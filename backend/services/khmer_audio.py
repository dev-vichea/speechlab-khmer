"""Small, bounded mono speech processing pipeline. All times are in seconds."""
from __future__ import annotations

import io
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

from ..core.exceptions import VoiceInvalid

RATE = 48000
MAX_BYTES = 24 * 1024 * 1024


def wav(a: np.ndarray, rate: int = RATE) -> bytes:
    dest = io.BytesIO()
    sf.write(dest, a, rate, format="WAV", subtype="PCM_16")
    return dest.getvalue()


def _ffmpeg(data: bytes, filters: str, *, source: bool) -> np.ndarray:
    # M4A often stores its index after the audio. Give FFmpeg a seekable,
    # anonymous local descriptor for imports, with no file or URL protocols.
    protocol = "fd" if source and data[4:8] == b"ftyp" else "pipe"
    args = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
            "-protocol_whitelist", protocol, "-i", protocol + ":", "-vn", "-ac", "1"]
    if source:
        args += ["-t", "61"]
    args += ["-af", filters, "-ar", str(RATE), "-f", "f32le", "pipe:1"]
    try:
        if protocol == "fd":
            with tempfile.TemporaryFile() as stream:
                stream.write(data)
                stream.seek(0)
                result = subprocess.run(args, stdin=stream, capture_output=True, timeout=45, check=True)
        else:
            result = subprocess.run(args, input=data, capture_output=True, timeout=45, check=True)
    except (subprocess.SubprocessError, OSError) as exc:
        raise VoiceInvalid("Audio could not be decoded. Use a clear WAV, MP3, OGG, M4A or FLAC clip.") from exc
    return np.frombuffer(result.stdout, dtype="<f4").copy()


def _frames(a: np.ndarray) -> np.ndarray:
    size = RATE // 100
    padded = np.pad(a, (0, -len(a) % size))
    return np.sqrt(np.mean(padded.reshape(-1, size) ** 2, axis=1))


def level(a: np.ndarray) -> np.ndarray:
    """Match active speech level, keeping at least 1.5 dB peak headroom."""
    if not len(a) or not np.isfinite(a).all() or np.max(np.abs(a)) < 0.0005:
        raise VoiceInvalid("No usable speech detected. Try a louder recording.")
    e = _frames(a)
    active = e[e > e.max() * 0.04]
    rms = np.sqrt(np.mean(active ** 2))
    return a * min(10 ** (-20 / 20) / rms, 10 ** (-1.5 / 20) / np.max(np.abs(a)))


def clean_reference(data: bytes) -> bytes:
    if not data or len(data) > MAX_BYTES:
        raise VoiceInvalid("Choose a non-empty audio file up to 24 MB.")
    # Mild stationary noise reduction. Preserve breaths and stop consonants.
    a = _ffmpeg(data, "afftdn=nr=6:nf=-50:tn=1", source=True)
    if len(a) > RATE * 60 or len(a) < RATE or not np.isfinite(a).all():
        raise VoiceInvalid("Choose a reference between 1 and 60 seconds.")
    a = sosfilt(butter(2, 68, btype="highpass", fs=RATE, output="sos"), a)
    e = _frames(a)
    voiced = np.flatnonzero(e > max(0.0005, e.max() * 0.022))
    if len(voiced) < 45:
        raise VoiceInvalid("Too little audible speech. Choose a clear, single-speaker recording.")
    hop = RATE // 100
    start = max(0, (voiced[0] - 9) * hop)
    end = min(len(a), (voiced[-1] + 14) * hop)
    # Limit only long internal gaps. Use a short fade at every cut.
    chunks = []
    for j in np.flatnonzero(np.diff(voiced) > 70):
        chunks.append(a[start:(voiced[j] + 20) * hop])
        start = (voiced[j + 1] - 18) * hop
    chunks.append(a[start:end])
    for c in chunks:
        n = min(len(c)//2, 240)
        if n:
            c[:n] *= np.linspace(0, 1, n)
            c[-n:] *= np.linspace(1, 0, n)
    a = np.concatenate(chunks)
    if len(a) < RATE:
        raise VoiceInvalid("Keep at least one second of speech after trimming.")
    if len(a) > 15 * RATE:
        # Bound prompt memory. End near a quiet point, not mid-phoneme.
        e = _frames(a)
        cut = (1200 + np.argmin(e[1200:1500])) * hop
        a = a[:cut]
        a[-960:] *= np.linspace(1, 0, 960)
    return wav(level(a))


def finish(parts: list[bytes], speed: float, pause_ms: int) -> bytes:
    """Preserve pitch when changing speed. Add silence only between sentences."""
    clips = []
    for raw in parts:
        if speed != 1:
            a = _ffmpeg(raw, f"atempo={speed:.4f}", source=False)
        else:
            a, sr = sf.read(io.BytesIO(raw), dtype="float32")
            if sr != RATE or a.ndim != 1:
                raise VoiceInvalid("Expected mono 48 kHz VoxCPM2 speech.")
        if clips:
            clips.append(np.zeros(round(RATE * pause_ms / 1000), dtype=np.float32))
        clips.append(a)
    return wav(level(np.concatenate(clips)))
