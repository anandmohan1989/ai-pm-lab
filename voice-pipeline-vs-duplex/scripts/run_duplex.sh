#!/usr/bin/env bash
# Full-duplex (Moshi) entry point. Own env (.venv-duplex): MLX build on the Mac, PyTorch build on a Linux GPU.
#   scripts/run_duplex.sh offline --input clip.wav [--set duplex.model=moshika-rl] [--set duplex.temp=0.4]
#   scripts/run_duplex.sh live [--set duplex.model=moshika-rl] [--quant 4|8 (Mac)]   # talk to it in a browser
#   scripts/run_duplex.sh bench [--quant 8|4]                                          # Mac speed test
set -euo pipefail
cd "$(dirname "$0")/.."
# Models are already downloaded (setup.sh --models): skip online update checks, which can hang.
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export PYTHONPATH=src
if [ "$(uname)" = "Darwin" ]; then REQ=requirements-duplex.txt; else REQ=requirements-duplex-linux.txt; fi
[ -x .venv-duplex/bin/python ] || { uv venv .venv-duplex --python 3.12 && uv pip install --python .venv-duplex -r "$REQ"; }
cmd="${1:-live}"; shift || true
case "$cmd" in
  bench) exec .venv-duplex/bin/python -m duplex.bench "$@" ;;
  offline)
    # Moshi runs first and exits (frees GPU/unified memory), then the referee analyses the recordings.
    out=$(.venv-duplex/bin/python -m duplex.run "$@" | tee /dev/stderr | grep '^RUN_DIR=' | cut -d= -f2-)
    [ -n "$out" ] && echo "$out" | tr '\n' '\0' | xargs -0 .venv/bin/python -m common.speech_turns ;;
  live)
    q=8; sets=()
    while [ $# -gt 0 ]; do case "$1" in
      --quant) q="$2"; shift 2 ;;
      --set) sets+=("$2"); shift 2 ;;
      *) break ;;
    esac; done
    if [ "$(uname)" = "Darwin" ]; then
      DUPLEX_SET="${sets[*]:-}" exec .venv-duplex/bin/python -m duplex.live -q "$q" --hf-repo "kyutai/moshika-mlx-q$q" "$@"
    else
      DUPLEX_SET="${sets[*]:-}" exec .venv-duplex/bin/python -m duplex.live_torch "$@"
    fi ;;
  *) echo "usage: scripts/run_duplex.sh offline|live|bench"; exit 2 ;;
esac
