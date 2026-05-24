from PyQt5 import QtCore, QtGui, QtWidgets
import numpy as np
from backend import config
from frontend.ui.dashboard_panel import DashboardPanel
from frontend.ui.diagnostics_panel import DiagnosticsPanel
from frontend.ui.live_feed_panel import LiveFeedPanel
from frontend.ui.settings_panel import SettingsPanel
from frontend.ui.weapon_control_panel import WeaponControlPanel
from frontend.ui.telemetry_panel import TelemetryPanel
from frontend.ui.system_logs_panel import SystemLogsPanel, SystemLogsWindow
from frontend.ui.header_bar import HeaderBar
from frontend.ui.model_viewer import ModelViewer


class _HoverPulseFilter(QtCore.QObject):
    """Adds a subtle pulse (blink) on hover for buttons via opacity animation."""
    def eventFilter(self, obj, event):
        if isinstance(obj, QtWidgets.QPushButton):
            if event.type() == QtCore.QEvent.Enter:
                if not obj.graphicsEffect():
                    effect = QtWidgets.QGraphicsOpacityEffect(obj)
                    obj.setGraphicsEffect(effect)
                else:
                    effect = obj.graphicsEffect()
                anim = getattr(obj, '_pulse_anim', None)
                if anim is None:
                    anim = QtCore.QPropertyAnimation(effect, b"opacity", obj)
                    anim.setDuration(900)
                    anim.setStartValue(1.0)
                    anim.setEndValue(0.85)
                    anim.setEasingCurve(QtCore.QEasingCurve.InOutSine)
                    anim.setLoopCount(-1)
                    obj._pulse_anim = anim
                anim.start()
            elif event.type() == QtCore.QEvent.Leave:
                anim = getattr(obj, '_pulse_anim', None)
                if anim is not None:
                    anim.stop()
                if obj.graphicsEffect():
                    obj.graphicsEffect().setOpacity(1.0)
        return super().eventFilter(obj, event)


class _GlowHoverFilter(QtCore.QObject):
    """Adds cyan neon glow on hover for buttons and group boxes."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover_blur = 22
        self._color = QtGui.QColor(255, 32, 32, 120)  # red neon glow

    def _create_effect(self, w: QtWidgets.QWidget):
        eff = QtWidgets.QGraphicsDropShadowEffect(w)
        eff.setBlurRadius(self._hover_blur)
        eff.setColor(self._color)
        eff.setOffset(0, 0)
        return eff

    def eventFilter(self, obj, event):
        if isinstance(obj, (QtWidgets.QPushButton, QtWidgets.QGroupBox)):
            if event.type() == QtCore.QEvent.Enter:
                obj.setGraphicsEffect(self._create_effect(obj))
            elif event.type() == QtCore.QEvent.Leave:
                obj.setGraphicsEffect(None)
        return super().eventFilter(obj, event)


class MainWindow(QtWidgets.QMainWindow):
    """
    The main PyQt window: manages all UI panels and signals.
    """
    # UI -> controller signals
    connect_stream = QtCore.pyqtSignal(str)
    stop_stream = QtCore.pyqtSignal()
    detect_serial = QtCore.pyqtSignal()
    open_serial = QtCore.pyqtSignal(str)
    close_serial = QtCore.pyqtSignal()
    pan_tilt_changed = QtCore.pyqtSignal(int, int)
    home_requested = QtCore.pyqtSignal()
    stop_requested = QtCore.pyqtSignal()
    fire_requested = QtCore.pyqtSignal()

    def __init__(self, controller=None):
        super().__init__()
        self.setWindowTitle(config.WINDOW_TITLE)
        self.resize(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root_v = QtWidgets.QVBoxLayout(central)
        # Header bar
        self.header = HeaderBar()
        root_v.addWidget(self.header, 0)
        top_h = QtWidgets.QHBoxLayout()
        root_v.addLayout(top_h, 1)

        # LEFT: dashboard + diagnostics
        left = QtWidgets.QVBoxLayout()
        left.setSpacing(6)
        top_h.addLayout(left, 1)
        # 3D Model viewer at the top of the left column
        import os
        _proj = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        _glb = os.path.join(_proj, 'frontend', 'assets', 'industrial machine 3d model_Clone1.glb')
        self.model_viewer = ModelViewer(glb_path=_glb)
        self.model_viewer.setMinimumHeight(150)
        left.addWidget(self.model_viewer, 1)   # stretch=1 fills the empty top space
        self.dashboard = DashboardPanel()
        self.dashboard.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        left.addWidget(self.dashboard)
        self.diagnostics = DiagnosticsPanel()
        self.diagnostics.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.diagnostics.setMaximumHeight(220)
        left.addWidget(self.diagnostics, 1)   # stretch=1 → diagnostics expands to fill space
        # Telemetry — compact, just shows data labels
        self.telemetry = TelemetryPanel()
        self.telemetry.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        left.addWidget(self.telemetry)
        # ------- Connect signals and slots -------
        # self.header.mode_changed.connect(self._controller.set_mode)
        

        # 🔹 Connect header mode to dashboard AI mode label
        self.header.mode_changed.connect(self.dashboard.lbl_ai_mode.setText)
        # 🔹 Feed CPU% from Dashboard into Diagnostics gauge directly
        try:
            self.dashboard.cpu_updated.connect(self.diagnostics.set_cpu_percent)
            # Also log to the System Logs (CPU tab)
            self.dashboard.cpu_updated.connect(lambda v: self.append_cpu_log(f"CPU: {v:.1f}%"))
        except Exception:
            pass


        # CENTER: live feed
        center = QtWidgets.QVBoxLayout()
        top_h.addLayout(center, 2)
        self.live_feed = LiveFeedPanel()
        # ⚡ CREATE MODEL (IMPORTANT!)
        from backend.model import VideoModel

        self.model = VideoModel()

        # Live feed shows frames from model
        self.model.frame_ready.connect(self.display_frame)

        # Use provided controller or create one
        if controller is not None:
            self._controller = controller
            # Set view and model on the controller
            self._controller.view = self
            self._controller.video = self.model
        else:
            # Don't create controller by default - it will be set externally
            self._controller = None

        # YOLO detection -> controller (only if controller exists)
        if self._controller is not None:
            self.model.detections_ready.connect(self._controller._on_detections)

        center.addWidget(self.live_feed)

        # RIGHT: settings, weapon control, telemetry
        right = QtWidgets.QVBoxLayout()
        top_h.addLayout(right, 1)
        self.settings = SettingsPanel()
        right.addWidget(self.settings)
        self.weapon_control = WeaponControlPanel()
        self.weapon_control.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        right.addWidget(self.weapon_control)
        right.addStretch(1)   # absorb remaining space below weapon control
        # Configure slider ranges to match configured degrees
        try:
            self.weapon_control.slider_pan.setRange(config.PAN_RANGE[0], config.PAN_RANGE[1])
            self.weapon_control.slider_tilt.setRange(config.TILT_RANGE[0], config.TILT_RANGE[1])
            self.weapon_control.slider_pan.setValue(0)
            self.weapon_control.slider_tilt.setValue(0)
        except Exception:
            pass

        # SYSTEM LOGS - now in separate window
        self.syslogs = SystemLogsWindow(self)
        self.syslogs.hide()  # Start hidden, will be shown when button is clicked

        # Status bar
        self.status = QtWidgets.QStatusBar()
        self.setStatusBar(self.status)

        # ------- Connect signals and slots -------
        self.settings.btn_connect.clicked.connect(self._on_connect_clicked)
        self.settings.btn_serial_refresh.clicked.connect(lambda: self.detect_serial.emit())
        self.settings.btn_open_serial.clicked.connect(self._on_serial_open_clicked)
        self.weapon_control.slider_pan.valueChanged.connect(self._on_pan_changed)
        self.weapon_control.slider_tilt.valueChanged.connect(self._on_tilt_changed)
        self.weapon_control.btn_home.clicked.connect(lambda: self.home_requested.emit())
        self.weapon_control.btn_stop.clicked.connect(lambda: self.stop_requested.emit())
        self.weapon_control.btn_fire.clicked.connect(lambda: self.fire_requested.emit())

        step_pan = 5
        step_tilt = 3
        self.weapon_control.btn_up.clicked.connect(lambda: self._nudge(0, +step_tilt))
        self.weapon_control.btn_down.clicked.connect(lambda: self._nudge(0, -step_tilt))
        self.weapon_control.btn_left.clicked.connect(lambda: self._nudge(-step_pan, 0))
        self.weapon_control.btn_right.clicked.connect(lambda: self._nudge(+step_pan, 0))
        # self.weapon_control.btn_track.toggled.connect(lambda on: self._controller.enable_tracking(on))


        self.apply_style()
        # (Removed) hover pulse animation to avoid conflicts with glow effects
        # neon glow on hover for buttons and group boxes
        self._glow_filter = _GlowHoverFilter(self)
        for btn in self.findChildren(QtWidgets.QPushButton):
            btn.setAttribute(QtCore.Qt.WA_Hover, True)
            btn.installEventFilter(self._glow_filter)
        for box in self.findChildren(QtWidgets.QGroupBox):
            box.setAttribute(QtCore.Qt.WA_Hover, True)
            box.installEventFilter(self._glow_filter)
        # hover brighten on cards (group boxes)
        class _CardHoverFilter(QtCore.QObject):
            def eventFilter(self, obj, event):
                if isinstance(obj, QtWidgets.QGroupBox):
                    if event.type() == QtCore.QEvent.Enter:
                        obj.setProperty('hovered', True)
                        obj.style().unpolish(obj)
                        obj.style().polish(obj)
                    elif event.type() == QtCore.QEvent.Leave:
                        obj.setProperty('hovered', False)
                        obj.style().unpolish(obj)
                        obj.style().polish(obj)
                return super().eventFilter(obj, event)
        self._card_hover_filter = _CardHoverFilter(self)
        for box in self.findChildren(QtWidgets.QGroupBox):
            box.setAttribute(QtCore.Qt.WA_Hover, True)
            box.installEventFilter(self._card_hover_filter)
        # respond to header signals (future: wire to controller if needed)
        self.header.mode_changed.connect(lambda m: self.show_status(f"Mode: {m}"))
        self.header.override_toggled.connect(lambda on: self.show_status(f"Override {'ON' if on else 'OFF'}"))
        self.header.mode_changed.connect(self._apply_mode_lock)
        # Connect logs button to show/hide logs window
        self.header.btn_logs.clicked.connect(self._toggle_logs_window)


        # Prefill RTSP builder from default URL if possible
        try:
            import re as _re
            url = config.DEFAULT_CAMERA_URL
            m = _re.match(r"rtsp://(?:(?P<user>[^:@/]+)(?::(?P<pwd>[^@/]*))?@)?(?P<host>[^:/]+)(?::(?P<port>\d+))?/cam/realmonitor\?channel=(?P<ch>\d+)&subtype=(?P<st>\d+)", url)
            if m:
                gd = m.groupdict()
                if gd.get('user'): self.settings.rtsp_user.setText(gd['user'])
                if gd.get('pwd') is not None: self.settings.rtsp_pass.setText(gd['pwd'])
                if gd.get('host'): self.settings.rtsp_host.setText(gd['host'])
                if gd.get('port'): self.settings.rtsp_port.setValue(int(gd['port']))
                if gd.get('ch'): self.settings.rtsp_channel.setValue(int(gd['ch']))
                if gd.get('st'): self.settings.rtsp_subtype.setValue(int(gd['st']))
            else:
                # If DEFAULT_CAMERA_URL is a full RTSP URL (not the cam/realmonitor style),
                # populate the raw input field so the UI will use it directly.
                try:
                    if url and not self.settings.input_url.text().strip():
                        self.settings.input_url.setText(url)
                except Exception:
                    pass
        except Exception:
            pass

    def _apply_mode_lock(self, mode: str):
        """Apply UI locks based on selected mode.

        Keep sliders enabled for Semi-Auto so tracking can update slider values.
        Disable manual nudge buttons in non-manual modes.
        """
        # normalize for safety
        normalized = (mode or "").strip().lower()

        is_manual = normalized == "manual"
        is_semi = "semi" in normalized  # accepts "semi-auto", "semi", "semiauto", etc.

        # Buttons used for manual nudging
        for btn in (self.weapon_control.btn_up,
                    self.weapon_control.btn_down,
                    self.weapon_control.btn_left,
                    self.weapon_control.btn_right):
            btn.setEnabled(is_manual)

        # Sliders should remain enabled in manual & semi to allow tracking to set values.
        self.weapon_control.slider_pan.setEnabled(is_manual or is_semi)
        self.weapon_control.slider_tilt.setEnabled(is_manual or is_semi)

        # Keep Track toggle always enabled (so operator can turn tracking on/off)
        try:
            self.weapon_control.btn_track.setEnabled(True)
        except Exception:
            pass

        # Update status message to user
        if is_manual:
            self.show_status("Mode: Manual (manual control enabled)")
        elif is_semi:
            self.show_status("Mode: Semi-Auto (tracking available)")
        else:
            self.show_status(f"Mode: {mode} (manual disabled)")



    @QtCore.pyqtSlot('QVariant')
    def set_ports(self, port_list):
        self.settings.combo_ports.clear()
        for device, desc in port_list:
            self.settings.combo_ports.addItem(f"{device} — {desc}", device)
        if not port_list:
            self.settings.combo_ports.addItem("No ports found", None)

    @QtCore.pyqtSlot(bool)
    def set_serial_open(self, opened: bool):
        self.settings.btn_open_serial.setText('Close Serial' if opened else 'Open Serial')

    @QtCore.pyqtSlot(bool)
    def set_streaming(self, streaming: bool):
        self.settings.btn_connect.setText('Stop Stream' if streaming else 'Connect Stream')

    @QtCore.pyqtSlot(str)
    def show_status(self, msg: str):
        self.status.showMessage(msg, 2500)
        try:
            self.syslogs.add_system(msg)
        except Exception:
            self.syslogs.logs.appendPlainText(msg)

    # Convenience categorized logs
    @QtCore.pyqtSlot(str)
    def append_cpu_log(self, msg: str):
        try:
            self.syslogs.add_cpu(msg)
        except Exception:
            self.syslogs.logs.appendPlainText(msg)

    @QtCore.pyqtSlot(str)
    def append_gpu_log(self, msg: str):
        try:
            self.syslogs.add_gpu(msg)
        except Exception:
            self.syslogs.logs.appendPlainText(msg)

    @QtCore.pyqtSlot(str)
    def append_detection_log(self, msg: str):
        try:
            self.syslogs.add_detection(msg)
        except Exception:
            self.syslogs.logs.appendPlainText(msg)

    @QtCore.pyqtSlot(object)
    def display_frame(self, rgb_frame):
        arr = np.ascontiguousarray(rgb_frame, dtype=np.uint8)
        h, w, ch = arr.shape
        bytes_per_line = ch * w
        img_bytes = arr.tobytes()
        qt_img = QtGui.QImage(img_bytes, w, h, bytes_per_line, QtGui.QImage.Format_RGB888)
        pix = QtGui.QPixmap.fromImage(qt_img).scaled(
            self.live_feed.video_label.size(), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        self.live_feed.video_label.setPixmap(pix)

    @QtCore.pyqtSlot(str)
    def append_log(self, msg: str):
        self.syslogs.logs.appendPlainText(msg)

    @QtCore.pyqtSlot(int)
    def set_targets(self, n: int):
        self.dashboard.lbl_targets.setText(str(n))

    @QtCore.pyqtSlot(int)
    def set_health(self, pct: int):
        self.dashboard.bar_health.setValue(max(0, min(100, pct)))

    @QtCore.pyqtSlot(str)
    def set_mode(self, mode: str):
        self.dashboard.lbl_ai_mode.setText(mode)

    def _on_connect_clicked(self):
        if self.settings.btn_connect.text().startswith('Connect'):
            self.connect_stream.emit(self.settings.input_url.text().strip())
        else:
            self.stop_stream.emit()

    def _on_serial_open_clicked(self):
        if self.settings.btn_open_serial.text().startswith('Open'):
            data = self.settings.combo_ports.currentData()
            if data:
                self.open_serial.emit(data)
            else:
                self.show_status("No serial port selected")
        else:
            self.close_serial.emit()

    def _on_pan_changed(self, v):
        self.weapon_control.lbl_pan_val.setText(f'Pan: {v}°')
        try:
            self.telemetry.tel_pan.setText(f'{v}°')
        except Exception:
            pass
        self.pan_tilt_changed.emit(v, self.weapon_control.slider_tilt.value())

    def _on_tilt_changed(self, v):
        self.weapon_control.lbl_tilt_val.setText(f'Tilt: {v}°')
        try:
            self.telemetry.tel_tilt.setText(f'{v}°')
        except Exception:
            pass
        self.pan_tilt_changed.emit(self.weapon_control.slider_pan.value(), v)

    def _nudge(self, d_pan: int, d_tilt: int):
        """Handle button nudges - buttons use relative movement (5° increments)."""
        if d_pan and hasattr(self, '_controller') and self._controller:
            # Send relative pan command (e.g., PAN:+5 or PAN:-5)
            self._controller.send_relative_pan_tilt(d_pan, 0)
            # Update UI slider to reflect new position
            val = self.weapon_control.slider_pan.value() + d_pan
            rng = (config.PAN_RANGE[0], config.PAN_RANGE[1])
            new_pan = int(np.clip(val, *rng))
            self.weapon_control.slider_pan.setValue(new_pan)
        if d_tilt and hasattr(self, '_controller') and self._controller:
            # Send relative tilt command (e.g., TILT:+5 or TILT:-5)
            # Motor will move, and MPU6050 will read the new angle and update the slider dynamically
            self._controller.send_relative_pan_tilt(0, d_tilt)
            # Don't update tilt slider here - let MPU6050 update it with actual angle

    def apply_style(self):
        qss = """
        /* SAWS-style dark theme with RED accent, gaming font */
        QWidget {
            background: #0b0f19;            /* background */
            color: #e6eef6;                 /* foreground */
            font-family: 'Orbitron', 'Audiowide', 'Exo 2', 'Rajdhani';
            font-size: 12px;
            letter-spacing: 0.3px;
        }
        #headerBar {
            background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #0b0f19, stop:1 #0b0f19);
            border-bottom: 1px solid rgba(255,32,32,0.15);
            padding: 6px 10px;
        }
        #hdr_title {
            color: #ff2020;
            font-size: 20px;
            font-weight: 800;
            letter-spacing: 2px;
        }
        #hdr_radio { color: #e6eef6; }
        QRadioButton#hdr_radio::indicator { width: 16px; height: 16px; border-radius: 8px; }
        QRadioButton#hdr_radio::indicator:unchecked { border: 2px solid rgba(255,32,32,0.45); background: transparent; }
        QRadioButton#hdr_radio::indicator:checked { border: 2px solid #ff2020; background: #ff2020; }
        #hdr_status_ok { color: #ff4444; font-weight: 700; }
        #hdr_time { color: #a7b1c2; }
        #hdr_override { color: #ff2020; font-weight: 700; }
        QGroupBox {
            background: rgba(255,255,255,0.03);  /* card */
            border: 1px solid rgba(255,32,32,0.15); /* border */
            border-radius: 12px; /* radius lg */
            padding: 10px;
            margin-top: 8px;
            color: #cbd5e1;
        }
        QGroupBox[hovered="true"] {
            background: rgba(255,32,32,0.06);
            border: 1px solid rgba(255,32,32,0.30);
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 4px;
            color: #ff6060;
            font-weight: 700;
            letter-spacing: 0.5px;
        }
        #video_label {
            background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0f172a, stop:1 #0b0f19);
            border-radius: 12px;
            color: #94a3b8;
        }
        QPushButton {
            background: rgba(255,32,32,0.05);
            color: #e6eef6;
            border: 1px solid rgba(255,32,32,0.25);
            padding: 8px 12px;
            border-radius: 10px; /* radius md */
        }
        QPushButton:hover { background: rgba(255,32,32,0.10); }
        QPushButton:pressed { background: rgba(255,32,32,0.08); }
        QPushButton#btn_primary {
            background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #ff2020, stop:1 #cc0000);
            color: #ffffff;
            border: none;
            font-weight: 700;
            letter-spacing: 0.3px;
        }
        QPushButton#btn_secondary {
            background: rgba(255,32,32,0.08);
            border: 1px solid rgba(255,32,32,0.25);
            color: #ffcccc;
        }
        QPushButton#btn_outline {
            background: transparent;
            border: 1px solid rgba(255,32,32,0.25);
            color: #e6eef6;
        }
        QPushButton#btn_destructive {
            background: #ff2020;
            border: none;
            color: #fff;
            font-weight: 700;
        }
        QSlider::groove:horizontal {
            height: 8px;
            background: rgba(255,32,32,0.15);
            border-radius: 6px;
        }
        QSlider::handle:horizontal {
            background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #ff2020, stop:1 #cc0000);
            width: 18px; height: 18px; margin: -6px 0; border-radius: 9px;
        }
        QLineEdit, QComboBox {
            background: rgba(255,32,32,0.03);
            border: 1px solid rgba(255,32,32,0.18);
            padding: 8px; border-radius: 8px; color: #e6eef6;
        }
        QStatusBar {
            background: transparent;
            color: #94a3b8;
            border-top: 1px solid rgba(255,32,32,0.12);
        }
        """
        self.setStyleSheet(qss)

    def _toggle_logs_window(self):
        """Toggle system logs window visibility."""
        if self.syslogs.isVisible():
            self.syslogs.hide()
        else:
            self.syslogs.show()
            self.syslogs.raise_()  # Bring to front
            self.syslogs.activateWindow()  # Focus the window
    
    def closeEvent(self, event):
        """Handle window close event - cleanup will be called by controller"""
        # Close logs window if open
        if hasattr(self, 'syslogs') and self.syslogs.isVisible():
            self.syslogs.close()
        event.accept()