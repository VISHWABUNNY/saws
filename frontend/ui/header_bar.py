from PyQt5 import QtCore, QtWidgets


class HeaderBar(QtWidgets.QWidget):
    """
    Top header bar styled like the provided screenshot:
    - Left: SAWS title
    - Center: mode radio buttons (Manual, Semi-Auto, Full Auto)
    - Right: status (TURRET ONLINE), datetime, and OVERRIDE toggle
    """
    mode_changed = QtCore.pyqtSignal(str)
    override_toggled = QtCore.pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('headerBar')
        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(12, 8, 12, 8)
        root.setSpacing(16)

        # Left: title — cyberpunk / futuristic style
        self.lbl_title = QtWidgets.QLabel('IAAIIC')
        self.lbl_title.setObjectName('hdr_title')
        self.lbl_title.setStyleSheet("""
            QLabel {
                font-family: 'Orbitron', 'Audiowide', 'Rajdhani', 'Consolas', monospace;
                font-size: 22px;
                font-weight: 900;
                letter-spacing: 6px;
                color: #ff2020;
                text-transform: uppercase;
            }
        """)
        root.addWidget(self.lbl_title, 0, QtCore.Qt.AlignVCenter)

        # Center: modes
        center = QtWidgets.QHBoxLayout()
        center.setSpacing(14)
        self.rb_manual = QtWidgets.QRadioButton('Manual')
        self.rb_semi = QtWidgets.QRadioButton('Semi-Auto')
        self.rb_full = QtWidgets.QRadioButton('Full Auto')
        self.rb_manual.setChecked(True)
        for rb in (self.rb_manual, self.rb_semi, self.rb_full):
            rb.setObjectName('hdr_radio')
            center.addWidget(rb)
            rb.toggled.connect(self._emit_mode)
        center_w = QtWidgets.QWidget()
        center_w.setLayout(center)
        root.addWidget(center_w, 1)

        # Right: status + time + logs button + override
        right = QtWidgets.QHBoxLayout()
        right.setSpacing(14)
        # Create status label but keep it hidden (exists so other code can reference it)
        self.lbl_status = QtWidgets.QLabel('TURRET ONLINE')
        self.lbl_status.setObjectName('hdr_status_ok')
        self.lbl_status.setVisible(False)
        # time label (visible)
        self.lbl_time = QtWidgets.QLabel('--/--/---- --:--:--')
        self.lbl_time.setObjectName('hdr_time')
        # logs button (visible)
        self.btn_logs = QtWidgets.QPushButton('LOGS')
        self.btn_logs.setObjectName('hdr_logs')
        self.btn_logs.setCheckable(False)
        # override checkbox exists but hidden (so it doesn't display)
        self.chk_override = QtWidgets.QCheckBox('OVERRIDE')
        self.chk_override.setObjectName('hdr_override')
        self.chk_override.setChecked(False)
        self.chk_override.setVisible(False)
        self.chk_override.toggled.connect(self.override_toggled.emit)
        for w in (self.lbl_status, self.lbl_time, self.btn_logs, self.chk_override):
            right.addWidget(w)
        right_w = QtWidgets.QWidget()
        right_w.setLayout(right)
        root.addWidget(right_w, 0, QtCore.Qt.AlignRight)

        # clock update timer
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._tick()

    def _tick(self):
        self.lbl_time.setText(QtCore.QDateTime.currentDateTime().toString('MM/dd/yyyy  hh:mm:ss'))

    def _emit_mode(self):
        if self.rb_full.isChecked():
            self.mode_changed.emit('Full Auto')
        elif self.rb_semi.isChecked():
            self.mode_changed.emit('Semi-Auto')
        else:
            self.mode_changed.emit('Manual')



