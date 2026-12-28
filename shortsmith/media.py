"""ffmpeg, ffprobe and yt-dlp helpers."""
import json
import shutil
import subprocess
from pathlib import Path


class MediaError(RuntimeError):
    pass


def run(cmd, **kw):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, stdin=subprocess.DEVNULL, **kw)
    if p.returncode:
        raise MediaError(f"{cmd[0]} failed: {p.stderr.decode('utf8', 'replace')[-800:]}")
    return p.stdout


def probe(path):
    d = json.loads(run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path]))
    video = next((s for s in d["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = any(s["codec_type"] == "audio" for s in d["streams"])
    out = {"duration": float(d["format"].get("duration") or 0), "audio": audio, "width": 0, "height": 0}
    if video:
        w, h = int(video["width"]), int(video["height"])
        rot = next((int(s["rotation"]) for s in video.get("side_data_list", []) if "rotation" in s), 0)
        out["width"], out["height"] = (h, w) if rot % 180 else (w, h)
    return out


def extract_audio(src, dst, start=0, dur=None):
    run(["ffmpeg", "-y", "-v", "error", "-ss", start, *(["-t", dur] if dur else []), "-i", src,
         "-vn", "-ac", 1, "-ar", 16000, dst])


def thumbnail(src, dst):
    run(["ffmpeg", "-y", "-v", "error", "-ss", 1, "-i", src, "-frames:v", 1, "-vf", "scale=360:-2", dst])


def _ydl(**opts):
    import yt_dlp
    base = {"quiet": True, "no_warnings": True, "noprogress": True}
    if shutil.which("node"):  # YouTube extraction needs a JavaScript runtime
        base["js_runtimes"] = {"node": {}}
    return yt_dlp.YoutubeDL({**base, **opts})


def download(url, folder: Path, on_progress=lambda f: None):
    def hook(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total:
            on_progress(min(1, d.get("downloaded_bytes", 0) / total))

    with _ydl(format="bv*[height<=1080]+ba/b[height<=1080]/b", merge_output_format="mkv", noplaylist=True,
              outtmpl=str(folder / "source.%(ext)s"), progress_hooks=[hook]) as y:
        info = y.extract_info(url, download=True)
    files = [f for f in folder.glob("source.*") if f.suffix not in (".part", ".ytdl")]
    if not files:
        raise MediaError("The download finished without producing a video file.")
    return max(files, key=lambda f: f.stat().st_size), info.get("title") or url


def list_uploads(url, limit=15):
    """Newest entries of a channel or playlist, as (id, url, title)."""
    with _ydl(extract_flat="in_playlist", playlistend=limit) as y:
        info = y.extract_info(url, download=False)
    return [(e["id"], e.get("url") or e.get("webpage_url"), e.get("title") or e["id"])
            for e in info.get("entries") or [] if e and e.get("id")]
