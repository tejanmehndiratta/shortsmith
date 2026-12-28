# Shortsmith

Shortsmith turns long videos into captioned vertical shorts. It runs on your own computer, and it has no accounts, credits, payments or watermarks.

## What it does

- Takes a YouTube, Twitch, Kick or Vimeo link, or a video file
- Transcribes speech and picks the strongest moments with a language model, giving each a score, title, hook, description and hashtags
- Reframes to 9:16 by following the most prominent face, with fill, fit, square and game (face cam on top) layouts
- Burns in animated captions in six styles, and can translate them
- Optionally cuts long pauses, zooms in on the speaker, adds transitions, plays music, and shows gameplay below the clip
- Lets you edit the trim, captions, text and look of each clip
- Schedules clips, and watches channels for new uploads

## Requirements

Shortsmith is developed and tested on Windows 11. Its dependencies are also available for macOS and Linux, but it has not been tested there yet.

| What | Why | Needed? |
|---|---|---|
| [Git](https://git-scm.com/downloads) | Downloads Shortsmith | Yes |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Installs Python 3.13 and the Python packages for you | Yes |
| [FFmpeg](https://ffmpeg.org/download.html) with libass | Reads and renders video, and draws the captions | Yes |
| [Node.js](https://nodejs.org) 22 or newer, or [Deno](https://deno.com) 2.3 or newer | Downloads from YouTube | Only for YouTube links |
| [Ollama](https://ollama.com/download) with a chat model | Picks better moments, writes titles and translates captions | Recommended |

You also need about 1 GB of free disk space for the packages and speech model, plus room for your videos. The language model suggested below takes about 5 GB more. No graphics card is needed.

## Install

### 1. Install the required programs

**Windows** (PowerShell)

```powershell
winget install -e --id Git.Git
winget install -e --id astral-sh.uv
winget install -e --id Gyan.FFmpeg
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Ollama.Ollama
```

**macOS** (with [Homebrew](https://brew.sh))

```bash
brew install git uv node ffmpeg-full
echo 'export PATH="$(brew --prefix ffmpeg-full)/bin:$PATH"' >> ~/.zshrc
```

Use `ffmpeg-full`, because Homebrew's regular `ffmpeg` does not include libass. Get Ollama from [its download page](https://ollama.com/download).

**Ubuntu or Debian**

```bash
sudo apt update
sudo apt install -y git ffmpeg curl unzip
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://deno.land/install.sh | sh
curl -fsSL https://ollama.com/install.sh | sh
```

This uses Deno because the Node.js in the system packages is often too old. If you already have Node.js, make sure it is version 22 or newer.

**Then close your terminal and open a new one**, so it can find the new programs. Check that these commands each print a version:

```
git --version
uv --version
ffmpeg -version
```

### 2. Download and install Shortsmith

```
git clone https://github.com/tejanmehndiratta/shortsmith.git
cd shortsmith
uv venv --python 3.13
uv pip install -e .
```

### 3. Get a language model (recommended)

With Ollama running, download a chat model. For example:

```
ollama pull gemma4:e2b
```

Shortsmith uses your smallest installed Ollama model unless you name one on the Settings page. Without a language model, it falls back to a simple keyword and pacing score, and it cannot translate.

## Run

In the `shortsmith` folder:

```
uv run --no-sync shortsmith
```

Open http://127.0.0.1:8484 in your browser. Keep the terminal open while you use Shortsmith, and press `Ctrl+C` in it to stop. Scheduled clips and channel checks only run while Shortsmith is running.

To use another port, add `--port 9000`.

### Make your first clips

1. On the **New** page, paste a video link or choose a video file. The video must contain speech.
2. Pick your options and start the job. The first job also downloads the speech model (about 150 MB), so it takes longer.
3. Open the project to watch, edit and download the finished clips.

## Update

Stop Shortsmith, then run this in the `shortsmith` folder:

```
git pull
uv pip install -U -e .
```

## Uninstall

Delete the `shortsmith` folder. Your projects, clips and settings are kept separately in `.shortsmith` in your home folder, so delete that too if you no longer want them. Speech models are in `.cache/huggingface/hub` in your home folder, which other AI tools may share.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ffmpeg was not found` | Install FFmpeg, then open a new terminal. |
| Rendering fails with an error about the `ass` filter | Your FFmpeg probably lacks libass. On macOS, use `ffmpeg-full` as shown above. On Windows, use the `Gyan.FFmpeg` package. |
| A YouTube link fails | Check that Node.js is version 22 or newer (`node --version`) or that Deno is installed. Then update the downloader with `uv pip install -U "yt-dlp[default]"` and restart Shortsmith. |
| Clip choices are basic, or translation fails | Make sure Ollama is running and `ollama list` shows a chat model. |
| The port is already in use | Start with another one, such as `--port 9000`. |
| Transcription is slow or inaccurate | On the Settings page, choose a smaller speech model for speed or a larger one for accuracy. |

## Settings

Most settings are on the Settings page. These are environment variables:

| Variable | Purpose |
|---|---|
| `SHORTSMITH_DATA` | Where projects are kept (default: `~/.shortsmith`) |
| `SHORTSMITH_API_KEY` | Required before you use `--host` to listen on a network |
| `SHORTSMITH_LLM_API_KEY` | Key for an OpenAI-compatible language model server |

If you choose a remote language model, transcripts are sent to that server. Otherwise your videos and transcripts stay on your computer.

## Posting to social networks

Shortsmith does not log in to TikTok, YouTube, Instagram or X. When a scheduled clip is due, it sends the video and its details to your publishing webhook as a multipart `POST` with the fields `video`, `title`, `description`, `hashtags`, `platforms`, `post_id` and `event`. A tool such as n8n can receive that and post with your own accounts. Each post is attempted once, so a failure never causes a duplicate.

## API

Interactive documentation is at `/docs` while the server runs.

```
curl -X POST http://127.0.0.1:8484/api/projects -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=VIDEO_ID", "options": {"length": "under60", "count": 5}}'
```

## Known limits

- Moments are chosen from speech, so videos without talking are not supported.
- Face tracking follows the largest steady face. It does not detect who is speaking.
- Jobs run one at a time.

## Development

```
uv pip install -e ".[dev]"
uv run --no-sync pytest
```

## Legal

Only use videos, music and footage that you own or have permission to edit, and follow the terms of the sites you download from.

Shortsmith is an independent project released under the [MIT License](LICENSE). Bundled third-party files keep their own licenses: the Anton and Poppins fonts (SIL Open Font License) and the YuNet face detector (MIT), all in `shortsmith/assets`. The test photo of Eileen Collins is a public-domain NASA image.
