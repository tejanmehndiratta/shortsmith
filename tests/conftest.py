import subprocess
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="session")
def video(tmp_path_factory):
    """Six seconds: a face moving left to right, then a hard cut to a pattern without a face."""
    out = tmp_path_factory.mktemp("v") / "in.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=0x33506b:s=1280x720:r=30:d=3",
                    "-loop", "1", "-t", "3", "-i", str(DATA / "astronaut.png"),
                    "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=3", "-f", "lavfi", "-i", "sine=440:d=6",
                    "-filter_complex", "[0][1]overlay=x='t*256':y=100:shortest=1,setsar=1,format=yuv420p[a];"
                    "[2]setsar=1,format=yuv420p[b];[a][b]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "3:a",
                    "-c:v", "libx264", "-preset", "ultrafast", str(out)], check=True)
    return out


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from shortsmith import app, config, pipeline
    for k, v in {"DATA": tmp_path, "PROJECTS": tmp_path / "projects", "LIBRARY": tmp_path / "library"}.items():
        monkeypatch.setattr(config, k, v)
    monkeypatch.setattr(pipeline, "start", lambda: None)  # no background threads: tests drive the work
    while not pipeline.jobs.empty():
        pipeline.jobs.get()
    with TestClient(app.app, base_url="http://127.0.0.1:8484") as c:
        yield c
