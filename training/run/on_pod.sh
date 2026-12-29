#!/bin/bash
# Prepares a new GPU machine. Checkpoints go to /workspace (the network disk), everything else to /data, which is lost with the machine.
#   on_pod.sh tools     training tools, the start checkpoint, the corrected scripts
#   on_pod.sh voices    Qwen3-TTS
#   on_pod.sh noise     MUSAN, about 11 GB
# The code comes from the user's computer: tar c training/run training/runs training/sentences/spoken.txt | ssh ... 'mkdir -p /data/code && tar x -C /data/code'
set -euo pipefail
export UV_LINK_MODE=copy UV_BREAK_SYSTEM_PACKAGES=1      # Ubuntu protects its Python: this machine is only for us
REVISION=$(sed -n 's/^REVISION = "\(.*\)"/\1/p' /data/code/training/run/trainer.py)
command -v uv > /dev/null || python -m pip install -q uv       # the only use of pip: uv does the rest
case "${1:-}" in
tools)
    uv pip install --system -q "k2==1.24.4.dev20261124+cuda12.8.torch2.8.0" --find-links https://k2-fsa.github.io/k2/cuda.html
    uv pip install --system -q numpy safetensors sentencepiece soundfile lhotse tensorboard kaldialign huggingface_hub
    [ -d /data/icefall ] || git clone -q --depth 1 https://github.com/k2-fsa/icefall.git /data/icefall
    git -C /data/icefall rev-parse HEAD > /workspace/icefall-commit.txt
    uv pip install --system -q --no-deps -e /data/icefall
    python - "$REVISION" <<'PY'
import shutil, sys
from pathlib import Path
from huggingface_hub import snapshot_download
snapshot_download("TelegramMessenger/TinyASR", revision=sys.argv[1], allow_patterns=["train/*", "checkpoints/float32/fr-de/*"], local_dir="/data/published")
start = Path("/data/start")
if not start.exists():
    shutil.copytree("/data/published/checkpoints/float32/fr-de", start)
    (start / "tokenizer/tok_fr_from_frde").rename(start / "tokenizer/fr")      # the name that the trainer expects
PY
    [ -d /data/scripts ] || python /data/code/training/run/trainer.py /data/published/train /data/scripts
    python -c "import torch, k2, lhotse, icefall; assert torch.cuda.is_available(); print('Ready:', torch.__version__, torch.cuda.get_device_name())" ;;
voices)
    uv pip install --system -q qwen-tts==0.1.1 soxr
    python -c "import torch, qwen_tts; assert torch.cuda.is_available(); print('Ready')" ;;
noise)
    [ -d /data/musan ] || curl -sSfL --retry 3 https://www.openslr.org/resources/17/musan.tar.gz | tar xz -C /data
    du -sh /data/musan ;;
*) sed -n '2,6p' "$0"; exit 1 ;;
esac
