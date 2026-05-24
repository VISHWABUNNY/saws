# =============================================================
# SAWS – Smart Automated Weapon System
# Setup & Launch Script (PowerShell)
# Run: pwsh setup.ps1        (Linux/macOS)
#      .\setup.ps1            (Windows)
# =============================================================

param(
    [switch]$ForceCPU   # Pass -ForceCPU to disable GPU
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# ── Helpers ──────────────────────────────────────────────────
function Write-Step { param([string]$Msg) Write-Host "`n[SETUP] $Msg" -ForegroundColor Cyan }
function Write-Ok   { param([string]$Msg) Write-Host "  ✓ $Msg" -ForegroundColor Green }
function Write-Warn { param([string]$Msg) Write-Host "  ⚠ $Msg" -ForegroundColor Yellow }
function Write-Fail { param([string]$Msg) Write-Host "  ✗ $Msg" -ForegroundColor Red; exit 1 }

$Root    = $PSScriptRoot
$VenvDir = Join-Path $Root "backend" ".venv"
$Req     = Join-Path $Root "backend" "requirements.txt"
$Entry   = Join-Path $Root "backend" "main.py"

# ── 1. Verify Python ─────────────────────────────────────────
Write-Step "Checking Python installation..."
$Python = $null
foreach ($cmd in @("python3", "python")) {
    try {
        $ver = & $cmd --version 2>&1
        if ($ver -match "Python 3") { $Python = $cmd; break }
    } catch {}
}
if (-not $Python) { Write-Fail "Python 3 not found. Install from https://python.org" }
Write-Ok "Found: $(& $Python --version)"

# ── 2. Create virtual environment (backend/.venv) ────────────
Write-Step "Creating virtual environment at backend/.venv ..."
if (-not (Test-Path $VenvDir)) {
    & $Python -m venv $VenvDir
    Write-Ok "Virtual environment created"
} else {
    Write-Ok "Virtual environment already exists — skipping"
}

# ── 3. Resolve platform-correct pip / python paths ───────────
Write-Step "Resolving pip path..."
if ($IsWindows -or $env:OS -eq "Windows_NT") {
    $Pip   = Join-Path $VenvDir "Scripts" "pip.exe"
    $PyExe = Join-Path $VenvDir "Scripts" "python.exe"
} else {
    $Pip   = Join-Path $VenvDir "bin" "pip"
    $PyExe = Join-Path $VenvDir "bin" "python"
}
if (-not (Test-Path $Pip)) { Write-Fail "pip not found at $Pip" }
Write-Ok "pip: $Pip"

# ── 4. Upgrade pip ───────────────────────────────────────────
Write-Step "Upgrading pip..."
& $PyExe -m pip install --upgrade pip --quiet
Write-Ok "pip upgraded"

# ── 5. Install backend dependencies ──────────────────────────
Write-Step "Installing dependencies from requirements.txt..."
if (-not (Test-Path $Req)) { Write-Fail "requirements.txt not found at $Req" }
& $Pip install -r $Req
Write-Ok "All dependencies installed"

# ── 6. Verify YOLO model ─────────────────────────────────────
$YoloModel = Join-Path $Root "yolov8n.pt"
if (Test-Path $YoloModel) {
    Write-Step "YOLO model found: yolov8n.pt"
    Write-Ok "Model ready"
} else {
    Write-Warn "yolov8n.pt not found — will auto-download on first run"
}

# ── 7. Launch application ─────────────────────────────────────
Write-Step "Starting SAWS application..."
Write-Host ""
Write-Host "  ┌─────────────────────────────────────────┐" -ForegroundColor DarkCyan
Write-Host "  │   SAWS – Smart Automated Weapon System  │" -ForegroundColor Cyan
Write-Host "  │   Starting pan_tilt_app.py ...          │" -ForegroundColor Cyan
Write-Host "  └─────────────────────────────────────────┘" -ForegroundColor DarkCyan
Write-Host ""

Set-Location $Root
if ($ForceCPU) {
    Write-Warn "GPU disabled (FORCE_CPU=1)"
    $env:FORCE_CPU = "1"
}

& $PyExe $Entry
