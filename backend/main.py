#!/usr/bin/env python3
import os
import sys

# ── Ensure project root is always in sys.path ──────────────────────────────────
# This file lives at backend/main.py. We need the parent (project root) so that
# `from backend import config` and `from frontend.view import ...` resolve correctly
# regardless of how the script is invoked (python backend/main.py OR python -m backend.main).
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
# ──────────────────────────────────────────────────────────────────────────────

from PyQt5 import QtWidgets, QtGui, QtCore
from frontend.view import MainWindow
# from backend.controller import Controller   # <- removed top-level import (was causing Controller to load before CUDA env set)
def main():
    """Main entry point for the Pan-Tilt Camera Controller app."""
    from backend import config

    # Prefer GPU by default; to force CPU for debugging set: FORCE_CPU=1 python3 pan_tilt_app.py
    if os.environ.get("FORCE_CPU", "0") == "1":
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        print("[startup] forcing CPU (CUDA_VISIBLE_DEVICES='')")

    # IMPORTANT:
    # - import Controller (which imports cv2) only after we set CUDA_VISIBLE_DEVICES
    # - but ALSO only after QApplication is constructed, otherwise OpenCV can
    #   hijack Qt's plugin paths and break the "xcb" platform plugin load.
    app = QtWidgets.QApplication(sys.argv)
    # Try to load bundled gaming fonts if present
    fonts_dir = os.path.join(_PROJECT_ROOT, 'assets', 'fonts')
    for fname in ('Audiowide-Regular.ttf', 'Orbitron-Regular.ttf', 'Orbitron-Bold.ttf', 'Rajdhani-Regular.ttf'):
        fpath = os.path.join(fonts_dir, fname)
        try:
            if os.path.exists(fpath):
                QtGui.QFontDatabase.addApplicationFont(fpath)
        except Exception:
            pass
    # Prefer gaming fonts in this order
    try:
        for family in ('Audiowide', 'Orbitron', 'Rajdhani'):
            pref = QtGui.QFont(family)
            if QtGui.QFontInfo(pref).family():
                break
        pref.setPointSize(12)
        pref.setStyleStrategy(QtGui.QFont.PreferAntialias)
        app.setFont(pref)
    except Exception:
        pass

    # Set application identity (needed for Linux WM to pick up the icon)
    app.setApplicationName('SAWS')
    app.setApplicationDisplayName('SAWS - Semi-Automated Weapon System')
    app.setDesktopFileName('SAWS')

    # Set application icon
    icon_path = os.path.join(_PROJECT_ROOT, 'frontend', 'assets', 'logo.png')
    if os.path.exists(icon_path):
        app_icon = QtGui.QIcon(icon_path)
        app.setWindowIcon(app_icon)
        # Force the icon into all standard sizes for the WM
        for size in (16, 24, 32, 48, 64, 128, 256):
            app_icon.addFile(icon_path, QtCore.QSize(size, size))

    # Create MainWindow first to get the model
    w = MainWindow()              # MainWindow creates model but no controller
    w.setWindowTitle('SAWS - Semi-Automated Weapon System')
    if os.path.exists(icon_path):
        w.setWindowIcon(app_icon)
    try:
        w.settings.input_url.setText(config.DEFAULT_CAMERA_URL)
    except Exception:
        pass

    # Import Controller only after QApplication is created (see note above)
    from backend.controller import Controller
    ctrl = Controller(w)          # Create controller with view
    ctrl.model = w.model          # Set the model
    w._controller = ctrl          # Set controller on MainWindow

    # The controller emits the overlayed frame. Disconnect raw-frame painting to avoid
    # racing raw and annotated frames against each other on the same label.
    try:
        w.model.frame_ready.disconnect(w.display_frame)
    except Exception:
        pass

    w.header.mode_changed.connect(ctrl.set_mode)

    # Track button
    w.weapon_control.btn_track.toggled.connect(ctrl.enable_tracking)



    # Override closeEvent to cleanup
    original_close = w.closeEvent
    def close_with_cleanup(event):
        try:
            ctrl.cleanup()
        except Exception:
            pass
        original_close(event)
    w.closeEvent = close_with_cleanup

    w.show()
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()
