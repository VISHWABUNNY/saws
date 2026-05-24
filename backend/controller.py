import time
import subprocess
import psutil
import re
import traceback
from backend import config   # config now lives in backend/config.py
from PyQt5 import QtCore
from concurrent.futures import ThreadPoolExecutor
from backend.model import SerialModel
from backend.semi_auto_tracker import SemiAutoTracker
import numpy as np
import cv2


class Controller(QtCore.QObject):
    """
    Main controller class: handles all connections between view (UI) and models/backend logic.
    """
    # signal to move frames from worker thread into the GUI thread
    frame_ready = QtCore.pyqtSignal(object)  # will carry a numpy RGB frame

    def __init__(self, view):
        super().__init__()
        self.view = view

        # IMPORTANT: do NOT assign to a local name `config` in this function.
        # Use the top-level imported module `config` everywhere.
        # Create video model using global config values:
        # self.video = VideoModel(out_w=config.VIDEO_OUTPUT_WIDTH, out_h=config.VIDEO_OUTPUT_HEIGHT)
        self.video = self.view.model

        self.serial = SerialModel()
        self._streaming = False
        self._serial_open = False
        self._last_send_ts = 0.0
        self._send_interval = config.PAN_TILT_SEND_INTERVAL
        # frame buffering for smooth display
        self._latest_frame = None   # numpy RGB
        self._detections = []       # list of boxes from detector
        self._frame_counter = 0
        # frame timing history for optional FPS diagnostics
        self._frame_times = []
        # last selected detection box (x, y, w, h) or None
        self.last_detection = None
        self._tracking_task_pending = False
        self._last_lock_log_key = None
        self._last_lock_log_ts = 0.0
        
        # Track current pan/tilt positions for auto-tracking
        self._current_pan = 0
        self._current_tilt = 0
        print("[DEBUG][Controller.__init__] Initialized with pan=0, tilt=0")
        
        # MPU6050 dynamic tilt tracking (integer)
        self._mpu6050_tilt = 0
        self._mpu6050_available = False
        self._use_mpu6050_tilt = getattr(config, 'USE_MPU6050_TILT', False)

        # Semi-Auto Tracker (handles automatic tracking with detection)
        self.tracker = SemiAutoTracker(self)
        print("[DEBUG][Controller.__init__] Semi-Auto Tracker initialized")

        # connect model signals
        self.video.frame_received.connect(self._on_frame)
        self.video.connection_lost.connect(lambda: self.view.show_status("Video connection lost"))
        # connect view signals
        self.view.connect_stream.connect(self.start_stream)
        self.view.stop_stream.connect(self.stop_stream)
        self.view.detect_serial.connect(self.detect_serial)
        self.view.open_serial.connect(self.open_serial)
        self.view.close_serial.connect(self.close_serial)
        self.view.pan_tilt_changed.connect(self.on_pan_tilt)
        self.view.home_requested.connect(self.home)
        self.view.stop_requested.connect(self.emergency_stop)
        self.view.fire_requested.connect(self.fire)

        # display timer: render latest frame at fixed FPS to keep smooth UI
        self.display_timer = QtCore.QTimer()
        self.display_timer.setInterval(1000 // config.DISPLAY_FPS)
        self.display_timer.timeout.connect(self._display_timer_tick)
        self.display_timer.start()

        self._detection_enabled = config.DETECTION_ENABLED
        # system stats timer
        self._sys_timer = QtCore.QTimer()
        self._sys_timer.setInterval(1000)  # 1s
        self._sys_timer.timeout.connect(self._update_system_stats)
        self._sys_timer.start()
        self._current_mode = "Manual"
        
        # MPU6050 tilt reading timer (slower to prevent flooding)
        self._mpu6050_timer = QtCore.QTimer()
        self._mpu6050_timer.setInterval(getattr(config, 'MPU6050_READ_INTERVAL', 500))  # Read every 500ms (2Hz)
        self._mpu6050_timer.timeout.connect(self._read_mpu6050_tilt)
        self._mpu6050_pending_response = False  # Track if we're waiting for a response
        self._mpu6050_last_request_ts = 0.0
        self._home_leveling_active = False  # Track if we're leveling to 0° after Home
        self._home_leveling_start_time = 0.0  # Track when home leveling started
        
        # Periodic UI update timer to show MPU status even when not available
        self._mpu6050_status_timer = QtCore.QTimer()
        self._mpu6050_status_timer.setInterval(2000)  # Update every 2 seconds
        self._mpu6050_status_timer.timeout.connect(self._update_mpu6050_status_ui)
        
        # Continuous serial reader timer (reads all incoming data)
        self._serial_reader_timer = QtCore.QTimer()
        self._serial_reader_timer.setInterval(50)  # Read every 50ms
        self._serial_reader_timer.timeout.connect(self._read_serial_responses)
        
        if self._use_mpu6050_tilt:
            print("[DEBUG][Controller.__init__] MPU6050 tilt reading enabled")

        # Connect frame_ready to the view display slot (GUI thread)
        try:
            self.frame_ready.connect(self.view.display_frame)
        except Exception:
            pass

        # ---------------------------------------------
        # AUTO OPEN SERIAL PORT: /dev/ttyUSB0
        # ---------------------------------------------
        # try:
        #     self.open_serial("/dev/ttyUSB0")
        #     print("[AUTO] Serial opened on /dev/ttyUSB0")
        # except Exception as e:
        #     print("[AUTO] Failed to open serial:", e)

        # detector related
        self.detector = None
        self.device = "cpu"
        # executor for async detection (keeps detector busy)
        self._det_executor = ThreadPoolExecutor(max_workers=1)
        self._det_future = None
        # target detector input size (adjust for performance)
        try:
            self.imgsz = max(320, min(config.VIDEO_OUTPUT_WIDTH, config.VIDEO_OUTPUT_HEIGHT))
        except Exception:
            self.imgsz = 640

        # decide device: try GPU if available (supports NVIDIA CUDA and AMD ROCm)
        try:
            import torch  # type: ignore
        except Exception:
            torch = None  # type: ignore

        try:
            preferred = getattr(config, "YOLO_DEVICE", "auto")
            if preferred and preferred != "auto":
                # allow explicit override even if torch reports unavailable; fallback on error
                self.device = preferred
                print(f"[DEBUG][Controller.__init__] Using preferred device from config: {self.device}")
            elif torch is not None and getattr(torch, "cuda", None) is not None and torch.cuda.is_available():
                # PyTorch reports a CUDA-capable device (NVIDIA CUDA or AMD ROCm build)
                self.device = "cuda:0"
            else:
                self.device = "cpu"
        except Exception:
            self.device = "cpu"

        # lazy create detector here (safe; won't import at module load)
        self._init_detector()
        
        self._tracking_enabled = False
        self._current_mode = "Manual"

    def _init_detector(self):
        """Import/create detector and prefer GPU if available."""
        print(f"[DEBUG][Controller._init_detector] Initializing detector on device: {self.device}")
        try:
            # import local detector implementation lazily
            from backend.detection.yolo_detector import YoloDetector
            try:
                model_path = getattr(config, "YOLO_MODEL_PATH", None)
                print(f"[DEBUG][Controller._init_detector] Loading YOLO model from: {model_path}")
                self.detector = YoloDetector(device=self.device, model_path=model_path)
                # wire detector signal -> controller handler
                try:
                    # YoloDetector exposes Qt signal `detections`
                    self.detector.detections.connect(self._on_detections)
                    print(f"[DEBUG][Controller._init_detector] Detector signals connected successfully")
                except Exception as e:
                    print(f"[DEBUG][Controller._init_detector] ERROR: Detector signal wiring failed: {e}")
                    traceback.print_exc()
                print(f"[DEBUG][Controller._init_detector] Detector initialized successfully on {self.device}")
            except Exception as e:
                print(f"[DEBUG][Controller._init_detector] ERROR: detector creation failed: {e}")
                traceback.print_exc()
                self.detector = None
        except Exception as e:
            print(f"[DEBUG][Controller._init_detector] ERROR: failed to import YoloDetector: {e}")
            traceback.print_exc()
            self.detector = None

    def start_stream(self, url):
        print("[DEBUG][Controller.start_stream] Called with URL:", url)
        if not url:
            print("[DEBUG][Controller.start_stream] ERROR: No URL provided")
            self.view.show_status("No URL")
            return
        self.video.start_capture(url)
        self._streaming = True
        self.view.set_streaming(True)
        print("[DEBUG][Controller.start_stream] Stream started successfully")
        self.view.show_status("Stream started (low-latency mode)")

    def stop_stream(self):
        print("[DEBUG][Controller.stop_stream] Stopping video stream")
        self.video.stop_capture()
        self._streaming = False
        self.view.set_streaming(False)
        self.view.show_status("Stream stopped")

    def _on_frame(self, rgb_frame):
        """Called by VideoModel when a RGB frame is ready (worker thread).
        Runs in parallel: display immediately, detection runs async (non-blocking).
        """
        self._frame_counter += 1
        # 1) Store latest frame for display (always update, no blocking)
        try:
            self._latest_frame = rgb_frame.copy() if hasattr(rgb_frame, 'copy') else rgb_frame
            self._frame_capture_time = time.time()  # <-- ADD THIS LINE
            # track timestamps for FPS diagnostics (keep only recent samples)
            now_ms = time.time() * 1000.0
            self._frame_times.append(now_ms)
            if len(self._frame_times) > 200:
                self._frame_times = self._frame_times[-200:]
            if self._frame_counter % 100 == 0:  # Log every 100 frames to reduce spam
                print(f"[DEBUG][Controller._on_frame] Frame #{self._frame_counter} received, shape={rgb_frame.shape}")
        except Exception as e:
            print(f"[DEBUG][Controller._on_frame] ERROR storing frame: {e}")
            traceback.print_exc()

        # 2) Submit for detection in parallel (non-blocking) - skip if detector busy
        # Uses frame stride to reduce load while maintaining smooth video
        try:
            if self._detection_enabled and self.detector is not None:
                # Apply frame stride: only process every Nth frame for detection
                stride = getattr(config, 'DETECTION_FRAME_STRIDE', 2)
                if self._frame_counter % stride != 0:
                    # Skip this frame for detection, but video display continues smoothly
                    return
                
                # Only submit if detector is ready (non-blocking)
                if self._det_future is None or self._det_future.done():
                    # Submit latest frame copy (detector processes in separate thread)
                    frame_copy = rgb_frame.copy() if hasattr(rgb_frame, 'copy') else np.copy(rgb_frame)
                    self._det_future = self._det_executor.submit(self.detector.process_frame, frame_copy)
                    # No logging here to avoid delay - detection runs fully in parallel
        except Exception as e:
            # Silently handle errors to avoid blocking video feed
            if self._frame_counter % 300 == 0:
                print(f"[DEBUG][Controller._on_frame] Detection error (non-critical): {e}")

    def _display_timer_tick(self):
        """Display latest frame immediately (non-blocking, runs in GUI thread)."""
        if self._latest_frame is None:
            return
        # Use reference instead of copy for speed (view will handle if needed)
        frame = self._latest_frame
        # overlay detections (draw on BGR for OpenCV, then convert back to RGB)
        if self._detections:
            try:
                bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
                h, w = bgr.shape[:2]
                lock_box = getattr(self.tracker, "lock_box", None)
                for det in self._detections:
                    try:
                        x = int(det.get('x', 0))
                        y = int(det.get('y', 0))
                        bw_box = int(det.get('w', 0))
                        bh_box = int(det.get('h', 0))
                        label = det.get('label', det.get('cls', 'person'))
                        color_rgb = det.get('color', (255, 0, 0))
                        is_locked_target = False
                        if lock_box and label == "civilian":
                            det_box = (x, y, x + bw_box, y + bh_box)
                            is_locked_target = self.tracker._iou(det_box, lock_box) > 0.3
                            if is_locked_target:
                                # Highlight the actively tracked civilian in blue.
                                color_rgb = (0, 0, 255)
                                label = f"{label} [LOCKED]"
                        color_bgr = (int(color_rgb[2]), int(color_rgb[1]), int(color_rgb[0]))
                        # clamp
                        x = max(0, min(x, w - 1))
                        y = max(0, min(y, h - 1))
                        x2 = max(0, min(x + bw_box, w - 1))
                        y2 = max(0, min(y + bh_box, h - 1))
                        thickness = 3 if is_locked_target else 2
                        cv2.rectangle(bgr, (x, y), (x2, y2), color_bgr, thickness=thickness)
                        txt = f"{label} {det.get('conf', 0):.2f}"
                        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                        cv2.rectangle(bgr, (x, max(0, y - th - 8)), (x + tw + 6, y), color_bgr, thickness=-1)
                        cv2.putText(bgr, txt, (x + 3, y - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2, cv2.LINE_AA)
                    except Exception as e:
                        print(f"[DEBUG][Controller._display_timer_tick] ERROR drawing detection box: {e}")
                        continue
                frame = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            except Exception as e:
                print(f"[DEBUG][Controller._display_timer_tick] ERROR overlaying detections: {e}")

        # Call auto-tracking ONLY in Semi-Auto mode (non-blocking, throttled internally)
        # This must NOT block the display update!
        try:
            normalized_mode = (self._current_mode or "").strip().lower()
            if "semi" in normalized_mode and not self._tracking_task_pending:
                # Only call tracking in semi-auto mode, and make it non-blocking
                # Use QTimer.singleShot to defer tracking to avoid blocking display
                self._tracking_task_pending = True
                QtCore.QTimer.singleShot(0, self.auto_track_target)
        except Exception as e:
            # Don't let tracking errors block display
            if self._frame_counter % 300 == 0:  # Log occasionally
                print(f"[DEBUG][Controller._display_timer_tick] ERROR scheduling auto_track_target: {e}")

        # ALWAYS send frame to view (even if tracking fails)
        try:
            self.frame_ready.emit(frame)
        except Exception as e:
            print(f"[DEBUG][Controller._display_timer_tick] ERROR emitting frame: {e}")
            try:
                self.view.display_frame(frame)
            except Exception:
                pass

    def _update_fps(self):
        if len(self._frame_times) < 2:
            return
        times = self._frame_times[-10:]
        if len(times) >= 2:
            dt = (times[-1] - times[0]) / 1000.0
            if dt > 0:
                fps = (len(times) - 1) / dt
                self.view.show_status(f"FPS: {fps:.1f}")

    def set_mode(self, mode):
        self._current_mode = mode
        print(f"[DEBUG][Controller.set_mode] Mode changed to: {mode}")
        self.view.append_detection_log(f"[MODE] Changed to: {mode}")
        
        # Don't automatically move motors when switching modes
        # User should click Home button to reset to 0°
        
        # Use SemiAutoTracker to handle mode-based tracking enable/disable
        self.tracker.enable_for_mode(mode)

    def enable_tracking(self, on):
        self._tracking_enabled = on
        status = "ENABLED" if on else "DISABLED"
        print(f"[DEBUG][Controller.enable_tracking] Tracking {status}")
        self.view.append_detection_log(f"[TRACKING] {status}")
        self.view.show_status(f"Auto-tracking {status.lower()}")
        try:
            self.view.weapon_control.btn_track.setText("Tracking ON" if on else "Enable Track")
        except Exception:
            pass

    def _on_detections(self, boxes):
        if getattr(config, "TRACKING_DEBUG", False):
            print(f"[DEBUG][Controller._on_detections] Received {len(boxes) if boxes else 0} detections")
        try:
            had_detections = bool(self._detections)
            filtered = []
            for b in (boxes or []):
                label = b.get('label', 'unknown')
                cls   = b.get('cls', 'unknown')
                if label in ('indian', 'civilian', 'person') or cls == 'person':
                    filtered.append(b)

            # ALWAYS update detections for display (even if tracking fails)
            self._detections = filtered

            # Delegate single-target selection + state machine to tracker (non-blocking)
            try:
                self.tracker.update_targets(filtered)
            except Exception as e:
                # Don't let tracker errors prevent detections from being shown
                if self._frame_counter % 300 == 0:
                    print(f"[DEBUG][Controller._on_detections] Tracker error (non-critical): {e}")

            locked_det = self.tracker.get_locked_detection(filtered) if filtered else None

            if self.last_detection and locked_det:
                try:
                    now = time.time()
                    lock_key = (
                        locked_det.get('label', 'person'),
                        int(locked_det.get('x', 0) // 40),
                        int(locked_det.get('y', 0) // 40),
                    )
                    if lock_key != self._last_lock_log_key or (now - self._last_lock_log_ts) >= float(getattr(config, "TRACKING_LOG_INTERVAL_SEC", 0.8)):
                        self.view.append_detection_log(
                            f"Locked target: {locked_det.get('label', 'person')} at ({locked_det.get('x')}, {locked_det.get('y')})"
                        )
                        self._last_lock_log_key = lock_key
                        self._last_lock_log_ts = now
                    # Auto-enable tracking in Semi-Auto
                    self.tracker.enable_on_detection()
                except Exception:
                    pass  # Don't let logging errors block detections
            else:
                self._last_lock_log_key = None

            if not filtered:
                self._last_lock_log_key = None
                if had_detections:
                    try:
                        self.view.append_detection_log("No valid target")
                    except Exception:
                        pass

        except Exception as e:
            print(f"[DEBUG][Controller._on_detections] ERROR processing detections: {e}")
            traceback.print_exc()
            # Keep previous detections if there's an error (don't clear them)
            # Only clear if we explicitly get empty results
            if boxes is not None and len(boxes) == 0:
                self._detections = []
                self.last_detection = None

    def auto_track_target(self):
        """Automatically move pan/tilt toward the last detected target (center tracking).
        ONLY works in Semi-Auto mode.
        - Tracks only when person is detected
        - Centers the person in the frame
        - Stops when person is centered or no person detected
        - No continuous rotation when no person or when centered
        
        This method delegates to SemiAutoTracker for all tracking logic.
        """
        try:
            # Delegate all tracking logic to SemiAutoTracker
            self.tracker.execute_tracking()
        except Exception as e:
            print(f"[DEBUG][Controller.auto_track_target] ERROR: {e}")
            traceback.print_exc()
        finally:
            self._tracking_task_pending = False





    def _update_system_stats(self):
        """Populate diagnostics with dynamic CPU/GPU/motor values and debug GPU usage."""
        try:
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent

            gpu_percent = None
            gpu_temp = None
            gpu_backend = None
            gpu_raw = None

            # Helper: run command and capture output
            def _run_cmd(cmd):
                try:
                    out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT)
                    return out
                except subprocess.CalledProcessError as e:
                    return e.output or ""
                except FileNotFoundError:
                    return ""

            # Try ROCm
            try:
                gpu_raw = _run_cmd(['rocm-smi'])
                if gpu_raw:
                    gpu_backend = 'rocm-smi'
                    # parse first non-header line
                    for line in gpu_raw.splitlines():
                        line = line.strip()
                        if not line or line.startswith('=') or line.lower().startswith('gpu'):
                            continue
                        parts = re.split(r'\s+', line)
                        # temp likely at idx 1 (e.g. '51.0c'), gpu% maybe last like '12%'
                        try:
                            t = parts[1].rstrip('cC')
                            gpu_temp = float(t)
                        except Exception:
                            gpu_temp = None
                        try:
                            last = parts[-1].rstrip('%')
                            gpu_percent = float(last)
                        except Exception:
                            gpu_percent = None
                        break
            except Exception as e:
                gpu_raw = str(e)

            # Fallback to nvidia-smi
            if gpu_percent is None and gpu_temp is None:
                try:
                    gpu_raw = _run_cmd(['nvidia-smi', '--query-gpu=utilization.gpu,temperature.gpu', '--format=csv,noheader,nounits'])
                    if gpu_raw:
                        gpu_backend = 'nvidia-smi'
                        parts = re.split(r'[,\s]+', gpu_raw.strip())
                        if len(parts) >= 2:
                            try:
                                gpu_percent = float(parts[0])
                            except Exception:
                                gpu_percent = None
                            try:
                                gpu_temp = float(parts[1])
                            except Exception:
                                gpu_temp = None
                except Exception as e:
                    # nothing available
                    gpu_raw = (gpu_raw or "") + f"\n[nvidia-smi error] {e}"

            # Debug output: only log GPU info every 60s to reduce console spam
            try:
                now_ts = time.time()
                if not hasattr(self, '_last_gpu_log') or (now_ts - self._last_gpu_log) > 60:
                    self._last_gpu_log = now_ts
                    print(f"[GPU] backend={gpu_backend or 'none'} util={gpu_percent}% temp={gpu_temp}°C")
            except Exception:
                pass

            # Update dashboard log line (throttled)
            try:
                health = max(0, 100 - int((cpu * 0.5 + ram * 0.5)))
                if not hasattr(self, '_last_dash_log') or (time.time() - self._last_dash_log) > 10:
                    self._last_dash_log = time.time()
                    print(f"[Stats] CPU:{cpu:.1f}% RAM:{ram:.1f}% Health:{health:.1f}%")
            except Exception:
                pass

            # Write into diagnostics hidden labels so UI uses them
            if hasattr(self.view, 'diagnostics'):
                try:
                    self.view.diagnostics.lbl_cpu.setText(f"{cpu:.1f}%")
                    if gpu_percent is not None:
                        self.view.diagnostics.lbl_gpu.setText(f"{gpu_percent:.1f}%")
                    if gpu_temp is not None:
                        self.view.diagnostics.lbl_temp.setText(f"{gpu_temp:.1f}°C")
                except Exception:
                    pass
        except Exception as e:
            print("[Controller] _update_system_stats error:", repr(e))

    def detect_serial(self):
        print("[DEBUG][Controller.detect_serial] Detecting serial ports...")
        ports = self.serial.detect_ports()
        print(f"[DEBUG][Controller.detect_serial] Found {len(ports)} ports: {ports}")
        self.view.set_ports(ports)

    def open_serial(self, device):
        print(f"[DEBUG][Controller.open_serial] Opening serial port: {device}")
        # Prevent duplicate opens
        if self._serial_open:
            print(f"[DEBUG][Controller.open_serial] Serial already open, closing first...")
            self.close_serial()
        
        try:
            self.serial.open(device)
            self._serial_open = True
            self.view.set_serial_open(True)
            print(f"[DEBUG][Controller.open_serial] Successfully opened {device}")
            self.view.show_status(f"Serial open: {device}")
            self.view.append_detection_log(f"[SERIAL] Opened: {device}")
            
            # Start continuous serial reader
            self._serial_reader_timer.start()
            
            # Don't initialize position on startup - wait for user to click Home
            # Tilt angle will be read from MPU6050 dynamically
            print("[DEBUG][Controller.open_serial] Serial opened - no automatic movement (use Home button to reset)")
            
            # Start MPU6050 reading if enabled (after delay to let serial stabilize)
            if self._use_mpu6050_tilt:
                QtCore.QTimer.singleShot(2000, self._mpu6050_timer.start)  # Start after 2s
                self._mpu6050_status_timer.start()  # Start status UI updates
        except Exception as e:
            print(f"[DEBUG][Controller.open_serial] ERROR: {e}")
            traceback.print_exc()
            self.view.show_status(f"Serial open failed: {e}")

    def close_serial(self):
        self._serial_reader_timer.stop()
        self._mpu6050_timer.stop()
        self._mpu6050_status_timer.stop()
        self.serial.close()
        self._serial_open = False
        self.view.set_serial_open(False)
        self._mpu6050_pending_response = False
        # Update UI to show MPU not available when serial closes
        QtCore.QTimer.singleShot(0, lambda: self._update_telemetry_tilt(None))
        self.view.show_status("Serial closed")

    def on_pan_tilt(self, pan, tilt, from_button=False):
        """Send pan/tilt commands to Arduino with absolute positioning.
        Buttons always rotate tilt motor (even in manual mode).
        Slider in manual mode: just displays MPU angle (no motor movement).
        Pan motor works normally in all modes.
        """
        now = time.time()
        
        # Throttle check - prevent command flooding (critical for smooth pan)
        if now - self._last_send_ts < self._send_interval:
            return  # Silently skip to prevent flooding

        self._last_send_ts = now
        
        # Clamp to valid ranges
        pan = max(config.PAN_RANGE[0], min(config.PAN_RANGE[1], int(pan)))
        tilt = max(config.TILT_RANGE[0], min(config.TILT_RANGE[1], int(tilt)))
        
        # Only send if position actually changed (avoid redundant commands)
        # Use small threshold for pan to ensure smooth tracking
        pan_threshold = 1  # degrees - allow small changes for smooth tracking
        tilt_threshold = 1  # degrees
        
        pan_changed = abs(pan - self._current_pan) >= pan_threshold
        tilt_changed = abs(tilt - self._current_tilt) >= tilt_threshold
        
        if not pan_changed and not tilt_changed:
            return
        
        # Store current positions
        if pan_changed:
            self._current_pan = pan
        if tilt_changed:
            self._current_tilt = tilt

        print(f"[DEBUG][Controller.on_pan_tilt] Sending absolute position: pan={pan}°, tilt={tilt}°")
        
        # Send pan motor command (always works)
        if pan_changed:
            self._send_command(f"SET_PAN:{pan}\n")
        
        # Tilt: Buttons always rotate motor. Slider in manual mode: no motor movement.
        normalized_mode = (self._current_mode or "").strip().lower()
        if tilt_changed:
            if "manual" in normalized_mode and not from_button:
                # Manual mode + slider movement: No tilt motor movement, just display MPU angle
                print(f"[DEBUG][Controller.on_pan_tilt] Manual mode (slider): Tilt target set to {tilt}° (no motor movement, MPU angle displays dynamically)")
            else:
                # Buttons or other modes: Send tilt motor command
                self._send_command(f"SET_TILT:{tilt}\n")

    def home(self):
        """Reset to home position: pan to 0°, tilt motor rotates until MPU reads 0° (within ±5°)."""
        print("[DEBUG][Controller.home] Initiating reset to home position (pan=0°, tilt=MPU 0°)")
        
        # Send pan to 0
        self._send_command("SET_PAN:0\n")
        
        # Reset internal position tracking
        self._current_pan = 0
        
        # Reset UI pan slider
        try:
            self.view.weapon_control.slider_pan.setValue(0)
            self.view.weapon_control.lbl_pan_val.setText('Pan: 0°')
        except Exception as e:
            print(f"[DEBUG][Controller.home] Could not update UI: {e}")
        
        # For tilt: Enable auto-leveling to rotate motor until MPU reads 0° (within ±5°)
        if self._use_mpu6050_tilt and self._mpu6050_available:
            print("[DEBUG][Controller.home] Enabling auto-leveling to level tilt to MPU 0° (within ±5°)")
            self._home_leveling_active = True
            self._home_leveling_start_time = time.time()
            # Enable auto-leveling
            self._send_command("AUTO_LEVEL_ON\n")
            # Set tilt target to 0° - auto-leveling will move motor until MPU6050 reads 0° (within ±5°)
            self._send_command("SET_TILT:0\n")
            self._current_tilt = 0
            # Reset UI tilt slider to 0
            try:
                self.view.weapon_control.slider_tilt.setValue(0)
                self.view.weapon_control.lbl_tilt_val.setText('Tilt: 0°')
            except Exception as e:
                print(f"[DEBUG][Controller.home] Could not update UI: {e}")
            self.view.show_status("Leveling tilt to MPU 0° (within ±5°)...")
            self.view.append_detection_log("[MOTOR] Home: Leveling tilt to MPU 0° (within ±5°)")
        else:
            # No MPU available - just set to 0 without auto-leveling
            self._send_command("AUTO_LEVEL_OFF\n")
            self._send_command("SET_TILT:0\n")
            self._current_tilt = 0
            try:
                self.view.weapon_control.slider_tilt.setValue(0)
                self.view.weapon_control.lbl_tilt_val.setText('Tilt: 0°')
            except Exception as e:
                print(f"[DEBUG][Controller.home] Could not update UI: {e}")
            self.view.show_status("Reset to home: pan=0°, tilt=0°")
            self.view.append_detection_log("[MOTOR] Reset to home: pan=0°, tilt=0°")

    def fire(self):
        """Send FIRE command to Arduino relay (pin 8)."""
        print("[DEBUG][Controller.fire] FIRE command triggered")
        self._send_command("FIRE\n")
        self.view.show_status("FIRE command sent - Relay activated")
        self.view.append_detection_log("[CMD] FIRE - Relay pin 8 activated")
        print("[DEBUG][Controller.fire] FIRE command sent to Arduino (relay pin 8)")

    def emergency_stop(self):
        self._send_command("STOP\n")
    
    def send_relative_pan_tilt(self, d_pan: int, d_tilt: int):
        """Send relative pan/tilt movement commands (for buttons).
        Format: PAN:+5, PAN:-5, TILT:+5, TILT:-5
        """
        now = time.time()
        
        # Throttle check
        if now - self._last_send_ts < self._send_interval:
            return
        
        self._last_send_ts = now
        
        # Send relative pan command if needed
        if d_pan != 0:
            # Clamp to valid range by checking if new position would be valid
            new_pan = self._current_pan + d_pan
            new_pan = max(config.PAN_RANGE[0], min(config.PAN_RANGE[1], new_pan))
            d_pan_actual = new_pan - self._current_pan  # Actual movement after clamping
            
            if d_pan_actual != 0:
                sign = '+' if d_pan_actual >= 0 else ''
                self._send_command(f"PAN:{sign}{d_pan_actual}\n")
                self._current_pan = new_pan
                # Update UI
                try:
                    self.view.weapon_control.slider_pan.setValue(int(new_pan))
                    self.view.weapon_control.lbl_pan_val.setText(f'Pan: {int(new_pan)}°')
                except Exception:
                    pass
        
        # Send relative tilt command if needed (buttons always rotate tilt motor)
        if d_tilt != 0:
            # Clamp to valid range by checking if new position would be valid
            new_tilt = self._current_tilt + d_tilt
            new_tilt = max(config.TILT_RANGE[0], min(config.TILT_RANGE[1], new_tilt))
            d_tilt_actual = new_tilt - self._current_tilt  # Actual movement after clamping
            
            if d_tilt_actual != 0:
                sign = '+' if d_tilt_actual >= 0 else ''
                self._send_command(f"TILT:{sign}{d_tilt_actual}\n")
                self._current_tilt = new_tilt
                # Don't update UI slider here - let MPU6050 update it dynamically
                # The motor is moving, so MPU6050 will read the new angle and update the slider
                # Trigger an immediate MPU6050 read to get the new angle faster
                if self._use_mpu6050_tilt and self._serial_open:
                    # Force immediate read (don't wait for timer)
                    QtCore.QTimer.singleShot(200, self._read_mpu6050_tilt)  # Read after 200ms (motor movement time)

    def manual_tilt_step_with_mpu(self, step_deg: int = 5):
        """Manual tilt step using MPU6050 as reference.
        Each press adjusts the desired tilt angle by ±step_deg.
        - If MPU data is available: base = current MPU tilt
        - Else: base = last known motor tilt
        Then sends an absolute SET_TILT command via on_pan_tilt(from_button=True),
        so tilt buttons always rotate the motor even in Manual mode.
        """
        try:
            mpu_tilt = self.get_mpu6050_tilt()
        except Exception:
            mpu_tilt = None

        if mpu_tilt is None:
            base_tilt = self._current_tilt
        else:
            base_tilt = mpu_tilt

        # Compute new target tilt and clamp
        new_tilt = base_tilt + int(step_deg)
        new_tilt = max(config.TILT_RANGE[0], min(config.TILT_RANGE[1], new_tilt))

        # Keep current pan; mark as from_button so tilt is always sent in Manual mode
        self.on_pan_tilt(self._current_pan, new_tilt, from_button=True)

    # Commands that are high-frequency background polls — suppress UI noise for these
    _SILENT_CMDS = {"GET_MPU6050_TILT", "GET_TILT", "STATUS"}

    def _send_command(self, cmd_text):
        try:
            cmd_strip = cmd_text.strip()
            # Safety: block direct relay ON/OFF
            if cmd_strip in ("ON", "OFF"):
                print(f"[SAFETY] Blocking relay command: {cmd_strip}")
                self.view.show_status(f"Blocked unsafe relay command: {cmd_strip}")
                return
            silent = cmd_strip in self._SILENT_CMDS
            if self._serial_open:
                if not silent:
                    print(f"[CMD] {cmd_strip}")
                self.serial.send(cmd_text.encode('ascii'))
                if not silent:
                    self.view.show_status(f"Sent: {cmd_strip}")
                    self.view.append_detection_log(f"[MOTOR] {cmd_strip}")
            else:
                if not silent:
                    print(f"[CMD-SIM] {cmd_strip}")
                    self.view.show_status(f"CMD (local): {cmd_strip}")
                    self.view.append_detection_log(f"[MOTOR-SIM] {cmd_strip}")
        except Exception as e:
            print(f"[ERROR] _send_command: {e}")
            self.view.show_status(f"Send failed: {e}")
    
    def _initialize_position(self):
        """Initialize position - removed to prevent automatic movement on startup."""
        # No automatic initialization - user must click Home button to reset
        pass
    
    def _read_mpu6050_tilt(self):
        """Request MPU6050 tilt angle from Arduino via serial."""
        if not self._serial_open or not self._use_mpu6050_tilt:
            return
        
        # Don't send if we're still waiting for a response
        if self._mpu6050_pending_response:
            return
        
        try:
            # Request tilt data from Arduino
            self._send_command("GET_MPU6050_TILT\n")
            self._mpu6050_pending_response = True
            self._mpu6050_last_request_ts = time.time()
        except Exception as e:
            if self._frame_counter % 100 == 0:  # Log occasionally
                print(f"[DEBUG][Controller._read_mpu6050_tilt] ERROR: {e}")
    
    def _read_serial_responses(self):
        """Continuously read and parse serial responses."""
        if not self._serial_open:
            return
        
        try:
            # Read all available lines (up to 10 at a time to prevent blocking)
            for _ in range(10):
                line = self.serial.read_line()
                if not line:
                    break
                
                # Parse MPU6050 tilt responses (be tolerant to several prefixes)
                # Examples accepted: "MPU6050_TILT:12", "MPU_TILT:12", "MPU6050:12", or lines containing a numeric tilt
                ln = line.strip()
                up = ln.upper()
                if ("MPU6050_TILT:" in up) or ("MPU_TILT:" in up) or up.startswith("MPU6050:") or up.startswith("MPU_TILT:") or "MPU6050_TILT" in up:
                    # Mark we received a response
                    self._mpu6050_pending_response = False
                    try:
                        # Extract first numeric value (signed float) from the line
                        m = re.search(r"(-?\d+(?:\.\d+)?)", ln)
                        if m:
                            tilt_str = m.group(1)
                            try:
                                parsed_val = float(tilt_str)
                            except Exception:
                                parsed_val = None
                            # Guard against spurious/malformed huge values (e.g., 6050)
                            if parsed_val is None or abs(parsed_val) > 360:
                                # suspicious value - log raw line for debugging and ignore
                                if self._frame_counter % 50 == 0:
                                    print(f"[WARN][Controller._read_serial_responses] Ignoring suspicious MPU tilt value: {tilt_str} (raw line: {line})")
                                # treat as not available for this read
                                self._mpu6050_pending_response = False
                                continue

                            # accept value and clamp to configured tilt range
                            was_available = self._mpu6050_available
                            clamped = int(round(parsed_val))
                            clamped = max(config.TILT_RANGE[0], min(config.TILT_RANGE[1], clamped))
                            self._mpu6050_tilt = clamped
                            self._mpu6050_available = True
                            print(f"[DEBUG][Controller._read_serial_responses] ✓ MPU6050 tilt received: {self._mpu6050_tilt}° (raw: {tilt_str})")

                            # Check if we're leveling to 0° after Home button
                            if self._home_leveling_active:
                                # Check timeout (15 seconds max)
                                if time.time() - self._home_leveling_start_time > 15.0:
                                    # Timeout - disable auto-leveling anyway
                                    print(f"[DEBUG][Controller._read_serial_responses] Home leveling timeout, disabling auto-leveling (current MPU: {self._mpu6050_tilt}°)")
                                    self._send_command("AUTO_LEVEL_OFF\n")
                                    self._home_leveling_active = False
                                    self.view.show_status(f"Home complete: pan=0°, tilt=MPU {self._mpu6050_tilt}°")
                                    self.view.append_detection_log(f"[MOTOR] Home complete: tilt at MPU {self._mpu6050_tilt}° (timeout)")
                                # Check if MPU6050 has reached 0° (within ±5° threshold)
                                elif abs(self._mpu6050_tilt) <= 5:
                                    # Reached 0° (within ±5°) - disable auto-leveling
                                    print(f"[DEBUG][Controller._read_serial_responses] Tilt leveled to MPU 0° ({self._mpu6050_tilt}° within ±5°), disabling auto-leveling")
                                    self._send_command("AUTO_LEVEL_OFF\n")
                                    self._home_leveling_active = False
                                    self.view.show_status(f"Home complete: pan=0°, tilt=MPU {self._mpu6050_tilt}°")
                                    self.view.append_detection_log(f"[MOTOR] Home complete: tilt leveled to MPU {self._mpu6050_tilt}° (within ±5°)")
                            # Don't automatically move motors when MPU becomes available
                            # User should click Home button to reset to 0°

                            # Update UI telemetry panel (use Qt signal to ensure thread safety)
                            QtCore.QTimer.singleShot(0, lambda t=self._mpu6050_tilt: self._update_telemetry_tilt(t))
                        else:
                            # No numeric value found -> treat as NOT_AVAILABLE
                            self._mpu6050_available = False
                            if self._home_leveling_active:
                                self._home_leveling_active = False
                                self._send_command("AUTO_LEVEL_OFF\n")
                    except (ValueError, IndexError) as e:
                        if self._frame_counter % 200 == 0:
                            print(f"[DEBUG][Controller._read_serial_responses] Parse error: {e}, line: {line}")
                elif "NOT_AVAILABLE" in up:
                    # Any NOT_AVAILABLE message -> mark unavailable
                    self._mpu6050_pending_response = False
                    self._mpu6050_available = False
                    QtCore.QTimer.singleShot(0, lambda: self._update_telemetry_tilt(None))
                    if self._frame_counter % 200 == 0:
                        print(f"[DEBUG][Controller._read_serial_responses] MPU6050 NOT_AVAILABLE (line: {line})")
            
            # Timeout: if no response after 1.5s, allow new request
            if self._mpu6050_pending_response and (time.time() - self._mpu6050_last_request_ts > 1.5):
                self._mpu6050_pending_response = False
                # Mark as unavailable if we keep timing out
                if not self._mpu6050_available:
                    # Update UI to show timeout/not available
                    QtCore.QTimer.singleShot(0, lambda: self._update_telemetry_tilt(None))
                if self._frame_counter % 100 == 0:
                    print("[DEBUG][Controller._read_serial_responses] MPU6050 response timeout - Arduino not responding to GET_MPU6050_TILT")
                    print("[DEBUG][Controller._read_serial_responses] Check: 1) Arduino Serial Monitor shows 'MPU6050:OK' after reset, 2) Wiring (SDA→A4, SCL→A5, GND→GND, VCC→5V or 3.3V)")
        except Exception as e:
            if self._frame_counter % 200 == 0:
                print(f"[DEBUG][Controller._read_serial_responses] ERROR: {e}")
    
    def _update_telemetry_tilt(self, tilt):
        """Update telemetry panel and weapon control tilt slider with MPU6050 tilt (thread-safe)."""
        try:
            if hasattr(self.view, 'telemetry') and hasattr(self.view.telemetry, 'update_mpu6050_tilt'):
                self.view.telemetry.update_mpu6050_tilt(tilt)
            try:
                if getattr(config, 'USE_MPU6050_DRIVES_UI_TILT', False):
                    if tilt is not None and hasattr(self.view, 'weapon_control') and hasattr(self.view.weapon_control, 'slider_tilt'):
                        self.view.weapon_control.slider_tilt.blockSignals(True)
                        tilt_clamped = max(config.TILT_RANGE[0], min(config.TILT_RANGE[1], tilt))
                        self.view.weapon_control.slider_tilt.setValue(int(tilt_clamped))
                        try:
                            self.view.weapon_control.lbl_tilt_val.setText(f'Tilt: {int(tilt_clamped)}°')
                        except Exception:
                            pass
                        self.view.weapon_control.slider_tilt.blockSignals(False)
                    else:
                        try:
                            if hasattr(self.view, 'weapon_control') and hasattr(self.view.weapon_control, 'lbl_tilt_val'):
                                self.view.weapon_control.lbl_tilt_val.setText('Tilt: —')
                        except Exception:
                            pass
            except Exception:
                pass
        except Exception:
            pass
    
    def get_mpu6050_tilt(self):
        """Get current MPU6050 tilt angle. Returns None if not available."""
        if self._mpu6050_available:
            return self._mpu6050_tilt
        return None
    
    def _update_mpu6050_status_ui(self):
        """Periodically update MPU6050 status in UI (even when not available)."""
        if not self._serial_open:
            # Serial not open - show not available
            QtCore.QTimer.singleShot(0, lambda: self._update_telemetry_tilt(None))
            return
        
        # If MPU is available, update with current value
        if self._mpu6050_available:
            QtCore.QTimer.singleShot(0, lambda t=self._mpu6050_tilt: self._update_telemetry_tilt(t))
        else:
            # MPU not available - show dash
            QtCore.QTimer.singleShot(0, lambda: self._update_telemetry_tilt(None))

    def cleanup(self):
        """Clean up resources on shutdown"""
        print("[Controller] Cleaning up...")
        # Stop video stream
        if self._streaming:
            self.stop_stream()
        if hasattr(self, 'detector_thread') and self.detector_thread.isRunning():
            self.detector_thread.quit()
            self.detector_thread.wait(1000)
        if self._serial_open:
            self.close_serial()
        try:
            if self._det_executor:
                self._det_executor.shutdown(wait=False)
        except Exception:
            pass
