"""Render one vertical clip: decode, compose each frame, then encode with captions and audio."""
import math
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from . import captions, config, media, reframe

FPS, OW, OH = config.FPS, config.OUT_W, config.OUT_H


def keep_intervals(words, start, end, auto_cut, min_pause=0.6, pad=0.12):
    """Frame ranges, relative to the clip start, that survive cutting the pauses."""
    n = max(1, round((end - start) * FPS))
    if not auto_cut:
        return [(0, n)]
    out, a = [], 0
    spoken = sorted((w for w in words if w["e"] > start and w["s"] < end), key=lambda w: w["s"])
    marks = [(w["s"] - start, w["e"] - start) for w in spoken]
    prev = 0.0
    for s, e in marks + [(end - start, end - start)]:
        if s - prev >= min_pause:
            x, y = round((prev + pad) * FPS) if prev else 0, round((s - pad) * FPS)
            if y > x:
                if x > a:
                    out.append((a, x))
                a = y
        prev = max(prev, e)
    if n > a:
        out.append((a, n))
    # A tail that only holds the padding before the clip's end is not worth a jump cut.
    out = [r for i, r in enumerate(out) if r[1] - r[0] >= 6 or len(out) == 1]
    return out or [(0, n)]


def remap(words, start, intervals):
    """Move source-time words onto the output timeline and drop the ones that were cut."""
    out, base = [], 0
    for a, b in intervals:
        lo, hi = start + a / FPS, start + b / FPS
        for w in words:
            if lo <= (w["s"] + w["e"]) / 2 < hi:
                s, e = max(w["s"], lo) - lo + base / FPS, min(w["e"], hi) - lo + base / FPS
                out.append({"w": w["w"], "s": s, "e": max(e, s + 0.04)})
        base += b - a
    return sorted(out, key=lambda w: w["s"])


def crop(frame, cx, cy, tw, th, zoom=1.0):
    """Largest tw:th window around a point, resized to exactly tw x th."""
    h, w = frame.shape[:2]
    ch, cw = h / zoom, h / zoom * tw / th
    if cw > w / zoom:
        cw, ch = w / zoom, w / zoom * th / tw
    x = int(round(min(max(cx * w - cw / 2, 0), w - cw)))
    y = int(round(min(max(cy * h - ch / 2, 0), h - ch)))
    part = frame[y:y + max(2, int(ch)), x:x + max(2, int(cw))]
    return cv2.resize(part, (tw, th), interpolation=cv2.INTER_LINEAR if part.shape[0] < th else cv2.INTER_AREA)


def fit(frame, tw, th):
    """Whole picture over a blurred, darkened copy of itself."""
    bg = cv2.GaussianBlur(crop(frame, 0.5, 0.5, tw // 10, th // 10), (0, 0), 5)
    out = cv2.resize((bg * 0.55).astype(np.uint8), (tw, th), interpolation=cv2.INTER_LINEAR)
    h, w = frame.shape[:2]
    k = min(tw / w, th / h)
    fw, fh = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    x, y = (tw - fw) // 2, (th - fh) // 2
    out[y:y + fh, x:x + fw] = cv2.resize(frame, (fw, fh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    return out


def _zoom_curve(words, n):
    """Punch in on every other sentence, easing over about a third of a second."""
    target, z, on = np.ones(n), 1.0, False
    for i, w in enumerate(words):
        if i and words[i - 1]["w"][-1:] in ".!?":
            on = not on
        a = min(n, int(w["s"] * FPS))
        target[a:] = 1.14 if on else 1.0
    out = np.empty(n)
    for i in range(n):
        z += (target[i] - z) * 0.22
        out[i] = z
    return out


def _loop(path, w, h):
    """Endless frames of an overlay video, from a random point."""
    dur = media.probe(path)["duration"]
    at = random.uniform(0, max(0, dur - 60))
    while True:
        got = False
        for f in reframe.frames(path, at, 36000, w, h):
            got = True
            yield f
        if not got and at == 0:
            raise media.MediaError("The gameplay video could not be read.")
        at = 0


def _audio_graph(intervals, has_audio, total, music_volume):
    k, parts = len(intervals), []
    if has_audio:
        parts.append(f"[1:a]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,asplit={k}"
                     + "".join(f"[i{j}]" for j in range(k)))
        for j, (a, b) in enumerate(intervals):
            d = (b - a) / FPS
            parts.append(f"[i{j}]atrim={a / FPS:.4f}:{b / FPS:.4f},asetpts=PTS-STARTPTS,apad=whole_dur={d:.4f},"
                         f"atrim=0:{d:.4f},afade=t=in:d=0.01,afade=t=out:st={max(0, d - .01):.4f}:d=0.01[s{j}]")
        parts.append("".join(f"[s{j}]" for j in range(k)) + f"concat=n={k}:v=0:a=1,loudnorm=I=-14:TP=-1.5:LRA=11,"
                     "aresample=48000[voice]")
    else:
        parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{total:.4f}[voice]")
    if music_volume is None:
        parts.append("[voice]anull[a]")
    else:
        parts.append(f"[2:a]aresample=48000,aformat=channel_layouts=stereo,volume={music_volume:.3f},"
                     f"afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[m]")
        parts.append("[voice][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
    return ";".join(parts)


def render(src, clip, opts, out, music=None, gameplay=None, on_progress=lambda f: None, cancelled=lambda: False):
    """`clip` needs start, end, words, hook and cta. Writes an MP4 to `out`."""
    info = media.probe(src)
    if not info["width"]:
        raise media.MediaError("The source has no video track.")
    start, end = clip["start"], min(clip["end"], info["duration"] or clip["end"])
    an = reframe.analyse(src, start, end - start, info)
    if not an["n"]:
        raise media.MediaError("No frames could be read for this time range.")
    end = min(end, start + an["n"] / FPS)
    keep = keep_intervals(clip.get("cut_words") or clip["words"], start, end, opts.get("auto_cut"))
    keep = [(a, min(b, an["n"])) for a, b in keep if a < an["n"]]
    n_out = sum(b - a for a, b in keep)
    total = n_out / FPS
    words = remap(clip["words"], start, keep)

    cx, cy, has_face = reframe.camera(an)
    layout = opts.get("layout", "auto")
    cam = reframe.facecam(an) if layout == "game" else None
    split = bool(gameplay) and layout != "game"
    main_h = 1100 if split else OH
    zoom = _zoom_curve(words, n_out) if opts.get("auto_zoom") else np.ones(n_out)
    cuts = set(an["cuts"][1:]) if opts.get("transitions") else set()
    over = _loop(gameplay, OW, OH - main_h) if split else None

    def compose(f, i, z):
        if layout == "game" and cam:
            top = 700
            # The facecam box is about three face-heights tall, in the shape of the top panel.
            fz = max(1.0, 1 / min(1.0, max(cam[3] * 3, 0.2)))
            return np.vstack([crop(f, cam[0], cam[1] + cam[3] * 0.25, OW, top, fz), crop(f, 0.5, 0.5, OW, OH - top)])
        if layout == "square":
            out_f = fit(f, OW, main_h)
            side = min(OW, main_h)
            y, x = (main_h - side) // 2, (OW - side) // 2
            out_f[y:y + side, x:x + side] = crop(f, cx[i], cy[i], side, side, z)
            return out_f
        if layout == "fit" or (layout in ("auto", "game") and not has_face[i]):
            return fit(f, OW, main_h)
        return crop(f, cx[i], cy[i], OW, main_h, z)

    sh = min(info["height"], 1080) // 2 * 2
    sw = round(info["width"] * sh / info["height"] / 2) * 2
    cap_y = main_h if split else captions.POSITIONS[opts.get("caption_position", "bottom")]
    if layout == "game" and cam:
        cap_y = 700
    out = Path(out)
    with tempfile.TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        shutil.copytree(config.ASSETS / "fonts", tmp / "fonts")
        (tmp / "c.ass").write_text(captions.build(
            words, total, opts.get("template", "pop"), cap_y, opts.get("captions", True),
            clip.get("hook") if opts.get("show_hook", True) else "", clip.get("cta") or ""), encoding="utf8")
        vol = float(opts.get("music_volume", 0.12)) if music else None
        graph = "[0:v]ass=c.ass:fontsdir=fonts,format=yuv420p[v];" + _audio_graph(keep, info["audio"], total, vol)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OW}x{OH}", "-r", FPS,
               "-i", "pipe:0", "-ss", start, "-t", end - start, "-i", Path(src).resolve(),
               *(["-stream_loop", -1, "-i", Path(music).resolve()] if music else []),
               "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", 20, "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.4f}", "-movflags", "+faststart", "out.mp4"]
        with open(tmp / "log", "wb") as log:
            enc = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.PIPE, stderr=log, cwd=tmp)
            stopped = False
            try:
                k, seg, fx, last = 0, 0, 99, None
                for i, f in enumerate(reframe.frames(src, start, end - start, sw, sh)):
                    while seg < len(keep) and i >= keep[seg][1]:
                        seg += 1
                    if seg == len(keep):
                        break
                    fx = 0 if i in cuts else fx + 1
                    if i < keep[seg][0] or i >= an["n"]:
                        continue
                    z = zoom[min(k, n_out - 1)]
                    img = compose(f, i, z * (1 + 0.25 * math.exp(-fx / 2)) if cuts and fx < 8 else z)
                    if cuts and fx < 6:
                        img = cv2.addWeighted(img, 1 - 0.35 * (1 - fx / 6), np.full_like(img, 255), 0.35 * (1 - fx / 6), 0)
                    last = np.vstack([img, next(over)]) if split else img
                    enc.stdin.write(last.tobytes())
                    k += 1
                    if k % 30 == 0:
                        on_progress(k / n_out)
                        if cancelled():
                            stopped = True
                            break
                while not stopped and last is not None and k < n_out:  # decoder rounding at the end
                    enc.stdin.write(last.tobytes())
                    k += 1
                enc.stdin.close()
            except (BrokenPipeError, OSError):
                pass  # ffmpeg stopped early; its log has the reason
            finally:
                if over:
                    over.close()
                if stopped:
                    enc.kill()
                try:
                    code = enc.wait(timeout=300)
                except subprocess.TimeoutExpired:
                    enc.kill()
                    code = enc.wait()
        if stopped:
            return None
        if code:
            raise media.MediaError("Rendering failed: " + (tmp / "log").read_text("utf8", "replace")[-800:])
        (tmp / "out.mp4").replace(out)
    return total
