# Shortsmith

Shortsmith turns long videos into captioned vertical shorts. It runs on your own computer, and it has no accounts, credits, payments or watermarks.

## Quick start

If you already have [Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/) and [FFmpeg](https://ffmpeg.org/download.html), run these commands one by one:

```
git clone https://github.com/tejanmehndiratta/shortsmith.git
cd shortsmith
uv venv --python 3.13
uv pip install -e .
uv run --no-sync shortsmith
```

Then open http://127.0.0.1:8484 in your browser.

New to this, or missing one of those programs? Follow the [complete installation guide](#complete-installation-guide), which starts from an empty computer.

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

You also need about 1 GB of free disk space for the packages and speech model, plus room for your videos. The language model suggested in step 6 takes about 5 GB more. No graphics card is needed.

## Complete installation guide

You do not need any programming experience. Follow the steps in order.

### Step 1: Open a terminal

You will type or paste commands into a terminal. Run them one line at a time, press Enter after each, and wait for one to finish before starting the next.

- **Windows:** open the Start menu, type `PowerShell` and open it.
- **macOS:** press `Cmd+Space`, type `Terminal` and press Enter.
- **Ubuntu or Debian:** press `Ctrl+Alt+T`, or open Terminal from your apps.

### Step 2: Install the required programs

Follow the part for your system. You can skip any program you already have.

#### Windows

```powershell
winget install -e --id Git.Git
winget install -e --id astral-sh.uv
winget install -e --id Gyan.FFmpeg
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Ollama.Ollama
```

Accept the terms if you are asked, and choose Yes if Windows asks for permission to install. If `winget` is not recognized, install **App Installer** from the Microsoft Store and try again.

#### macOS

Install [Homebrew](https://brew.sh) first by following the instructions on its website. Then run:

```bash
brew install git uv node ffmpeg-full
echo 'export PATH="$(brew --prefix ffmpeg-full)/bin:$PATH"' >> ~/.zshrc
```

Use `ffmpeg-full`, because Homebrew's regular `ffmpeg` does not include libass. Then download and install [Ollama](https://ollama.com/download).

#### Ubuntu or Debian

```bash
sudo apt update
sudo apt install -y git ffmpeg curl unzip
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://deno.land/install.sh | sh
curl -fsSL https://ollama.com/install.sh | sh
```

This uses Deno because the Node.js in the system packages is often too old. If you already have Node.js, make sure it is version 22 or newer.

### Step 3: Check that the programs work

**Close the terminal and open a new one**, so it can find the programs you just installed. Then run:

```
git --version
uv --version
ffmpeg -version
```

Each command should print a version number. If one says "not found" or "not recognized", install that program again and open another new terminal.

### Step 4: Download Shortsmith

```
git clone https://github.com/tejanmehndiratta/shortsmith.git
cd shortsmith
```

The first command downloads Shortsmith into a new folder called `shortsmith`. The second one moves you into that folder. Run all the remaining commands from there.

### Step 5: Install Shortsmith

```
uv venv --python 3.13
uv pip install -e .
```

The first command sets up Python for Shortsmith, downloading it if needed. The second installs the packages Shortsmith uses, which can take a few minutes.

### Step 6: Download a language model (recommended)

Shortsmith uses a language model on your own computer to pick better moments, write titles and translate captions. On Windows and macOS, open the Ollama app first. Then run:

```
ollama pull gemma4:e2b
```

This downloads about 5 GB. You can use any other Ollama chat model instead. Shortsmith picks your smallest installed model unless you name one on the Settings page.

You can skip this step. Shortsmith then uses a simple keyword and pacing score, and it cannot translate.

### Step 7: Start Shortsmith

```
uv run --no-sync shortsmith
```

When you see `Shortsmith is running at http://127.0.0.1:8484`, it is ready. Keep this terminal open while you use it.

### Step 8: Open it in your browser

Go to http://127.0.0.1:8484. There is no account to create and nothing to sign in to.

### Step 9: Make your first clips

1. On the **New** page, paste a video link, or click **Choose file** and pick a video. The video must contain speech.
2. Choose the clip length, the most clips to make, and a caption style.
3. Click **Make clips**. The first job also downloads the speech model (about 150 MB), so it takes longer.
4. When the clips are ready, click **Download** to save one, or **Edit** to change it.

### Step 10: Stop it, and start it again later

To stop Shortsmith, press `Ctrl+C` in its terminal. Your projects are saved.

To start it again, open a terminal and run:

```
cd shortsmith
uv run --no-sync shortsmith
```

If you downloaded Shortsmith somewhere other than your home folder, use the full path to its folder after `cd`. Scheduled clips and channel checks only run while Shortsmith is running.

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
| Rendering fails with an error about the `ass` filter | Your FFmpeg probably lacks libass. On macOS, use `ffmpeg-full` as shown in step 2. On Windows, use the `Gyan.FFmpeg` package. |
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
