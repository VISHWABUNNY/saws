from PyQt5 import QtCore, QtWidgets


class SystemLogsWindow(QtWidgets.QMainWindow):
    """
    Separate window for displaying system logs.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('System Logs - SAWS')
        self.setMinimumSize(800, 600)
        
        # Create central widget
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Filter buttons row
        row = QtWidgets.QHBoxLayout()
        self.btn_all = QtWidgets.QPushButton('ALL')
        self.btn_all.setObjectName('btn_secondary')
        self.btn_sys = QtWidgets.QPushButton('SYSTEM')
        self.btn_cpu = QtWidgets.QPushButton('CPU')
        self.btn_gpu = QtWidgets.QPushButton('GPU')
        self.btn_det = QtWidgets.QPushButton('DETECTION')
        for b in (self.btn_all, self.btn_sys, self.btn_cpu, self.btn_gpu, self.btn_det):
            b.setCheckable(True)
            row.addWidget(b)
        row.addStretch(1)
        layout.addLayout(row)

        self.logs = QtWidgets.QPlainTextEdit()
        self.logs.setObjectName('logs')
        self.logs.setReadOnly(True)
        layout.addWidget(self.logs)
        
        # storage for logs
        self._entries = []  # list of (category, text)
        self._active = 'ALL'

        self.btn_all.clicked.connect(lambda: self._set_filter('ALL'))
        self.btn_sys.clicked.connect(lambda: self._set_filter('SYSTEM'))
        self.btn_cpu.clicked.connect(lambda: self._set_filter('CPU'))
        self.btn_gpu.clicked.connect(lambda: self._set_filter('GPU'))
        self.btn_det.clicked.connect(lambda: self._set_filter('DETECTION'))
        self._set_filter('ALL')
        
        # Apply stylesheet
        self._apply_style()

    def _apply_style(self):
        """Apply styling to match the main window."""
        qss = """
        QWidget {
            background: #0b0f19;
            color: #e6eef6;
        }
        QPushButton {
            background: rgba(255,32,32,0.05);
            color: #e6eef6;
            border: 1px solid rgba(255,32,32,0.25);
            padding: 8px 12px;
            border-radius: 10px;
        }
        QPushButton:hover { background: rgba(255,32,32,0.10); }
        QPushButton:checked {
            background: rgba(255,32,32,0.15);
            border: 1px solid rgba(255,32,32,0.50);
        }
        QPushButton#btn_secondary {
            background: rgba(255,32,32,0.08);
            border: 1px solid rgba(255,32,32,0.25);
            color: #ffcccc;
        }
        QPlainTextEdit#logs {
            background: rgba(0,0,0,0.3);
            border: 1px solid rgba(255,32,32,0.18);
            border-radius: 8px;
            color: #e6eef6;
            font-family: 'Courier New', monospace;
            font-size: 11px;
        }
        """
        self.setStyleSheet(qss)

    def _set_filter(self, cat: str):
        self._active = cat
        for btn, name in (
            (self.btn_all, 'ALL'), (self.btn_sys, 'SYSTEM'), (self.btn_cpu, 'CPU'), 
            (self.btn_gpu, 'GPU'), (self.btn_det, 'DETECTION')
        ):
            btn.setChecked(name == cat)
        # rebuild text area
        buf = []
        for c, t in self._entries:
            if cat == 'ALL' or c == cat:
                buf.append(f"[{c}] {t}")
        self.logs.setPlainText('\n'.join(buf))
        self.logs.verticalScrollBar().setValue(self.logs.verticalScrollBar().maximum())

    @QtCore.pyqtSlot(str)
    def add_system(self, text: str):
        self._entries.append(('SYSTEM', text))
        self._set_filter(self._active)

    @QtCore.pyqtSlot(str)
    def add_cpu(self, text: str):
        self._entries.append(('CPU', text))
        self._set_filter(self._active)

    @QtCore.pyqtSlot(str)
    def add_gpu(self, text: str):
        self._entries.append(('GPU', text))
        self._set_filter(self._active)

    @QtCore.pyqtSlot(str)
    def add_detection(self, text: str):
        self._entries.append(('DETECTION', text))
        self._set_filter(self._active)
    
    def appendPlainText(self, text: str):
        """Compatibility method for direct log appending."""
        self._entries.append(('SYSTEM', text))
        self._set_filter(self._active)


class SystemLogsPanel(QtWidgets.QGroupBox):
    """
    UI panel for displaying system logs output.
    """
    def __init__(self, parent=None):
        super().__init__('System Logs', parent)
        layout = QtWidgets.QVBoxLayout(self)

        # Filter buttons row
        row = QtWidgets.QHBoxLayout()
        self.btn_all = QtWidgets.QPushButton('ALL')
        self.btn_all.setObjectName('btn_secondary')
        self.btn_sys = QtWidgets.QPushButton('SYSTEM')
        self.btn_cpu = QtWidgets.QPushButton('CPU')
        self.btn_gpu = QtWidgets.QPushButton('GPU')
        self.btn_det = QtWidgets.QPushButton('DETECTION')
        for b in (self.btn_all, self.btn_sys, self.btn_cpu, self.btn_gpu):
            b.setCheckable(True)
            row.addWidget(b)
        self.btn_det.setCheckable(True)
        row.addWidget(self.btn_det)
        row.addStretch(1)
        layout.addLayout(row)

        self.logs = QtWidgets.QPlainTextEdit()
        self.logs.setObjectName('logs')
        self.logs.setReadOnly(True)
        self.logs.setMaximumHeight(200)
        layout.addWidget(self.logs)
        self.setLayout(layout)

        # storage for logs
        self._entries = []  # list of (category, text)
        self._active = 'ALL'

        self.btn_all.clicked.connect(lambda: self._set_filter('ALL'))
        self.btn_sys.clicked.connect(lambda: self._set_filter('SYSTEM'))
        self.btn_cpu.clicked.connect(lambda: self._set_filter('CPU'))
        self.btn_gpu.clicked.connect(lambda: self._set_filter('GPU'))
        self.btn_det.clicked.connect(lambda: self._set_filter('DETECTION'))
        self._set_filter('ALL')

    def _set_filter(self, cat: str):
        self._active = cat
        for btn, name in (
            (self.btn_all, 'ALL'), (self.btn_sys, 'SYSTEM'), (self.btn_cpu, 'CPU'), (self.btn_gpu, 'GPU'), (self.btn_det, 'DETECTION')
        ):
            btn.setChecked(name == cat)
        # rebuild text area
        buf = []
        for c, t in self._entries:
            if cat == 'ALL' or c == cat:
                buf.append(f"[{c}] {t}")
        self.logs.setPlainText('\n'.join(buf))
        self.logs.verticalScrollBar().setValue(self.logs.verticalScrollBar().maximum())

    @QtCore.pyqtSlot(str)
    def add_system(self, text: str):
        self._entries.append(('SYSTEM', text))
        self._set_filter(self._active)

    @QtCore.pyqtSlot(str)
    def add_cpu(self, text: str):
        self._entries.append(('CPU', text))
        self._set_filter(self._active)

    @QtCore.pyqtSlot(str)
    def add_gpu(self, text: str):
        self._entries.append(('GPU', text))
        self._set_filter(self._active)

    @QtCore.pyqtSlot(str)
    def add_detection(self, text: str):
        self._entries.append(('DETECTION', text))
        self._set_filter(self._active)
