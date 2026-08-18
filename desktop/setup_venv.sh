#!/usr/bin/env bash
# 
# DEPRECATED — kept for reference only, no longer used.
# Replaced by desktop/build-backend/ (PyInstaller). See README_PYINSTALLER.md.
# 
# QatariProp Desktop — Python Backend Setup Script (legacy)
# 
#
# This script is bundled inside the Electron desktop app's extraResources.
# It is run automatically on first launch (detected by absence of .venv/).
# It can also be run manually to repair or update the Python environment.
#
# Usage:
#   ./setup_venv.sh              — normal install
#   ./setup_venv.sh --force      — delete and recreate .venv
#   ./setup_venv.sh --check      — verify environment only (exit 0 if OK)
#
# Requirements:
#   Python 3.10+ must be installed and on PATH (or PYTHON_PATH env var set)
# 

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="${SCRIPT_DIR}"
VENV_DIR="${BACKEND_DIR}/.venv"
REQ_FILE="${BACKEND_DIR}/requirements.txt"
PYTHON_MIN_MAJOR=3
PYTHON_MIN_MINOR=10

#  Colours 
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
info()    { echo -e "${CYAN}[QatariProp]${NC} $*"; }
success() { echo -e "${GREEN}[QatariProp]${NC} $*"; }
warn()    { echo -e "${YELLOW}[QatariProp]${NC} WARNING: $*"; }
error()   { echo -e "${RED}[QatariProp]${NC} ERROR: $*" >&2; }

#  Parse flags 
FORCE=0; CHECK_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --force)      FORCE=1 ;;
    --check)      CHECK_ONLY=1 ;;
    -h|--help)
      echo "Usage: $0 [--force] [--check]"
      exit 0 ;;
  esac
done

#  Locate Python 
find_python() {
  local candidates=("${PYTHON_PATH:-}" python3.12 python3.11 python3.10 python3 python)
  for cmd in "${candidates[@]}"; do
    [[ -z "$cmd" ]] && continue
    if command -v "$cmd" &>/dev/null; then
      local ver
      ver=$("$cmd" -c "import sys; print(sys.version_info.major, sys.version_info.minor)" 2>/dev/null)
      local major minor
      read -r major minor <<< "$ver"
      if [[ "$major" -ge "$PYTHON_MIN_MAJOR" && "$minor" -ge "$PYTHON_MIN_MINOR" ]]; then
        echo "$cmd"
        return 0
      fi
    fi
  done
  return 1
}

PYTHON=$(find_python || true)
if [[ -z "$PYTHON" ]]; then
  error "Python ${PYTHON_MIN_MAJOR}.${PYTHON_MIN_MINOR}+ not found."
  error "Please install Python from https://www.python.org/downloads/ and re-run."
  exit 1
fi

PYTHON_VERSION=$("$PYTHON" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')")
info "Using Python $PYTHON_VERSION at: $(command -v "$PYTHON")"

#  Check-only mode 
if [[ "$CHECK_ONLY" -eq 1 ]]; then
  if [[ -f "${VENV_DIR}/bin/python" || -f "${VENV_DIR}/Scripts/python.exe" ]]; then
    success "Virtual environment OK at: ${VENV_DIR}"
    exit 0
  else
    error "Virtual environment not found at: ${VENV_DIR}"
    exit 1
  fi
fi

#  Force re-create 
if [[ "$FORCE" -eq 1 && -d "$VENV_DIR" ]]; then
  warn "Removing existing virtual environment (--force)"
  rm -rf "$VENV_DIR"
fi

#  Create virtual environment 
if [[ ! -d "$VENV_DIR" ]]; then
  info "Creating Python virtual environment…"
  "$PYTHON" -m venv "$VENV_DIR"
  success "Virtual environment created at: ${VENV_DIR}"
else
  info "Virtual environment already exists — checking for updates…"
fi

# Activate for this script
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" || -n "${WINDIR:-}" ]]; then
  PIP="${VENV_DIR}/Scripts/pip"
  VENV_PYTHON="${VENV_DIR}/Scripts/python"
else
  PIP="${VENV_DIR}/bin/pip"
  VENV_PYTHON="${VENV_DIR}/bin/python"
fi

#  Upgrade pip/setuptools silently 
info "Upgrading pip and setuptools…"
"$VENV_PYTHON" -m pip install --upgrade pip setuptools wheel --quiet

#  Install requirements 
if [[ ! -f "$REQ_FILE" ]]; then
  error "requirements.txt not found at: ${REQ_FILE}"
  exit 1
fi

info "Installing Python dependencies (this may take a few minutes)…"
"$PIP" install -r "$REQ_FILE" --quiet --no-warn-script-location

success "All Python dependencies installed successfully."

#  Create .env if missing 
ENV_FILE="${BACKEND_DIR}/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  info "Creating default .env configuration file…"
  cat > "$ENV_FILE" << 'ENVEOF'
# QatariProp Desktop — Default Configuration
# Edit this file to configure your installation.

# Database
DATABASE_URL=sqlite:///./qatariprop.db

# Security (generate a strong random key for production!)
SECRET_KEY=change-me-in-production-32-chars-min

# Application
DEBUG=false
APP_ENV=production
PORT=8765

# Payment Gateways (configure as needed)
HYPERPAY_SANDBOX=true
TAP_SANDBOX=true
QPAY_SANDBOX=true

# AI Platform (optional — demo mode works without a key)
# OPENAI_API_KEY=sk-...

# Ejar Integration (optional)
# EJAR_API_KEY=...
ENVEOF
  success ".env created at: ${ENV_FILE}"
  warn "Please review and update .env before using the application in production."
fi

#  Verify installation 
info "Verifying installation…"
"$VENV_PYTHON" -c "import fastapi, sqlalchemy, httpx; print('Core packages OK')"

echo ""
success ""
success " QatariProp Desktop backend environment is ready!"
success " Python: $PYTHON_VERSION"
success " Location: ${VENV_DIR}"
success ""
