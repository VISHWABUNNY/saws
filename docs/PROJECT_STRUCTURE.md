# Project Structure Documentation

## Overview

This project follows the **Model-View-Controller (MVC)** architecture pattern, making it easy to extend and maintain.

## Directory Structure

```
iaaiic_detection/
├── pan_tilt_app.py        # Main entry point
├── controller.py          # MVC Controller (business logic)
├── view.py                # MVC View (UI components)
├── model.py               # MVC Model (data layer)
│   ├── VideoModel         # Video capture and streaming
│   └── SerialModel        # Serial port communication
├── yolo_detector.py       # YOLO person detection
├── detection.py           # HOG fallback detector
├── config.py              # Centralized configuration
├── requirements.txt       # Python dependencies
├── setup.sh               # Setup script
├── README.md              # Main documentation
└── .gitignore            # Git ignore rules
```

## Architecture Layers

### 1. View Layer (`view.py`)
**Responsibility**: User interface and user interaction

- **MainWindow**: PyQt5 main window widget
- **Signals**: Emits user actions (button clicks, slider changes)
- **Slots**: Receives updates from controller (display frame, show status)

**Key Signals**:
- `connect_stream(str)` - Request to start/stop video stream
- `pan_tilt_changed(int, int)` - Pan/tilt slider values changed
- `open_serial(str)` - Request to open serial port
- `home_requested()` - Request pan/tilt home position
- `stop_requested()` - Emergency stop request

**Key Slots**:
- `display_frame(numpy.ndarray)` - Display video frame
- `set_ports(list)` - Update serial port dropdown
- `set_streaming(bool)` - Update stream button state
- `show_status(str)` - Display status message

### 2. Controller Layer (`controller.py`)
**Responsibility**: Coordinates between View and Model

- **Controller**: Main coordinator class
- **Orchestration**: Manages video streaming, detection, and serial communication
- **Signal Routing**: Connects View signals to Model actions

**Key Methods**:
- `start_stream(url)` - Start video capture
- `stop_stream()` - Stop video capture
- `on_pan_tilt(pan, tilt)` - Handle pan/tilt changes
- `open_serial(device)` - Open serial port
- `cleanup()` - Clean up resources on shutdown

**Features**:
- Frame buffering for smooth display
- FPS tracking and display
- Detection result overlay
- Throttled command sending (20 Hz max)

### 3. Model Layer (`model.py`)
**Responsibility**: Data access and business logic

- **VideoModel**: Video capture thread
  - Supports RTSP, HTTP, and GStreamer
  - Hardware acceleration (VA-API)
  - Frame resizing and buffering
  - Automatic reconnection on failure

- **SerialModel**: Serial port communication
  - Port detection
  - Command sending
  - Error handling

### 4. Detection Layer
**YOLO Detector** (`yolo_detector.py`):
- GPU acceleration (CUDA/ROCm)
- Person detection only
- Runs in separate thread for smooth UI

**HOG Detector** (`detection.py`):
- CPU-based fallback
- Lighter weight, slower than YOLO

### 5. Configuration (`config.py`)
**All settings centralized**:
- Video settings (resolution, FPS)
- Detection settings (model, confidence)
- Serial settings (baud rate, timeout)
- UI settings (window size, ranges)

## Data Flow

### Video Streaming Flow

1. **User clicks "Connect Stream"**
   - View emits `connect_stream(url)` signal
   - Controller receives signal → calls `video.start_capture(url)`
   - VideoModel thread starts capturing frames
   - VideoModel emits `frame_received(rgb)` signal
   - Controller receives frame → stores in `_latest_frame`
   - Display timer (30 FPS) triggers `_display_timer_tick()`
   - Controller overlays detections → calls `view.display_frame()`
   - View updates video label with new frame

### Detection Flow

1. **Frame arrives** (`_on_frame()`)
   - Controller stores latest frame
   - Controller dispatches frame to detector thread (non-blocking)
   - YOLO detector processes frame in worker thread
   - Detector emits `detections(boxes)` signal
   - Controller receives detections → stores in `_detections`
   - Display loop overlays boxes on next frame render

### Pan/Tilt Control Flow

1. **User moves slider**
   - View emits `pan_tilt_changed(pan, tilt)` signal
   - Controller receives signal → `on_pan_tilt()` (throttled to 20 Hz)
   - Controller formats command → `_send_command()`
   - SerialModel sends command via serial port

## Extension Guide

### Adding a New Feature

**Example: Adding temperature monitoring**

1. **Update Model** (`model.py`):
   ```python
   class SerialModel:
       def read_temperature(self):
           if self.ser:
               self.ser.write(b"TEMP?\n")
               return self.ser.readline().decode().strip()
           return None
   ```

2. **Update Controller** (`controller.py`):
   ```python
   def __init__(self, view):
       # ... existing code ...
       self.temp_timer = QtCore.QTimer()
       self.temp_timer.timeout.connect(self._update_temperature)
       self.temp_timer.start(1000)  # Every second
   
   def _update_temperature(self):
       temp = self.serial.read_temperature()
       if temp:
           self.view.set_temperature(temp)
   ```

3. **Update View** (`view.py`):
   ```python
   class MainWindow:
       def __init__(self):
           # ... existing code ...
           self.lbl_temp = QtWidgets.QLabel('Temp: —')
           tel_l.addRow('Temperature:', self.lbl_temp)
       
       @QtCore.pyqtSlot(str)
       def set_temperature(self, temp):
           self.lbl_temp.setText(f'{temp}°C')
   ```

4. **Update Config** (`config.py`):
   ```python
   TEMP_UPDATE_INTERVAL = 1000  # milliseconds
   ```

### Adding a New Detection Class

1. **Update YOLO Detector** (`yolo_detector.py`):
   ```python
   # In process_frame(), change filter:
   if cls_name in ["person", "car", "bicycle"]:  # Add classes
       out.append({...})
   ```

2. **Update Controller** (`controller.py`):
   ```python
   # In _display_timer_tick(), add color coding:
   if det.get('cls') == 'car':
       color = (255, 0, 0)  # Blue for cars
   ```

3. **Update Config** (`config.py`):
   ```python
   DETECTION_CLASSES = ["person", "car", "bicycle"]
   ```

## Thread Safety

- **VideoModel**: Runs in separate QThread
- **YOLO Detector**: Runs in separate QThread
- **Display Timer**: Runs in main UI thread
- **Signals/Slots**: PyQt5 ensures thread-safe communication

## Performance Considerations

1. **Video Latency**:
   - Minimize buffer size (`VIDEO_BUFFER_SIZE = 1`)
   - Use hardware acceleration when available
   - Resize frames early in pipeline

2. **Detection Performance**:
   - Use smaller YOLO model (yolov8n.pt)
   - Enable GPU acceleration
   - Process detections in worker thread

3. **UI Responsiveness**:
   - Display updates fixed at 30 FPS (configurable)
   - Pan/tilt commands throttled to 20 Hz
   - Heavy processing in background threads

## Future Enhancements

Potential easy additions following the same pattern:

- **Recording**: Add VideoWriter to VideoModel
- **PTZ Presets**: Store/recall camera positions
- **Motion Tracking**: Pan/tilt follows detected persons
- **Alerts**: Notify when person detected
- **Multi-camera**: Add camera selection dropdown
- **Uniform Detection**: Integrate `detection_uniform.py`

All can be added following the MVC pattern without breaking existing code.

