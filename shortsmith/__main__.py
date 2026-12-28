import argparse
import logging
import shutil
import sys

import uvicorn

from . import config


def main():
    ap = argparse.ArgumentParser(prog="shortsmith", description="Turn long videos into captioned vertical shorts.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8484)
    a = ap.parse_args()
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} was not found. Install FFmpeg and make sure it is on your PATH.")
    if a.host not in ("127.0.0.1", "localhost", "::1") and not config.API_KEY:
        sys.exit("Set SHORTSMITH_API_KEY before you listen on a network address.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    print(f"Shortsmith is running at http://{a.host}:{a.port}")
    uvicorn.run("shortsmith.app:app", host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
