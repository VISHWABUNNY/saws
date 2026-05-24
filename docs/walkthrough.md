# SAWS — Full Project Understanding

## What Is SAWS?

**SAWS (Smart Automated Weapon System)** is a desktop application for **real-time pan-tilt camera control** with **AI-powered person detection and automatic tracking**. It's designed to:

1. Stream live RTSP video from an IP camera
2. Detect people using **YOLOv8** (GPU-accelerated)
3. Classify them as **Indian Army** vs **Civilian** using **OpenAI CLIP**
4. Automatically track and center **civilians** in the camera frame by controlling **stepper motors** via an **Arduino**
5. Provide a gaming-style dark UI with real-time telemetry

---

## Architecture Overview

```mermaid
graph TD
    subgraph "Frontend (PyQt5 UI)"
        MW[MainWindow<br>view.py]
        HB[HeaderBar]
        DP[DashboardPanel]
        LF[LiveFeedPanel]
        WC[WeaponControlPanel]
        SP[SettingsPanel]
        DG[DiagnosticsPanel]
        TP[TelemetryPanel]
        SL[SystemLogsPanel]
        MV[ModelViewer 3D]
    end

    subgraph "Backend (Python)"
        CTRL[Controller<br>controller.py]
        VM[VideoModel<br>model.py]
        SM[SerialModel<br>model.py]
        YD[YoloDetector<br>yolo_detector.py]
        SAT[SemiAutoTracker<br>semi_auto_tracker.py]
        CFG[config.py]
    end

    subgraph "Hardware"
        ARD[Arduino<br>sketch_oct31b.ino]
        PAN[Pan Stepper Motor]
        TILT1[Tilt Motor 1]
        TILT2[Tilt Motor 2]
        RELAY[Fire Relay x2]
        MPU[MPU6050 Gyro]
        CAM[RTSP IP Camera]
    end

    MW --> CTRL
    CTRL --> VM
    CTRL --> SM
    CTRL --> YD
    CTRL --> SAT
    VM --> CAM
    SM --> ARD
    ARD --> PAN
    ARD --> TILT1
    ARD --> TILT2
    ARD --> RELAY
    ARD --> MPU
```

---

## Project File Map

| Path | Purpose |
|------|---------|
| [main.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/main.py) | **Entry point** — creates QApplication, loads fonts, wires Controller↔View |
| [config.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/config.py) | **All tunables** — video, detection, motor, tracking, camera settings |
| [controller.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/controller.py) | **Central orchestrator** (986 lines) — video, detection, serial, tracking, system stats |
| [model.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/model.py) | **VideoModel** (QThread RTSP capture + ffmpeg fallback) and **SerialModel** |
| [yolo_detector.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/detection/yolo_detector.py) | **YOLOv8 + CLIP** inference — detects persons, classifies indian/civilian |
| [semi_auto_tracker.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/semi_auto_tracker.py) | **Tracking state machine** — P-gain + EMA + deadzone + anti-oscillation |
| [view.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/view.py) | **MainWindow** — 3-column layout, QSS dark theme, signal/slot wiring |
| [pan_control.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/pan_control.py) | **Standalone pan-tilt UI** (legacy, mostly commented out original) |
| [sketch_oct31b.ino](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/sketch_oct31b/sketch_oct31b.ino) | **Arduino firmware** (781 lines) — motor control, MPU6050, PID, relay, serial parser |
| [requirements.txt](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/requirements.txt) | PyQt5, OpenCV, ultralytics, torch, pyserial, psutil, trimesh, PyOpenGL |
| [setup.sh](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/setup.sh) | Automated venv creation + dependency install + launch |
| [build.sh](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/build.sh) | PyInstaller single-executable bundling |

### Frontend UI Panels (`frontend/ui/`)

| Panel | File | Role |
|-------|------|------|
| Header Bar | [header_bar.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/header_bar.py) | Mode selector (Manual / Semi-Auto / Full Auto), override toggle, clock |
| Dashboard | [dashboard_panel.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/dashboard_panel.py) | AI mode, target count, system health bar |
| Diagnostics | [diagnostics_panel.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/diagnostics_panel.py) | CPU/GPU/temp gauges with red-themed animated arcs |
| Live Feed | [live_feed_panel.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/live_feed_panel.py) | Video display label |
| Weapon Control | [weapon_control_panel.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/weapon_control_panel.py) | Pan/tilt sliders, directional buttons, Home, Stop, Fire, Track toggle |
| Settings | [settings_panel.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/settings_panel.py) | RTSP URL builder, stream connect, serial port selection |
| Telemetry | [telemetry_panel.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/telemetry_panel.py) | Pan/tilt angle readouts, MPU6050 live tilt |
| System Logs | [system_logs_panel.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/system_logs_panel.py) | Tabbed log viewer (System, CPU, GPU, Detection) — separate window |
| 3D Model Viewer | [model_viewer.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/frontend/ui/model_viewer.py) | OpenGL GLB model viewer for the industrial machine asset |

### Assets

| Asset | Path |
|-------|------|
| App Logo | `frontend/assets/logo.png` (854 KB) |
| 3D Model | `frontend/assets/industrial machine 3d model_Clone1.glb` (45 MB) |
| YOLO Model | `backend/models/yolov8n.pt` (6.5 MB, YOLOv8 Nano) |

---

## How the System Works

### Thread Architecture

```mermaid
graph LR
    subgraph "Main GUI Thread"
        DT[Display Timer<br>120 FPS]
        SS[System Stats Timer<br>1 Hz]
        MPU[MPU6050 Timer<br>2 Hz]
        SR[Serial Reader<br>20 Hz]
    end

    subgraph "Worker Threads"
        VT[Video Capture Thread<br>QThread - max FPS]
        DE[Detection Executor<br>ThreadPoolExecutor]
    end

    VT -->|frame_received signal| DT
    VT -->|frame copy| DE
    DE -->|detections signal| DT
    DT -->|display_frame| UI
    MPU -->|GET_MPU6050_TILT| Arduino
    SR -->|parse responses| UI
```

### Operating Modes

| Mode | Pan/Tilt | Detection | Tracking |
|------|----------|-----------|----------|
| **Manual** | Sliders + buttons active | Runs (display only) | Disabled |
| **Semi-Auto** | Sliders visible, buttons disabled | Runs + feeds tracker | **Auto-tracks civilians** |
| **Full Auto** | Disabled | Future | Future |

### Detection → Tracking Pipeline

1. **VideoModel** captures RTSP frame via ffmpeg raw pipe (TCP, low-latency)
2. **Controller._on_frame()** stores frame, submits copy to **YoloDetector** (async, every Nth frame per `DETECTION_FRAME_STRIDE`)
3. **YoloDetector.process_frame()** runs YOLOv8 → filters for `person` class only → crops each person → runs CLIP classification → emits `detections` signal with labeled boxes (`indian`/`civilian`/`person`)
4. **Controller._on_detections()** filters results, passes to **SemiAutoTracker.update_targets()**
5. **SemiAutoTracker** maintains a state machine:
   - `IDLE` → `LOCKED` when a civilian is detected
   - Selects best target by weighted scoring: **40% size** + **35% center proximity** + **25% lower position**
   - Maintains lock via IoU overlap (>0.3) across frames
   - Handles label fluctuations (civilian → indian temporarily) by keeping lock as long as person overlaps
   - `LOCKED` → `LOST` after 1.5s without seeing the locked target
6. **execute_tracking()** calculates pixel error → converts to degrees via FOV → applies:
   - **Proportional gain** (12% near, 8% far) → **EMA smoothing** (α=0.35) → **Anti-oscillation** (40% damping on direction reversal) → **Deadzone** (15px near, 20px far with hysteresis)
   - Clamps max speed to 3°/cmd (near) or 1.5°/cmd (far)
7. Sends `SET_PAN:X` and `SET_TILT:Y` to Arduino at max 8 Hz

### Arduino Serial Protocol

| Command | Action |
|---------|--------|
| `SET_PAN:<angle>` | Absolute pan to angle (with drift compensation) |
| `SET_TILT:<angle>` | Absolute tilt to angle (with drift compensation) |
| `PAN:±<deg>` | Relative pan movement |
| `TILT:±<deg>` | Relative tilt movement |
| `HOME` | Smooth homing to (0°, 0°) |
| `FIRE` | Pulse both relays for 500ms |
| `STOP` | Emergency stop |
| `GET_MPU6050_TILT` | Request current MPU6050 tilt angle |
| `AUTO_LEVEL_ON/OFF` | Enable/disable PID-based auto-leveling |
| `SET_PID_KP/KI/KD:<val>` | Live PID tuning |
| `INVERT_PAN_DIR` / `INVERT_TILT_DIR` | Toggle motor direction polarity |

### Arduino Hardware

| Component | Pins |
|-----------|------|
| Pan Motor | PUL=7, DIR=6 |
| Tilt Motor 1 | PUL=5, DIR=4 |
| Tilt Motor 2 | PUL=3, DIR=2 (opposite direction) |
| Relay 1 | Pin 8 |
| Relay 2 | Pin 9 |
| Fire Button | Pin 2 (INPUT_PULLUP, active LOW) |
| MPU6050 | I2C (SDA=A4, SCL=A5) |

Motor calibration: **4.44 steps/deg (pan)**, **14.11 steps/deg (tilt)**. Acceleration ramp with min delay 600μs, max delay 1500μs.

---

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| ffmpeg raw pipe over OpenCV RTSP | Lower latency, more reliable TCP transport, fflags=nobuffer |
| ThreadPoolExecutor for YOLO | Non-blocking — skips frames if detector busy, video never stalls |
| CLIP on top of YOLO | Two-stage: YOLO finds persons, CLIP classifies uniform vs civilian |
| P-gain + EMA tracking | Simpler than Kalman but effective; anti-oscillation prevents hunting |
| MPU6050 for tilt feedback | Closed-loop tilt control compensates for mechanical drift/weight |
| PID auto-leveling on Arduino | Smooth motor corrections at 20Hz based on accelerometer feedback |
| Dual tilt motors | Balanced movement: both step simultaneously in opposite directions |
| Deferred Controller import | Prevents OpenCV from hijacking Qt's xcb platform plugin paths |

---

## Config Highlights ([config.py](file:///home/vishwa/Desktop/AARIC2403codex_hyd/SAWS/backend/config.py))

| Setting | Value | Notes |
|---------|-------|-------|
| Video resolution | 640×480 | Downsized for latency |
| Display FPS | 120 | Smooth UI refresh |
| YOLO model | yolov8n.pt | Nano (fastest) |
| YOLO confidence | 0.35 | Person detection threshold |
| YOLO image size | 1080 | Inference resolution |
| Camera URL | `rtsp://admin:123456@192.168.0.102:554/stream1` | TP-Link RTSP |
| Pan range | ±190° | |
| Tilt range | ±135° | |
| Tracking P-gain | 0.12 | 12% of error per step |
| Tracking max speed | 3°/cmd | Hard clamp |
| Tracking deadzone | 15px | No movement inside this radius |
| Command rate | 8 Hz | 150ms interval |
| MPU6050 read | 500ms | 2Hz polling from Python |

---

## Future Enhancements (from README)

- [ ] Full Auto mode
- [ ] Multiple target tracking
- [ ] Recording/playback
- [ ] Web interface
- [ ] Mobile app control
- [ ] Kalman filter tracking
- [ ] Multi-camera support
- [ ] Cloud integration
