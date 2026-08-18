# -*- mode: python ; coding: utf-8 -*-
"""
qatariprop-backend.spec
~~~~~~~~~~~~~~~~~~~~~~~~
PyInstaller spec for freezing QatariProp's FastAPI backend (web_main.py)
into a single onedir bundle that does NOT require Python to be installed
on the end-user's machine.

Build:
    pyinstaller --noconfirm qatariprop-backend.spec

Output:
    dist/qatariprop-backend/qatariprop-backend(.exe)
"""

import sys
from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_submodules,
    collect_dynamic_libs,
)

# This spec lives at desktop/build-backend/qatariprop-backend.spec.
# The actual Python backend source (web_main.py, presentation/, domain/, ...)
# lives two levels up, at the repository root.
SPEC_DIR     = Path(__file__).parent.resolve() if "__file__" in globals() else Path(".").resolve()
PROJECT_ROOT = (SPEC_DIR / ".." / "..").resolve()

block_cipher = None

# ── Data files: Jinja2 templates, static assets, anything read from disk
#    at runtime rather than imported as Python code ─────────────────────
datas = []
datas += [(str(PROJECT_ROOT / "presentation" / "web" / "templates"), "presentation/web/templates")]
datas += [(str(PROJECT_ROOT / "presentation" / "web" / "static"),    "presentation/web/static")]

# Babel ships locale data (.dat files) that PyInstaller's default import
# hook will not pick up automatically.
datas += collect_data_files("babel")

# WeasyPrint + fonttools + tinycss2 occasionally need their data files too
datas += collect_data_files("weasyprint")
datas += collect_data_files("fontTools")

# Alembic migration scripts are read from disk (not imported), so they must
# be bundled as data, not collected as a hidden import.
alembic_dir = PROJECT_ROOT / "infrastructure" / "database" / "migrations"
if alembic_dir.exists():
    datas += [(str(alembic_dir), "infrastructure/database/migrations")]

# ── Hidden imports ───────────────────────────────────────────────────────
# SQLAlchemy and Babel both do a lot of dynamic/plugin-style importing that
# PyInstaller's static analysis cannot see by following `import` statements
# alone, so they're collected explicitly.
hiddenimports = []
hiddenimports += collect_submodules("sqlalchemy.dialects.postgresql")
hiddenimports += collect_submodules("babel.locale-data")
hiddenimports += [
    "psycopg2",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "passlib.handlers.bcrypt",
    "jose.backends.cryptography_backend",
    "weasyprint",
    "PIL._tkinter_finder",  # harmless if PIL/Tk isn't actually used; avoids a common false-negative
]

# Every first-party package under the project root that uses dynamic
# importing patterns (e.g. plugin-style router registration) should be
# added here too. Clean-architecture layers are typically static imports
# and PyInstaller's analysis handles them fine — but list them defensively
# since the codebase is large (349 .py files across many packages).
for pkg in ["domain", "application", "infrastructure", "presentation", "services", "identity"]:
    if (PROJECT_ROOT / pkg).exists():
        hiddenimports += collect_submodules(pkg)

a = Analysis(
    [str(PROJECT_ROOT / "web_main.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Dev/test-only tooling that should never ship in the frozen binary
        "pytest", "pytest_asyncio", "ipython", "jupyter",
    ],
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="qatariprop-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,        # keep a console on Windows for now so backend logs are visible;
                          # switch to False once the Electron shell pipes stdout/stderr itself
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="qatariprop-backend",
)
