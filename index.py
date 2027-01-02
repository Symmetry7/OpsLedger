"""Compatibility ASGI adapter; Vercel Services uses app.main:app directly."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
from app.vercel_runtime import configure_runtime  # noqa: E402

configure_runtime()
from app.main import app  # noqa: E402, F401
