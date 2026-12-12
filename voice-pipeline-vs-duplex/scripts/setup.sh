#!/usr/bin/env bash
# One-time setup: system audio libs, Python 3.12 env, .env file, model downloads.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v brew >/dev/null && brew list portaudio >/dev/null 2>&1 || brew install portaudio
command -v ffmpeg >/dev/null || brew install ffmpeg
command -v uv >/dev/null || { echo "Install uv first: brew install uv"; exit 1; }
uv sync
[ -f .env ] || { cp .env.example .env; echo "Created .env — add your ANTHROPIC_API_KEY (or export it in your shell)."; }
if [ "${1:-}" = "--models" ]; then
  echo "Downloading and warming local models (Whisper, Kokoro, Silero)…"
  uv run python -c "
from common.config import load_config
from pipeline.stt import make_stt; from pipeline.tts import make_tts; from pipeline.vad import Endpointer
c = load_config()['pipeline']
Endpointer(**c['vad']); make_stt(c['stt']).warmup(); make_tts(c['tts']).warmup()
print('models ready')"
fi
echo "Setup done."
