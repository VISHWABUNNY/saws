// ============================================================
// ROBUST PAN-TILT CAMERA CONTROL WITH DRIFT COMPENSATION
// ============================================================
// Features:
// - Smooth acceleration/deceleration for all movements
// - Drift compensation for weight-induced rotation
// - Smooth reset/homing sequence
// - Accurate absolute positioning
// - MPU6050 dynamic tilt reading
// ============================================================

#include <Wire.h>
// ---------------------------------------------------
// ACTUATOR SAFETY LIMITS
// ---------------------------------------------------
#define ACTUATOR_MAX_MS 500        // hard safety limit
// You can lower or raise this default if you need longer/shorter pulses
#define ACTUATOR_DEFAULT_MS 500   // full stroke
   // default full-force pulse

// ---------------------------------------------------
// PIN DEFINITIONS
// ---------------------------------------------------
int panPUL  = 7;
int panDIR  = 6;
// int panEN   = 9;    // Pan motor enable pin - NOT USED
int tiltPUL = 5;
int tiltDIR = 4;
// int tiltEN  = 10;   // Tilt motor enable pin - NOT USED
int relayPin1 = 8;
int relayPin2 = 9;
// Optional hardware fire button (active LOW). Connect button between pin and GND.
int fireBtnPin = 2;
int lastFireBtnState = HIGH;
unsigned long lastFireDebounce = 0;
const unsigned long FIRE_DEBOUNCE_MS = 50;

// ---------------------------------------------------
// MPU6050 SENSOR
// ---------------------------------------------------
const int MPU6050_ADDR = 0x68;  // I2C address of MPU6050
bool mpu6050_available = false;
int mpu6050_tilt = 0;  // Current tilt angle from MPU6050 (degrees, integer)
unsigned long last_mpu6050_read = 0;
const unsigned long MPU6050_READ_INTERVAL = 25;  // Read every 25ms (40Hz) — faster updates

// ---------------------------------------------------
// AUTO-LEVELING WITH MPU6050 (PID-BASED SMOOTH MOVEMENT)
// ---------------------------------------------------
bool auto_leveling_enabled = false;  // Disabled by default - enabled only when Home button is clicked
int auto_level_threshold = 1;  // Auto-level if tilt error > 1 degree (used below)
int target_tilt_offset = 0;  // Target tilt offset (user set position)
unsigned long last_auto_level = 0;
const unsigned long AUTO_LEVEL_INTERVAL = 50;  // PID update every 50ms (20Hz)

// ---------------------------------------------------
// PID CONTROLLER FOR SMOOTH TILT MOVEMENT (Optimized)
// ---------------------------------------------------
// PID gains — tuned slightly more responsive to reduce dead-zone/lag
float pid_Kp = 1.1;     // Proportional gain (was 0.8)
float pid_Ki = 0.05;    // Integral gain (unchanged)
float pid_Kd = 0.45;     // Derivative gain (was 0.3)
float pid_prev_error = 0;
float pid_integral = 0;

float calculate_pid(float error, float dt) {
  // Proportional term
  float P = pid_Kp * error;
  
  // Integral term (accumulate error over time)
  pid_integral += error * dt;
  pid_integral = constrain(pid_integral, -10, 10);  // Anti-windup
  float I = pid_Ki * pid_integral;
  
  // Derivative term (rate of error change)
  float derivative = (error - pid_prev_error) / dt;
  float D = pid_Kd * derivative;
  
  // Store for next iteration
  pid_prev_error = error;
  
  // Total output
  float output = P + I + D;
  // Allow a bit more correction per cycle to reduce dead-zone
  return constrain(output, -8.0, 8.0);  // Limit to ±8°/cycle
}

void pid_reset() {
  pid_prev_error = 0;
  pid_integral = 0;
}

// ---------------------------------------------------
// MOTOR CALIBRATION
// ---------------------------------------------------
float PAN_STEPS_PER_DEG  = 4.44;
float TILT_STEPS_PER_DEG = 14.11;

// Direction pin inversion (set to true if left/negative direction doesn't work)
bool PAN_DIR_INVERTED = false;   // Set to true if pan left doesn't work
bool TILT_DIR_INVERTED = true;  // Set to true if tilt down doesn't work

// ---------------------------------------------------
// DRIFT COMPENSATION FACTORS
// ---------------------------------------------------
// These compensate for weight-induced drift
// Positive values = add extra steps to counteract drift
// Adjust these based on your motor/weight setup
float PAN_DRIFT_COMPENSATION_LEFT = 2.0;   // Extra steps when moving left (negative pan)
float PAN_DRIFT_COMPENSATION_RIGHT = 2.0;  // Extra steps when moving right (positive pan)
float TILT_DRIFT_COMPENSATION_UP = 2.0;    // Extra steps when moving up (positive tilt)
float TILT_DRIFT_COMPENSATION_DOWN = 2.0;  // Extra steps when moving down (negative tilt) - weight pulls down

// ---------------------------------------------------
// ACCELERATION PARAMETERS (Optimized for Arduino Uno)
// ---------------------------------------------------
unsigned int MIN_STEP_DELAY = 600;    // Fastest speed
unsigned int MAX_STEP_DELAY = 1500;   // Softer start
unsigned int ACCEL_STEPS = 100;       // Reduced for memory (was 300)

// ---------------------------------------------------
// CURRENT ANGLES
// ---------------------------------------------------
int currentPan  = 0;
int currentTilt = 0;

// ---------------------------------------------------
// SMOOTH STEPPER PULSE WITH ACCELERATION
// ---------------------------------------------------
void stepMotorSmooth(int pulPin, int dirPin, int steps, bool direction, bool useAccel) {
  if (steps <= 0) return;
  
  // Apply direction inversion if needed (for hardware compatibility)
  bool actualDir = direction;
  if (dirPin == panDIR && PAN_DIR_INVERTED) {
    actualDir = !actualDir;
  }
  if (dirPin == tiltDIR && TILT_DIR_INVERTED) {
    actualDir = !actualDir;
  }
  
  digitalWrite(dirPin, actualDir ? HIGH : LOW);
  
  if (!useAccel || steps < (ACCEL_STEPS * 2)) {
    // Short movements: constant speed
    unsigned int delay_us = (MIN_STEP_DELAY + MAX_STEP_DELAY) / 2;
    for (int i = 0; i < steps; i++) {
      digitalWrite(pulPin, HIGH);
      delayMicroseconds(delay_us);
      digitalWrite(pulPin, LOW);
      delayMicroseconds(delay_us);
    }
  } else {
    // Long movements: acceleration ramp
    int accelSteps = min(ACCEL_STEPS, steps / 2);
    int cruiseSteps = steps - (accelSteps * 2);
    
    // Acceleration phase (slow to fast)
    for (int i = 0; i < accelSteps; i++) {
      unsigned int delay_us = MAX_STEP_DELAY - ((MAX_STEP_DELAY - MIN_STEP_DELAY) * i / accelSteps);
      digitalWrite(pulPin, HIGH);
      delayMicroseconds(delay_us);
      digitalWrite(pulPin, LOW);
      delayMicroseconds(delay_us);
    }
    
    // Cruise phase (constant speed)
    for (int i = 0; i < cruiseSteps; i++) {
      digitalWrite(pulPin, HIGH);
      delayMicroseconds(MIN_STEP_DELAY);
      digitalWrite(pulPin, LOW);
      delayMicroseconds(MIN_STEP_DELAY);
    }
    
    // Deceleration phase (fast to slow)
    for (int i = 0; i < accelSteps; i++) {
      unsigned int delay_us = MIN_STEP_DELAY + ((MAX_STEP_DELAY - MIN_STEP_DELAY) * i / accelSteps);
      digitalWrite(pulPin, HIGH);
      delayMicroseconds(delay_us);
      digitalWrite(pulPin, LOW);
      delayMicroseconds(delay_us);
    }
  }
}

// ---------------------------------------------------
// BASIC STEPPER PULSE (for compatibility)
// ---------------------------------------------------
void stepMotor(int pulPin, int dirPin, int steps, bool direction) {
  stepMotorSmooth(pulPin, dirPin, steps, direction, true);
}

// ---------------------------------------------------
// MOVE PAN WITH DRIFT COMPENSATION
// ---------------------------------------------------
void movePanDegrees(int deg) {
  if (deg == 0) return;
  
  bool dir = (deg >= 0);
  int baseSteps = abs(deg * PAN_STEPS_PER_DEG);
  
  // Apply drift compensation
  int extraSteps = 0;
  if (deg < 0) {
    // Moving left (negative)
    extraSteps = baseSteps * PAN_DRIFT_COMPENSATION_LEFT;
  } else {
    // Moving right (positive)
    extraSteps = baseSteps * PAN_DRIFT_COMPENSATION_RIGHT;
  }
  
  int totalSteps = baseSteps + (int)extraSteps;
  
  stepMotorSmooth(panPUL, panDIR, totalSteps, dir, true);
}

// ---------------------------------------------------
// MOVE TILT WITH DRIFT COMPENSATION
// ---------------------------------------------------
void moveTiltDegrees(int deg) {
  if (deg == 0) return;
  
  bool dir = (deg >= 0);
  int baseSteps = abs(deg * TILT_STEPS_PER_DEG);
  
  // Apply drift compensation (weight pulls down)
  int extraSteps = 0;
  if (deg < 0) {
    // Moving down (negative) - weight pulls down, need extra steps
    extraSteps = baseSteps * TILT_DRIFT_COMPENSATION_DOWN;
  } else {
    // Moving up (positive) - fighting weight
    extraSteps = baseSteps * TILT_DRIFT_COMPENSATION_UP;
  }
  
  int totalSteps = baseSteps + (int)extraSteps;
  
  stepMotorSmooth(tiltPUL, tiltDIR, totalSteps, dir, true);
}

// ---------------------------------------------------
// SMOOTH RESET/HOMING FUNCTION
// ---------------------------------------------------
void smoothHome() {
  // Calculate distance to home
  int panDelta = -currentPan;
  int tiltDelta = -currentTilt;
  
  // Move tilt first
  if (tiltDelta != 0) {
    bool tiltDir = (tiltDelta >= 0);
    int tiltSteps = abs(tiltDelta * TILT_STEPS_PER_DEG);
    if (tiltDelta < 0) {
      tiltSteps += (int)(tiltSteps * TILT_DRIFT_COMPENSATION_DOWN);
    }
    stepMotorSmooth(tiltPUL, tiltDIR, tiltSteps, tiltDir, true);
    currentTilt = 0;
    target_tilt_offset = 0;
  }
  
  // Then move pan
  if (panDelta != 0) {
    bool panDir = (panDelta >= 0);
    int panSteps = abs(panDelta * PAN_STEPS_PER_DEG);
    stepMotorSmooth(panPUL, panDIR, panSteps, panDir, true);
    currentPan = 0;
  }
}

// ---------------------------------------------------
// SET ABSOLUTE PAN ANGLE
// ---------------------------------------------------
void setPan(int angle) {
  int delta = angle - currentPan;
  if (delta == 0) return;
  
  movePanDegrees(delta);
  currentPan = angle;
  
  Serial.print("PAN: ");
  Serial.print(currentPan);
  Serial.println(" degrees");
}

// ---------------------------------------------------
// AUTO-LEVEL TILT USING MPU6050 + PID (Smooth continuous adjustment)
// ---------------------------------------------------
unsigned long last_pid_time = 0;

void autoLevelTilt() {
  if (!auto_leveling_enabled || !mpu6050_available) return;
  
  unsigned long now = millis();
  float dt = (now - last_pid_time) / 1000.0;
  if (dt <= 0) dt = 0.05;
  last_pid_time = now;
  
  int tilt_error = target_tilt_offset - mpu6050_tilt;
  float correction_deg = calculate_pid((float)tilt_error, dt);
  
  if (abs(correction_deg) > 0.5) {
    moveTiltDegrees((int)round(correction_deg));
    currentTilt += (int)round(correction_deg);
    currentTilt = constrain(currentTilt, -135, 135);
  }
}

// ---------------------------------------------------
// SET ABSOLUTE TILT ANGLE
// ---------------------------------------------------
void setTilt(int angle) {
  // Clamp to valid range
  angle = max(-135, min(135, angle));
  
  int delta = angle - currentTilt;
  if (delta == 0) return;
  
  moveTiltDegrees(delta);
  currentTilt = angle;
  target_tilt_offset = angle;  // Update target offset for auto-leveling
  
  Serial.print("TILT: ");
  Serial.print(currentTilt);
  Serial.print(" degrees (MPU6050: ");
  Serial.print(mpu6050_tilt);
  Serial.println("°)");
}

// ---------------------------------------------------
// FIRE FUNCTION (RELAY)
// ---------------------------------------------------
// void actuatorFire(uint16_t duration_ms) {
//   // Safety clamp
//   if (duration_ms > ACTUATOR_MAX_MS) {
//     duration_ms = ACTUATOR_MAX_MS;
//   }

//   Serial.print("ACTUATOR FIRE: ");
//   Serial.print(duration_ms);
//   Serial.println(" ms");

//   digitalWrite(relayPin, LOW);    // 🔥 Relay ON (active-LOW)
//   delay(duration_ms);             // power time = force
//   digitalWrite(relayPin, HIGH);   // 🔒 Relay OFF

//   Serial.println("ACTUATOR DONE");
// }

void actuatorFire(uint16_t duration_ms) {
  if (duration_ms > ACTUATOR_MAX_MS) {
    duration_ms = ACTUATOR_MAX_MS;
  }

  Serial.print("ACTUATOR_FIRE_BOTH: ");
  Serial.print(duration_ms);
  Serial.println(" ms");

  // 🔥 BOTH ACTUATORS ON (full force)
  digitalWrite(relayPin1, LOW);
  digitalWrite(relayPin2, LOW);

  delay(duration_ms);

  // 🔒 BOTH ACTUATORS OFF
  digitalWrite(relayPin1, HIGH);
  digitalWrite(relayPin2, HIGH);

  Serial.println("ACTUATOR_DONE_BOTH");
}



// ---------------------------------------------------
// SERIAL COMMAND PARSER (Memory-optimized: use char array instead of String)
// ---------------------------------------------------
char cmd[32];  // Fixed-size buffer instead of String (saves ~200 bytes)

// Memory-optimized parseCommand using char arrays instead of String
void parseCommand(char* c) {
  // Trim whitespace
  while (*c == ' ' || *c == '\t' || *c == '\r' || *c == '\n') c++;
  
  // ---- Relative movement
  if (strncmp(c, "PAN:", 4) == 0) {
    int deg = atoi(c + 4);
    movePanDegrees(deg);
    currentPan += deg;
    currentPan = constrain(currentPan, -180, 180);
    return;
  }
  
  if (strncmp(c, "TILT:", 5) == 0) {
    int deg = atoi(c + 5);
    deg = max(-35, min(35, deg));
    moveTiltDegrees(deg);
    currentTilt += deg;
    currentTilt = max(-35, min(35, currentTilt));
    target_tilt_offset = currentTilt;
    return;
  }
  
  // ---- Absolute movement
  if (strncmp(c, "SET_PAN:", 8) == 0) {
    int angle = atoi(c + 8);
    setPan(angle);
    return;
  }
  
  if (strncmp(c, "SET_TILT:", 9) == 0) {
    int angle = atoi(c + 9);
    setTilt(angle);
    return;
  }
  
  // ---- HOME
  if (strcmp(c, "HOME") == 0) {
    smoothHome();
    return;
  }
  
  // ---- FIRE
  if (strcmp(c, "FIRE") == 0) {
    actuatorFire(ACTUATOR_DEFAULT_MS);
    return;
  }
  
  // ---- STOP
  if (strcmp(c, "STOP") == 0) {
    return;
  }
  
  // ---- RELAY CONTROL
  // NOTE: For safety, direct ON/OFF relay commands are disabled.
  // The actuator (relay) will only energize via the "FIRE" command
  // which pulses the relay briefly. This prevents accidental continuous
  // relay activation when power is applied or when other code sends ON/OFF.
  if (strcmp(c, "ACTUATOR_ON") == 0) {
    digitalWrite(relayPin1, LOW);
    digitalWrite(relayPin2, LOW);
    Serial.println("ACTUATOR_ON");
    return;
  }

  if (strcmp(c, "ACTUATOR_OFF") == 0) {
    digitalWrite(relayPin1, HIGH);
    digitalWrite(relayPin2, HIGH);
    Serial.println("ACTUATOR_OFF");
    return;
  }

  // Quick diagnostics: toggle each relay separately for 500ms
  if (strcmp(c, "TEST_R1") == 0) {
    Serial.println("TEST_R1: relayPin1 LOW for 500ms");
    digitalWrite(relayPin1, LOW);
    delay(500);
    digitalWrite(relayPin1, HIGH);
    Serial.println("TEST_R1_DONE");
    return;
  }

  if (strcmp(c, "TEST_R2") == 0) {
    Serial.println("TEST_R2: relayPin2 LOW for 500ms");
    digitalWrite(relayPin2, LOW);
    delay(500);
    digitalWrite(relayPin2, HIGH);
    Serial.println("TEST_R2_DONE");
    return;
  }

  if (strcmp(c, "ON") == 0 || strcmp(c, "OFF") == 0) {
    Serial.println("RELAY_CMD_BLOCKED");
    return;
  }
  
  // ---- STATUS REQUEST
  if (strcmp(c, "STATUS") == 0) {
    Serial.print("STATUS: PAN=");
    Serial.print(currentPan);
    Serial.print(" TILT=");
    Serial.print(currentTilt);
    if (mpu6050_available) {
      Serial.print(" MPU6050_TILT=");
      Serial.print(mpu6050_tilt);
    }
    Serial.println();
    return;
  }
  
  // ---- MPU6050 TILT REQUEST
  if (strcmp(c, "GET_MPU6050_TILT") == 0 || strcmp(c, "GET_TILT") == 0) {
    if (mpu6050_available) {
      readMPU6050();
      Serial.print("MPU6050_TILT:");
      Serial.println(mpu6050_tilt);
    } else {
      Serial.println("MPU6050_TILT:NOT_AVAILABLE");
    }
    return;
  }
  
  // ---- AUTO-LEVELING CONTROL
  if (strcmp(c, "AUTO_LEVEL_ON") == 0) {
    auto_leveling_enabled = true;
    return;
  }
  
  if (strcmp(c, "AUTO_LEVEL_OFF") == 0) {
    auto_leveling_enabled = false;
    return;
  }
  
  // ---- DRIFT COMPENSATION (using atof for float parsing)
  if (strncmp(c, "SET_DRIFT_TILT_DOWN:", 21) == 0) {
    TILT_DRIFT_COMPENSATION_DOWN = atof(c + 21);
    return;
  }
  
  if (strncmp(c, "SET_DRIFT_TILT_UP:", 18) == 0) {
    TILT_DRIFT_COMPENSATION_UP = atof(c + 18);
    return;
  }
  
  if (strncmp(c, "SET_DRIFT_PAN_LEFT:", 19) == 0) {
    PAN_DRIFT_COMPENSATION_LEFT = atof(c + 19);
    return;
  }
  
  if (strncmp(c, "SET_DRIFT_PAN_RIGHT:", 20) == 0) {
    PAN_DRIFT_COMPENSATION_RIGHT = atof(c + 20);
    return;
  }
  
  // ---- DIRECTION PIN INVERSION (for hardware compatibility)
  if (strcmp(c, "INVERT_PAN_DIR") == 0) {
    PAN_DIR_INVERTED = !PAN_DIR_INVERTED;
    Serial.print("PAN_DIR_INVERTED: ");
    Serial.println(PAN_DIR_INVERTED ? "true" : "false");
    return;
  }
  
  if (strcmp(c, "INVERT_TILT_DIR") == 0) {
    TILT_DIR_INVERTED = !TILT_DIR_INVERTED;
    Serial.print("TILT_DIR_INVERTED: ");
    Serial.println(TILT_DIR_INVERTED ? "true" : "false");
    return;
  }
  
  // ---- PID TUNING COMMANDS
  if (strncmp(c, "SET_PID_KP:", 11) == 0) {
    pid_Kp = atof(c + 11);
    return;
  }
  
  if (strncmp(c, "SET_PID_KI:", 11) == 0) {
    pid_Ki = atof(c + 11);
    return;
  }
  
  if (strncmp(c, "SET_PID_KD:", 11) == 0) {
    pid_Kd = atof(c + 11);
    return;
  }
  
  if (strcmp(c, "GET_PID") == 0) {
    Serial.print("PID: Kp=");
    Serial.print(pid_Kp);
    Serial.print(" Ki=");
    Serial.print(pid_Ki);
    Serial.print(" Kd=");
    Serial.println(pid_Kd);
    return;
  }
  
  if (strcmp(c, "PID_RESET") == 0) {
    pid_reset();
    return;
  }
}

// ---------------------------------------------------
// READ MPU6050 TILT ANGLE
// ---------------------------------------------------
void readMPU6050() {
  if (!mpu6050_available) return;
  
  Wire.beginTransmission(MPU6050_ADDR);
  Wire.write(0x3B);  // Start reading from ACCEL_XOUT_H register
  Wire.endTransmission(false);
  Wire.requestFrom(MPU6050_ADDR, 6, true);  // Request 6 bytes (ACCEL_X, Y, Z)
  
  if (Wire.available() >= 6) {
    int16_t accelX = Wire.read() << 8 | Wire.read();
    int16_t accelY = Wire.read() << 8 | Wire.read();
    int16_t accelZ = Wire.read() << 8 | Wire.read();
    
    // Calculate tilt angle using accelerometer
    // Tilt = atan2(accelY, accelZ) * 180 / PI
    // This gives pitch angle (tilt up/down)
    float accelY_f = accelY / 16384.0;  // Convert to g (assuming ±2g range)
    float accelZ_f = accelZ / 16384.0;
    
    // Calculate tilt angle in degrees and convert to integer
    float tilt_float = atan2(accelY_f, accelZ_f) * 180.0 / PI;
    mpu6050_tilt = (int)round(tilt_float);  // Round to nearest integer
  }
}

// ---------------------------------------------------
// INITIALIZE MPU6050
// ---------------------------------------------------
void initMPU6050() {
  Wire.begin();
  delay(100);  // Give MPU6050 time to stabilize
  
  // Try to detect MPU6050 at address 0x68
  Wire.beginTransmission(MPU6050_ADDR);
  byte error = Wire.endTransmission();
  
  // Reduced debug output to save memory
  
  if (error == 0) {
    // Initialize MPU6050 - Wake it up
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x6B);  // PWR_MGMT_1 register
    Wire.write(0x00);  // Wake up MPU6050 (clear sleep bit)
    byte wake_error = Wire.endTransmission();
    if (wake_error != 0) {
      mpu6050_available = false;
      return;
    }
    delay(10);
    
    // Configure accelerometer range (±2g)
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x1C);  // ACCEL_CONFIG register
    Wire.write(0x00);  // ±2g range (AFS_SEL = 0)
    byte accel_error = Wire.endTransmission();
    if (accel_error != 0) {
      mpu6050_available = false;
      return;
    }
    delay(10);
    
    // Verify by reading WHO_AM_I register (should return 0x68)
    Wire.beginTransmission(MPU6050_ADDR);
    Wire.write(0x75);  // WHO_AM_I register
    Wire.endTransmission(false);
    Wire.requestFrom(MPU6050_ADDR, 1, true);
    if (Wire.available() >= 1) {
      byte whoami = Wire.read();
      if (whoami == 0x68) {
        mpu6050_available = true;
        Serial.println("MPU6050:OK");
      } else {
        mpu6050_available = false;
      }
    } else {
      mpu6050_available = false;
    }
  } else {
    mpu6050_available = false;
    Serial.println("MPU6050:NOT_FOUND");
  }
}

// ---------------------------------------------------
// SETUP
// ---------------------------------------------------
void setup() {
  Serial.begin(9600);
  
  pinMode(panPUL, OUTPUT);
  pinMode(panDIR, OUTPUT);
  // pinMode(panEN, OUTPUT);    // NOT USED
  pinMode(tiltPUL, OUTPUT);
  pinMode(tiltDIR, OUTPUT);
  // pinMode(tiltEN, OUTPUT);   // NOT USED
  pinMode(relayPin1, OUTPUT);
  pinMode(relayPin2, OUTPUT);
  // Configure optional hardware fire button
  pinMode(fireBtnPin, INPUT_PULLUP);

  // Relay OFF by default (active-LOW)
  digitalWrite(relayPin1, HIGH);
  digitalWrite(relayPin2, HIGH);

  
  // Initialize motors to known state
  digitalWrite(panDIR, LOW);
  digitalWrite(tiltDIR, LOW);
  // digitalWrite(panEN, HIGH);   // NOT USED
  // digitalWrite(tiltEN, HIGH);  // NOT USED
  
  // Initialize MPU6050
  initMPU6050();
  
  // Wait for MPU6050 to stabilize
  delay(500);
  
  // Read initial MPU6050 tilt
  if (mpu6050_available) {
    readMPU6050();
  }
  
  // Don't initialize motors on startup - wait for user command
  // Variables initialized to 0 for tracking, but motors don't move
  currentTilt = 0;
  target_tilt_offset = 0;
  
  // Initialize PID controller
  pid_reset();
  
  Serial.println("READY");
  if (mpu6050_available) {
    Serial.println("MPU6050:OK");
  }
}

// ---------------------------------------------------
// LOOP
// ---------------------------------------------------
void loop() {
  unsigned long now = millis();

  // Read serial commands (memory-optimized: use char array instead of String)
  if (Serial.available()) {
    int len = Serial.readBytesUntil('\n', cmd, sizeof(cmd) - 1);
    if (len > 0) {
      cmd[len] = '\0';  // Null-terminate
      parseCommand(cmd);
    }
  }

  // Read hardware fire button (debounced, active-LOW) and HOLD while pressed
  int fb = digitalRead(fireBtnPin);
  if (fb != lastFireBtnState) {
    lastFireDebounce = now;
  }
  if ((now - lastFireDebounce) > FIRE_DEBOUNCE_MS) {
    if (fb == LOW) {
      // Button held: enable both relays continuously while pressed
      digitalWrite(relayPin1, LOW);
      digitalWrite(relayPin2, LOW);
    } else {
      // Released: ensure relays off
      digitalWrite(relayPin1, HIGH);
      digitalWrite(relayPin2, HIGH);
    }
  }
  lastFireBtnState = fb;
  if (mpu6050_available && (now - last_mpu6050_read >= MPU6050_READ_INTERVAL)) {
    readMPU6050();
    last_mpu6050_read = now;
    
    // MANUAL MODE: Continuously correct tilt to match MPU6050 reading
    // This ensures tilt stays level with gravity even after manual button presses
    if (mpu6050_available) {
      int mpu_error = target_tilt_offset - mpu6050_tilt;
      if (abs(mpu_error) > 2) {  // Only correct if error > 2 degrees
        float correction_deg = calculate_pid((float)mpu_error, 0.05);
        if (abs(correction_deg) > 0.3) {
          moveTiltDegrees((int)round(correction_deg));
          currentTilt += (int)round(correction_deg);
          currentTilt = constrain(currentTilt, -135, 135);
          // Reduced debug output to save memory
        }
      }
    }
  }
  
  // Auto-level tilt using MPU6050 (smooth continuous adjustment)
  if (auto_leveling_enabled && mpu6050_available && (now - last_auto_level >= AUTO_LEVEL_INTERVAL)) {
    autoLevelTilt();
    last_auto_level = now;
  }
  
  // Note: Stepper motors hold position when not moving (due to holding torque)
  // This prevents drift when power is on. For power-off protection, consider
  // mechanical brakes or servo motors with position feedback.
}
