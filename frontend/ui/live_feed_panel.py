from PyQt5 import QtCore, QtWidgets


class LiveFeedPanel(QtWidgets.QGroupBox):
    """
    UI panel for live video feed.
    """
    def __init__(self, parent=None):
        super().__init__('Live Feed', parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        self.video_label = QtWidgets.QLabel('Video feed will appear here')
        self.video_label.setObjectName('video_label')
        self.video_label.setAlignment(QtCore.Qt.AlignCenter)
        # Make video label responsive - use size policy instead of fixed minimum
        self.video_label.setMinimumSize(320, 180)  # Reduced minimum for smaller screens
        self.video_label.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.video_label.setScaledContents(False)  # We'll handle scaling in display_frame
        layout.addWidget(self.video_label, 10)  # High stretch factor to take most space
        toolbar = QtWidgets.QHBoxLayout()
        self.btn_snapshot = QtWidgets.QPushButton('Snapshot')
        self.btn_snapshot.setObjectName('btn_outline')
        self.btn_analyze = QtWidgets.QPushButton('Analyze Feed for Targets')
        self.btn_analyze.setObjectName('btn_primary')
        toolbar.addStretch(1)
        toolbar.addWidget(self.btn_snapshot)
        toolbar.addSpacing(6)
        toolbar.addWidget(self.btn_analyze)
        toolbar.addStretch(1)
        layout.addLayout(toolbar, 0)
        self.setLayout(layout)
