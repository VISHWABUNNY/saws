# Debug Logging and Tracking Fix Summary

## Critical Bug Fixed

### **Problem**: Auto-tracking was not working correctly
- `auto_track_target()` calculated **relative adjustments** (pan_adj, tilt_adj)
- But `on_pan_tilt()` expects **absolute positions** (pan, tilt)
- This caused incorrect motor commands and tracking failure

### **Solution**: 
- Track current pan/tilt positions from UI sliders
- Calculate new absolute positions by adding adjustments to current positions
- Update UI sliders to reflect new positions
- Send absolute positions to motors
- Added bounds checking to prevent invalid ranges

## Changes Made

### 1. **Controller (`backend/controller.py`)**
   - Added `_current_pan` and `_current_tilt` tracking variables
   - **Fixed `auto_track_target()`**:
     - Gets current positions from UI sliders
     - Calculates relative adjustments (5% of error)
     - Adds adjustments to current positions
     - Clamps to valid ranges (PAN_RANGE, TILT_RANGE)
     - Updates UI sliders
     - Sends absolute positions to motors
   - Added comprehensive debug logging throughout:
     - Frame reception and processing
     - Detection results
     - Tracking calculations
     - Motor commands
     - Serial communication
     - Mode changes
     - Tracking enable/disable

### 2. **YOLO Detector (`backend/detection/yolo_detector.py`)**
   - Added debug logging:
     - Model loading status
     - Inference timing
     - Detection counts
     - Box filtering
     - CLIP classification results

### 3. **Serial Model (`backend/model.py`)**
   - Added debug logging for serial command sending
   - Better error reporting

## How to Verify Tracking is Working

### Step 1: Check Debug Logs
Run the application and watch the console output. You should see:

```
[DEBUG][Controller.__init__] Initialized with pan=0, tilt=0
[DEBUG][Controller._init_detector] Initializing detector on device: cuda
[DEBUG][Controller.start_stream] Stream started successfully
[DEBUG][Controller._on_frame] Frame #30 received, shape=(360, 640, 3)
[DEBUG][YoloDetector.process_frame] Running YOLO prediction...
[DEBUG][YoloDetector.process_frame] YOLO found 2 raw boxes
[DEBUG][Controller._on_detections] Received 1 detections
[DEBUG][Controller._on_detections] Stored last_detection: x=150, y=80, w=120, h=200
```

### Step 2: Enable Tracking
1. Start video stream
2. Click "Track" button in Weapon Control panel
3. Should see: `[DEBUG][Controller.enable_tracking] Tracking ENABLED`

### Step 3: Verify Detection
When a person is detected, you should see:
```
[DEBUG][Controller._on_detections] Accepted detection: label=person, cls=person, x=150, y=80, w=120, h=200, conf=0.85
[DEBUG][Controller._on_detections] Stored last_detection: x=150, y=80, w=120, h=200
```

### Step 4: Verify Tracking Calculation
When tracking is active and target detected:
```
[DEBUG][Controller.auto_track_target] Target center: (210, 180), Frame center: (320, 180)
[DEBUG][Controller.auto_track_target] Error: dx=-110, dy=0
[DEBUG][Controller.auto_track_target] Adjustment: pan_adj=6°, tilt_adj=0°
[DEBUG][Controller.auto_track_target] Current: pan=0°, tilt=0°
[DEBUG][Controller.auto_track_target] New: pan=6°, tilt=0°
```

### Step 5: Verify Motor Commands
Should see motor commands being sent:
```
[DEBUG][Controller.on_pan_tilt] Sending pan=6°, tilt=0°
[DEBUG][Controller._send_command] Sending via serial: SET_PAN:6
[DEBUG][SerialModel.send] Writing to serial: SET_PAN:6
[DEBUG][SerialModel.send] Successfully sent: SET_PAN:6
[DEBUG][Controller._send_command] Sending via serial: SET_TILT:0
```

### Step 6: Verify UI Updates
- Pan/Tilt sliders should move automatically when tracking
- Telemetry panel should show updated angles
- Detection log should show tracking movements

## Expected Behavior

1. **Person detected** → Green/Red box drawn on video
2. **Tracking enabled** → Camera starts moving to center target
3. **Target moves** → Camera follows smoothly
4. **Target centered** → Adjustments become smaller (minimal movement)
5. **No target** → Camera stops moving

## Debug Log Locations

All debug logs use prefix `[DEBUG][Component.function]` format:
- **Controller**: All logic and coordination
- **YoloDetector**: Detection processing
- **SerialModel**: Serial communication
- **View**: UI updates (if added)

## Troubleshooting

### If tracking doesn't work:

1. **Check serial connection**:
   ```
   [DEBUG][Controller.open_serial] Opening serial port: /dev/ttyUSB0
   [DEBUG][Controller.open_serial] Successfully opened /dev/ttyUSB0
   ```

2. **Check detections**:
   ```
   [DEBUG][Controller._on_detections] Received 1 detections
   ```

3. **Check tracking enabled**:
   ```
   [DEBUG][Controller.enable_tracking] Tracking ENABLED
   ```

4. **Check calculations**:
   ```
   [DEBUG][Controller.auto_track_target] Adjustment: pan_adj=5°, tilt_adj=-2°
   ```

5. **Check motor commands**:
   ```
   [DEBUG][Controller._send_command] Sending via serial: SET_PAN:5
   ```

### If detections are missing:
- Check YOLO model loaded: `[DEBUG][Controller._init_detector] Detector initialized successfully`
- Check frame processing: `[DEBUG][Controller._on_frame] Frame #X received`
- Check inference: `[DEBUG][YoloDetector.process_frame] YOLO inference took Xms`

## Performance Notes

- Debug logs are throttled for frame processing (every 30-60 frames)
- Tracking calculations log every movement
- Serial commands log every send
- Inference timing shows detection performance

## Testing Checklist

- [ ] Video stream connects and displays
- [ ] Person detections appear with boxes
- [ ] Serial port opens successfully
- [ ] Track button enables/disables tracking
- [ ] Camera moves when person detected (tracking enabled)
- [ ] Camera follows moving person
- [ ] UI sliders update during tracking
- [ ] Telemetry shows correct angles
- [ ] Debug logs show all steps working

