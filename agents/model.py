"""Talks to Ollama, which runs the AI model on this computer."""

import os

import httpx

from agents.engine import ModelProblem

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:9b")
MEMORY = 16384  # how much text the model can keep in mind, in tokens


def request_body(messages: list[dict], tools: list[dict] | None = None, form: dict | None = None) -> dict:
    body = {
        "model": OLLAMA_MODEL, "messages": messages, "stream": False, "think": False,
        "options": {"temperature": 0, "num_ctx": MEMORY, "num_predict": 2500 if form else 700},
    }
    if tools:
        body["tools"] = tools
    if form:
        body["format"] = form
    return body


def chat(messages: list[dict], tools: list[dict] | None = None, form: dict | None = None) -> dict:
    try:
        response = httpx.post(f"{OLLAMA_URL}/api/chat", json=request_body(messages, tools, form), timeout=300)
    except httpx.HTTPError:
        raise ModelProblem("Ollama does not answer. Start Ollama and try again.") from None
    if response.status_code == 404:
        raise ModelProblem(f"The model {OLLAMA_MODEL} is not installed. Run: ollama pull {OLLAMA_MODEL}")
    try:
        response.raise_for_status()
        return response.json()["message"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise ModelProblem("Ollama gave an error. Look at the Ollama log for details.") from None
