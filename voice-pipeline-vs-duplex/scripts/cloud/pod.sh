#!/usr/bin/env bash
# Mac-side helper for the RunPod pod. Put the pod's SSH address in .env (from RunPod's
# "Connect" -> "SSH over exposed TCP"):   POD_HOST=root@203.0.113.7   POD_PORT=12345
#
#   scripts/cloud/pod.sh push        copy code + clips to the pod (never .env, venvs or runs)
#   scripts/cloud/pod.sh setup       push, then install + download all models on the pod (~30 min)
#   scripts/cloud/pod.sh run CMD...  run a command in the project folder on the pod
#   scripts/cloud/pod.sh pull        copy the pod's runs/ back here (timelines open locally)
#   scripts/cloud/pod.sh tunnel      forward pipeline (8770) + Moshi (8998) pages to this Mac
#   scripts/cloud/pod.sh ssh         open a shell on the pod
set -euo pipefail
cd "$(dirname "$0")/../.."
[ -f .env ] && eval "$(grep -E '^POD_(HOST|PORT)=' .env || true)"
: "${POD_HOST:?Add POD_HOST=root@<ip> to .env (RunPod -> Connect -> SSH over exposed TCP)}"
: "${POD_PORT:?Add POD_PORT=<port> to .env}"
KEY="${POD_KEY:-$HOME/.ssh/runpod_voicelab}"
SSH=(ssh -i "$KEY" -p "$POD_PORT" -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30)
DIR=/workspace/voice-pipeline-vs-duplex
ENV="source $DIR/scripts/cloud/podenv.sh"

push() {
  "${SSH[@]}" "$POD_HOST" "command -v rsync >/dev/null || (apt-get update -qq && apt-get install -y -qq rsync >/dev/null); mkdir -p $DIR"
  rsync -az --stats -e "ssh -i $KEY -p $POD_PORT -o StrictHostKeyChecking=accept-new" \
    --exclude .venv --exclude .venv-duplex --exclude runs --exclude .env --exclude __pycache__ \
    --exclude .git --exclude .DS_Store --exclude '.claude' ./ "$POD_HOST:$DIR/"
}
cmd="${1:-}"; shift || true
case "$cmd" in
  push)   push ;;
  setup)  push; "${SSH[@]}" -t "$POD_HOST" "$ENV && bash scripts/cloud/setup_pod.sh" ;;
  run)    "${SSH[@]}" -t "$POD_HOST" "$ENV && $*" ;;
  pull)   mkdir -p runs; rsync -az --stats -e "ssh -i $KEY -p $POD_PORT" "$POD_HOST:$DIR/runs/" runs/ ;;
  tunnel) echo "Pipeline: http://localhost:8770   Moshi: http://localhost:8998   (Ctrl-C to close)"
          "${SSH[@]}" -N -L 8770:localhost:8770 -L 8998:localhost:8998 "$POD_HOST" ;;
  ssh)    "${SSH[@]}" -t "$POD_HOST" "$ENV && exec bash" ;;
  *) sed -n '2,12p' "$0"; exit 2 ;;
esac
