#!/usr/bin/env bash
# ============================================================
# Event Check-In System — Start Script
# ============================================================
set -e

VENV_DIR=".venv"

# Activate virtual environment if it exists
if [ -d "$VENV_DIR" ]; then
  source $VENV_DIR/bin/activate
fi

exec event-checkin start "$@"
