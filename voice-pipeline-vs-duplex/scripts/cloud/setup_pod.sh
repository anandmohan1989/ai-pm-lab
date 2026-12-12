#!/usr/bin/env bash
# Runs ON the RunPod pod (Linux + NVIDIA GPU), in the project folder that pod.sh pushed.
# Installs both environments and downloads every model up front, so paid time later is
# spent running experiments, not downloading. Everything lives under /workspace, which
# survives stopping the pod (not deleting it).
#
# Needs in the pod's environment variables (set in RunPod's UI by you, never in files):
#   HF_TOKEN            Hugging Face read token (Moshi RL is gated: accept its terms first)
#   ANTHROPIC_API_KEY   for the pipeline's Claude (not needed for the free fake LLM)
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/cloud/podenv.sh
: "${HF_TOKEN:?HF_TOKEN is not set: add it to the pod environment variables in RunPod}"

echo "== GPU"; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
echo "== system packages"
apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg libportaudio2 rsync >/dev/null
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh

echo "== pipeline env (.venv): faster-whisper + PyTorch Kokoro on CUDA"
uv sync
echo "== CUDA 12 libraries for faster-whisper (pod may ship CUDA 13)"
[ -d /root/envs/cu12/nvidia ] || uv pip install --quiet --target /root/envs/cu12 nvidia-cublas-cu12 nvidia-cuda-runtime-cu12
source scripts/cloud/podenv.sh
echo "== Moshi env (.venv-duplex): Kyutai's PyTorch package"
[ -x /root/envs/.venv-duplex/bin/python ] || uv venv /root/envs/.venv-duplex --python 3.12
uv pip install --python /root/envs/.venv-duplex -r requirements-duplex-linux.txt

echo "== models (about 32 GB)"
for repo in kyutai/moshika-pytorch-bf16 kyutai/moshika-rl-seamless; do
  .venv-duplex/bin/huggingface-cli download "$repo" >/dev/null && echo "  $repo"
done
.venv-duplex/bin/huggingface-cli download kyutai/moshi-artifacts dist.tgz >/dev/null && echo "  Moshi web UI"

echo "== pipeline models + warm-up (also checks the GPU builds work)"
PYTHONPATH=src .venv/bin/python - <<'PY'
import time, torch
from common.config import load_config
from pipeline.stt import make_stt
from pipeline.tts import make_tts
from pipeline.vad import Endpointer
c = load_config()["pipeline"]
print("  CUDA available:", torch.cuda.is_available())
Endpointer(**c["vad"])
s = make_stt(c["stt"]); s.warmup(); t = time.time(); s.warmup(); print(f"  Whisper ({s.name}, {s.device}): {time.time()-t:.2f} s for 1 s of audio")
k = make_tts(c["tts"]); k.warmup(); t = time.time(); a = k.synth("Your order is out for delivery today."); print(f"  Kokoro ({k.name}, {k.device}): {time.time()-t:.2f} s for {len(a)/24000:.1f} s of speech")
PY
echo "== done. Disk used:"; du -sh /workspace/hf-cache /workspace 2>/dev/null | cat
