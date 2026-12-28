"""Background work: one render queue, plus a timer for scheduled posts and channel automations."""
import json
import logging
import queue
import shutil
import threading
import time

import httpx

from . import config, curate, db, llm, media, render, transcribe

log = logging.getLogger("shortsmith")
jobs: queue.Queue = queue.Queue()
_stop = threading.Event()


class Cancelled(Exception):
    pass


def folder(pid):
    return config.PROJECTS / pid


def clip_file(clip):
    return folder(clip["project_id"]) / f"{clip['id']}-{clip['version']}.mp4"


def library_file(kind, name):
    """Resolve a library entry by plain file name only."""
    if not name:
        return None
    p = config.LIBRARY / kind / name
    if p.parent != config.LIBRARY / kind or not p.is_file():
        raise media.MediaError(f"{name} is not in the {kind} library.")
    return p


def submit_project(source, title, options, src_path=None, automation_id=None):
    p = db.insert("projects", source=source, title=title, status="queued", stage="Waiting", progress=0,
                  options=options, src_path=src_path, automation_id=automation_id)
    jobs.put(("project", p["id"]))
    return p


def submit_clip(cid):
    db.update("clips", cid, status="queued", error=None)
    jobs.put(("clip", cid))


def _stage(pid, name, lo, hi):
    if not db.get("projects", pid):
        raise Cancelled
    db.update("projects", pid, stage=name, progress=lo)
    last = [0.0]

    def tick(f):
        if time.time() - last[0] > 0.7:
            last[0] = time.time()
            if not db.get("projects", pid):
                raise Cancelled
            db.update("projects", pid, progress=round(lo + (hi - lo) * f, 1))
    return tick


def transcript(pid):
    f = folder(pid) / "transcript.json"
    return json.loads(f.read_text("utf8")) if f.exists() else {"language": None, "words": []}


def words_between(words, a, b):
    return [w for w in words if a - 0.05 <= (w["s"] + w["e"]) / 2 <= b + 0.05]


def run_project(pid):
    p = db.get("projects", pid)
    if not p:
        return
    o, st, d = p["options"], db.settings(), folder(pid)
    d.mkdir(parents=True, exist_ok=True)
    # A restart can interrupt a project half way, so begin again from a clean slate.
    db.delete("clips", "project_id=?", (pid,))
    db.update("projects", pid, status="processing", error=None)
    src = p["src_path"]
    if not src:
        tick = _stage(pid, "Downloading", 0, 20)
        path, title = media.download(p["source"], d, tick)
        src = str(path)
        db.update("projects", pid, src_path=src, title=title)
    info = media.probe(src)
    if not info["width"]:
        raise media.MediaError("This file has no video track.")
    start = max(0, float(o.get("start") or 0))
    end = min(float(o.get("end") or info["duration"]), info["duration"])
    if end - start < 3:
        raise media.MediaError("The selected range is shorter than three seconds.")
    db.update("projects", pid, duration=info["duration"])

    tick = _stage(pid, "Transcribing", 20, 45)
    lang, words = None, []
    if info["audio"]:
        wav = d / "audio.wav"
        media.extract_audio(src, wav, start, end - start)
        lang, words = transcribe.transcribe(wav, st["whisper_model"], st["whisper_device"], o.get("language"),
                                            start, end - start, tick)
        wav.unlink(missing_ok=True)
    (d / "transcript.json").write_text(json.dumps({"language": lang, "words": words}), "utf8")
    if not words:
        raise media.MediaError("No speech was found, and moments are chosen from what is said.")

    tick = _stage(pid, "Finding the best moments", 45, 60)
    found, warning = curate.curate(words, o.get("length", "under60"), int(o.get("count", 5)), st, tick)
    clips = []
    for n, c in enumerate(found):
        cw = words_between(words, c["start"], c["end"])
        if o.get("translate_to"):
            _stage(pid, f"Translating captions {n + 1}/{len(found)}", 60, 60)
            try:
                cw = curate.translate(cw, o["translate_to"], st)
            except (llm.LLMUnavailable, KeyError, TypeError) as e:
                warning = f"Captions were left untranslated. {e}"
        clips.append(db.insert(
            "clips", project_id=pid, idx=n, start=max(start, c["start"] - 0.15), end=min(end, c["end"] + 0.35),
            title=c["title"], hook=c["hook"], cta=o.get("cta") or "", description=c["description"],
            hashtags=c["hashtags"], score=c["score"], reason=c["reason"], words=cw, status="queued", version=0,
            options={k: v for k, v in o.items() if k in CLIP_OPTIONS}))
    failed = 0
    for n, c in enumerate(clips):
        a, b = 60 + 40 * n / len(clips), 60 + 40 * (n + 1) / len(clips)
        failed += not run_clip(c["id"], _stage(pid, f"Rendering clip {n + 1} of {len(clips)}", a, b))
    if failed == len(clips):
        raise media.MediaError("None of the clips could be rendered. Open a clip to see why.")
    db.update("projects", pid, status="completed", stage="Done", progress=100, error=warning)
    _auto_post(p, clips)
    _notify(st["done_webhook"], {"event": "project.completed", "project_id": pid,
                                 "clips": [public_clip(c) for c in db.query("clips", "project_id=?", (pid,), "idx")]})


CLIP_OPTIONS = {"layout", "template", "captions", "caption_position", "show_hook", "auto_cut", "auto_zoom",
                "transitions", "music", "music_volume", "gameplay"}


def run_clip(cid, on_progress=lambda f: None):
    c = db.get("clips", cid)
    p = c and db.get("projects", c["project_id"])
    if not p:
        return False
    db.update("clips", cid, status="rendering", error=None)
    try:
        o, old, version = c["options"], clip_file(c), c["version"] + 1
        new = clip_file({**c, "version": version})
        cut_words = words_between(transcript(p["id"])["words"], c["start"], c["end"])
        done = render.render(p["src_path"], {**c, "cut_words": cut_words}, o, new,
                             library_file("music", o.get("music")), library_file("gameplay", o.get("gameplay")),
                             on_progress, lambda: db.get("clips", cid) is None)
        if done is None:
            raise Cancelled
        media.thumbnail(new, new.with_suffix(".jpg"))
        # The clip may have been edited again while it was rendering; that edit has its own queued job.
        status = "queued" if db.get("clips", cid)["status"] == "queued" else "ready"
        db.update("clips", cid, status=status, version=version, length=done)
        for f in (old, old.with_suffix(".jpg")):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass  # still being played on Windows; removed along with the project
        return True
    except Cancelled:
        raise
    except Exception as e:
        log.exception("clip %s", cid)
        db.update("clips", cid, status="failed", error=str(e)[:1000])
        return False


def public_clip(c):
    c = dict(c)
    ready = c["version"] > 0
    c["video_url"] = f"/media/{c['project_id']}/{c['id']}-{c['version']}.mp4" if ready else None
    c["thumb_url"] = f"/media/{c['project_id']}/{c['id']}-{c['version']}.jpg" if ready else None
    return c


def remove_project(pid):
    ids = [c["id"] for c in db.query("clips", "project_id=?", (pid,))]
    for i in ids:
        db.delete("posts", "clip_id=?", (i,))
    db.delete("clips", "project_id=?", (pid,))
    db.delete("projects", "id=?", (pid,))
    shutil.rmtree(folder(pid), ignore_errors=True)


def _worker():
    while not _stop.is_set():
        try:
            kind, id = jobs.get(timeout=0.5)
        except queue.Empty:
            continue
        try:
            run_project(id) if kind == "project" else run_clip(id)
        except Cancelled:
            pid = id if kind == "project" else None
            if pid and not db.get("projects", pid):
                shutil.rmtree(folder(pid), ignore_errors=True)
        except Exception as e:
            log.exception("%s %s", kind, id)
            if kind == "project":
                db.update("projects", id, status="failed", error=str(e)[:1000])


# ---- scheduled posts and automations -------------------------------------------------------

def _notify(url, payload):
    if not url:
        return
    try:
        httpx.post(url, json=payload, timeout=20).raise_for_status()
    except httpx.HTTPError as e:
        log.warning("webhook failed: %s", e)


def _auto_post(project, clips):
    a = project["automation_id"] and db.get("automations", project["automation_id"])
    if not a or not a["auto_post"]:
        return
    good = [c for c in clips if c["score"] >= a["min_score"] and db.get("clips", c["id"])["status"] == "ready"]
    for n, c in enumerate(good):
        db.insert("posts", clip_id=c["id"], due=time.time() + 600 + n * 4 * 3600, status="scheduled",
                  platforms=project["options"].get("platforms") or [])


def publish_due(now=None):
    """Hand due clips to the user's publishing webhook. Each post is attempted once."""
    for post in db.query("posts", "status='scheduled' AND due<=?", (now or time.time(),), "due"):
        c, url = db.get("clips", post["clip_id"]), db.settings()["publish_webhook"]
        try:
            if not url:
                raise RuntimeError("No publishing webhook is set. Add one in Settings.")
            if not c or c["status"] != "ready":
                raise RuntimeError("The clip was not ready at its scheduled time.")
            db.update("posts", post["id"], status="sending")
            with open(clip_file(c), "rb") as f:
                r = httpx.post(url, timeout=300, files={"video": (f"{c['id']}.mp4", f, "video/mp4")}, data={
                    "event": "post.due", "post_id": post["id"], "title": c["title"], "description": c["description"],
                    "hashtags": " ".join("#" + h for h in c["hashtags"] or []),
                    "platforms": ",".join(post["platforms"] or [])})
            r.raise_for_status()
            db.update("posts", post["id"], status="sent", error=None)
        except Exception as e:
            db.update("posts", post["id"], status="failed", error=str(e)[:500])


def check_automation(a):
    """Create a project for each upload not seen before. The first check only records what exists."""
    try:
        found = media.list_uploads(a["url"])
        seen = a["seen"]
        if seen is not None:
            for vid, url, title in reversed([x for x in found if x[0] not in set(seen)]):
                submit_project(url, title, a["options"], automation_id=a["id"])
        ids = [x[0] for x in found]
        db.update("automations", a["id"], seen=list(dict.fromkeys(ids + (seen or [])))[:500],
                  last_check=time.time(), error=None)
    except Exception as e:
        db.update("automations", a["id"], last_check=time.time(), error=str(e)[:500])


def _timer():
    while not _stop.wait(10):
        try:
            publish_due()
            for a in db.query("automations", "enabled=1 AND (last_check IS NULL OR last_check<?)", (time.time() - 1800,)):
                check_automation(a)
        except Exception:
            log.exception("timer")


def start():
    _stop.clear()
    # Pick up whatever a previous run left unfinished. A post caught mid-send may have gone out, so it is not resent.
    for post in db.query("posts", "status='sending'"):
        db.update("posts", post["id"], status="failed", error="Interrupted while sending. Check before you retry.")
    for p in db.query("projects", "status IN ('queued','processing')", order="created"):
        jobs.put(("project", p["id"]))
    for c in db.query("clips", "status IN ('queued','rendering') AND project_id IN "
                               "(SELECT id FROM projects WHERE status='completed')"):
        jobs.put(("clip", c["id"]))
    for t in (_worker, _timer):
        threading.Thread(target=t, daemon=True).start()


def stop():
    _stop.set()
