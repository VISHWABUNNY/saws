from PyQt5 import QtCore, QtWidgets


class SettingsPanel(QtWidgets.QGroupBox):
    """
    UI panel for stream/serial settings.
    """
    def __init__(self, parent=None):
        super().__init__('Settings', parent)
        # Responsive size policy
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)

        layout = QtWidgets.QFormLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        # RTSP builder fields
        self.rtsp_user = QtWidgets.QLineEdit()
        self.rtsp_user.setPlaceholderText('admin')
        self.rtsp_user.setMinimumHeight(30)
        self.rtsp_user.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        self.rtsp_pass = QtWidgets.QLineEdit()
        self.rtsp_pass.setEchoMode(QtWidgets.QLineEdit.Password)
        self.rtsp_pass.setPlaceholderText('password')
        self.rtsp_pass.setMinimumHeight(30)
        self.rtsp_pass.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        user_row = QtWidgets.QHBoxLayout()
        user_row.setSpacing(4)
        user_row.addWidget(self.rtsp_user, 1)
        user_row.addWidget(self.rtsp_pass, 1)
        user_w = QtWidgets.QWidget()
        user_w.setLayout(user_row)
        layout.addRow('User / Pass:', user_w)

        self.rtsp_host = QtWidgets.QLineEdit()
        self.rtsp_host.setPlaceholderText('192.168.1.240')
        self.rtsp_host.setMinimumHeight(30)
        self.rtsp_host.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        self.rtsp_port = QtWidgets.QSpinBox()
        self.rtsp_port.setRange(1, 65535)
        self.rtsp_port.setValue(554)
        self.rtsp_port.setMinimumHeight(30)
        self.rtsp_port.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Preferred)
        host_row = QtWidgets.QHBoxLayout()
        host_row.setSpacing(4)
        host_row.addWidget(self.rtsp_host, 2)
        host_row.addWidget(self.rtsp_port, 1)
        host_w = QtWidgets.QWidget()
        host_w.setLayout(host_row)
        layout.addRow('Host / Port:', host_w)

        self.rtsp_channel = QtWidgets.QSpinBox()
        self.rtsp_channel.setRange(1, 64)
        self.rtsp_channel.setValue(1)
        self.rtsp_channel.setMinimumHeight(30)
        self.rtsp_channel.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        self.rtsp_subtype = QtWidgets.QSpinBox()
        self.rtsp_subtype.setRange(0, 3)
        self.rtsp_subtype.setValue(0)
        self.rtsp_subtype.setMinimumHeight(30)
        self.rtsp_subtype.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        ch_row = QtWidgets.QHBoxLayout()
        ch_row.setSpacing(4)
        ch_row.addWidget(self.rtsp_channel, 1)
        ch_row.addWidget(self.rtsp_subtype, 1)
        ch_w = QtWidgets.QWidget()
        ch_w.setLayout(ch_row)
        layout.addRow('Channel / Subtype:', ch_w)

        self.input_url = QtWidgets.QLineEdit()
        self.input_url.setMinimumHeight(30)
        self.input_url.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        layout.addRow('RTSP URL:', self.input_url)
        self.btn_connect = QtWidgets.QPushButton('Connect Stream')
        self.btn_connect.setObjectName('btn_primary')
        self.btn_connect.setToolTip('Connect or stop the live stream')
        self.btn_connect.setMinimumHeight(34)
        self.btn_connect.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        layout.addRow(self.btn_connect)
        self.btn_serial_refresh = QtWidgets.QPushButton('Detect Serial Ports')
        self.btn_serial_refresh.setObjectName('btn_secondary')
        self.btn_serial_refresh.setToolTip('Scan for available serial devices')
        self.btn_serial_refresh.setMinimumHeight(32)
        self.combo_ports = QtWidgets.QComboBox()
        self.combo_ports.setMinimumHeight(30)
        self.combo_ports.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        serial_row = QtWidgets.QHBoxLayout()
        serial_row.setSpacing(4)
        serial_row.addWidget(self.btn_serial_refresh)
        serial_row.addWidget(self.combo_ports, 1)
        serial_w = QtWidgets.QWidget()
        serial_w.setLayout(serial_row)
        layout.addRow(serial_w)
        self.btn_open_serial = QtWidgets.QPushButton('Open Serial')
        self.btn_open_serial.setObjectName('btn_outline')
        self.btn_open_serial.setToolTip('Open or close the selected serial port')
        self.btn_open_serial.setMinimumHeight(34)
        self.btn_open_serial.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        layout.addRow(self.btn_open_serial)
        self.setLayout(layout)

        # Auto-update URL when fields change
        for w in (self.rtsp_user, self.rtsp_pass, self.rtsp_host):
            w.textChanged.connect(self._rebuild_rtsp)
        for s in (self.rtsp_port, self.rtsp_channel, self.rtsp_subtype):
            s.valueChanged.connect(self._rebuild_rtsp)
        QtCore.QTimer.singleShot(0, self._rebuild_rtsp)

    def _rebuild_rtsp(self):
        user = self.rtsp_user.text().strip()
        pwd = self.rtsp_pass.text()
        host = self.rtsp_host.text().strip() or '0.0.0.0'
        port = int(self.rtsp_port.value())
        ch = int(self.rtsp_channel.value())
        st = int(self.rtsp_subtype.value())
        auth = f"{user}:{pwd}@" if user or pwd else ""
        assembled = f"rtsp://{auth}{host}:{port}/cam/realmonitor?channel={ch}&subtype={st}"
        cur = self.input_url.text().strip()
        # If the input_url already contains a full RTSP URL that differs from
        # the assembled one (for example user pasted a working /stream1 path),
        # preserve it instead of overwriting. This allows pasting full URLs.
        if cur.lower().startswith("rtsp://") and cur != assembled:
            return
        # Otherwise update input field with assembled URL
        self.input_url.setText(assembled)
