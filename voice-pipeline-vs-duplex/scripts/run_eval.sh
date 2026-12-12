#!/usr/bin/env bash
# One-command regression eval: pipeline over the 57 labelled clips, then score.
#   scripts/run_eval.sh NAME                                   # config.yaml as is
#   scripts/run_eval.sh NAME --set pipeline.vad.end_of_turn_silence_ms=300
#   scripts/run_eval.sh NAME --only interrupt_taj,backchannel_chai --set pipeline.barge_in.mode=stop
# Output: runs/NAME/pipeline_eot<ms>/<clip>/ + runs/NAME/SCORES.md (compare with runs/v1/SCORES.md).
# Cost: real Claude ≈ $0.01 per full run; add --set pipeline.llm.provider=fake for $0 (content checks then fail).
# Plays clips in real time (~17 min for all 57). Moshi arms need a GPU: scripts/cloud/run_all.sh NAME on the pod.
set -euo pipefail
cd "$(dirname "$0")/.."
NAME="${1:?usage: scripts/run_eval.sh NAME [--only ids] [--set key=value ...]}"; shift
export HF_HUB_OFFLINE=1
uv run python evals/run_batch.py --batch "$NAME" "$@"
uv run python evals/score.py "runs/$NAME"
