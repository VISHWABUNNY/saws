# Installation Guide

## Quick Start

### Option 1: Use the Setup Script (Recommended)

```bash
cd /home/user/Desktop/iaaiic/iaaiic_detection
./setup.sh
```

### Option 2: Manual Installation

```bash
# 1. Create virtual environment
python3 -m venv .venv

# 2. Activate virtual environment
source .venv/bin/activate  # Linux/Mac
# OR
.venv\Scripts\activate     # Windows

# 3. Install dependencies
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
```

## Fixing "externally-managed-environment" Error

If you get this error even in a virtual environment:

```bash
# Use python3 -m pip instead of pip
python3 -m pip install -r requirements.txt

# OR explicitly use venv's pip
.venv/bin/pip install -r requirements.txt
```

## Verification

After installation, verify everything works:

```bash
# In your activated virtual environment
python3 -c "import cv2; print('OpenCV:', cv2.__version__)"
python3 -c "from PyQt5.QtWidgets import QApplication; print('PyQt5: OK')"
python3 -c "import serial; print('pyserial: OK')"
```

## Running the Application

```bash
# Make sure virtual environment is activated
source .venv/bin/activate

# Run the application
python3 pan_tilt_app.py
```

## Optional: GPU Acceleration

For faster YOLO detection:

```bash
# NVIDIA CUDA
export YOLO_DEVICE=cuda

# AMD ROCm
export YOLO_DEVICE=cuda  # ROCm uses CUDA API

# CPU only
export YOLO_DEVICE=cpu
```

## Troubleshooting

### cv2 not found
```bash
python3 -m pip install opencv-python
```

### PyQt5 not found
```bash
python3 -m pip install PyQt5
```

### Serial port permissions (Linux)
```bash
sudo usermod -a -G dialout $USER
# Log out and log back in
```

## Next Steps

1. Edit `config.py` to set your camera URL and other settings
2. Run `python3 pan_tilt_app.py`
3. Click "Detect Serial Ports" to find your pan-tilt controller
4. Enter camera URL and click "Connect Stream"

