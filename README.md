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

## Install

You need [FFmpeg](https://ffmpeg.org/download.html) with libass, [uv](https://docs.astral.sh/uv/), and Python 3.11 to 3.13 (uv can install it). [Ollama](https://ollama.com) with any chat model is recommended. YouTube links also need Node.js or Deno.

```
uv venv --python 3.13
uv pip install -e .
uv run --no-sync shortsmith
```

Open http://127.0.0.1:8484. The first job downloads the speech model.

Without a language model, Shortsmith falls back to a simple keyword and pacing score, and it cannot translate.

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
