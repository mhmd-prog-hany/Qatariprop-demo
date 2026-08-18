#!/usr/bin/env bash
# ============================================================
# QatariProp — Startup Script
# تشغيل نظام إدارة العقارات القطرية
# ============================================================
# Usage:
#   ./start.sh          → Start Web GUI (default)
#   ./start.sh web      → Start Web GUI on port 8000
#   ./start.sh cli      → Start CLI interface
#   ./start.sh seed     → Seed demo data then start Web GUI
#   ./start.sh setup    → First-time setup (install deps + copy .env)
# ============================================================

set -e

#  Colors 
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

#  Helpers 
info()    { echo -e "${CYAN}[INFO]${NC}  $*"; }
success() { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

#  Banner 
echo -e "${BOLD}${CYAN}"
echo "  "
echo "         QatariProp v4.0.0               "
echo "     نظام إدارة العقارات القطرية          "
echo "  "
echo -e "${NC}"

#  Project root 
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

#  Python check 
PYTHON=""
for cmd in python3.11 python3.12 python3 python; do
    if command -v "$cmd" &>/dev/null; then
        VER=$("$cmd" -c "import sys; print(sys.version_info >= (3,11))" 2>/dev/null)
        if [ "$VER" = "True" ]; then
            PYTHON="$cmd"
            break
        fi
    fi
done
[ -z "$PYTHON" ] && error "Python 3.11+ is required. Please install it first."
success "Using $($PYTHON --version)"

#  Virtual env (optional but preferred) 
if [ -d ".venv" ]; then
    info "Activating virtual environment..."
    # shellcheck disable=SC1091
    source .venv/bin/activate 2>/dev/null || source .venv/Scripts/activate 2>/dev/null || true
    success "Virtual environment active"
fi

#  .env setup 
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        warn ".env not found — copying from .env.example"
        cp .env.example .env
        warn "Please review .env and set SECRET_KEY before production!"
    else
        error ".env file missing and no .env.example to copy from."
    fi
fi

#  Mode 
MODE="${1:-web}"
PORT="${2:-8000}"

case "$MODE" in
#  Setup 
setup)
    info "Installing dependencies..."
    $PYTHON -m pip install --upgrade pip -q
    $PYTHON -m pip install -r requirements.txt -q
    success "Dependencies installed"

    if [ ! -f ".env" ]; then
        cp .env.example .env
        success "Created .env from .env.example"
        warn "Edit .env and set a strong SECRET_KEY before going live."
    else
        info ".env already exists — skipping"
    fi

    info "Initializing database..."
    $PYTHON -c "
from infrastructure.database.base import init_db
init_db()
print('Database initialized.')
"
    success "Setup complete! Run ./start.sh to launch the web GUI."
    ;;

#  Seed 
seed)
    info "Seeding demo data..."
    $PYTHON scripts/seed_data.py && success "Demo data seeded"
    info "Starting Web GUI on http://localhost:${PORT} ..."
    exec $PYTHON -m uvicorn web_main:app --host 0.0.0.0 --port "$PORT" --reload
    ;;

#  CLI 
cli)
    info "Starting CLI interface..."
    exec $PYTHON main.py "${@:2}"
    ;;

#  Web (default) 
web|"")
    # Check uvicorn
    $PYTHON -c "import uvicorn" 2>/dev/null || {
        warn "uvicorn not found — installing..."
        $PYTHON -m pip install "uvicorn[standard]" -q
    }

    info "Starting Web GUI..."
    echo ""
    echo -e "  ${BOLD}URL:${NC}     http://localhost:${PORT}"
    echo -e "  ${BOLD}Mode:${NC}    development (--reload)"
    echo -e "  ${BOLD}Stop:${NC}    Ctrl+C"
    echo ""

    exec $PYTHON -m uvicorn web_main:app --host 0.0.0.0 --port "$PORT" --reload
    ;;

#  Prod (production — no hot-reload, 4 workers) 
prod)
    info "Running database migrations..."
    $PYTHON -m alembic upgrade head
    info "Starting production server (4 workers)..."
    echo ""
    echo -e "  ${BOLD}URL:${NC}     http://localhost:${PORT}"
    echo -e "  ${BOLD}Mode:${NC}    production (4 workers)"
    echo ""
    exec $PYTHON -m uvicorn web_main_enterprise:app --host 0.0.0.0 --port "$PORT" --workers 4
    ;;

*)
    echo "Usage: $0 [web|prod|cli|seed|setup] [port]"
    echo ""
    echo "  web    Start the Web GUI (default, port 8000)"
    echo "  cli    Start the CLI"
    echo "  seed   Seed demo data then start Web GUI"
    echo "  setup  First-time install: deps + .env + DB init"
    echo ""
    echo "Examples:"
    echo "  ./start.sh              # Web GUI on port 8000"
    echo "  ./start.sh web 9000     # Web GUI on port 9000"
    echo "  ./start.sh seed         # Seed data + start"
    echo "  ./start.sh cli --help   # CLI help"
    exit 1
    ;;
esac
