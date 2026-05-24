# Drift Compensation & Smooth Reset Guide

## Overview

This guide explains the improvements made to handle:
1. **Smooth reset/homing** - Gentle acceleration/deceleration when returning to home position
2. **Drift compensation** - Corrects for weight-induced rotation (tilt falling down, pan drifting)
3. **Accurate positioning** - Ensures motors move the same angle regardless of direction

## Key Features

### 1. Smooth Acceleration/Deceleration
- All motor movements now use acceleration ramping
- Prevents jerky movements and reduces mechanical stress
- Configurable via `MIN_STEP_DELAY`, `MAX_STEP_DELAY`, and `ACCEL_STEPS` in Arduino code

### 2. Drift Compensation
- Compensates for weight pulling the tilt motor down
- Can compensate for pan drift if needed
- Configurable via Arduino serial commands or Python config

### 3. Smooth Reset
- `HOME` command now uses smooth acceleration/deceleration
- Moves tilt first (heavier), then pan
- Resets both motors to (0°, 0°) position

## Calibration Process

### Step 1: Test Basic Movement
1. Upload the new Arduino sketch
2. Open serial monitor (9600 baud)
3. Test movements:
   ```
   SET_PAN:30
   SET_PAN:-30
   SET_PAN:0
   SET_TILT:20
   SET_TILT:-20
   SET_TILT:0
   ```

### Step 2: Identify Drift Direction
1. Move tilt to +20° (up)
2. Move tilt back to 0°
3. **Observe**: Does the tilt fall below 0°? If yes, you need DOWN compensation
4. Move tilt to -20° (down)
5. Move tilt back to 0°
6. **Observe**: Does the tilt stay at 0° or drift? Adjust UP compensation if needed

### Step 3: Calibrate Tilt Down Compensation
The tilt motor typically falls down due to weight. To calibrate:

1. **Method A - Using Serial Commands:**
   ```
   SET_TILT:0        # Start at home
   SET_TILT:-20      # Move down 20 degrees
   SET_TILT:0        # Move back up
   ```
   If tilt doesn't return to exactly 0°, increase DOWN compensation:
   ```
   SET_DRIFT_TILT_DOWN:2.5    # Try 2.5% extra steps when moving down
   SET_TILT:0                  # Test again
   SET_TILT:-20
   SET_TILT:0
   ```
   Adjust the value (2.0, 2.5, 3.0, etc.) until it returns to exactly 0°.

2. **Method B - Using Python Config:**
   Edit `config.py`:
   ```python
   TILT_DRIFT_COMPENSATION_DOWN = 2.5  # Adjust this value
   ```
   Then restart the application.

### Step 4: Calibrate Tilt Up Compensation (if needed)
If moving up doesn't reach the target (fighting weight):

1. Test:
   ```
   SET_TILT:0
   SET_TILT:20      # Move up
   SET_TILT:0       # Move back down
   ```
   If tilt doesn't reach exactly 20°, increase UP compensation:
   ```
   SET_DRIFT_TILT_UP:0.5    # Try 0.5% extra steps when moving up
   ```

### Step 5: Calibrate Pan Compensation (if needed)
Pan motors usually don't drift, but if yours does:

1. Test left movement:
   ```
   SET_PAN:0
   SET_PAN:-30      # Move left
   SET_PAN:0        # Move back right
   ```
   If pan doesn't return to 0°, adjust:
   ```
   SET_DRIFT_PAN_LEFT:0.5    # Extra steps when moving left
   ```

2. Test right movement:
   ```
   SET_PAN:0
   SET_PAN:30       # Move right
   SET_PAN:0        # Move back left
   ```
   If pan doesn't return to 0°, adjust:
   ```
   SET_DRIFT_PAN_RIGHT:0.5   # Extra steps when moving right
   ```

## Arduino Serial Commands

### Movement Commands
- `SET_PAN:X` - Set pan to X degrees (absolute)
- `SET_TILT:X` - Set tilt to X degrees (absolute)
- `PAN:X` - Move pan X degrees (relative)
- `TILT:X` - Move tilt X degrees (relative)
- `HOME` - Smooth reset to (0°, 0°)

### Calibration Commands
- `SET_DRIFT_TILT_DOWN:X` - Set tilt down compensation (X = percentage, e.g., 2.0 = 2%)
- `SET_DRIFT_TILT_UP:X` - Set tilt up compensation
- `SET_DRIFT_PAN_LEFT:X` - Set pan left compensation
- `SET_DRIFT_PAN_RIGHT:X` - Set pan right compensation
- `STATUS` - Show current position

### Other Commands
- `FIRE` - Trigger relay pulse
- `STOP` - Emergency stop (motors hold position)
- `ON` / `OFF` - Relay control

## Python Configuration

Edit `config.py` to set default drift compensation:

```python
# Drift Compensation (for weight-induced rotation)
PAN_DRIFT_COMPENSATION_LEFT = 0.0   # Extra steps when moving left
PAN_DRIFT_COMPENSATION_RIGHT = 0.0   # Extra steps when moving right
TILT_DRIFT_COMPENSATION_UP = 0.0     # Extra steps when moving up
TILT_DRIFT_COMPENSATION_DOWN = 2.0   # Extra steps when moving down (weight pulls down)
```

## How It Works

### Drift Compensation Formula
```
Total Steps = Base Steps × (1 + Compensation Factor)
```

Example:
- Moving tilt down 20° with 2.0% compensation:
  - Base steps = 20 × 1.11 = 22.2 steps
  - Extra steps = 22.2 × 0.02 = 0.444 steps
  - Total steps = 22.2 + 0.444 ≈ 23 steps

### Smooth Reset Sequence
1. Calculate distance to home (0°, 0°)
2. Move tilt first (heavier, needs more care)
3. Move pan second
4. Both movements use acceleration/deceleration ramping
5. Position tracking updated to (0°, 0°)

## Troubleshooting

### Problem: Tilt still falls down after power-off
**Solution**: Stepper motors hold position when powered. For power-off protection:
- Consider mechanical brakes
- Use servo motors with position feedback
- Add limit switches for safety

### Problem: Movements are too slow/fast
**Solution**: Adjust acceleration parameters in Arduino code:
```cpp
unsigned int MIN_STEP_DELAY = 200;    // Lower = faster (minimum 100)
unsigned int MAX_STEP_DELAY = 800;    // Lower = faster start
unsigned int ACCEL_STEPS = 50;        // More = smoother but slower
```

### Problem: Compensation values don't work
**Solution**: 
1. Make sure you're testing with the actual weight/camera attached
2. Test multiple times and average the results
3. Fine-tune in small increments (0.1-0.5%)
4. Check motor wiring and step calibration

### Problem: Position tracking is wrong
**Solution**:
1. Always start from HOME position (0°, 0°)
2. Use `STATUS` command to verify Arduino's internal position
3. Ensure Python controller's `_current_pan` and `_current_tilt` match Arduino
4. Reset if positions drift: `HOME` command

## Best Practices

1. **Always start from HOME**: Run `HOME` command on startup
2. **Calibrate with actual weight**: Test with camera/weight attached
3. **Test both directions**: Verify accuracy moving both up/down and left/right
4. **Use smooth reset**: Always use `HOME` command instead of manually setting to 0
5. **Monitor position**: Use `STATUS` command periodically to verify accuracy
6. **Fine-tune gradually**: Adjust compensation in small increments

## Example Calibration Session

```
# 1. Start at home
HOME

# 2. Test tilt down
SET_TILT:-20
SET_TILT:0
# Observe: tilt ends at -2° (drifted down)

# 3. Increase down compensation
SET_DRIFT_TILT_DOWN:2.5

# 4. Test again
SET_TILT:-20
SET_TILT:0
# Observe: tilt ends at -1° (better, but still drifting)

# 5. Increase more
SET_DRIFT_TILT_DOWN:3.0

# 6. Test again
SET_TILT:-20
SET_TILT:0
# Observe: tilt ends at 0° (perfect!)

# 7. Save to config.py
TILT_DRIFT_COMPENSATION_DOWN = 3.0
```

## Technical Details

### Acceleration Algorithm
- **Acceleration Phase**: Steps 0 to ACCEL_STEPS
  - Delay decreases from MAX_STEP_DELAY to MIN_STEP_DELAY
- **Cruise Phase**: Constant speed at MIN_STEP_DELAY
- **Deceleration Phase**: Delay increases back to MAX_STEP_DELAY

### Position Tracking
- Arduino maintains `currentPan` and `currentTilt` variables
- Python controller tracks `_current_pan` and `_current_tilt`
- Both should stay synchronized
- Use `HOME` command to resync if they drift

### Thread Safety
- Arduino commands are processed sequentially (no threading issues)
- Python sends commands with throttling (20 Hz max)
- UI updates are thread-safe via Qt signals

---

**Last Updated**: 2024
**Version**: 2.0 - Robust with drift compensation
