"""Install only missing starter voices and generate the Mac-specific launchd file."""
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import tempfile
from zipfile import ZipFile


def prepare(root):
    backend = root / "backend"
    voices = backend / "uploads" / "khmer-library"
    voices.mkdir(parents=True, exist_ok=True, mode=0o700)
    with ZipFile(root / "setup" / "khmer-starter-profiles.zip") as bundle:
        for entry in bundle.namelist():
            if not re.fullmatch(r"khmer-library/kmv-[0-9a-f]{16}/profile.json", entry):
                continue
            folder = Path(entry).parent
            key = folder.name
            profile = json.loads(bundle.read(entry))
            if profile["id"] != key or not re.fullmatch(r"[a-f0-9]{12}", profile["revision"]):
                raise ValueError(f"Invalid starter profile {key}")
            if (voices / key).exists():
                continue
            with tempfile.TemporaryDirectory(dir=voices) as temp:
                source = Path(temp) / key
                source.mkdir()
                for name in ("profile.json", key + ".wav", f"preview-{profile['revision']}.wav"):
                    (source / name).write_bytes(bundle.read(str(folder / name)))
                source.rename(voices / key)
            print("Added", profile["name"])

    label = "local.speechlab.khmer"
    plist = root / (label + ".plist")
    log = root / "khmer-tests" / "server.log"
    log.parent.mkdir(exist_ok=True)
    if plist.exists():
        print("Keeping existing", plist)
        return
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("Install FFmpeg first, then rerun this command.")
    env = dict(HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_OFFLINE="1",
               PYTORCH_ENABLE_MPS_FALLBACK="1", VOXCPM_MPS_DTYPE="bfloat16",
               TOKENIZERS_PARALLELISM="false", DEFAULT_ENGINE="nanovllm_km",
               NANOVLLM_BACKEND="reference", VOXCPM_MODEL_PATH=str(backend / "models" / "VoxCPM2"),
               PATH=os.path.dirname(ffmpeg) + ":/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin")
    args = [str(backend / "venv" / "bin" / "python"), "-u", "-m", "backend.cli",
            "--host", "127.0.0.1", "--port", "8880", "--device", "mps"]
    config = dict(Label=label, EnvironmentVariables=env, ProgramArguments=args,
                  KeepAlive=False, RunAtLoad=True, WorkingDirectory=str(root),
                  StandardErrorPath=str(log), StandardOutPath=str(log))
    with plist.open("xb") as f:
        plistlib.dump(config, f)
    print("Created", plist)


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parents[1])
