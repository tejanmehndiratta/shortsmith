"""Structured JSON from Ollama or any OpenAI-compatible server."""
import json

import httpx

from . import config


class LLMUnavailable(RuntimeError):
    pass


def _ollama_model(base, wanted):
    models = httpx.get(f"{base}/api/tags", timeout=5).raise_for_status().json()["models"]
    if wanted:
        return wanted
    if not models:
        raise LLMUnavailable("Ollama has no models installed.")
    return min(models, key=lambda m: m.get("size", 0))["name"]


def ask_json(settings, system, prompt, schema):
    base, provider = settings["llm_url"].rstrip("/"), settings["llm_provider"]
    if provider == "off":
        raise LLMUnavailable("The language model is turned off.")
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    try:
        if provider == "ollama":
            r = httpx.post(f"{base}/api/chat", timeout=600, json={
                "model": _ollama_model(base, settings["llm_model"]), "messages": msgs, "stream": False,
                "think": False, "format": schema, "options": {"temperature": 0.3, "num_ctx": 12288}})
            text = r.raise_for_status().json()["message"]["content"]
        else:
            headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"} if config.LLM_API_KEY else {}
            r = httpx.post(f"{base}/chat/completions", timeout=600, headers=headers, json={
                "model": settings["llm_model"], "messages": msgs,
                "response_format": {"type": "json_schema", "json_schema": {"name": "result", "schema": schema}}})
            text = r.raise_for_status().json()["choices"][0]["message"]["content"]
        return json.loads(text)
    except LLMUnavailable:
        raise
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as e:
        raise LLMUnavailable(f"{type(e).__name__}: {e}") from e
