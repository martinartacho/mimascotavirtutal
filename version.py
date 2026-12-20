from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).parent
_FILES = [*_ROOT.glob("*.py"), *(_ROOT / "static").glob("*.js"), _ROOT / "static" / "index.html"]


def build() -> str:
    newest = max(f.stat().st_mtime for f in _FILES if f.exists())
    return datetime.fromtimestamp(newest, timezone.utc).strftime("%Y.%m.%d-%H%M")


VERSION = build()
