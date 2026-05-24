from PyQt5 import QtWidgets


class TelemetryPanel(QtWidgets.QGroupBox):
    """
    UI panel for telemetry data.
    """
    def __init__(self, parent=None):
        super().__init__('Telemetry', parent)
        layout = QtWidgets.QFormLayout(self)
        self.tel_pan = QtWidgets.QLabel('0°')
        self.tel_tilt = QtWidgets.QLabel('0°')
        self.tel_mpu6050_tilt = QtWidgets.QLabel('—')
        self.tel_temp = QtWidgets.QLabel('—')
        self.tel_drv = QtWidgets.QLabel('—')
        layout.addRow('Pan angle:', self.tel_pan)
        layout.addRow('Tilt angle:', self.tel_tilt)
        layout.addRow('MPU6050 Tilt:', self.tel_mpu6050_tilt)
        layout.addRow('Motor temp:', self.tel_temp)
        layout.addRow('Driver status:', self.tel_drv)
        self.setLayout(layout)
    
    def update_mpu6050_tilt(self, tilt):
        """Update MPU6050 tilt display."""
        if tilt is not None:
            # Handle both int and float
            if isinstance(tilt, (int, float)):
                self.tel_mpu6050_tilt.setText(f'{int(tilt)}°')
            else:
                self.tel_mpu6050_tilt.setText('—')
        else:
            self.tel_mpu6050_tilt.setText('—')