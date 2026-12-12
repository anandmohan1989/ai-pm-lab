#!/usr/bin/env bash
# Run the pipeline agent.  No args = live mic.  Examples:
#   scripts/run_pipeline.sh --input data/raw/smoke/order.wav
#   scripts/run_pipeline.sh --input clip.wav --set pipeline.vad.end_of_turn_silence_ms=300
#   scripts/run_pipeline.sh --set pipeline.llm.provider=fake      # no API cost
set -euo pipefail
cd "$(dirname "$0")/.."
# Models are already downloaded (setup.sh --models): skip online update checks, which can hang.
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
exec uv run python -m pipeline.run "$@"
