# import sys
# import serial
# from PyQt5.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout, QHBoxLayout, QLabel

# class MotorControl(QWidget):
#     def __init__(self):
#         super().__init__()

#         # ---- Change this to your Arduino COM Port ----
#         self.arduino = serial.Serial("/dev/ttyUSB0", 115200)  # Linux
#         # self.arduino = serial.Serial("COM4", 115200)         # Windows
#         # ----------------------------------------------------

#         self.initUI()

#     def initUI(self):
#         self.setWindowTitle("Stepper Motor Control")

#         # ----- Buttons -----
#         btnL90 = QPushButton("LEFT 90°")
#         btnR90 = QPushButton("RIGHT 90°")
#         btnL180 = QPushButton("LEFT 180°")
#         btnR180 = QPushButton("RIGHT 180°")
#         btnStop = QPushButton("STOP")

#         # ----- Connect signals -----
#         btnL90.clicked.connect(lambda: self.send_cmd("L90"))
#         btnR90.clicked.connect(lambda: self.send_cmd("R90"))
#         btnL180.clicked.connect(lambda: self.send_cmd("L180"))
#         btnR180.clicked.connect(lambda: self.send_cmd("R180"))
#         btnStop.clicked.connect(lambda: self.send_cmd("STOP"))

#         # ----- Layout -----
#         layout = QVBoxLayout()

#         row1 = QHBoxLayout()
#         row1.addWidget(btnL90)
#         row1.addWidget(btnR90)

#         row2 = QHBoxLayout()
#         row2.addWidget(btnL180)
#         row2.addWidget(btnR180)

#         layout.addLayout(row1)
#         layout.addLayout(row2)
#         layout.addWidget(btnStop)

#         self.setLayout(layout)
#         self.resize(300, 200)

#     def send_cmd(self, cmd):
#         print("Sending:", cmd)
#         self.arduino.write((cmd + "\n").encode())

# if __name__ == "__main__":
#     app = QApplication(sys.argv)
#     window = MotorControl()
#     window.show()
#     sys.exit(app.exec_())



#!/usr/bin/env python3
# pan_tilt_ui.py
# Requires: PyQt5, pyserial
# run: python3 pan_tilt_ui.py

import sys
import time
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication, QWidget, QPushButton, QLabel, QSlider, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFrame, QCheckBox, QSpinBox, QGroupBox, QLineEdit
)

# -----------------------
# USER CONFIG - change these
# -----------------------
SERIAL_PORT = "/dev/ttyUSB0"   # e.g. /dev/ttyUSB0 or COM3
BAUD = 9600
STEP_DEG = 5                   # degrees per arrow press (default 5)
DEFAULT_PAN_STEPS_PER_DEG = 4  # example: 4 steps per degree -> change to your value
DEFAULT_TILT_STEPS_PER_DEG = 4
SEND_FORMAT_A_DEFAULT = True   # PAN:+5 etc.
SEND_FORMAT_B_DEFAULT = True   # PAN_FWD_5 etc.
# -----------------------

try:
    import serial
    SERIAL_AVAILABLE = True
except Exception:
    serial = None
    SERIAL_AVAILABLE = False

def open_serial(port, baud):
    if not SERIAL_AVAILABLE:
        print("pyserial not installed or unavailable; serial disabled.")
        return None
    try:
        ser = serial.Serial(port, baud, timeout=0.5)
        time.sleep(0.1)
        print("Opened serial:", port, baud)
        return ser
    except Exception as e:
        print("Could not open serial port:", e)
        return None


class PanTiltUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Pan-Tilt Motor Controller")
        self.setFixedSize(420, 480)

        # state
        self.pan_angle = 0
        self.tilt_angle = 0
        self.step_deg = STEP_DEG

        self.steps_per_deg_pan = DEFAULT_PAN_STEPS_PER_DEG
        self.steps_per_deg_tilt = DEFAULT_TILT_STEPS_PER_DEG

        self.send_format_a = SEND_FORMAT_A_DEFAULT
        self.send_format_b = SEND_FORMAT_B_DEFAULT

        self.serial = open_serial(SERIAL_PORT, BAUD)

        self._build_ui()

    def _build_ui(self):
        main = QVBoxLayout()
        main.setContentsMargins(12, 12, 12, 12)

        # Top: Arrow cluster + FIRE button
        arrows_box = QHBoxLayout()
        arrows_box.addStretch(1)

        grid = QGridLayout()
        grid.setSpacing(8)

        # Up
        btn_up = QPushButton("▲")
        btn_up.setFixedSize(80, 36)
        btn_up.clicked.connect(lambda: self.change_tilt(+self.step_deg))
        grid.addWidget(btn_up, 0, 1)

        # Left
        btn_left = QPushButton("◀")
        btn_left.setFixedSize(80, 36)
        btn_left.clicked.connect(lambda: self.change_pan(-self.step_deg))
        grid.addWidget(btn_left, 1, 0)

        # FIRE (center)
        btn_fire = QPushButton("FIRE")
        btn_fire.setStyleSheet("background-color: #00f7ff; font-weight:bold;")
        btn_fire.setFixedSize(120, 48)
        btn_fire.clicked.connect(self.fire_action)
        grid.addWidget(btn_fire, 1, 1)

        # Right
        btn_right = QPushButton("▶")
        btn_right.setFixedSize(80, 36)
        btn_right.clicked.connect(lambda: self.change_pan(+self.step_deg))
        grid.addWidget(btn_right, 1, 2)

        # Down
        btn_down = QPushButton("▼")
        btn_down.setFixedSize(80, 36)
        btn_down.clicked.connect(lambda: self.change_tilt(-self.step_deg))
        grid.addWidget(btn_down, 2, 1)

        arrows_box.addLayout(grid)
        arrows_box.addStretch(1)
        main.addLayout(arrows_box)
        main.addSpacing(8)

        # Pan label + slider
        pan_layout = QVBoxLayout()
        self.pan_label = QLabel(f"Pan: {self.pan_angle}°")
        self.pan_label.setFixedHeight(20)
        pan_layout.addWidget(self.pan_label)

        self.pan_slider = QSlider(Qt.Horizontal)
        self.pan_slider.setRange(-180, 180)
        self.pan_slider.setValue(self.pan_angle)
        self.pan_slider.setTickInterval(5)
        self.pan_slider.sliderReleased.connect(self.pan_slider_released)
        self.pan_slider.valueChanged.connect(self.pan_slider_moved)
        pan_layout.addWidget(self.pan_slider)

        main.addLayout(pan_layout)
        main.addSpacing(6)

        # Tilt label + slider
        tilt_layout = QVBoxLayout()
        self.tilt_label = QLabel(f"Tilt: {self.tilt_angle}°")
        self.tilt_label.setFixedHeight(20)
        tilt_layout.addWidget(self.tilt_label)

        self.tilt_slider = QSlider(Qt.Horizontal)
        self.tilt_slider.setRange(-90, 90)
        self.tilt_slider.setValue(self.tilt_angle)
        self.tilt_slider.setTickInterval(5)
        self.tilt_slider.sliderReleased.connect(self.tilt_slider_released)
        self.tilt_slider.valueChanged.connect(self.tilt_slider_moved)
        tilt_layout.addWidget(self.tilt_slider)

        main.addLayout(tilt_layout)
        main.addSpacing(12)

        # Options area: send formats, steps/deg, step size
        options = QGroupBox("Options")
        opt_layout = QHBoxLayout()

        self.cb_format_a = QCheckBox("Send Format A (PAN:+5)")
        self.cb_format_a.setChecked(self.send_format_a)
        self.cb_format_a.stateChanged.connect(lambda s: self._set_format_a(s==Qt.Checked))
        opt_layout.addWidget(self.cb_format_a)

        self.cb_format_b = QCheckBox("Send Format B (PAN_FWD_5)")
        self.cb_format_b.setChecked(self.send_format_b)
        self.cb_format_b.stateChanged.connect(lambda s: self._set_format_b(s==Qt.Checked))
        opt_layout.addWidget(self.cb_format_b)

        options.setLayout(opt_layout)
        main.addWidget(options)

        # Steps per degree controls
        spd_layout = QHBoxLayout()
        spd_layout.addWidget(QLabel("Pan steps/deg:"))
        self.spin_pan_steps = QSpinBox()
        self.spin_pan_steps.setRange(1, 10000)
        self.spin_pan_steps.setValue(self.steps_per_deg_pan)
        self.spin_pan_steps.valueChanged.connect(self._pan_steps_changed)
        spd_layout.addWidget(self.spin_pan_steps)

        spd_layout.addWidget(QLabel("Tilt steps/deg:"))
        self.spin_tilt_steps = QSpinBox()
        self.spin_tilt_steps.setRange(1, 10000)
        self.spin_tilt_steps.setValue(self.steps_per_deg_tilt)
        self.spin_tilt_steps.valueChanged.connect(self._tilt_steps_changed)
        spd_layout.addWidget(self.spin_tilt_steps)

        spd_layout.addStretch(1)
        main.addLayout(spd_layout)
        main.addSpacing(8)

        # Bottom: Home / Enable Track / STOP
        bottom = QHBoxLayout()
        btn_home = QPushButton("Home")
        btn_home.clicked.connect(self.go_home)
        bottom.addWidget(btn_home)

        btn_track = QPushButton("Enable Track")
        btn_track.setStyleSheet("background-color: #00f7ff;")
        btn_track.clicked.connect(self.enable_track)
        bottom.addWidget(btn_track)

        btn_stop = QPushButton("STOP")
        btn_stop.setStyleSheet("background-color: #00f7ff; font-weight:bold;")
        btn_stop.clicked.connect(self.stop_action)
        bottom.addWidget(btn_stop)

        main.addStretch(1)
        main.addLayout(bottom)

        # Status line
        self.status = QLabel("Serial: " + (SERIAL_PORT if self.serial else "DISABLED"))
        main.addWidget(self.status)

        self.setLayout(main)

    # ----- UI callbacks -----
    def _set_format_a(self, enabled: bool):
        self.send_format_a = enabled

    def _set_format_b(self, enabled: bool):
        self.send_format_b = enabled

    def _pan_steps_changed(self, val):
        self.steps_per_deg_pan = val

    def _tilt_steps_changed(self, val):
        self.steps_per_deg_tilt = val

    def pan_slider_moved(self, v):
        self.pan_angle = v
        self.pan_label.setText(f"Pan: {self.pan_angle}°")

    def pan_slider_released(self):
        # send SET_PAN when slider moved and released
        self._send_set_pan(self.pan_angle)

    def tilt_slider_moved(self, v):
        self.tilt_angle = v
        self.tilt_label.setText(f"Tilt: {self.tilt_angle}°")

    def tilt_slider_released(self):
        self._send_set_tilt(self.tilt_angle)

    def change_pan(self, delta_deg):
        # delta_deg positive -> right (increase), negative -> left
        self.pan_angle += delta_deg
        # clamp to slider range
        self.pan_angle = max(-180, min(180, self.pan_angle))
        self.pan_slider.setValue(self.pan_angle)
        self.pan_label.setText(f"Pan: {self.pan_angle}°")
        # send incremental commands
        self._send_increment('PAN', delta_deg)

    def change_tilt(self, delta_deg):
        self.tilt_angle += delta_deg
        self.tilt_angle = max(-90, min(90, self.tilt_angle))
        self.tilt_slider.setValue(self.tilt_angle)
        self.tilt_label.setText(f"Tilt: {self.tilt_angle}°")
        self._send_increment('TILT', delta_deg)

    # ----- Actions -----
    def _send_increment(self, axis, delta_deg):
        # Build both formats if enabled
        if delta_deg == 0:
            return
        sign = '+' if delta_deg > 0 else '-'
        abs_deg = abs(int(delta_deg))

        # Format A example: PAN:+5
        if self.send_format_a:
            cmd_a = f"{axis}:{sign}{abs_deg}"
            self._serial_write(cmd_a)

        # Format B example: PAN_FWD_5 or PAN_BACK_5
        if self.send_format_b:
            if axis == 'PAN':
                dirword = 'FWD' if delta_deg > 0 else 'BACK'
                cmd_b = f"PAN_{dirword}_{abs_deg}"
            else:
                dirword = 'UP' if delta_deg > 0 else 'DOWN'
                cmd_b = f"TILT_{dirword}_{abs_deg}"
            self._serial_write(cmd_b)

        # Optionally, send a steps-based command derived from steps_per_deg:
        # Example: PAN_STEPS_20  (you can enable/modify this to match your Arduino)
        steps = None
        if axis == 'PAN':
            steps = int(abs_deg * self.steps_per_deg_pan)
        else:
            steps = int(abs_deg * self.steps_per_deg_tilt)

        # Example extra command (comment / uncomment as needed):
        # self._serial_write(f"{axis}_STEPS_{steps}")

    def _send_set_pan(self, angle_deg):
        if self.send_format_a:
            cmd = f"SET_PAN:{int(angle_deg)}"
            self._serial_write(cmd)
        if self.send_format_b:
            # Format B doesn't define SET in the original spec; we send a SET as well
            cmd = f"SET_PAN_{int(angle_deg)}"
            self._serial_write(cmd)

    def _send_set_tilt(self, angle_deg):
        if self.send_format_a:
            cmd = f"SET_TILT:{int(angle_deg)}"
            self._serial_write(cmd)
        if self.send_format_b:
            cmd = f"SET_TILT_{int(angle_deg)}"
            self._serial_write(cmd)

    def fire_action(self):
        # Example FIRE command
        self._serial_write("FIRE")
        self.status.setText("FIRE sent")

    def go_home(self):
        self._serial_write("HOME")
        # also reset UI angles if you want
        self.pan_angle = 0
        self.tilt_angle = 0
        self.pan_slider.setValue(self.pan_angle)
        self.tilt_slider.setValue(self.tilt_angle)
        self.pan_label.setText(f"Pan: {self.pan_angle}°")
        self.tilt_label.setText(f"Tilt: {self.tilt_angle}°")

    def enable_track(self):
        self._serial_write("ENABLE_TRACK")
        self.status.setText("TRACK ENABLED")

    def stop_action(self):
        self._serial_write("STOP")
        self.status.setText("STOP sent")

    # ----- Serial helper -----
    def _serial_write(self, text: str):
        line = text.strip() + "\n"
        try:
            if self.serial:
                self.serial.write(line.encode())
                # small delay to avoid flooding
                time.sleep(0.01)
                self.status.setText(f"Sent: {text}")
                print("Serial ->", text)
            else:
                # Serial disabled — just print to console
                print("SIM SERIAL ->", text)
                self.status.setText("SIM: " + text)
        except Exception as e:
            print("Serial write failed:", e)
            self.status.setText("Serial write failed")

    def closeEvent(self, event):
        if self.serial:
            try:
                self.serial.close()
            except Exception:
                pass
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = PanTiltUI()
    w.show()
    sys.exit(app.exec_())
