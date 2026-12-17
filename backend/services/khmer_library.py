"""Persistent Khmer identities. Only the initial anchor uses design mode."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import threading
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..core.exceptions import ModelNotLoaded, TextInvalid, VoiceInvalid, VoiceNotFound
from .khmer_audio import clean_reference, finish
from .synth_progress import synth_progress
from .synthesize import Speaker, SynthRequest, SynthService

COMPARISON = "ព្រះអាទិត្យរះលើទន្លេ។ ទូកតូចមួយកំពុងឆ្ពោះទៅកាន់ភូមិ។"
ANCHOR = "នៅពេលព្រឹក ខ្ញុំចូលចិត្តដើរតាមផ្លូវតូចមួយ ហើយស្តាប់សំឡេងបក្សីនៅលើដើមឈើ។"
STYLES = {
    "Storytelling": "intimate storytelling, expressive phrasing, gentle suspense",
    "Energetic narration": "upbeat lively narration, crisp emphasis and brisk rhythm",
    "Documentary": "measured documentary narration with deliberate phrasing",
    "Comedy": "playful delivery with dry comic timing and lively inflection",
    "Educational": "patient teaching voice, clear articulation and even phrasing",
    "Conversational": "casual natural conversation, relaxed phrasing",
}
EMOTIONS = ["Natural", "Joyful", "Calm", "Curious", "Excited", "Serious", "Tender", "Sad"]
TONES = ["Natural", "Warm", "Bright", "Deep", "Soft", "Crisp", "Authoritative"]
ENGINE = "nanovllm_km"


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=48)
    gender: Literal["male", "female", "other"]
    style: Literal["Storytelling", "Energetic narration", "Documentary", "Comedy", "Educational", "Conversational"]
    emotion: Literal["Natural", "Joyful", "Calm", "Curious", "Excited", "Serious", "Tender", "Sad"] = "Natural"
    tone: Literal["Natural", "Warm", "Bright", "Deep", "Soft", "Crisp", "Authoritative"] = "Natural"
    speed: float = Field(1, ge=0.75, le=1.35)
    pause_ms: int = Field(0, ge=0, le=1500)

    def direction(self) -> str:
        cues = [STYLES[self.style]]
        if self.emotion != "Natural":
            cues.append(self.emotion.lower() + " emotion")
        if self.tone != "Natural":
            cues.append(self.tone.lower() + " tone")
        return ", ".join(cues)


class Profile(Settings):
    id: str = Field(pattern=r"^kmv-[0-9a-f]{16}$")
    origin: Literal["Designed", "Imported"]
    seed: int = Field(ge=0, le=2147483647)
    design: str = ""
    revision: str = Field(pattern=r"^[0-9a-f]{12}$")


def atomic_write(path: Path, data: bytes):
    temp = path.with_suffix("." + secrets.token_hex(6) + ".tmp")
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class KhmerLibrary:
    def __init__(self, uploads: Path, synth: SynthService):
        self.root = Path(uploads) / "khmer-library"
        self.root.mkdir(parents=True, exist_ok=True)
        self.synth = synth
        self.lock = threading.RLock()

    def folder(self, key: str) -> Path:
        if not re.fullmatch(r"kmv-[0-9a-f]{16}", key):
            raise VoiceNotFound("Unknown Khmer voice.")
        return self.root / key

    def get(self, key: str) -> Profile:
        path = self.folder(key) / "profile.json"
        if not path.is_file():
            raise VoiceNotFound("Voice not found. Refresh the library.")
        p = Profile.model_validate_json(path.read_bytes())
        if p.id != key:
            raise VoiceInvalid("Profile folder and ID disagree.")
        return p

    def catalog(self):
        profiles = []
        for f in self.root.glob("kmv-*/profile.json"):
            try:
                profiles.append(self.get(f.parent.name))
            except (VoiceNotFound, VoiceInvalid, ValueError, OSError):
                continue
        return sorted(profiles, key=lambda p: (list(STYLES).index(p.style), p.name.casefold()))

    @contextmanager
    def job(self, text: str):
        with self.lock:
            if self.synth.active_engine_name != ENGINE:
                raise ModelNotLoaded("Switch to VoxCPM2 · Khmer before generating.")
            synth_progress.begin(ENGINE, text)
            try:
                yield
            finally:
                synth_progress.finish()

    def _say(self, text: str, seed: int, instruction: str, key: str = "") -> bytes:
        req = SynthRequest(text=text, speakers=[Speaker("Voice", key, "clone" if key else "design", instruction)],
                           engine=ENGINE, language_id="km", cfg_scale=2.0, inference_steps=10, seed=seed)
        return self.synth.synthesize(req).wav_bytes

    def render(self, p: Profile, text: str) -> bytes:
        text = text.strip()
        if not text or len(text) > 5000:
            raise TextInvalid("Enter between 1 and 5,000 characters.")
        pieces = [text]
        if p.pause_ms:
            pieces = [s.strip() for s in re.split(r"(?<=[។៕!?])\s*|\n+", text) if s.strip()]
            if len(pieces) > 50:
                raise TextInvalid("Use at most 50 sentences per take when adding pauses.")
        with self.job(text):
            clips = [self._say(s, p.seed, p.direction(), p.id) for s in pieces]
            return finish(clips, p.speed, p.pause_ms)

    def _publish(self, profile: Profile) -> Profile:
        directory = self.folder(profile.id)
        preview = self.render(profile, COMPARISON)
        revision = hashlib.sha256(preview).hexdigest()[:12]
        profile = profile.model_copy(update={"revision": revision})
        atomic_write(directory / f"preview-{revision}.wav", preview)
        atomic_write(directory / "profile.json", profile.model_dump_json(indent=2).encode())
        for f in directory.glob("preview-*.wav"):
            if f.name != f"preview-{revision}.wav":
                f.unlink(missing_ok=True)
        return profile

    def create(self, settings: Settings, *, data: bytes | None = None, design: str = "",
               seed: int | None = None, generated: bool = False) -> Profile:
        seed = secrets.randbelow(2**30) if seed is None else seed
        key = "kmv-" + secrets.token_hex(8)
        if data is None:
            if not design.strip() or len(design) > 320:
                raise VoiceInvalid("Describe the original voice in 1–320 characters.")
            with self.job(ANCHOR):
                data = self._say(ANCHOR, seed, f"{settings.gender} adult Khmer voice, {design}, {settings.direction()}")
            generated = True
        clean = clean_reference(data)
        p = Profile(**settings.model_dump(), id=key, origin="Designed" if generated else "Imported",
                    design=design, seed=seed, revision="000000000000")
        directory = self.folder(key)
        with self.lock:
            directory.mkdir()
            try:
                atomic_write(directory / f"{key}.wav", clean)
                return self._publish(p)
            except Exception:
                shutil.rmtree(directory, ignore_errors=True)
                raise

    def update(self, key: str, settings: Settings) -> Profile:
        with self.lock:
            old = self.get(key)
            new = old.model_copy(update=settings.model_dump())
            if old.direction() == new.direction() and old.speed == new.speed and old.pause_ms == new.pause_ms:
                atomic_write(self.folder(key) / "profile.json", new.model_dump_json(indent=2).encode())
                return new
            return self._publish(new)

    def delete(self, key: str):
        with self.lock:
            self.get(key)
            shutil.rmtree(self.folder(key))
