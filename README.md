# SAWS - Pan-Tilt Camera Controller with AI Detection

A real-time pan-tilt camera control system with AI-powered person detection and automatic tracking capabilities. Built with PyQt5, YOLOv8, and Arduino integration.

## 📋 Table of Contents

- [Overview](#overview)
- [Features](#features)
- [System Architecture](#system-architecture)
- [How It Works](#how-it-works)
- [Installation](#installation)
- [Hardware Setup](#hardware-setup)
- [Running the Application](#running-the-application)
- [Configuration](#configuration)
- [Operating Modes](#operating-modes)
- [Troubleshooting](#troubleshooting)
- [Project Structure](#project-structure)

---

## 🎯 Overview

SAWS (Smart Automated Weapon System) is a desktop application that provides real-time video streaming, AI-powered person detection, and automated pan-tilt camera control. The system can operate in three modes:

- **Manual Mode**: Full manual control via sliders and buttons
- **Semi-Auto Mode**: AI detects persons and automatically tracks them by adjusting pan/tilt
- **Full Auto Mode**: Fully automated operation (future implementation)

The system uses YOLOv8 for person detection, CLIP for classification (Indian vs Civilian), and communicates with an Arduino-based pan-tilt mechanism via serial communication.

---

## ✨ Features

### Core Capabilities

- **Real-time Video Streaming**: RTSP camera feed with low-latency display
- **AI Person Detection**: YOLOv8-based detection with GPU acceleration (CUDA/ROCm)
- **Person Classification**: CLIP-based classification (Indian Army vs Civilian)
- **Automatic Tracking**: Semi-automatic mode that centers detected persons in frame
- **Dual Motor Tilt Control**: Two tilt motors running in opposite directions for balanced movement
- **Serial Communication**: Direct control of Arduino-based pan-tilt mechanism
- **System Monitoring**: Real-time CPU, GPU, RAM, and health metrics
- **Modern UI**: Dark-themed gaming-style interface with real-time telemetry

### Technical Features

- **Multi-threaded Architecture**: Non-blocking video processing and detection
- **GPU Acceleration**: Automatic GPU detection (NVIDIA CUDA or AMD ROCm)
- **Throttled Commands**: Rate-limited motor commands to prevent overload
- **Smooth Display**: 120 FPS display refresh with detection overlay
- **Error Handling**: Robust error handling with graceful degradation

---

## 🏗️ System Architecture

### Component Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    PyQt5 GUI (Main Window)                   │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │Dashboard │  │Live Feed │  │Settings  │  │Weapon    │   │
│  │Panel     │  │Panel     │  │Panel     │  │Control   │   │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘   │
└──────────────────────┬──────────────────────────────────────┘
                       │ Qt Signals/Slots
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                    Controller (Backend)                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │VideoModel   │  │YoloDetector  │  │SerialModel   │      │
│  │(RTSP Stream)│  │(AI Detection)│  │(Arduino)     │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         SemiAutoTracker (Tracking Logic)             │   │
│  └──────────────────────────────────────────────────────┘   │
└──────────────────────┬──────────────────────────────────────┘
                       │ Serial Commands
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                    Arduino (Hardware)                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│  │Pan Motor │  │Tilt Motor│  │Tilt Motor│  │Fire Relay│   │
│  │          │  │   #1     │  │   #2     │  │          │   │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘   │
└─────────────────────────────────────────────────────────────┘
```

### Thread Architecture

1. **Main GUI Thread**: Handles all UI updates and user interactions
2. **Video Capture Thread**: Captures frames from RTSP stream
3. **Detection Thread**: Runs YOLO inference on captured frames
4. **Display Timer**: Updates video display at 120 FPS
5. **System Stats Timer**: Updates CPU/GPU/RAM metrics every second

---

## 🔄 How It Works

### 1. Application Startup

```
pan_tilt_app.py
    ↓
Sets CUDA_VISIBLE_DEVICES (if FORCE_CPU)
    ↓
Creates QApplication
    ↓
Creates MainWindow (view.py)
    ↓
Creates Controller (backend/controller.py)
    ↓
Initializes:
  - VideoModel (RTSP capture)
  - YoloDetector (AI model loading)
  - SerialModel (Arduino communication)
  - SemiAutoTracker (tracking logic)
  - Display Timer (120 FPS refresh)
```

### 2. Video Processing Flow

```
RTSP Camera
    ↓
VideoModel captures frame (worker thread)
    ↓
Frame stored in _latest_frame buffer
    ↓
Display Timer (GUI thread, 120 FPS)
    ↓
Draws detection boxes on frame
    ↓
Emits frame_ready signal
    ↓
MainWindow.display_frame() updates UI
```

### 3. Detection Flow

```
VideoModel captures frame
    ↓
Controller._on_frame() receives frame
    ↓
Submits to YoloDetector.process_frame() (async)
    ↓
YOLO inference on GPU/CPU
    ↓
CLIP classification (if enabled)
    ↓
YoloDetector emits detections signal
    ↓
Controller._on_detections() receives results
    ↓
Filters detections (person/indian/civilian)
    ↓
Stores in _detections list
    ↓
SemiAutoTracker.update_targets() selects best target
    ↓
Display Timer draws boxes on next frame
```

### 4. Semi-Auto Tracking Flow

```
Detection found → SemiAutoTracker.update_targets()
    ↓
Selects best person (largest, lowest in frame)
    ↓
State machine: IDLE → LOCKED → (tracking)
    ↓
Display Timer calls auto_track_target() (non-blocking)
    ↓
SemiAutoTracker.calculate_tracking_movement()
    ↓
Calculates pixel error (person center vs frame center)
    ↓
Converts to degrees using FOV
    ↓
Applies proportional gain (40% of error)
    ↓
Updates UI sliders
    ↓
Controller.on_pan_tilt() sends serial command
    ↓
Arduino receives SET_PAN:X, SET_TILT:Y
    ↓
Arduino moves motors to new position
```

### 5. Dual Motor Tilt Control

The tilt mechanism uses **two motors running in opposite directions**:

```
Tilt Command: +10 degrees (up)
    ↓
Motor 1: Rotates forward (DIR=HIGH)
Motor 2: Rotates backward (DIR=LOW)
    ↓
Both motors step simultaneously
    ↓
Result: Balanced tilt movement
```

**Arduino Implementation:**
- `tiltPUL=5, tiltDIR=4` (Motor 1)
- `tilt2PUL=3, tilt2DIR=2` (Motor 2)
- `stepTiltMotors()` function controls both motors in sync with opposite directions

---

## 📦 Installation

### Prerequisites

- **Python 3.8+** (Python 3.12 recommended)
- **Linux** (tested on Ubuntu/Debian)
- **GPU** (optional but recommended): NVIDIA GPU with CUDA or AMD GPU with ROCm
- **Arduino** with stepper motor drivers (for pan-tilt control)

### Step 1: Clone Repository

```bash
cd ~/Desktop/iaaiic/iaaiic_detection
```

### Step 2: Create Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Step 3: Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### Step 4: Download YOLO Model (Auto-downloads on first run)

The YOLOv8 model (`yolov8n.pt`) will be automatically downloaded on first run if not present.

### Step 5: Verify GPU Support (Optional)

```bash
# For NVIDIA CUDA
python -c "import torch; print(torch.cuda.is_available())"

# For AMD ROCm
python -c "import torch; print(torch.cuda.is_available())"  # ROCm also uses torch.cuda
```

---

## 🔧 Hardware Setup

### Arduino Configuration

1. **Upload Sketch**: Upload `sketch_oct31b/sketch_oct31b.ino` to your Arduino

2. **Pin Connections**:
   ```
   Pan Motor:
   - PUL: Pin 7
   - DIR: Pin 6
   
   Tilt Motor 1:
   - PUL: Pin 5
   - DIR: Pin 4
   
   Tilt Motor 2 (opposite direction):
   - PUL: Pin 3
   - DIR: Pin 2
   
   Fire Relay:
   - Pin 8
   ```

3. **Motor Calibration** (in `sketch_oct31b.ino`):
   ```cpp
   float PAN_STEPS_PER_DEG = 4.44;   // Adjust based on your motor
   float TILT_STEPS_PER_DEG = 1.11;  // Adjust based on your motor
   ```

4. **Serial Settings**:
   - Baudrate: 9600
   - Port: Usually `/dev/ttyUSB0` or `/dev/ttyACM0`

### Camera Setup

1. **RTSP Camera**: Configure your IP camera with RTSP streaming
2. **Update Config**: Edit `config.py` with your camera URL:
   ```python
   DEFAULT_CAMERA_URL = "rtsp://user:password@ip:port/path"
   ```

---

## 🚀 Running the Application

### Basic Usage

```bash
# Activate virtual environment
source .venv/bin/activate

# Run with GPU (default)
python pan_tilt_app.py

# Run with CPU only (for debugging)
FORCE_CPU=1 python pan_tilt_app.py
```

### First Run Steps

1. **Connect Camera**: 
   - Click "Connect Stream" in Settings panel
   - Or enter RTSP URL manually

2. **Connect Arduino**:
   - Click "Refresh" to scan for serial ports
   - Select your Arduino port (e.g., `/dev/ttyUSB0`)
   - Click "Open Serial"

3. **Select Mode**:
   - **Manual**: Use sliders/buttons for control
   - **Semi-Auto**: AI automatically tracks detected persons
   - **Full Auto**: (Future implementation)

4. **Enable Tracking** (Semi-Auto mode):
   - Toggle "Track" button to enable automatic tracking
   - System will automatically center detected persons

### UI Controls

**Dashboard Panel:**
- AI Mode indicator
- Target count
- System health bar
- CPU/RAM/GPU metrics

**Live Feed Panel:**
- Real-time video with detection boxes
- Person labels (person/indian/civilian)
- Confidence scores

**Weapon Control Panel:**
- Pan/Tilt sliders (-90° to +90° pan, -35° to +35° tilt)
- Direction buttons (Up/Down/Left/Right)
- Home button (returns to 0°, 0°)
- Stop button (emergency stop)
- Fire button (activates relay)
- Track toggle (enable/disable auto-tracking)

**Settings Panel:**
- RTSP URL input
- Connect/Disconnect stream
- Serial port selection
- Open/Close serial

---

## ⚙️ Configuration

### Main Configuration File: `config.py`

**Video Settings:**
```python
VIDEO_OUTPUT_WIDTH = 640
VIDEO_OUTPUT_HEIGHT = 360
VIDEO_FPS_TARGET = 60
DISPLAY_FPS = 120  # UI refresh rate
```

**Detection Settings:**
```python
DETECTION_ENABLED = True
YOLO_MODEL_PATH = "yolov8n.pt"
YOLO_CONFIDENCE_THRESHOLD = 0.35
YOLO_DEVICE = "auto"  # "auto", "cpu", "cuda:0"
DETECTION_FRAME_STRIDE = 2  # Process every Nth frame
```

**Motor Control:**
```python
PAN_RANGE = (-90, 90)
TILT_RANGE = (-35, 35)
PAN_TILT_SEND_INTERVAL = 0.05  # 20 Hz max
```

**Tracking Settings:**
```python
CAMERA_PAN_FOV = 60.0   # Horizontal field of view
CAMERA_TILT_FOV = 45.0  # Vertical field of view
TRACKING_P_GAIN = 0.4   # Proportional gain (40% of error)
```

**Camera URL:**
```python
DEFAULT_CAMERA_URL = "rtsp://user:pass@ip:port/path"
```

### Environment Variables

```bash
# Force CPU mode
FORCE_CPU=1 python pan_tilt_app.py

# Enable experimental ROCm features
TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1 python pan_tilt_app.py
```

---

## 🎮 Operating Modes

### Manual Mode

- **Full Control**: All sliders and buttons active
- **No AI Tracking**: Detection runs but doesn't control motors
- **Use Case**: Precise manual positioning

### Semi-Auto Mode

- **AI Detection**: YOLO detects persons in real-time
- **Automatic Tracking**: System centers detected persons automatically
- **Manual Override**: Sliders remain active for manual adjustment
- **Use Case**: Automated person tracking with operator oversight

**How Semi-Auto Works:**
1. YOLO detects persons in frame
2. SemiAutoTracker selects best target (largest, lowest)
3. Calculates pixel error from frame center
4. Converts to pan/tilt degrees using camera FOV
5. Applies 40% proportional gain (prevents overshoot)
6. Sends motor commands at 20 Hz max rate
7. Updates UI sliders to show current position

**Tracking Behavior:**
- **Dead Zone**: No movement if person within 5% of frame center
- **Hysteresis**: Locks onto target for 0.8s before switching
- **Lost Target**: Tolerates 0.7s of missing target before giving up
- **Smooth Movement**: Clamped to max 5° per command

### Full Auto Mode

- **Future Implementation**: Fully automated operation
- **Use Case**: Autonomous operation without operator

---

## 🐛 Troubleshooting

### Video Not Displaying

**Problem**: Black screen or no video feed

**Solutions:**
1. Check RTSP URL format: `rtsp://user:pass@ip:port/path`
2. Verify camera is accessible: `ffplay rtsp://...`
3. Check network connectivity
4. Try CPU mode: `FORCE_CPU=1 python pan_tilt_app.py`
5. Enable pipe mode in config: `FORCE_PIPE = True`

### Detection Not Working

**Problem**: No detection boxes or labels

**Solutions:**
1. Verify GPU/CPU: Check console for "Detector initialized successfully"
2. Check model file: `yolov8n.pt` should exist
3. Verify detection enabled: `DETECTION_ENABLED = True` in config
4. Check confidence threshold: Lower `YOLO_CONFIDENCE_THRESHOLD` if needed
5. Verify frame processing: Check console for "Received X detections"

### Tracking Not Working (Semi-Auto)

**Problem**: Motors don't move in semi-auto mode

**Solutions:**
1. Verify mode: Check "Semi-Auto" is selected in header
2. Enable tracking: Toggle "Track" button ON
3. Check detections: Ensure persons are being detected
4. Verify serial: Check "Open Serial" is connected
5. Check motor range: Verify target position is within `PAN_RANGE` and `TILT_RANGE`
6. Check console: Look for "TRACKING MOVEMENT" debug messages

### Serial Communication Issues

**Problem**: Arduino not responding

**Solutions:**
1. Check port: Verify correct `/dev/ttyUSB0` or `/dev/ttyACM0`
2. Check permissions: `sudo chmod 666 /dev/ttyUSB0`
3. Verify baudrate: Must match Arduino (9600)
4. Check wiring: Verify PUL/DIR pins connected correctly
5. Test manually: Use Arduino Serial Monitor to test commands

### GPU Not Detected

**Problem**: Using CPU instead of GPU

**Solutions:**
1. **NVIDIA**: Install CUDA toolkit and PyTorch with CUDA support
2. **AMD**: Install ROCm and PyTorch with ROCm support
3. Verify: `python -c "import torch; print(torch.cuda.is_available())"`
4. Force device: Set `YOLO_DEVICE = "cuda:0"` in config
5. Check drivers: `nvidia-smi` or `rocm-smi`

### Application Hanging

**Problem**: UI freezes or becomes unresponsive

**Solutions:**
1. Check console: Look for error messages
2. Reduce display FPS: Lower `DISPLAY_FPS` in config
3. Increase detection stride: Higher `DETECTION_FRAME_STRIDE`
4. Disable CLIP: Comment out CLIP initialization in `yolo_detector.py`
5. Use CPU mode: `FORCE_CPU=1 python pan_tilt_app.py`

### Motors Moving Wrong Direction

**Problem**: Pan or tilt moves opposite to expected

**Solutions:**
1. Swap DIR pin: Reverse `panDIR` or `tiltDIR` in Arduino code
2. Invert direction: Change `direction ? HIGH : LOW` logic
3. For tilt: Verify both motors are wired correctly (opposite directions)

---

## 📁 Project Structure

```
iaaiic_detection/
├── pan_tilt_app.py          # Main entry point
├── view.py                  # Main window UI
├── config.py                # Configuration file
├── requirements.txt         # Python dependencies
│
├── backend/
│   ├── controller.py       # Main controller (orchestrates everything)
│   ├── model.py            # Video and Serial models
│   ├── semi_auto_tracker.py # Tracking logic for semi-auto mode
│   └── detection/
│       └── yolo_detector.py # YOLO detection wrapper
│
├── ui/                      # UI panel modules
│   ├── dashboard_panel.py
│   ├── live_feed_panel.py
│   ├── settings_panel.py
│   ├── weapon_control_panel.py
│   ├── telemetry_panel.py
│   ├── diagnostics_panel.py
│   ├── system_logs_panel.py
│   └── header_bar.py
│
├── sketch_oct31b/
│   ├── sketch_oct31b.ino   # Arduino code
│   └── view.py             # (legacy file)
│
├── assets/                  # Fonts and resources
│   └── fonts/
│
└── yolov8n.pt              # YOLO model (auto-downloaded)
```

### Key Files Explained

- **`pan_tilt_app.py`**: Application entry point, sets up Qt app and creates main window
- **`view.py`**: Main window class, connects UI signals to controller
- **`backend/controller.py`**: Core logic, manages video, detection, serial, and tracking
- **`backend/semi_auto_tracker.py`**: Implements automatic tracking algorithm
- **`backend/detection/yolo_detector.py`**: Wraps YOLOv8 and CLIP models
- **`sketch_oct31b/sketch_oct31b.ino`**: Arduino firmware for motor control

---

## 🔐 Security Notes

- **Credentials**: The default camera URL in `config.py` contains example credentials. **Do not commit real credentials to version control.**
- **Network**: RTSP streams are unencrypted by default. Use VPN or secure network for production.
- **Serial**: Serial communication is unauthenticated. Secure physical access to Arduino.

---

## 📝 License

This project is for educational and research purposes. Ensure compliance with local laws and regulations regarding automated systems.

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

---

## 📧 Support

For issues, questions, or contributions, please open an issue on the repository.

---

## 🎯 Future Enhancements

- [ ] Full Auto mode implementation
- [ ] Multiple target tracking
- [ ] Recording and playback functionality
- [ ] Web interface
- [ ] Mobile app control
- [ ] Advanced tracking algorithms (Kalman filter)
- [ ] Multi-camera support
- [ ] Cloud integration

---

**Last Updated**: 2024
**Version**: 1.0
**Status**: Production Ready
