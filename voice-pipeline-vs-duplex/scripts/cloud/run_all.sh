#!/usr/bin/env bash
# Runs ON the pod: every scenario clip through Moshi base, Moshi RL, then the pipeline.
#   bash scripts/cloud/run_all.sh BATCH_NAME [pipeline --set overrides...]
# Moshi runs offline (behaviour = real time, speed doesn't matter); the pipeline runs alone
# afterwards so its latency isn't disturbed by Moshi sharing the GPU.
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/cloud/podenv.sh
export HF_HUB_OFFLINE=1 PYTHONPATH=src
B="${1:?batch name}"; shift
CLIPS=$(ls data/raw/scenarios/*.wav)
for m in moshika moshika-rl; do
  echo "##### $m  $(date +%T)"
  scripts/run_duplex.sh offline --batch "$B" --set duplex.model=$m --input $CLIPS
done
echo "##### pipeline  $(date +%T)"
.venv/bin/python evals/run_batch.py --batch "$B" "$@"
echo "##### ALL DONE  $(date +%T)"
