import subprocess

import cv2
import pytest

from shortsmith import captions, media, reframe, render
from test_core import W

CLIP = {"start": 0, "end": 6, "hook": "A hook title", "cta": "Follow", "words": W("one two three. four five", 0.2)}


def test_tracking_follows_the_face_and_finds_the_cut(video):
    an = reframe.analyse(video, 0, 6, media.probe(video))
    assert len(an["cuts"]) == 2 and abs(an["cuts"][1] - 90) <= 1
    cx, _, has = reframe.camera(an)
    assert has[10] and not has[120]
    assert cx[85] - cx[5] > 0.35  # the face travels about 0.6 of the width; the camera eases behind it


@pytest.mark.parametrize("opts", [
    {"layout": "auto", "auto_zoom": True, "transitions": True}, {"layout": "square", "template": "boxed"},
    {"layout": "game", "template": "karaoke"}, {"layout": "fit", "template": "neon"}, {"layout": "fill", "auto_cut": True}])
def test_render_layouts(video, tmp_path, opts):
    out = tmp_path / "o.mp4"
    total = render.render(video, CLIP, opts, out)
    info = media.probe(out)
    assert (info["width"], info["height"], info["audio"]) == (1080, 1920, True)
    assert abs(info["duration"] - total) < 0.1
    assert total < 3 if opts.get("auto_cut") else abs(total - 6) < 0.1


def test_music_gameplay_and_silent_source(video, tmp_path):
    silent = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-an", "-c:v", "copy", str(silent)], check=True)
    out = tmp_path / "o.mp4"
    render.render(silent, {**CLIP, "end": 3}, {}, out, music=video, gameplay=video)
    assert media.probe(out)["audio"] and abs(media.probe(out)["duration"] - 3) < 0.1


def test_cancel_leaves_no_file(video, tmp_path):
    out = tmp_path / "o.mp4"
    assert render.render(video, CLIP, {}, out, cancelled=lambda: True) is None and not out.exists()
