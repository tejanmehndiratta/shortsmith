"""Shot detection and face tracking, turned into a smooth per-frame camera path."""
import subprocess

import cv2
import numpy as np

from . import config

W = 640  # analysis width


def _reader(src, start, dur, w, h):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(src), "-an", "-sn",
                             "-vf", f"fps={config.FPS},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                            stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def frames(src, start, dur, w, h):
    p = _reader(src, start, dur, w, h)
    try:
        while len(buf := p.stdout.read(w * h * 3)) == w * h * 3:
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def analyse(src, start, dur, info, every=6):
    """Returns {cuts: [frame], faces: {frame: [(cx, cy, w, h)]}, n}, with faces as fractions of the picture."""
    h = max(2, round(W * info["height"] / info["width"] / 2) * 2)
    det = cv2.FaceDetectorYN.create(str(config.ASSETS / "yunet.onnx"), "", (W, h), 0.7, 0.3, 50)
    cuts, faces, prev, n = [0], {}, None, 0
    for n, f in enumerate(frames(src, start, dur, W, h), 1):
        i = n - 1
        small = cv2.resize(f, (64, 36), interpolation=cv2.INTER_AREA)
        hist = cv2.calcHist([small], [0, 1, 2], None, [6, 6, 6], [0, 256] * 3)
        cv2.normalize(hist, hist, 1, 0, cv2.NORM_L1)
        cur = small.astype(np.int16)
        if prev is not None:
            moved = np.abs(cur - prev[0]).mean()
            if moved > 18 and cv2.compareHist(hist, prev[1], cv2.HISTCMP_BHATTACHARYYA) > 0.45 and i - cuts[-1] > 8:
                cuts.append(i)
        prev = (cur, hist)
        if i % every == 0 or i == cuts[-1]:
            _, found = det.detect(f)
            faces[i] = [((x + w / 2) / W, (y + fh / 2) / h, w / W, fh / h)
                        for x, y, w, fh in (r[:4] for r in (found if found is not None else []))]
    return {"cuts": cuts, "faces": faces, "n": n}


def shots(an):
    ends = an["cuts"][1:] + [an["n"]]
    return list(zip(an["cuts"], ends))


def main_track(an, a, b):
    """Follow the dominant face of a shot. Returns [(frame, cx, cy, w)], or [] without a steady face."""
    seen = [(i, f) for i, f in sorted(an["faces"].items()) if a <= i < b]
    track, last = [], None
    for i, fs in seen:
        if not fs:
            continue
        def rank(f):  # size, with a bonus for staying on the same person
            return f[2] * f[3] * (1 if last is None else 2.5 if abs(f[0] - last[0]) < 0.12 else 1)
        last = max(fs, key=rank)
        track.append((i, last[0], last[1], last[2]))
    return track if len(track) >= max(1, 0.35 * len(seen)) else []


def camera(an):
    """Per-frame (cx, cy) and a mask of frames that belong to a shot with a face."""
    n = an["n"]
    cx, cy, has = np.full(n, 0.5), np.full(n, 0.5), np.zeros(n, bool)
    for a, b in shots(an):
        tr = main_track(an, a, b)
        if not tr or b <= a:
            continue
        has[a:b] = True
        xs = np.array([t[0] for t in tr])
        for k, out in ((1, cx), (2, cy)):
            v = np.array([t[k] for t in tr])
            if len(v) >= 5:  # drop single-sample detector glitches
                pad = np.pad(v, 2, mode="edge")
                v = np.median(np.lib.stride_tricks.sliding_window_view(pad, 5), axis=1)
            raw = np.interp(np.arange(a, b), xs, v)
            # Dead zone: the camera rests until the subject really moves, then eases after it.
            pos, target, path = raw[0], raw[0], np.empty(b - a)
            for j, r in enumerate(raw):
                if abs(r - target) > 0.035:
                    target = r
                pos += (target - pos) * 0.12
                path[j] = pos
            out[a:b] = path
    return cx, cy, has


def facecam(an):
    """Median box of the most persistent face over the whole clip, for the game layout."""
    fs = [max(f, key=lambda x: x[2] * x[3]) for f in an["faces"].values() if f]
    if len(fs) < max(1, 0.25 * len(an["faces"])):
        return None
    return tuple(float(v) for v in np.median(np.array(fs), axis=0))
