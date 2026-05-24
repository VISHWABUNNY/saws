#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# SAWS Build Script — creates a single executable in the project root
# Usage:  bash build.sh
# ─────────────────────────────────────────────────────────────────────────────
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$SCRIPT_DIR/backend/.venv"
ENTRY="$SCRIPT_DIR/backend/main.py"
ICON="$SCRIPT_DIR/frontend/assets/logo.png"
APP_NAME="SAWS"

echo ""
echo "┌─────────────────────────────────────────┐"
echo "│        SAWS — Build Executable          │"
echo "└─────────────────────────────────────────┘"
echo ""

# ── 1. Ensure virtual environment exists ──────────────────────────────────────
if [ ! -d "$VENV_DIR" ]; then
    echo "[1/4] Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
else
    echo "[1/4] Virtual environment exists ✅"
fi

source "$VENV_DIR/bin/activate"

# ── 2. Install PyInstaller if missing ─────────────────────────────────────────
echo "[2/4] Checking PyInstaller..."
pip install --quiet pyinstaller 2>/dev/null
echo "  ✅ PyInstaller ready"

# ── 3. Build the executable ───────────────────────────────────────────────────
echo "[3/4] Building executable..."
echo "  Entry point: $ENTRY"
echo "  Icon: $ICON"
echo ""

# Clean previous build artifacts
rm -rf "$SCRIPT_DIR/build" "$SCRIPT_DIR/dist" "$SCRIPT_DIR/$APP_NAME.spec"

pyinstaller \
    --onefile \
    --name "$APP_NAME" \
    --icon "$ICON" \
    --distpath "$SCRIPT_DIR" \
    --workpath "$SCRIPT_DIR/build" \
    --specpath "$SCRIPT_DIR/build" \
    --add-data "$SCRIPT_DIR/frontend:frontend" \
    --add-data "$SCRIPT_DIR/backend/config.py:backend" \
    --add-data "$SCRIPT_DIR/backend/models:backend/models" \
    --hidden-import "backend" \
    --hidden-import "backend.config" \
    --hidden-import "backend.controller" \
    --hidden-import "backend.model" \
    --hidden-import "backend.semi_auto_tracker" \
    --hidden-import "backend.detection" \
    --hidden-import "backend.detection.yolo_detector" \
    --hidden-import "frontend" \
    --hidden-import "frontend.view" \
    --hidden-import "frontend.pan_control" \
    --hidden-import "frontend.ui" \
    --hidden-import "frontend.ui.dashboard_panel" \
    --hidden-import "frontend.ui.diagnostics_panel" \
    --hidden-import "frontend.ui.header_bar" \
    --hidden-import "frontend.ui.live_feed_panel" \
    --hidden-import "frontend.ui.settings_panel" \
    --hidden-import "frontend.ui.system_logs_panel" \
    --hidden-import "frontend.ui.telemetry_panel" \
    --hidden-import "frontend.ui.weapon_control_panel" \
    --hidden-import "PyQt5" \
    --hidden-import "cv2" \
    --hidden-import "numpy" \
    --hidden-import "psutil" \
    --hidden-import "serial" \
    --hidden-import "ultralytics" \
    --noconfirm \
    --clean \
    "$ENTRY"

# ── 4. Clean up build artifacts (keep only the executable) ────────────────────
echo ""
echo "[4/4] Cleaning up build artifacts..."
rm -rf "$SCRIPT_DIR/build"

if [ -f "$SCRIPT_DIR/$APP_NAME" ]; then
    chmod +x "$SCRIPT_DIR/$APP_NAME"
    echo ""
    echo "┌─────────────────────────────────────────┐"
    echo "│  ✅ Build complete!                      │"
    echo "│  Executable: ./$APP_NAME                 │"
    echo "│  Run with:   ./$APP_NAME                 │"
    echo "└─────────────────────────────────────────┘"
    echo ""
else
    echo "❌ Build failed — executable not found"
    exit 1
fi
