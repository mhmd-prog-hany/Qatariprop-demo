#!/usr/bin/env python3
"""
scripts/test_migrations.py

يفحص migration files بدون الحاجة لتثبيت alembic/sqlalchemy.
يستخرج revision و down_revision بـ regex ويتحقق من سلامة الـ chain.

الاستخدام:
    python scripts/test_migrations.py
"""
import re
import sys
from pathlib import Path

MIGRATIONS_DIR = (
    Path(__file__).parent.parent
    / "infrastructure" / "database" / "migrations" / "versions"
)

REV_RE  = re.compile(r'^revision\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
DOWN_RE = re.compile(r'^down_revision\s*=\s*(?:["\']([^"\']*)["\']|None)', re.MULTILINE)

def main():
    files = sorted(MIGRATIONS_DIR.glob("*.py"))
    if not files:
        print(" No migration files found in", MIGRATIONS_DIR)
        sys.exit(1)

    print(f" Checking {len(files)} migration files...\n")

    revisions = {}   # rev → {file, down}
    errors    = []

    for f in files:
        try:
            src  = f.read_text(encoding="utf-8")
        except Exception as e:
            errors.append(f"   {f.name} — cannot read: {e}")
            continue

        rev_match  = REV_RE.search(src)
        down_match = DOWN_RE.search(src)

        if not rev_match:
            errors.append(f"   {f.name} — missing `revision =`")
            continue

        rev  = rev_match.group(1)
        down = down_match.group(1) if down_match and down_match.group(1) else None

        revisions[rev] = {"file": f.name, "down": down}
        print(f"   {f.name:<52}  rev={rev[:8]}  down={str(down)[:8] if down else 'None'}")

    # Chain integrity check
    print("\n Checking revision chain integrity...\n")
    for rev, info in revisions.items():
        down = info["down"]
        if down and down not in revisions:
            errors.append(
                f"   {info['file']} — down_revision={down!r} not found in any migration"
            )

    # Check no duplicate revisions
    seen = {}
    for rev, info in revisions.items():
        if rev in seen:
            errors.append(f"   Duplicate revision {rev!r} in {seen[rev]} and {info['file']}")
        seen[rev] = info["file"]

    if errors:
        print("Errors found:\n")
        for e in errors:
            print(e)
        sys.exit(1)
    else:
        print(f" All {len(files)} migrations are valid — chain is intact.\n")

if __name__ == "__main__":
    main()
