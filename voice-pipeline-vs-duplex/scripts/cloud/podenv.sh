# Sourced on the pod before every command (pod.sh does this). Not secret: it only copies
# the keys YOU set in RunPod's UI from the pod's main process into this shell, because
# RunPod's env vars are not passed to SSH logins.
while IFS= read -r -d '' kv; do
  case "$kv" in HF_TOKEN=*|ANTHROPIC_API_KEY=*) export "$kv" ;; esac
done < /proc/1/environ
# Models (big files) on the persistent network volume; Python envs (many small files) on
# the fast local disk, linked in as .venv / .venv-duplex. Local disk is lost on stop.
export HF_HOME=/workspace/hf-cache UV_CACHE_DIR=/root/.cache/uv PATH="$HOME/.local/bin:$PATH" \
       UV_PROJECT_ENVIRONMENT=/root/envs/.venv
cd /workspace/voice-pipeline-vs-duplex
for v in .venv .venv-duplex; do
  [ -L "$v" ] || { rm -rf "$v"; mkdir -p /root/envs; ln -s "/root/envs/$v" "$v"; }
done
# faster-whisper (CTranslate2) is built for CUDA 12; newer pods ship CUDA 13. Give it only
# CUDA 12's cuBLAS + runtime (own folder, from setup_pod.sh) and let it share PyTorch's
# cuDNN. Putting a CUDA 12 cuDNN on the path breaks PyTorch (Kokoro) instead.
if [ -d /root/envs/cu12/nvidia ]; then
  SP=/root/envs/.venv/lib/python3.12/site-packages
  export LD_LIBRARY_PATH="/root/envs/cu12/nvidia/cublas/lib:/root/envs/cu12/nvidia/cuda_runtime/lib:$SP/nvidia/cudnn/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
