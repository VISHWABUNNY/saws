#!/bin/bash
# =============================================================
# SAWS – Smart Automated Weapon System
# Setup & Launch Script (Bash)
# Usage:
#   bash setup.sh           — install deps and launch
#   FORCE_CPU=1 bash setup.sh — launch without GPU
# =============================================================

set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$ROOT/backend/.venv"

echo ""
echo "┌─────────────────────────────────────────┐"
echo "│   SAWS – Smart Automated Weapon System  │"
echo "│   Setup Script                          │"
echo "└─────────────────────────────────────────┘"
echo ""

# ── 1. Check Python ──────────────────────────────────────────
echo "[1/5] Checking Python 3..."
if ! command -v python3 &>/dev/null; then
    echo "❌ Python 3 not found. Install from https://python.org"
    exit 1
fi
echo "✅ $(python3 --version)"

# ── 2. Create virtual environment (backend/.venv) ────────────
echo ""
echo "[2/5] Setting up virtual environment at backend/.venv ..."
if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR"
    echo "✅ Virtual environment created"
else
    echo "✅ Virtual environment already exists — skipping"
fi

# ── 3. Activate venv ─────────────────────────────────────────
echo ""
echo "[3/5] Activating virtual environment..."
source "$VENV_DIR/bin/activate"
echo "✅ Activated: $VIRTUAL_ENV"

# ── 4. Install dependencies ───────────────────────────────────
echo ""
echo "[4/5] Installing dependencies from requirements.txt..."
pip install --upgrade pip --quiet
pip install -r "$ROOT/backend/requirements.txt"
echo "✅ Dependencies installed"

# ── 5. Verify critical packages ───────────────────────────────
echo ""
echo "[5/5] Verifying installation..."
python3 -c "import cv2;     print('  ✅ OpenCV:', cv2.__version__)"     || echo "  ❌ OpenCV failed"
python3 -c "from PyQt5.QtWidgets import QApplication; print('  ✅ PyQt5: OK')" || echo "  ❌ PyQt5 failed"
python3 -c "import serial;  print('  ✅ pyserial: OK')"                 || echo "  ❌ pyserial failed"
python3 -c "import numpy;   print('  ✅ NumPy:', numpy.__version__)"    || echo "  ❌ NumPy failed"
python3 -c "import torch;   print('  ✅ Torch:', torch.__version__)"    || echo "  ⚠  PyTorch not installed (detection disabled)"

# ffmpeg check
if command -v ffmpeg &>/dev/null; then
    echo "  ✅ ffmpeg: $(ffmpeg -version 2>&1 | head -n1 | cut -d' ' -f3)"
else
    echo "  ⚠  ffmpeg not found — install with: sudo apt install ffmpeg"
fi

# ── Launch ────────────────────────────────────────────────────
echo ""
echo "┌─────────────────────────────────────────┐"
echo "│   Launching pan_tilt_app.py ...         │"
echo "└─────────────────────────────────────────┘"
echo ""

cd "$ROOT"
exec python3 backend/main.py "$@"
