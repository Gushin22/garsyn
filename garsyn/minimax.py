"""MiniMax-H3-uncensored on XiuAI.

The key's model list exposes this id on the OpenAI Responses route.
POST /v1/responses with {"model": "MiniMax-H3-uncensored", "input": "..."}
returns a completed video task. The Anthropic Messages route rejects the
same id because billing is per video task, not a text relay.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from html.parser import HTMLParser

MODEL_ID = "MiniMax-H3-uncensored"
DEFAULT_BASE_URL = "https://router-api.xiu.ai"


class MiniMaxError(RuntimeError):
    """XiuAI rejected the request or returned an unfinished task."""


class _VideoSrcParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.srcs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "video":
            return
        for name, value in attrs:
            if name == "src" and value:
                self.srcs.append(value)


def request_body(prompt: str) -> dict[str, str]:
    text = prompt.strip()
    if not text:
        raise MiniMaxError("prompt is empty")
    return {"model": MODEL_ID, "input": text}


def video_urls(response: dict) -> list[str]:
    """Pull video URLs out of a Responses payload.

    A finished task puts an HTML video tag in output_text. A bare https URL
    in that same text is kept as a fallback.
    """
    found: list[str] = []
    for item in response.get("output") or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if not isinstance(part, dict):
                continue
            text = part.get("text") or ""
            parser = _VideoSrcParser()
            parser.feed(text)
            found.extend(parser.srcs)
            stripped = text.strip()
            if stripped.startswith("https://"):
                found.append(stripped)
    seen: set[str] = set()
    unique: list[str] = []
    for url in found:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique


def create_response(
    prompt: str,
    *,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = 180,
) -> dict:
    """Generate a video and return the Responses JSON.

    Generation is synchronous on this route and often takes about a minute.
    The signed video URL inside the payload expires, so save the file promptly.
    """
    key = (api_key or os.environ.get("XIUAI_API_KEY") or "").strip()
    if not key:
        raise MiniMaxError("XIUAI_API_KEY is not set")

    payload = json.dumps(request_body(prompt)).encode()
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/v1/responses",
        data=payload,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode()
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise MiniMaxError(f"XiuAI HTTP {error.code}: {detail}") from None
    except urllib.error.URLError as error:
        raise MiniMaxError(f"XiuAI request failed: {error.reason}") from None

    try:
        body = json.loads(raw)
    except json.JSONDecodeError as error:
        raise MiniMaxError(f"XiuAI returned non-JSON: {error}") from None

    if body.get("error"):
        raise MiniMaxError(f"XiuAI error: {body['error']}")
    status = body.get("status")
    if status not in (None, "completed"):
        raise MiniMaxError(f"XiuAI task status: {status}")
    return body
