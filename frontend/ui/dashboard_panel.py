# from PyQt5 import QtWidgets


# class DashboardPanel(QtWidgets.QGroupBox):
#     """
#     UI panel for system and weapon dashboard values.
#     """
#     def __init__(self, parent=None):
#         super().__init__('Dashboard', parent)
#         layout = QtWidgets.QFormLayout(self)
#         self.lbl_targets = QtWidgets.QLabel('0')
#         self.lbl_readiness = QtWidgets.QLabel('ARMED')
#         self.bar_health = QtWidgets.QProgressBar()
#         self.bar_health.setRange(0, 100)
#         self.bar_health.setValue(100)
#         self.lbl_ai_mode = QtWidgets.QLabel('Manual')
#         layout.addRow('Targets Detected:', self.lbl_targets)
#         layout.addRow('Weapon Readiness:', self.lbl_readiness)
#         layout.addRow('System Health:', self.bar_health)
#         layout.addRow('AI Mode:', self.lbl_ai_mode)
#         self.setLayout(layout)

from PyQt5 import QtWidgets, QtCore
import psutil

class DashboardPanel(QtWidgets.QGroupBox):
    cpu_updated = QtCore.pyqtSignal(float)
    def __init__(self, parent=None):
        super().__init__('Dashboard', parent)
        layout = QtWidgets.QFormLayout(self)

        # Labels for dashboard info
        self.lbl_targets = QtWidgets.QLabel('0')
        self.lbl_readiness = QtWidgets.QLabel('ARMED')
        self.lbl_ai_mode = QtWidgets.QLabel('Manual')
        self.lbl_health_display = QtWidgets.QLabel()  # dynamic system health text

        layout.addRow('Targets Detected:', self.lbl_targets)
        layout.addRow('Weapon Readiness:', self.lbl_readiness)
        layout.addRow('System Health:', self.lbl_health_display)
        layout.addRow('AI Mode:', self.lbl_ai_mode)

        self.setLayout(layout)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        # Timer to update system health every 2 seconds
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.update_system_health)
        self.timer.start(2000)

        self.update_system_health()  # run once at start

    def update_system_health(self):
        cpu_usage = psutil.cpu_percent()
        mem_usage = psutil.virtual_memory().percent

        # Health calculation
        health = 100 - ((cpu_usage + mem_usage) / 2)
        health = max(0, min(100, health))

        # Create progress bar style text
        total_blocks = 20
        filled_blocks = int((health / 100) * total_blocks)
        empty_blocks = total_blocks - filled_blocks
        bar = "■" * filled_blocks + "□" * empty_blocks

        # Color by health level
        if health > 70:
            color = "limegreen"
        elif health > 40:
            color = "orange"
        else:
            color = "red"

        # Update label with styled text
        self.lbl_health_display.setText(
            f'<span style="color:{color};">[{bar}] {int(health)}%</span>'
        )

        print(f"[DashboardPanel] CPU: {cpu_usage:.1f}% | RAM: {mem_usage:.1f}% | Health: {health:.1f}%")
        try:
            self.cpu_updated.emit(float(cpu_usage))
        except Exception:
            pass
