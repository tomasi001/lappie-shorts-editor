#!/bin/bash
# Lappie Shorts Editor — Environment Setup
# Run this script to check and install prerequisites

set -e

echo "=== Lappie Shorts Editor Setup ==="
echo ""

# Check Node.js
if command -v node &> /dev/null; then
    NODE_VERSION=$(node --version)
    echo "[OK] Node.js $NODE_VERSION"
else
    echo "[MISSING] Node.js — install from https://nodejs.org (v20+ required)"
    exit 1
fi

# Check pnpm
if command -v pnpm &> /dev/null; then
    PNPM_VERSION=$(pnpm --version)
    echo "[OK] pnpm $PNPM_VERSION"
else
    echo "[MISSING] pnpm — installing..."
    npm install -g pnpm
    echo "[OK] pnpm installed"
fi

# Check FFmpeg
if command -v ffmpeg &> /dev/null; then
    FFMPEG_VERSION=$(ffmpeg -version 2>&1 | head -1)
    echo "[OK] $FFMPEG_VERSION"
else
    echo "[MISSING] FFmpeg — install from https://ffmpeg.org/download.html"
    echo "  Windows: Download from https://www.gyan.dev/ffmpeg/builds/ (full build with libass)"
    echo "  Make sure ffmpeg and ffprobe are in your PATH"
fi

# Check Python
if command -v python &> /dev/null; then
    PYTHON_VERSION=$(python --version)
    echo "[OK] $PYTHON_VERSION"
else
    echo "[MISSING] Python — install from https://python.org (v3.10+ required)"
    exit 1
fi

# Check/create Python venv and install faster-whisper
echo ""
echo "Setting up Python environment..."

if [ ! -d "venv" ]; then
    python -m venv venv
    echo "[OK] Created Python virtual environment"
fi

# Activate venv
if [ -f "venv/Scripts/activate" ]; then
    source venv/Scripts/activate  # Windows
elif [ -f "venv/bin/activate" ]; then
    source venv/bin/activate  # Unix
fi

pip install --quiet faster-whisper
echo "[OK] faster-whisper installed"

echo ""
echo "=== Setup Complete ==="
echo ""
echo "Next steps:"
echo "  1. Make sure FFmpeg is in your PATH (with libass support)"
echo "  2. Run: pnpm install"
echo "  3. Run: pnpm dev"
echo "  4. Open: http://localhost:3000"
