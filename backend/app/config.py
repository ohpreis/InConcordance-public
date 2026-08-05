from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path.cwd()
HOST = os.getenv("RESEARCH_TOOL_HOST", "127.0.0.1")
PORT = int(os.getenv("RESEARCH_TOOL_PORT", "8000"))
STATIC_DIR = Path(os.getenv("RESEARCH_TOOL_STATIC", ROOT_DIR / "dist"))


def cors_origins() -> list[str]:
    raw = os.getenv("RESEARCH_TOOL_CORS_ORIGINS", "").strip()
    if raw:
        return [origin.strip() for origin in raw.split(",") if origin.strip()]
    return [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:5174",
        "http://localhost:5174",
    ]


def static_dir_ready() -> Path | None:
    if STATIC_DIR.is_dir() and (STATIC_DIR / "index.html").is_file():
        return STATIC_DIR
    return None
