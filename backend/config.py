"""
Configuration module for the Pan-Tilt Camera Controller application.
Centralize all configuration here for easy modification and extension.
"""

# Video Streaming Configuration
VIDEO_OUTPUT_WIDTH = 640
VIDEO_OUTPUT_HEIGHT = 480
VIDEO_FPS_TARGET = 60
VIDEO_BUFFER_SIZE = 1  # Minimal buffering for low latency

# Detection Configuration
DETECTION_ENABLED = True
YOLO_MODEL_PATH = "backend/models/yolov8n.pt"  # Will auto-download if not present
YOLO_CONFIDENCE_THRESHOLD = 0.35
YOLO_MAX_DETECTIONS = 50
# Preferred device for YOLO/CLIP. Options: "auto", "cpu", "cuda", "cuda:0", etc.
# Leave as "auto" to let the app pick GPU when PyTorch reports availability.
YOLO_DEVICE = "auto"
# Use half precision on GPU (keep False on ROCm if you hit stability issues)
YOLO_USE_HALF = False
TARGET_CLASS_NAME = "civilian"  # class to count as hostile/target
DRAW_ONLY_TARGET_CLASS = False  # show ALL labels; still count only TARGET_CLASS_NAME

# Detection smoothing / performance
MIN_PERSON_BOX_AREA_RATIO = 0.002  # ignore tiny person boxes (<0.2% of frame area)
CLIP_FRAME_STRIDE = 3              # run CLIP every N frames to reduce latency

# Serial Communication Configuration
SERIAL_BAUDRATE = 9600
SERIAL_TIMEOUT = 0.5
# Pan/Tilt angle limits for your UI + Arduino
PAN_RANGE = (-190, 190)
TILT_RANGE = (-135, 135)



# Display Configuration
DISPLAY_FPS = 120  # Target display refresh rate (higher = smoother, no delay)
FPS_UPDATE_INTERVAL = 1000  # milliseconds between FPS updates (reduce logging overhead)

# Pan/Tilt Control
PAN_TILT_SEND_INTERVAL = 0.15 # ~8 Hz max command rate (seconds) - slower for stability with camera latency

# Drift Compensation (for weight-induced rotation)
# These values are multipliers applied to step counts to compensate for drift
# Adjust based on your motor/weight setup (calibrate using Arduino commands)
PAN_DRIFT_COMPENSATION_LEFT = 0.0   # Extra steps when moving left (negative pan)
PAN_DRIFT_COMPENSATION_RIGHT = 0.0  # Extra steps when moving right (positive pan)
TILT_DRIFT_COMPENSATION_UP = 0.0    # Extra steps when moving up (positive tilt)
TILT_DRIFT_COMPENSATION_DOWN = 0.0  # Extra steps when moving down (negative tilt) - weight pulls down

# Smooth Reset/Homing Settings
SMOOTH_RESET_ENABLED = True          # Use smooth acceleration/deceleration for reset
RESET_SPEED_FACTOR = 0.8             # Reset speed multiplier (0.5-1.0, lower = slower/smoother)

# Camera Field of View (for tracking calculations)
CAMERA_PAN_FOV = 60.0   # Horizontal FOV in degrees (typical webcam/IP camera)
CAMERA_TILT_FOV = 45.0  # Vertical FOV in degrees (typical webcam/IP camera)

# Tracking Control Gains
TRACKING_P_GAIN = 0.12              # Proportional gain (lower = smoother, less overshoot)
TRACKING_MAX_SPEED_DEG = 3.0        # Max degrees per command (hard clamp)
TRACKING_ALPHA = 0.35               # EMA smoothing: 0=no smoothing, 1=no response
TRACKING_DEADZONE_PX = 15           # Dead zone in pixels (no movement inside this radius)
TRACKING_DEADZONE_EXIT_PX = 20      # Hysteresis: must move this far outside to re-engage
TRACKING_MIN_STEP_DEG = 1           # Minimum step when movement is needed but rounds to 0
TRACKING_FAR_P_GAIN = 0.08          # Lower gain for far/small targets to reduce hunting
TRACKING_FAR_MAX_SPEED_DEG = 1.5    # Slower far-target motion for steadier tracking
TRACKING_FAR_DEADZONE_PX = 20       # Slightly larger dead zone for far targets
TRACKING_FAR_BOX_AREA_RATIO = 0.01  # At or below this ratio, treat target as far
TRACKING_NEAR_BOX_AREA_RATIO = 0.08 # At or above this ratio, treat target as near
TRACKING_LOG_INTERVAL_SEC = 0.8     # Throttle tracking log spam in the UI
TRACKING_DEBUG = False              # Enable verbose console debugging for tracker internals
TRACKING_RETURN_TO_CENTER = True    # Slowly return to 0,0 when target is lost
TRACKING_RETURN_SPEED_DEG = 1       # Degrees per step when returning to center
# Approximate end-to-end camera latency (seconds). Used to further damp tracking.
CAMERA_LATENCY_SEC = 0.3
# Default Camera URL (can be overridden in UI)
# Updated to working TP-Link RTSP path discovered by probe
DEFAULT_CAMERA_URL = "rtsp://admin:123456@192.168.0.102:554/stream1"

# Hardware Acceleration (auto-detected)
USE_VAAPI = False  # AMD/Intel GPU: change if using hardware accel

# RTSP pipe FPS (when using ffmpeg fallback)
PIPE_FPS = 30

# Detection throttling (process every Nth frame for parallel processing)
# Lower = more detection but more CPU. Higher = less detection but smoother video
DETECTION_FRAME_STRIDE = 1  # Process every 2nd frame (good balance)

# YOLO inference image size
YOLO_IMAGE_SIZE = 1080

# Force using the ffmpeg rawvideo pipe. Helpful if OpenCV backends are missing.
FORCE_PIPE = True  # use ffmpeg raw pipe for more consistent, lower-latency RTSP handling

# Application Window
WINDOW_TITLE = "SAWS"
WINDOW_WIDTH = 500
WINDOW_HEIGHT = 500

# MPU6050 Configuration
USE_MPU6050_TILT = True  # Enable reading dynamic tilt from MPU6050 sensor
MPU6050_READ_INTERVAL = 500  # Read tilt every N milliseconds (200ms = 5Hz, more responsive for button control)
USE_MPU6050_FOR_CONTROL = False  # Use MPU6050 tilt for motor control (stabilization)
# If True, the UI tilt slider/value will be driven by the MPU6050 reading
# (buttons still send motor commands; MPU updates the displayed angle).
USE_MPU6050_DRIVES_UI_TILT = True

