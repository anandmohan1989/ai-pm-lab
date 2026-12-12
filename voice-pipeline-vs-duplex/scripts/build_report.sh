#!/usr/bin/env bash
# Build analysis/MATRIX.md + reports/report.html from runs/v1 (and runs/ab_bc if present).
set -euo pipefail
cd "$(dirname "$0")/.."
uv run python analysis/matrix.py > /dev/null
uv run python analysis/build_report.py
