"""Offline regression checks for isolated, persistent Khmer profiles."""
import io
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from pydantic import ValidationError

from backend.core.exceptions import ModelNotLoaded, TextInvalid, VoiceInvalid, VoiceNotFound
from backend.services.khmer_audio import RATE, clean_reference, finish, wav
from backend.services.khmer_library import COMPARISON, ENGINE, KhmerLibrary, Settings
from backend.services.voices import VoiceRegistry


def tone(seconds=2):
    return .04 * np.sin(2*np.pi*203*np.arange(int(RATE*seconds))/RATE)


class Stub:
    active_engine_name = ENGINE

    def __init__(self):
        self.calls = []

    def synthesize(self, request):
        self.calls.append(request)
        return SimpleNamespace(wav_bytes=wav(tone()))


@pytest.fixture
def store(tmp_path):
    return KhmerLibrary(tmp_path, Stub())


def settings(**kw):
    return Settings(name="Test", gender="male", style="Comedy", **kw)


def test_reference_trims_edges_and_long_gaps_and_levels():
    gap = np.zeros(RATE)
    raw = wav(np.concatenate([gap, tone(), gap, tone(), gap]))
    clean, rate = sf.read(io.BytesIO(clean_reference(raw)))
    assert rate == RATE and clean.ndim == 1
    assert 4 < len(clean)/rate < 4.8
    assert .08 < np.sqrt(np.mean(clean**2)) < .11
    assert abs(clean).max() < .85
    assert sf.info(io.BytesIO(clean_reference(wav(tone(18))))).duration <= 15


@pytest.mark.parametrize("data", [b"", b"invalid", wav(np.zeros(RATE*2)), wav(tone(.4))])
def test_reject_bad_recordings(store, data):
    with pytest.raises(VoiceInvalid):
        store.create(settings(), data=data)
    assert not store.catalog() and not store.synth.calls


def test_speed_and_pause():
    a, rate = sf.read(io.BytesIO(finish([wav(tone()), wav(tone())], 1.25, 450)))
    assert len(a)/rate == pytest.approx(3.65, abs=.05)
    assert not a[int(rate*1.65):int(rate*1.99)].any()


def test_design_once_clone_each_script_and_reopen(store, tmp_path):
    p = store.create(settings(), design="Gravelly and playful", seed=16)
    assert p.origin == "Designed"
    reg = VoiceRegistry(tmp_path / "builtin", tmp_path)
    assert reg.get(p.id).is_file()
    store.render(p, "សួស្តី។")
    assert [c.speakers[0].voice_mode for c in store.synth.calls] == ["design","clone","clone"]
    assert store.synth.calls[1].text == COMPARISON
    assert all(c.seed == 16 and c.speakers[0].voice_id == p.id for c in store.synth.calls[1:])
    assert KhmerLibrary(tmp_path, Stub()).catalog() == [p]
    store.delete(p.id)
    with pytest.raises(VoiceNotFound):
        reg.get(p.id)
    with pytest.raises(VoiceNotFound):
        store.delete("../voices")


def test_update_reuses_anchor_and_rolls_back(store):
    p = store.create(settings(), data=wav(tone()))
    ref = store.folder(p.id) / (p.id + ".wav")
    original = ref.read_bytes()
    q = store.update(p.id, settings(speed=1.2, emotion="Joyful", tone="Warm", pause_ms=300))
    assert q.revision != p.revision and ref.read_bytes() == original
    assert len(store.synth.calls) == 3
    assert "joyful emotion, warm tone" in store.synth.calls[-1].speakers[0].instruct
    store.synth.active_engine_name = "other"
    with pytest.raises(ModelNotLoaded):
        store.update(p.id, settings())
    assert store.get(p.id) == q
    with pytest.raises(ModelNotLoaded):
        store.create(settings(), data=wav(tone()))
    assert len(list(store.root.iterdir())) == 1
    with pytest.raises(TextInvalid):
        store.render(q, " ")
    with pytest.raises(TextInvalid):
        store.render(q, "តេស្ត។"*51)
    with pytest.raises(ValidationError):
        settings(speed=2)


@pytest.mark.parametrize("suffix", ["wav", "flac", "mp3", "ogg", "m4a"])
def test_import_supported_formats(tmp_path, suffix):
    import subprocess
    path = tmp_path / ("voice." + suffix)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", "pipe:0", str(path)],
                   input=wav(tone()), check=True)
    clip = sf.info(io.BytesIO(clean_reference(path.read_bytes())))
    assert clip.samplerate == RATE and clip.channels == 1
    assert 1.8 < clip.duration < 2.2


def test_api_permission_and_paths_are_scoped_to_library(store):
    from fastapi import HTTPException
    from backend.api import khmer_library as api
    f = SimpleNamespace(file=io.BytesIO(wav(tone())), size=RATE*4)
    with pytest.raises(HTTPException) as e:
        api.upload(f, settings().model_dump_json(), False, store)
    assert e.value.status_code == 400 and not store.synth.calls
    p = api.upload(f, settings().model_dump_json(), True, store)
    assert api.catalog(store)["profiles"] == [p]
    assert api.audio(p.id, "preview", store).path.is_file()
    with pytest.raises(VoiceNotFound):
        api.audio("../voices", "reference", store)
    r = api.generate(p.id, api.Narration(text="ខ្ញុំស្រឡាញ់កម្ពុជា។", settings=settings(speed=1.2)), store)
    assert r.headers["X-Voice-Id"] == p.id and r.body.startswith(b"RIFF")
    assert store.get(p.id).speed == 1
    assert api.remove(p.id, store).status_code == 204


def test_malformed_profile_does_not_hide_valid_voices(store):
    p = store.create(settings(), data=wav(tone()))
    broken = store.root / "kmv-0000000000000000"
    broken.mkdir()
    (broken / "profile.json").write_text("broken")
    assert store.catalog() == [p]
