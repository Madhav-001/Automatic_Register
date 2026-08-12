#!/usr/bin/env bash
# ============================================================
# Event Check-In System — Installation Script
# Designed for Raspberry Pi (Raspberry Pi OS / Debian / Ubuntu)
# ============================================================
set -e

PYTHON=${PYTHON:-python3}
VENV_DIR=".venv"

echo ""
echo "  Event Check-In System — Installer"
echo ""

# Check Python version
PYTHON_VERSION=$($PYTHON -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "  Python: $PYTHON_VERSION"

# Create directories
echo "  Creating directories..."
mkdir -p data logs backups secrets

# Create virtual environment if it doesn't exist
if [ ! -d "$VENV_DIR" ]; then
  echo "  Creating virtual environment..."
  $PYTHON -m venv $VENV_DIR
fi

# Activate virtual environment
source $VENV_DIR/bin/activate

# Upgrade pip
pip install --upgrade pip --quiet

# Install dependencies
echo "  Installing Python dependencies..."
pip install -r requirements.txt --quiet

# Install package in editable mode
pip install -e . --quiet

# Copy .env.example if .env doesn't exist
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "  Created .env from .env.example — please edit it."
fi

echo ""
echo "  Installation complete!"
echo ""
echo "  Next steps:"
echo "    1. Edit .env and set ADMIN_PASSWORD and SECRET_KEY"
echo "    2. Run: source .venv/bin/activate"
echo "    3. Run: event-checkin setup  (interactive setup)"
echo "    4. Run: event-checkin start"
echo ""
