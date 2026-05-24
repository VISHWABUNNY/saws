import time
import subprocess
import cv2
import numpy as np
import os
import re
import traceback
try:
    import serial
    import serial.tools.list_ports
except Exception:
    serial = None

from PyQt5 import QtCore
from backend import config


class VideoModel(QtCore.QThread):
    """
    Captures frames and emits latest RGB numpy frames.
    - Resizes frames to out_w/out_h to reduce latency/CPU.
    - Tries OpenCV capture first; falls back to ffmpeg for RTSP if needed.
    """
    frame_ready = QtCore.pyqtSignal(np.ndarray)
    detections_ready = QtCore.pyqtSignal(list)
    tracking_ready = QtCore.pyqtSignal()
    # NOTE:
    # - Older controller code listens to `frame_received`
    # - Newer UI code (view) listens to `frame_ready`
    #   Emit BOTH so detection + display work together.
    frame_received = QtCore.pyqtSignal(np.ndarray)
    connection_lost = QtCore.pyqtSignal()

    def __init__(self, parent=None, out_w=640, out_h=360):
        super().__init__(parent)
        self.src = None
        self._run = False
        self.cap = None
        self.out_w = out_w
        self.out_h = out_h

    def start_capture(self, src):
        self.src = src
        print("[VideoModel] start_capture:", src)
        if not self.isRunning():
            self.start()

    def _open_capture(self):
        print("[VideoModel] _open_capture, src:", self.src)
        try:
            from backend import config as _cfg
            if getattr(_cfg, 'FORCE_PIPE', False):
                print("[VideoModel] FORCE_PIPE enabled -> skipping cv2.VideoCapture")
                return None
        except Exception:
            pass
        if isinstance(self.src, str) and self.src.startswith("gst:"):
            pipeline = self.src[len("gst:"):]
            print("[VideoModel] opening GStreamer pipeline")
            try:
                cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
            except Exception as e:
                print("[VideoModel] cv2 VideoCapture(gs) error:", e)
                return None
            print("[VideoModel] cap.opened:", getattr(cap, "isOpened", lambda: False)())
            return cap
        else:
            print("[VideoModel] opening default VideoCapture")
            try:
                cap = cv2.VideoCapture(self.src)
            except Exception as e:
                print("[VideoModel] cv2 VideoCapture error:", e)
                return None
            print("[VideoModel] cap.opened:", getattr(cap, "isOpened", lambda: False)())
            return cap

    def stop_capture(self):
        print("[VideoModel] stop_capture")
        self._run = False
        try:
            if self.cap and getattr(self.cap, "isOpened", lambda: False)():
                try:
                    self.cap.release()
                except Exception:
                    pass
                self.cap = None
        except Exception:
            pass
        self.wait(1000)

    def run(self):
        self._run = True
        ff_w, ff_h = self.out_w, self.out_h
        while self._run:
            # try open capture
            if not self.cap or not getattr(self.cap, "isOpened", lambda: False)():
                self.cap = self._open_capture()
                try:
                    if self.cap:
                        # Minimal buffer (1 frame) for lowest latency
                        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                        self.cap.set(cv2.CAP_PROP_FPS, 60)
                        # Don't limit FPS - capture at maximum speed
                        # self.cap.set(cv2.CAP_PROP_FPS, config.VIDEO_FPS_TARGET)
                except Exception:
                    pass
                time.sleep(0.2)

            # if cv capture available, read latest frame only (skip old frames for low latency)
            if self.cap and getattr(self.cap, "isOpened", lambda: False)():
                ret, frame = self.cap.read()
                if frame is not None and ret:
                    try:
                        # resize to target output to reduce processing & latency
                        if (frame.shape[1], frame.shape[0]) != (self.out_w, self.out_h):
                            frame = cv2.resize(
                                frame,
                                (self.out_w, self.out_h),
                                # interpolation=cv2.INTER_LINEAR
                                interpolation=cv2.INTER_NEAREST
                            )
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    except Exception:
                        rgb = frame[..., ::-1]
                    # Emit both for compatibility with controller + view (non-blocking)
                    self.frame_received.emit(rgb)
                    self.frame_ready.emit(rgb)
                    # No sleep - run at maximum speed for smooth feed
                    continue
                # failed read -> release and retry
                try:
                    self.cap.release()
                except Exception:
                    pass
                self.cap = None
                self.connection_lost.emit()
                time.sleep(0.5)
                continue

            # prepare RTSP fallback URL
            fallback_rtsp = None
            if isinstance(self.src, str):
                if self.src.startswith(("rtsp://", "rtsp:")):
                    fallback_rtsp = self.src
                elif self.src.startswith("gst:"):
                    import re
                    m = re.search(r"location=([^\s!]+)", self.src)
                    if m:
                        fallback_rtsp = m.group(1).strip('"').strip("'")
            if fallback_rtsp:
                vaapi_dev = "/dev/dri/renderD128"
                use_vaapi = config.USE_VAAPI
                print("[VideoModel] falling back to ffmpeg pipe for RTSP, vaapi:", use_vaapi)
                if use_vaapi:
                    vf = f"format=nv12,hwdownload,format=bgr24,scale={ff_w}:{ff_h}"
                else:
                    vf = f"scale={ff_w}:{ff_h}"

                # Low-latency ffmpeg options for RTSP:
                # - Use TCP transport
                # - Disable internal buffering as much as possible
                # - Keep probe/analyze small
                common_opts = [
                    "-rtsp_transport", "tcp",
                    "-rtsp_flags", "prefer_tcp",
                    "-fflags", "nobuffer",
                    "-flags", "low_delay",
                    "-max_delay", "500000",    # 0.5s max delay (in microseconds)
                    "-probesize", "512k",
                    "-analyzeduration", "1M",
                    "-i", fallback_rtsp,
                    "-an", "-sn",
                    "-vf", vf,
                    "-vsync", "0",
                    "-pix_fmt", "bgr24",
                    "-f", "rawvideo",
                    "-"
                ]

                if use_vaapi:
                    cmd = [
                        "ffmpeg",
                        "-hwaccel", "vaapi",
                        "-vaapi_device", vaapi_dev,
                    ] + common_opts
                else:
                    cmd = ["ffmpeg"] + common_opts
                try:
                    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=False)
                except FileNotFoundError:
                    print("[VideoModel] ffmpeg not found; install ffmpeg or enable GStreamer in OpenCV")
                    self.connection_lost.emit()
                    time.sleep(1.0)
                    continue
                frame_size = ff_w * ff_h * 3
                try:
                    while self._run:
                        raw = proc.stdout.read(frame_size)
                        if not raw or len(raw) < frame_size:
                            print("[VideoModel] ffmpeg pipe ended or partial frame")
                            try:
                                err = proc.stderr.read()
                                if err:
                                    print("[VideoModel] ffmpeg stderr:", err[:4096])
                            except Exception:
                                pass
                            break
                        frame = np.frombuffer(raw, dtype=np.uint8).reshape((ff_h, ff_w, 3))
                        rgb = frame[..., ::-1]
                        # Emit both for compatibility (non-blocking signals)
                        self.frame_received.emit(rgb)
                        self.frame_ready.emit(rgb)
                        # No sleep - process frames as fast as possible for smooth feed
                finally:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    try:
                        proc.stdout.close()
                    except Exception:
                        pass
                    self.connection_lost.emit()
                    time.sleep(0.5)
                    continue
            print("[VideoModel] no valid capture available, retrying...")
            self.connection_lost.emit()
            time.sleep(1.0)


class SerialModel:
    """
    Serial port logic for device communications.
    """
    def __init__(self):
        self.port = None
        self.ser = None

    def detect_ports(self):
        if serial is None:
            return []
        ports = serial.tools.list_ports.comports()
        return [(p.device, p.description) for p in ports]

    def open(self, device, baud=None, timeout=None):
        if serial is None:
            raise RuntimeError("pyserial not installed")
        if baud is None:
            baud = config.SERIAL_BAUDRATE
        if timeout is None:
            timeout = config.SERIAL_TIMEOUT
        self.ser = serial.Serial(device, baudrate=baud, timeout=timeout)
        self.port = device
        return self.ser

    def close(self):
        if getattr(self, "ser", None):
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
            self.port = None

    def send(self, data: bytes):
        cmd_str = data.decode(errors="ignore").strip()
        if getattr(self, "ser", None):
            try:
                self.ser.write(data)
            except Exception as e:
                print(f"[SerialModel] ERROR writing '{cmd_str}': {e}")
                raise e
        else:
            print(f"[SerialModel] not open, simulating: {cmd_str}")
    
    def read_line(self):
        """Read a line from serial if available. Returns None if no data."""
        if getattr(self, "ser", None) and self.ser.in_waiting > 0:
            try:
                line = self.ser.readline().decode(errors="ignore").strip()
                return line if line else None
            except Exception as e:
                print(f"[DEBUG][SerialModel.read_line] ERROR reading serial: {e}")
                return None
        return None
        
    def _handle_serial_line(self, line: str):
        line = line.strip()

        if line.startswith("MPU_TILT:"):
            try:
                tilt = float(line.split(":")[1])
                self.controller._mpu6050_tilt = tilt
                self.controller._mpu6050_available = True
                print(f"[MPU] Tilt received: {tilt}")
            except ValueError:
                pass
