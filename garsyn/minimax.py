"""MiniMax-H3-uncensored on XiuAI.

Use the native video route for prompt + image attachments and a local
download. The Responses route still works for text-only jobs; the Anthropic
Messages route rejects this model because billing is per video task.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

MODEL_ID = "MiniMax-H3-uncensored"
DEFAULT_BASE_URL = "https://router-api.xiu.ai"
DEFAULT_POLL_INTERVAL = 5.0
DEFAULT_POLL_TIMEOUT = 600.0
DONE_STATUSES = frozenset(
    {"succeeded", "success", "completed", "failed", "error", "cancelled", "canceled"}
)
FAILED_STATUSES = frozenset({"failed", "error", "cancelled", "canceled"})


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


def _api_key(api_key: str | None) -> str:
    key = (api_key or os.environ.get("XIUAI_API_KEY") or "").strip()
    if not key:
        raise MiniMaxError("XIUAI_API_KEY is not set")
    return key


def _request_json(
    method: str,
    url: str,
    *,
    api_key: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 180,
) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode()
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise MiniMaxError(f"XiuAI HTTP {error.code}: {detail}") from None
    except urllib.error.URLError as error:
        raise MiniMaxError(f"XiuAI request failed: {error.reason}") from None

    if not raw.strip():
        return {}
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as error:
        raise MiniMaxError(f"XiuAI returned non-JSON: {error}") from None
    if not isinstance(body, dict):
        raise MiniMaxError(f"XiuAI returned unexpected JSON: {type(body).__name__}")
    if body.get("error"):
        raise MiniMaxError(f"XiuAI error: {body['error']}")
    base = body.get("base_resp")
    if isinstance(base, dict):
        code = base.get("status_code")
        if code not in (None, 0, "0"):
            raise MiniMaxError(f"XiuAI base_resp: {base}")
    return body


def request_body(prompt: str) -> dict[str, str]:
    text = prompt.strip()
    if not text:
        raise MiniMaxError("prompt is empty")
    return {"model": MODEL_ID, "input": text}


def video_urls(response: dict) -> list[str]:
    """Pull video URLs out of a Responses payload."""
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
    return _unique(found)


def create_response(
    prompt: str,
    *,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = 180,
) -> dict[str, Any]:
    """Generate a text-only video through POST /v1/responses."""
    key = _api_key(api_key)
    body = _request_json(
        "POST",
        f"{base_url.rstrip('/')}/v1/responses",
        api_key=key,
        payload=request_body(prompt),
        timeout=timeout,
    )
    status = body.get("status")
    if status not in (None, "completed"):
        raise MiniMaxError(f"XiuAI task status: {status}")
    return body


def image_data_url(path: str | Path) -> str:
    file_path = Path(path).expanduser().resolve()
    if not file_path.is_file():
        raise MiniMaxError(f"image not found: {file_path}")
    mime, _ = mimetypes.guess_type(file_path.name)
    if not mime or not mime.startswith("image/"):
        mime = "image/jpeg"
    encoded = base64.b64encode(file_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def build_video_content(
    prompt: str,
    images: list[str | Path] | None = None,
    *,
    image_role: str = "reference_image",
) -> list[dict[str, Any]]:
    text = prompt.strip()
    if not text:
        raise MiniMaxError("prompt is empty")
    content: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for image in images or []:
        item: dict[str, Any] = {
            "type": "image_url",
            "image_url": {"url": image_data_url(image)},
        }
        if image_role:
            item["role"] = image_role
        content.append(item)
    return content


def video_request_body(
    prompt: str,
    images: list[str | Path] | None = None,
    *,
    duration: int = 5,
    resolution: str = "768P",
    ratio: str = "9:16",
    generate_audio: bool = True,
    image_role: str = "reference_image",
) -> dict[str, Any]:
    if duration < 4 or duration > 15:
        raise MiniMaxError("duration must be between 4 and 15 seconds")
    return {
        "model": MODEL_ID,
        "content": build_video_content(prompt, images, image_role=image_role),
        "resolution": resolution,
        "duration": duration,
        "ratio": ratio,
        "generate_audio": generate_audio,
    }


def create_video_task(
    prompt: str,
    images: list[str | Path] | None = None,
    *,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    duration: int = 5,
    resolution: str = "768P",
    ratio: str = "9:16",
    generate_audio: bool = True,
    image_role: str = "reference_image",
    timeout: float = 180,
) -> str:
    """Create a native video job and return its task_id."""
    key = _api_key(api_key)
    body = _request_json(
        "POST",
        f"{base_url.rstrip('/')}/v2/video_generation",
        api_key=key,
        payload=video_request_body(
            prompt,
            images,
            duration=duration,
            resolution=resolution,
            ratio=ratio,
            generate_audio=generate_audio,
            image_role=image_role,
        ),
        timeout=timeout,
    )
    task_id = body.get("task_id")
    if not task_id and isinstance(body.get("task"), dict):
        task_id = body["task"].get("id") or body["task"].get("task_id")
    if not task_id:
        raise MiniMaxError(f"XiuAI create response missing task_id: {body}")
    return str(task_id)


def query_video_task(
    task_id: str,
    *,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    timeout: float = 60,
) -> dict[str, Any]:
    key = _api_key(api_key)
    return _request_json(
        "GET",
        f"{base_url.rstrip('/')}/v2/query/video_generation/{task_id}",
        api_key=key,
        timeout=timeout,
    )


def task_payload(response: dict[str, Any]) -> dict[str, Any]:
    task = response.get("task")
    return task if isinstance(task, dict) else response


def task_status(response: dict[str, Any]) -> str:
    task = task_payload(response)
    status = task.get("status") or response.get("status") or response.get("task_status")
    return str(status or "").lower()


def task_video_url(response: dict[str, Any]) -> str | None:
    task = task_payload(response)
    content = task.get("content")
    if isinstance(content, dict):
        url = content.get("url")
        if isinstance(url, str) and url:
            return url
    if isinstance(content, str) and content.startswith("http"):
        return content
    file_obj = task.get("file")
    if isinstance(file_obj, dict):
        url = file_obj.get("download_url") or file_obj.get("url")
        if isinstance(url, str) and url:
            return url
    return None


def wait_for_video_task(
    task_id: str,
    *,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    poll_timeout: float = DEFAULT_POLL_TIMEOUT,
) -> dict[str, Any]:
    deadline = time.monotonic() + poll_timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        last = query_video_task(task_id, api_key=api_key, base_url=base_url)
        status = task_status(last)
        if status in DONE_STATUSES:
            if status in FAILED_STATUSES:
                raise MiniMaxError(f"XiuAI task {task_id} {status}: {last}")
            return last
        time.sleep(poll_interval)
    raise MiniMaxError(f"XiuAI task {task_id} timed out after {poll_timeout:.0f}s: {last}")


def download_file(url: str, destination: str | Path, *, timeout: float = 180) -> Path:
    dest = Path(destination).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            dest.write_bytes(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise MiniMaxError(f"download HTTP {error.code}: {detail}") from None
    except urllib.error.URLError as error:
        raise MiniMaxError(f"download failed: {error.reason}") from None
    return dest


def generate_video(
    prompt: str,
    images: list[str | Path] | None = None,
    *,
    output: str | Path,
    api_key: str | None = None,
    base_url: str = DEFAULT_BASE_URL,
    duration: int = 5,
    resolution: str = "768P",
    ratio: str = "9:16",
    generate_audio: bool = True,
    image_role: str = "reference_image",
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    poll_timeout: float = DEFAULT_POLL_TIMEOUT,
) -> dict[str, Any]:
    """Create, wait, and download a video. Returns task metadata plus local path."""
    task_id = create_video_task(
        prompt,
        images,
        api_key=api_key,
        base_url=base_url,
        duration=duration,
        resolution=resolution,
        ratio=ratio,
        generate_audio=generate_audio,
        image_role=image_role,
    )
    result = wait_for_video_task(
        task_id,
        api_key=api_key,
        base_url=base_url,
        poll_interval=poll_interval,
        poll_timeout=poll_timeout,
    )
    url = task_video_url(result)
    if not url:
        raise MiniMaxError(f"XiuAI task {task_id} finished without a video url: {result}")
    path = download_file(url, output)
    return {
        "task_id": task_id,
        "status": task_status(result),
        "video_url": url,
        "output": str(path),
        "task": task_payload(result),
    }


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            unique.append(value)
    return unique
