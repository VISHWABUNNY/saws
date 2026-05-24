import sys
import serial
from PyQt5.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel
from PyQt5.QtCore import QTimer
import pyqtgraph as pg

SERIAL_PORT = "/dev/ttyUSB0"
BAUD_RATE = 115200


class TiltUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MPU6050 Tilt Monitor")
        self.resize(600, 400)

        self.angle_label = QLabel("Tilt: 0.0°")
        self.angle_label.setStyleSheet("font-size: 24px;")

        self.plot = pg.PlotWidget()
        self.plot.setYRange(-90, 90)
        self.plot.setLabel("left", "Angle (deg)")
        self.plot.setLabel("bottom", "Samples")

        self.data = []
        self.curve = self.plot.plot()

        layout = QVBoxLayout()
        layout.addWidget(self.angle_label)
        layout.addWidget(self.plot)
        self.setLayout(layout)

        self.ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)

        self.timer = QTimer()
        self.timer.timeout.connect(self.read_serial)
        self.timer.start(50)

    def read_serial(self):
        if not self.ser.in_waiting:
            return

        try:
            line = self.ser.readline().decode(errors="ignore").strip()
            angle = float(line)

            self.angle_label.setText(f"Tilt: {angle:.2f}°")

            self.data.append(angle)
            if len(self.data) > 200:
                self.data.pop(0)

            self.curve.setData(self.data)

        except ValueError:
            pass  # ignore bad serial junk safely

if __name__ == "__main__":
    app = QApplication(sys.argv)
    ui = TiltUI()
    ui.show()
    sys.exit(app.exec_())
