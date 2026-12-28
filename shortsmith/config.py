import os
from pathlib import Path

PKG = Path(__file__).parent
ASSETS = PKG / "assets"
DATA = Path(os.environ.get("SHORTSMITH_DATA", Path.home() / ".shortsmith")).resolve()
PROJECTS, LIBRARY = DATA / "projects", DATA / "library"
# Set an API key if you expose the server beyond this computer.
API_KEY = os.environ.get("SHORTSMITH_API_KEY", "")
LLM_API_KEY = os.environ.get("SHORTSMITH_LLM_API_KEY", "")
FPS = 30
OUT_W, OUT_H = 1080, 1920

DEFAULT_SETTINGS = {
    "whisper_model": os.environ.get("SHORTSMITH_WHISPER_MODEL", "base"),
    "whisper_device": os.environ.get("SHORTSMITH_WHISPER_DEVICE", "cpu"),
    # "ollama", "openai" (any OpenAI-compatible server) or "off"
    "llm_provider": os.environ.get("SHORTSMITH_LLM_PROVIDER", "ollama"),
    "llm_url": os.environ.get("SHORTSMITH_LLM_URL", "http://127.0.0.1:11434"),
    "llm_model": os.environ.get("SHORTSMITH_LLM_MODEL", ""),
    "publish_webhook": "",
    "done_webhook": "",
}


def ensure_dirs():
    for p in (PROJECTS, LIBRARY / "music", LIBRARY / "gameplay"):
        p.mkdir(parents=True, exist_ok=True)
