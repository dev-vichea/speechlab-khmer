"""Local Khmer voice profiles for the existing Text-to-Voice editor."""
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

from ..services.khmer_audio import MAX_BYTES
from ..services.khmer_library import COMPARISON, EMOTIONS, STYLES, TONES, KhmerLibrary, Settings

router = APIRouter(prefix="/api/khmer-library", tags=["Khmer voice library"])


def library(request: Request) -> KhmerLibrary:
    return request.app.state.khmer_library


class Design(BaseModel):
    settings: Settings
    description: str = Field(min_length=1, max_length=320)


class Narration(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    settings: Settings | None = None


@router.get("")
def catalog(lib: KhmerLibrary = Depends(library)):
    return dict(profiles=lib.catalog(), comparison=COMPARISON, styles=list(STYLES),
                emotions=EMOTIONS, tones=TONES)


@router.post("/design", status_code=201)
def design(body: Design, lib: KhmerLibrary = Depends(library)):
    return lib.create(body.settings, design=body.description)


@router.post("/import", status_code=201)
def upload(file: UploadFile = File(...), settings: str = Form(...), permitted: bool = Form(False),
           lib: KhmerLibrary = Depends(library)):
    if not permitted:
        raise HTTPException(400, "Confirm you have permission to clone the recording.")
    try:
        values = Settings.model_validate_json(settings)
    except ValidationError as exc:
        raise HTTPException(422, "Check the name, gender and delivery settings.") from exc
    if file.size and file.size > MAX_BYTES:
        raise HTTPException(413, "This recording exceeds 24 MB.")
    return lib.create(values, data=file.file.read(MAX_BYTES + 1))


@router.get("/{key}/audio/{kind}")
def audio(key: str, kind: Literal["preview", "reference"], lib: KhmerLibrary = Depends(library)):
    p = lib.get(key)
    file = f"{key}.wav" if kind == "reference" else f"preview-{p.revision}.wav"
    path = lib.folder(key) / file
    if not path.is_file():
        raise HTTPException(404, "Recording unavailable.")
    return FileResponse(path, media_type="audio/wav", headers={"Cache-Control": "private, no-cache"})


@router.put("/{key}")
def update(key: str, settings: Settings, lib: KhmerLibrary = Depends(library)):
    return lib.update(key, settings)


@router.delete("/{key}", status_code=204)
def remove(key: str, lib: KhmerLibrary = Depends(library)):
    lib.delete(key)
    return Response(status_code=204)


@router.post("/{key}/generate")
def generate(key: str, body: Narration, lib: KhmerLibrary = Depends(library)):
    p = lib.get(key)
    if body.settings:
        p = p.model_copy(update=body.settings.model_dump())
    return Response(content=lib.render(p, body.text), media_type="audio/wav",
                    headers={"Cache-Control": "no-store", "X-Voice-Id": key})
