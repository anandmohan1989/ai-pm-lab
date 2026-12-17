#!/usr/bin/env bash
# One-time setup: install dependencies into .venv and build the fake store.
set -euo pipefail
cd "$(dirname "$0")/.."
uv sync
uv run python scripts/build_world.py
uv run pytest -q
