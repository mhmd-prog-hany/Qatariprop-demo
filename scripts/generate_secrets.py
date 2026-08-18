#!/usr/bin/env python3
"""
scripts/generate_secrets.py

يولّد secrets جديدة ويكتبها في .env تلقائياً.
الاستخدام:
    python scripts/generate_secrets.py
"""
import secrets
import re
import sys
from pathlib import Path

try:
    from cryptography.fernet import Fernet
except ImportError:
    print(" cryptography غير مثبت — شغّل: pip install cryptography")
    sys.exit(1)

ROOT = Path(__file__).parent.parent
ENV_FILE    = ROOT / ".env"
EXAMPLE_FILE = ROOT / ".env.example"

KEYS_TO_GENERATE = {
    "JWT_SECRET_KEY":        lambda: secrets.token_hex(32),
    "SESSION_SECRET_KEY":    lambda: secrets.token_hex(32),
    "ENCRYPTION_KEY":        lambda: secrets.token_hex(32),
    "BACKUP_ENCRYPTION_KEY": lambda: Fernet.generate_key().decode(),
    "POSTGRES_PASSWORD":     lambda: secrets.token_urlsafe(20),
    "REDIS_PASSWORD":        lambda: secrets.token_urlsafe(20),
    "GRAFANA_PASSWORD":      lambda: secrets.token_urlsafe(16),
}

def generate(target: Path) -> None:
    if not target.exists():
        if EXAMPLE_FILE.exists():
            import shutil
            shutil.copy(EXAMPLE_FILE, target)
            print(f" تم نسخ {EXAMPLE_FILE.name} ← {target.name}")
        else:
            target.write_text("")

    content = target.read_text()
    generated = {}

    for key, factory in KEYS_TO_GENERATE.items():
        new_val = factory()
        generated[key] = new_val
        if re.search(rf"^{re.escape(key)}=", content, re.MULTILINE):
            content = re.sub(
                rf"^({re.escape(key)}=).*$",
                rf"\g<1>{new_val}",
                content,
                flags=re.MULTILINE,
            )
        else:
            content += f"\n{key}={new_val}"

    target.write_text(content)
    print(f"\n تم توليد وكتابة {len(generated)} مفتاح في {target.name}:\n")
    for k, v in generated.items():
        print(f"   {k:<30} = {v[:16]}...")
    print("\n  احتفظ بهذا الملف سرياً — لا ترفعه على GitHub أبداً.\n")

if __name__ == "__main__":
    generate(ENV_FILE)
