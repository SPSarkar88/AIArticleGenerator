#!/usr/bin/env python
r"""Run the backend from the repository root.

The FastAPI package lives in ``backend/app``, so ``uvicorn app.main:app`` only works
when the backend directory is on ``sys.path``. This launcher handles that setup.

Usage:
    .\.venv\Scripts\python serve.py
    .\.venv\Scripts\python serve.py --port 8001 --no-reload
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"

if not (BACKEND_DIR / "app" / "main.py").is_file():
    raise SystemExit(f"backend package not found at {BACKEND_DIR}")

# Make ``app`` importable and run with backend/ as the working directory so that
# relative paths in .env (for example sqlite:///./data/editorial.db) resolve there.
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

import uvicorn  # imported after sys.path setup so "app" resolves


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AI Editorial Workspace backend.")
    parser.add_argument(
        "--host",
        default=os.environ.get("BACKEND_HOST", "127.0.0.1"),
        help="Bind host (default: 127.0.0.1, or BACKEND_HOST).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("BACKEND_PORT", "8000")),
        help="Bind port (default: 8000, or BACKEND_PORT).",
    )
    parser.add_argument(
        "--no-reload",
        action="store_true",
        help="Disable auto-reload (useful for production-like runs).",
    )
    args = parser.parse_args()

    reload = not args.no_reload
    options: dict[str, object] = {}
    if reload:
        options["reload_dirs"] = [str(BACKEND_DIR)]

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=reload,
        **options,
    )


if __name__ == "__main__":
    main()
