import json
import time

from shortsmith import config, db, media, pipeline
from test_core import W


def make_project(client, video, monkeypatch, **options):
    words = W("Nobody tells you the biggest secret. It is why this works every time.", 0.3)
    monkeypatch.setattr(pipeline.transcribe, "transcribe", lambda *a: ("en", words))
    with open(video, "rb") as f:
        up = client.post("/api/uploads", files={"file": ("my video.mp4", f)}).json()
    db.save_settings({"llm_provider": "off"})
    r = client.post("/api/projects", json={**up, "options": {"length": "under30", "count": 1, **options}})
    assert r.status_code == 201, r.text
    pipeline.run_project(r.json()["id"])
    return client.get("/api/projects/" + r.json()["id"]).json()


def test_upload_to_clip_edit_and_delete(client, video, monkeypatch):
    p = make_project(client, video, monkeypatch)
    assert p["status"] == "completed", p
    c = p["clips"][0]
    assert client.get(c["video_url"]).headers["content-type"] == "video/mp4"
    assert client.get(c["thumb_url"]).status_code == 200
    r = client.patch("/api/clips/" + c["id"], json={"title": "Only text"})
    assert r.json()["status"] == "ready"  # titles do not need a new render
    r = client.patch("/api/clips/" + c["id"], json={"hook": "New", "end": 3})
    assert r.json()["status"] == "queued" and all(w["s"] < 3 for w in r.json()["words"])
    pipeline.run_clip(c["id"])
    c = client.get("/api/clips/" + c["id"]).json()
    assert c["version"] == 2 and c["status"] == "ready"
    assert client.patch("/api/clips/" + c["id"], json={"start": 5, "end": 5.2}).status_code == 422
    assert client.delete("/api/projects/" + p["id"]).status_code == 204
    assert not (config.PROJECTS / p["id"]).exists() and not list((config.DATA / "uploads").iterdir())


def test_publishing_sends_each_post_once(client, video, monkeypatch):
    c = make_project(client, video, monkeypatch)["clips"][0]
    sent = []

    class OK:
        def raise_for_status(self): return self
    monkeypatch.setattr(pipeline.httpx, "post", lambda url, **k: sent.append((url, k["data"])) or OK())
    body = {"clip_id": c["id"], "due": time.time() - 1, "platforms": ["TikTok"]}
    client.post("/api/posts", json=body)
    pipeline.publish_due()
    assert client.get("/api/posts").json()[0]["status"] == "failed"  # no webhook is set yet
    db.save_settings({"publish_webhook": "http://example.test/hook"})
    client.post("/api/posts", json=body)
    pipeline.publish_due()
    pipeline.publish_due()
    assert len(sent) == 1 and sent[0][1]["platforms"] == "TikTok"


def test_automation_skips_the_back_catalogue(client, monkeypatch):
    ups = [("a", "https://x.test/a", "A")]
    monkeypatch.setattr(media, "list_uploads", lambda u: ups)
    a = client.post("/api/automations", json={"url": "https://x.test/@me"}).json()
    pipeline.check_automation(db.get("automations", a["id"]))
    assert client.get("/api/projects").json() == []
    ups.insert(0, ("b", "https://x.test/b", "B"))
    for _ in range(2):
        pipeline.check_automation(db.get("automations", a["id"]))
    assert [p["title"] for p in client.get("/api/projects").json()] == ["B"]


def test_rejects_bad_input_and_foreign_callers(client, monkeypatch):
    post = lambda b, **k: client.post("/api/projects", json=b, **k).status_code
    assert post({"url": "file:///etc/passwd"}) == 422
    assert post({"upload": "../shortsmith.db"}) == 422
    assert post({}) == 422
    assert post({"url": "https://x.test/v", "options": {"music": "../../shortsmith.db"}}) == 422
    assert post({"url": "https://x.test/v", "options": {"start": 9, "end": 3}}) == 422
    assert post({"url": "https://x.test/v"}, headers={"Origin": "https://evil.test"}) == 403
    assert client.get("/api/projects", headers={"Host": "evil.test"}).status_code == 403
    monkeypatch.setattr(config, "API_KEY", "k")
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"X-API-Key": "k"}).status_code == 200


def test_library_round_trip(client):
    add = lambda: client.post("/api/library/music", files={"file": ("..\\..\\my song!.mp3", b"x")})
    assert add().json()["name"] == "my song.mp3" and add().status_code == 409
    assert client.delete("/api/library/music/my song.mp3").status_code == 204


def test_shared_upload_survives_until_its_last_project_is_deleted(client):
    up = client.post("/api/uploads", files={"file": ("a.mp4", b"x")}).json()
    ids = [client.post("/api/projects", json=up).json()["id"] for _ in range(2)]
    f = config.DATA / "uploads" / up["upload"]
    client.delete("/api/projects/" + ids[0])
    assert f.exists()
    client.delete("/api/projects/" + ids[1])
    assert not f.exists()


def test_transcriber_reads_our_wav(video, tmp_path):
    media.extract_audio(video, tmp_path / "a.wav", 0, 2)
    a = pipeline.transcribe.load_wav(tmp_path / "a.wav")
    assert abs(len(a) - 32000) < 400 and a.dtype == "float32" and 0.05 < abs(a).max() <= 1
