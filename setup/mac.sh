#!/bin/bash
# Fresh Apple Silicon installation. Do not replace an existing virtual environment.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "$(uname -s)-$(uname -m)" == Darwin-arm64 ]] || { echo "Use a native Apple Silicon terminal."; exit 1; }
for tool in uv npm ffmpeg; do
    command -v "$tool" >/dev/null || { echo "Install $tool first. See SETUP.md."; exit 1; }
done
for env in backend/venv backend/venv-nanovllm; do
    if [[ ! -x "$env/bin/python" ]]; then uv venv --python 3.12 "$env"; fi
done
web=backend/venv/bin/python
engine=backend/venv-nanovllm/bin/python
uv pip install --python "$web" -r setup/requirements-web.txt
uv pip install --python "$engine" -r backend/requirements-nanovllm-lite.txt 'voxcpm==2.0.3' torchaudio
"$engine" -c 'from voxcpm import VoxCPM; import torch; assert torch.backends.mps.is_available(), "MPS unavailable"'
touch backend/venv-nanovllm/.nanovllm-ready
(cd frontend && npm ci && npm run build)
"$web" - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download("openbmb/VoxCPM2", local_dir="backend/models/VoxCPM2",
                  revision="7936080b41163874f38610f46f438e2c0757f9fd",
                  max_workers=2)
PY
"$web" setup/prepare_mac.py
echo "Ready. Start with ./speechlab start"
