"""HTTP API and static web app."""
import re
import secrets
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, captions, config, db, pipeline

VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
AUDIO = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
LOCAL = {"127.0.0.1", "localhost", "::1"}


@asynccontextmanager
async def lifespan(_):
    db.connect()
    pipeline.start()
    yield
    pipeline.stop()


app = FastAPI(title="Shortsmith", version=__version__, lifespan=lifespan)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Keep other websites, and other machines without the key, away from this server."""
    host = urlsplit(f"//{request.headers.get('host', '')}").hostname or ""
    key = request.headers.get("x-api-key") or request.cookies.get("shortsmith_key") or ""
    if config.API_KEY:
        open_path = not request.url.path.startswith(("/api", "/media", "/docs", "/openapi"))
        if not open_path and not secrets.compare_digest(key.encode(), config.API_KEY.encode()):
            return JSONResponse({"detail": "Missing or wrong API key."}, 401)
    elif host not in LOCAL:
        return JSONResponse({"detail": "Set SHORTSMITH_API_KEY to use Shortsmith from another address."}, 403)
    origin = request.headers.get("origin")
    if origin and request.method not in ("GET", "HEAD") and urlsplit(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "Cross-site requests are not allowed."}, 403)
    return await call_next(request)


class ClipOptions(BaseModel):
    layout: Literal["auto", "fill", "fit", "square", "game"] = "auto"
    template: Literal["pop", "karaoke", "single", "boxed", "clean", "neon"] = "pop"
    captions: bool = True
    caption_position: Literal["top", "middle", "bottom"] = "bottom"
    show_hook: bool = True
    auto_cut: bool = False
    auto_zoom: bool = False
    transitions: bool = False
    music: str = ""
    music_volume: float = Field(0.12, ge=0, le=1)
    gameplay: str = ""


class ProjectOptions(ClipOptions):
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, gt=0)
    length: Literal["under30", "under60", "under90", "under180"] = "under60"
    count: int = Field(5, ge=1, le=20)
    language: str | None = Field(None, pattern=r"^[a-z]{2,3}$")
    translate_to: str = Field("", max_length=40)
    cta: str = Field("", max_length=80)
    platforms: list[str] = []


class NewProject(BaseModel):
    url: str | None = None
    upload: str | None = None
    title: str = Field("", max_length=200)
    options: ProjectOptions = ProjectOptions()


class Word(BaseModel):
    w: str = Field(max_length=100)
    s: float
    e: float


class ClipEdit(BaseModel):
    start: float | None = Field(None, ge=0)
    end: float | None = None
    title: str | None = Field(None, max_length=200)
    hook: str | None = Field(None, max_length=120)
    cta: str | None = Field(None, max_length=80)
    description: str | None = Field(None, max_length=3000)
    hashtags: list[str] | None = None
    words: list[Word] | None = None
    options: ClipOptions | None = None


class NewPost(BaseModel):
    clip_id: str
    due: float
    platforms: list[str] = []


class Automation(BaseModel):
    url: str
    options: ProjectOptions = ProjectOptions()
    auto_post: bool = False
    min_score: int = Field(70, ge=0, le=100)


class Settings(BaseModel):
    whisper_model: Literal["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"]
    whisper_device: Literal["cpu", "cuda"]
    llm_provider: Literal["ollama", "openai", "off"]
    llm_url: str
    llm_model: str = ""
    publish_webhook: str = ""
    done_webhook: str = ""


def web_url(u, optional=False):
    u = (u or "").strip()
    if not u and optional:
        return ""
    if urlsplit(u).scheme not in ("http", "https") or not urlsplit(u).hostname:
        raise HTTPException(422, "Enter a full http or https link.")
    return u


def need(table, id):
    row = db.get(table, id)
    if not row:
        raise HTTPException(404, "Not found.")
    return row


def check_library(o):
    for kind in ("music", "gameplay"):
        try:
            pipeline.library_file(kind, getattr(o, kind))
        except RuntimeError as e:
            raise HTTPException(422, str(e))


def save_upload(f: UploadFile, dst: Path):
    try:
        with open(dst, "wb") as out:
            shutil.copyfileobj(f.file, out, 1 << 20)
    except OSError as e:
        dst.unlink(missing_ok=True)
        raise HTTPException(507, f"The upload could not be saved: {e}")


@app.get("/api/meta")
def meta():
    return {"version": __version__, "templates": [{"id": k, **{x: v.get(x) for x in ("label", "font", "color", "active", "box", "upper")}}
                                                  for k, v in captions.TEMPLATES.items()]}


@app.post("/api/uploads")
def upload(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in VIDEO:
        raise HTTPException(422, "Upload an MP4, MOV, WebM, MKV or M4V file.")
    folder = config.DATA / "uploads"
    folder.mkdir(exist_ok=True)
    name = uuid.uuid4().hex + ext
    save_upload(file, folder / name)
    return {"upload": name, "title": Path(file.filename).stem}


@app.post("/api/projects", status_code=201)
def create_project(body: NewProject):
    o = body.options
    if o.end is not None and o.end <= (o.start or 0):
        raise HTTPException(422, "The end time must be after the start time.")
    if bool(body.url) == bool(body.upload):
        raise HTTPException(422, "Give either a link or an uploaded file.")
    check_library(o)
    if body.url:
        u = web_url(body.url)
        return pipeline.submit_project(u, body.title or u, o.model_dump())
    path = config.DATA / "uploads" / body.upload
    if not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]+", body.upload) or not path.is_file():
        raise HTTPException(422, "That upload was not found.")
    return pipeline.submit_project("upload", body.title or "Uploaded video", o.model_dump(), str(path))


@app.get("/api/projects")
def projects():
    out = db.query("projects")
    for p in out:
        cs = db.query("clips", "project_id=?", (p["id"],), "idx")
        p["clip_count"] = len(cs)
        p["thumb_url"] = next((pipeline.public_clip(c)["thumb_url"] for c in cs if c["version"]), None)
    return out


@app.get("/api/projects/{id}")
def project(id: str):
    p = need("projects", id)
    p["clips"] = [pipeline.public_clip(c) for c in db.query("clips", "project_id=?", (id,), "idx")]
    return p


@app.post("/api/projects/{id}/retry")
def retry(id: str):
    if need("projects", id)["status"] != "failed":
        raise HTTPException(409, "Only failed projects can be retried.")
    db.update("projects", id, status="queued", stage="Waiting", progress=0, error=None)
    pipeline.jobs.put(("project", id))
    return db.get("projects", id)


@app.delete("/api/projects/{id}", status_code=204)
def delete_project(id: str):
    p = need("projects", id)
    pipeline.remove_project(id)
    if p["source"] == "upload" and not db.query("projects", "src_path=?", (p["src_path"],)):
        try:
            Path(p["src_path"]).unlink(missing_ok=True)
        except OSError:
            pass  # a render still has it open


@app.get("/api/clips/{id}")
def clip(id: str):
    c = pipeline.public_clip(need("clips", id))
    c["source_duration"] = need("projects", c["project_id"])["duration"]
    return c


@app.patch("/api/clips/{id}")
def edit_clip(id: str, body: ClipEdit):
    c = need("clips", id)
    p = need("projects", c["project_id"])
    if p["status"] in ("queued", "processing"):
        raise HTTPException(409, "Wait for the project to finish first.")
    v = body.model_dump(exclude_none=True)
    a, b = v.get("start", c["start"]), min(v.get("end", c["end"]), p["duration"])
    if b - a < 1 or b - a > 600:
        raise HTTPException(422, "A clip must last between 1 second and 10 minutes.")
    if body.options:
        check_library(body.options)
    moved = abs(a - c["start"]) > 0.01 or abs(b - c["end"]) > 0.01
    if moved:
        v["start"], v["end"] = a, b
        old = v.get("words", c["words"])
        lo, hi = c["start"], c["end"]
        # Keep corrected captions, and take newly included time from the transcript.
        fresh = pipeline.words_between(pipeline.transcript(p["id"])["words"], a, b)
        mid = lambda w: (w["s"] + w["e"]) / 2
        v["words"] = sorted([w for w in old if a <= mid(w) <= b]
                            + [w for w in fresh if not lo - 0.05 <= mid(w) <= hi + 0.05], key=lambda w: w["s"])
    db.update("clips", id, **v)
    if moved or {"hook", "cta", "words", "options"} & v.keys():
        pipeline.submit_clip(id)
    return pipeline.public_clip(db.get("clips", id))


@app.get("/api/posts")
def posts():
    out = db.query("posts", order="due")
    for p in out:
        c = db.get("clips", p["clip_id"])
        p["title"], p["project_id"] = c["title"], c["project_id"]
    return out


@app.post("/api/posts", status_code=201)
def new_post(body: NewPost):
    if need("clips", body.clip_id)["status"] != "ready":
        raise HTTPException(409, "Wait until the clip has rendered.")
    return db.insert("posts", clip_id=body.clip_id, due=body.due, platforms=body.platforms, status="scheduled")


@app.delete("/api/posts/{id}", status_code=204)
def delete_post(id: str):
    need("posts", id)
    db.delete("posts", "id=?", (id,))


@app.get("/api/automations")
def automations():
    return [{k: v for k, v in a.items() if k != "seen"} for a in db.query("automations")]


@app.post("/api/automations", status_code=201)
def new_automation(body: Automation):
    check_library(body.options)
    db.insert("automations", url=web_url(body.url), options=body.options.model_dump(), enabled=1, seen=None,
              auto_post=int(body.auto_post), min_score=body.min_score)
    return automations()[0]


@app.post("/api/automations/{id}/toggle")
def toggle(id: str):
    a = need("automations", id)
    db.update("automations", id, enabled=0 if a["enabled"] else 1)
    return {"enabled": not a["enabled"]}


@app.delete("/api/automations/{id}", status_code=204)
def delete_automation(id: str):
    need("automations", id)
    db.delete("automations", "id=?", (id,))


@app.get("/api/library")
def library():
    return {k: sorted(f.name for f in (config.LIBRARY / k).iterdir() if f.is_file()) for k in ("music", "gameplay")}


@app.post("/api/library/{kind}", status_code=201)
def add_library(kind: Literal["music", "gameplay"], file: UploadFile = File(...)):
    raw = Path((file.filename or "").replace("\\", "/")).name
    ext = Path(raw).suffix.lower()
    if ext not in (AUDIO if kind == "music" else VIDEO):
        raise HTTPException(422, "That file type is not supported here.")
    name = (re.sub(r"[^\w\- ]+", "", Path(raw).stem).strip()[:80] or "file") + ext
    if (config.LIBRARY / kind / name).exists():
        raise HTTPException(409, "A file with this name is already in the library.")
    save_upload(file, config.LIBRARY / kind / name)
    return {"name": name}


@app.delete("/api/library/{kind}/{name}", status_code=204)
def delete_library(kind: Literal["music", "gameplay"], name: str):
    try:
        pipeline.library_file(kind, name).unlink()
    except RuntimeError:
        raise HTTPException(404, "Not found.")


@app.get("/api/settings")
def get_settings():
    return db.settings()


@app.put("/api/settings")
def put_settings(body: Settings):
    v = body.model_dump()
    v["llm_url"] = web_url(v["llm_url"])
    for k in ("publish_webhook", "done_webhook"):
        v[k] = web_url(v[k], optional=True)
    db.save_settings(v)
    return db.settings()


@app.get("/media/{pid}/{name}")
def media_file(pid: str, name: str, download: bool = False):
    m = re.fullmatch(r"([0-9a-f]{12})-\d+\.(mp4|jpg)", name)
    c = m and db.get("clips", m[1])
    path = config.PROJECTS / pid / name
    if not c or c["project_id"] != pid or not path.is_file():
        raise HTTPException(404, "Not found.")
    slug = re.sub(r"[^\w\- ]+", "", c["title"] or "").strip()[:60] or c["id"]
    return FileResponse(path, filename=f"{slug}.{m[2]}" if download else None)


app.mount("/fonts", StaticFiles(directory=config.ASSETS / "fonts"))
app.mount("/", StaticFiles(directory=config.PKG / "static", html=True))
