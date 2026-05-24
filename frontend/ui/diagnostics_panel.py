from PyQt5 import QtCore, QtGui, QtWidgets
import psutil
import time
import shutil
import subprocess


# ─────────────────────────────────────────────────────────────────────────────
# DiagnosticsPanel — 3 stacked horizontal metric rows
#
#  CPU    [○]  [═══════════ sparkline ═══════════]  12%
#  MEM    [○]  [═══════════ sparkline ═══════════]  51%
#  MOTOR  [○]  [═══════════ sparkline ═══════════]   0%
#                                        SYS 0d 11h
# ─────────────────────────────────────────────────────────────────────────────
class DiagnosticsPanel(QtWidgets.QGroupBox):
    """Vertical stack of horizontal metric rows with real-time sparklines."""

    def __init__(self, parent=None):
        super().__init__('Diagnostics', parent)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        # ── Three metric rows ─────────────────────────────────────────────────
        self.gauge_cpu   = RingGauge()
        self.gauge_gpu   = RingGauge()
        self.gauge_motor = RingGauge()

        self.spark_cpu   = SparklineGraph(color=QtGui.QColor('#ff2020'))
        self.spark_gpu   = SparklineGraph(color=QtGui.QColor('#ff5555'))
        self.spark_motor = SparklineGraph(color=QtGui.QColor('#cc0000'))

        self.val_cpu     = QtWidgets.QLabel("0%")
        self.val_gpu     = QtWidgets.QLabel("0%")
        self.val_motor   = QtWidgets.QLabel("0%")

        _val_style = "color:#ff2020; font-size:11px; font-weight:700; min-width:38px;"
        for lbl in (self.val_cpu, self.val_gpu, self.val_motor):
            lbl.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            lbl.setStyleSheet(_val_style)

        for name, gauge, spark, val_lbl in (
            ("CPU",   self.gauge_cpu,   self.spark_cpu,   self.val_cpu),
            ("GPU",   self.gauge_gpu,   self.spark_gpu,   self.val_gpu),
            ("MOTOR", self.gauge_motor, self.spark_motor, self.val_motor),
        ):
            root.addLayout(self._make_row(name, gauge, spark, val_lbl))

        # ── Uptime footer ──────────────────────────────────────────────────────
        footer = QtWidgets.QHBoxLayout()
        footer.addStretch(1)
        up_cap = QtWidgets.QLabel("SYS UPTIME")
        up_cap.setStyleSheet("color:rgba(255,32,32,0.5); font-size:9px; letter-spacing:1px;")
        self.lbl_uptime = QtWidgets.QLabel("—")
        self.lbl_uptime.setStyleSheet("color:#ff2020; font-size:11px; font-weight:700;")
        footer.addWidget(up_cap)
        footer.addSpacing(6)
        footer.addWidget(self.lbl_uptime)
        root.addLayout(footer)

        # ── Hidden compat labels ──────────────────────────────────────────────
        self.lbl_cpu  = QtWidgets.QLabel('—')
        self.lbl_gpu  = QtWidgets.QLabel('—')
        self.lbl_temp = QtWidgets.QLabel('—')
        for lbl in (self.lbl_cpu, self.lbl_gpu, self.lbl_temp):
            lbl.setVisible(False)

        # ── Real-time timer (1 second) ────────────────────────────────────────
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self._tick()

    # ─── Row builder ──────────────────────────────────────────────────────────
    def _make_row(self, name, gauge, spark, val_lbl):
        """Returns HBoxLayout: [name label | ring gauge | sparkline | value]"""
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)

        name_lbl = QtWidgets.QLabel(name)
        name_lbl.setFixedWidth(44)
        name_lbl.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        name_lbl.setStyleSheet(
            "color:rgba(255,32,32,0.7); font-size:10px; font-weight:700; letter-spacing:1px;"
        )

        row.addWidget(name_lbl)
        row.addWidget(gauge)
        row.addWidget(spark, 1)   # stretch — takes remaining width
        row.addWidget(val_lbl)
        return row

    # ─── Real-time update ─────────────────────────────────────────────────────
    def _tick(self):
        try:
            # CPU
            cpu = psutil.cpu_percent(interval=None)
            self.gauge_cpu.setValue(cpu)
            self.spark_cpu.add_value(cpu)
            self.val_cpu.setText(f"{cpu:.0f}%")

            # GPU (nvidia-smi / rocm-smi, else 0)
            gpu = self._read_gpu_util() or 0.0
            self.gauge_gpu.setValue(gpu)
            self.spark_gpu.add_value(gpu)
            self.val_gpu.setText(f"{gpu:.0f}%")

            # MOTOR — shows 0 until real hardware is connected and sending data
            self.gauge_motor.setValue(0)
            self.val_motor.setText("—")

            # Uptime
            up_s = max(0, int(time.time() - psutil.boot_time()))
            d, rem  = divmod(up_s, 86400)
            h_, rem = divmod(rem, 3600)
            m, _    = divmod(rem, 60)
            self.lbl_uptime.setText(f"{d}d {h_:02d}h {m:02d}m")

        except Exception:
            pass

    def _read_gpu_util(self):
        try:
            if shutil.which('nvidia-smi'):
                out = subprocess.check_output(
                    ['nvidia-smi', '--query-gpu=utilization.gpu', '--format=csv,noheader,nounits'],
                    stderr=subprocess.DEVNULL, text=True, timeout=1
                ).strip().splitlines()
                if out:
                    return float(out[0])
        except Exception:
            pass
        return None

    # ─── Compat slot ──────────────────────────────────────────────────────────
    @QtCore.pyqtSlot(float)
    def set_cpu_percent(self, value: float):
        try:
            v = float(value)
            self.gauge_cpu.setValue(v)
            self.spark_cpu.add_value(v)
            self.val_cpu.setText(f"{v:.0f}%")
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# RingGauge — small fixed-size circular gauge
# ─────────────────────────────────────────────────────────────────────────────
class RingGauge(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._val = 0.0
        self.setFixedSize(52, 52)

    def setValue(self, v: float):
        try:
            self._val = max(0.0, min(100.0, float(v)))
        except Exception:
            self._val = 0.0
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        m = 4
        r = self.rect().adjusted(m, m, -m, -m)
        sz = min(r.width(), r.height())
        cx, cy = r.center().x(), r.center().y()
        base = QtCore.QRectF(cx - sz/2, cy - sz/2, sz, sz)

        # Background ring
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 22), 5, cap=QtCore.Qt.RoundCap))
        p.drawArc(base, 0, 16 * 360)

        # Progress arc (270° sweep, gap at bottom-left)
        span = int(270 * self._val / 100.0)
        grad = QtGui.QConicalGradient(base.center(), 135)
        grad.setColorAt(0.0, QtGui.QColor('#ff2020'))
        grad.setColorAt(1.0, QtGui.QColor('#880000'))
        p.setPen(QtGui.QPen(QtGui.QBrush(grad), 5, cap=QtCore.Qt.RoundCap))
        p.drawArc(base, 16 * 135, -16 * max(0, min(270, span)))

        # Center value text
        p.setPen(QtGui.QColor('#ff2020'))
        f = self.font()
        f.setPointSize(max(6, int(sz * 0.19)))
        f.setBold(True)
        p.setFont(f)
        p.drawText(base, QtCore.Qt.AlignCenter, f"{self._val:.0f}%")


# ─────────────────────────────────────────────────────────────────────────────
# SparklineGraph — wide real-time filled line graph
# ─────────────────────────────────────────────────────────────────────────────
class SparklineGraph(QtWidgets.QWidget):
    def __init__(self, color: QtGui.QColor = QtGui.QColor('#ff2020'), parent=None):
        super().__init__(parent)
        self._values  = []
        self._max_len = 60
        self._color   = color
        self.setMinimumHeight(42)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

    def add_value(self, v: float):
        try:
            self._values.append(max(0.0, min(100.0, float(v))))
        except Exception:
            return
        if len(self._values) > self._max_len:
            self._values = self._values[-self._max_len:]
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = self.rect().adjusted(3, 3, -3, -3)

        # Background
        p.fillRect(r, QtGui.QColor(255, 255, 255, 7))
        pen_b = QtGui.QPen(QtGui.QColor(255, 32, 32, 50))
        pen_b.setWidth(1)
        p.setPen(pen_b)
        p.drawRoundedRect(r, 4, 4)

        if len(self._values) < 2:
            p.setPen(QtGui.QColor(255, 32, 32, 60))
            p.drawText(r, QtCore.Qt.AlignCenter, "LIVE")
            return

        n = len(self._values)
        w = r.width()
        h = r.height()

        def xp(i):   return r.left() + (i / (n - 1)) * w
        def yp(val): return r.bottom() - (val / 100.0) * h

        # Filled area
        fill = QtGui.QPainterPath()
        fill.moveTo(xp(0), r.bottom())
        for i, v in enumerate(self._values):
            fill.lineTo(xp(i), yp(v))
        fill.lineTo(xp(n - 1), r.bottom())
        fill.closeSubpath()
        fc = QtGui.QColor(self._color)
        fc.setAlpha(35)
        p.fillPath(fill, fc)

        # Line
        path = QtGui.QPainterPath()
        path.moveTo(xp(0), yp(self._values[0]))
        for i in range(1, n):
            path.lineTo(xp(i), yp(self._values[i]))
        pen = QtGui.QPen(self._color, 1.5)
        p.setPen(pen)
        p.drawPath(path)