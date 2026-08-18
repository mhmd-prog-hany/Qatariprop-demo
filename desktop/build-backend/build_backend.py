#!/usr/bin/env python3
"""
build_backend.py
~~~~~~~~~~~~~~~~~
Freezes the QatariProp FastAPI backend into a standalone executable using
PyInstaller, so the Electron desktop app no longer requires Python to be
installed on the end-user's machine.

This replaces the old setup_venv.sh / setup_venv.bat first-run flow, where
main.js would create a virtualenv and pip-install requirements.txt on the
user's computer the first time the app launched.

Usage (run from the desktop/ directory, or anywhere — paths are resolved
relative to this script's location):

    python build-backend/build_backend.py

Requirements (on the BUILD machine only — never on the end-user's machine):
    pip install -r ../requirements.txt
    pip install pyinstaller

Output:
    desktop/build-backend/dist/qatariprop-backend/qatariprop-backend(.exe)
    + the entire _internal/ folder next to it (PyInstaller "onedir" mode —
      do not move the executable away from its _internal folder).

This script must be run once per target OS (Windows build → produces a
Windows .exe, macOS build → produces a macOS binary, Linux build → produces
a Linux ELF binary). PyInstaller does not cross-compile, so CI pipelines
that need all three should run this on a Windows runner, a macOS runner,
and a Linux runner respectively (e.g. three jobs in a GitHub Actions matrix).
"""
from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path

THIS_DIR     = Path(__file__).parent.resolve()
DESKTOP_DIR  = THIS_DIR.parent
PROJECT_ROOT = DESKTOP_DIR.parent
SPEC_FILE    = THIS_DIR / "qatariprop-backend.spec"


def run(cmd: list[str], cwd: Path) -> None:
    print(f"\n$ {' '.join(cmd)}  (cwd={cwd})")
    result = subprocess.run(cmd, cwd=str(cwd))
    if result.returncode != 0:
        sys.exit(result.returncode)


def main() -> None:
    print(f"=== QatariProp backend freeze — platform: {platform.system()} ===")

    if not SPEC_FILE.exists():
        print(f"ERROR: spec file not found at {SPEC_FILE}")
        sys.exit(1)

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("ERROR: PyInstaller is not installed in this Python environment.")
        print("Run:  pip install pyinstaller")
        sys.exit(1)

    # The spec file resolves PROJECT_ROOT relative to its own location now,
    # so it can be invoked from anywhere — no need to chdir into PROJECT_ROOT.
    run(
        [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm",
            "--distpath", str(THIS_DIR / "dist"),
            "--workpath", str(THIS_DIR / "build"),
            str(SPEC_FILE),
        ],
        cwd=THIS_DIR,
    )

    exe_name = "qatariprop-backend.exe" if platform.system() == "Windows" else "qatariprop-backend"
    exe_path = THIS_DIR / "dist" / "qatariprop-backend" / exe_name

    if not exe_path.exists():
        print(f"ERROR: expected output not found at {exe_path}")
        sys.exit(1)

    size_mb = exe_path.stat().st_size / (1024 * 1024)
    bundle_size_mb = sum(
        f.stat().st_size for f in (THIS_DIR / "dist" / "qatariprop-backend").rglob("*") if f.is_file()
    ) / (1024 * 1024)

    print(f"\n Backend frozen successfully.")
    print(f"  Executable: {exe_path}  ({size_mb:.1f} MB)")
    print(f"  Full bundle (executable + _internal/): {bundle_size_mb:.0f} MB")
    print(f"\nNext: run electron-builder as usual (npm run build:win / :mac / :linux).")
    print(f"electron-builder.yml is already configured to pick up")
    print(f"build-backend/dist/qatariprop-backend/ as an extraResource.")


if __name__ == "__main__":
    main()
