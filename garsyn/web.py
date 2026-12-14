"""Local web UI for MiniMax-H3-uncensored video generation."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import uuid
import urllib.request
from pathlib import Path

from flask import (
    Flask,
    jsonify,
    render_template,
    request,
    send_file,
)

from garsyn.config import apply_saved_key, key_ready, save_api_key
from garsyn.minimax import MiniMaxError, generate_video


def package_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "garsyn"
    return Path(__file__).resolve().parent


PACKAGE_DIR = package_dir()
JOBS_ROOT = Path(os.environ.get("GARSYN_JOBS_DIR", Path.home() / ".garsyn" / "jobs"))
ALLOWED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}

app = Flask(
    __name__,
    template_folder=str(PACKAGE_DIR / "templates"),
    static_folder=str(PACKAGE_DIR / "static"),
)

_jobs_lock = threading.Lock()
_jobs: dict[str, dict] = {}


def _job_dir(job_id: str) -> Path:
    path = JOBS_ROOT / job_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _public_job(job: dict) -> dict:
    return {
        "id": job["id"],
        "status": job["status"],
        "prompt": job["prompt"],
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "duration": job["duration"],
        "resolution": job["resolution"],
        "ratio": job["ratio"],
        "generate_audio": job["generate_audio"],
        "image_count": job["image_count"],
        "task_id": job.get("task_id"),
        "error": job.get("error"),
        "download_ready": bool(job.get("output") and Path(job["output"]).is_file()),
    }


def _set_job(job_id: str, **fields: object) -> None:
    with _jobs_lock:
        job = _jobs[job_id]
        job.update(fields)
        job["updated_at"] = time.time()


def _run_job(job_id: str) -> None:
    with _jobs_lock:
        job = dict(_jobs[job_id])
    output = Path(job["output"])
    try:
        _set_job(job_id, status="running", error=None)
        result = generate_video(
            job["prompt"],
            job["images"],
            output=output,
            duration=job["duration"],
            resolution=job["resolution"],
            ratio=job["ratio"],
            generate_audio=job["generate_audio"],
            image_role=job["image_role"],
        )
        _set_job(
            job_id,
            status="succeeded",
            task_id=result["task_id"],
            output=result["output"],
            video_url=result.get("video_url"),
            error=None,
        )
    except MiniMaxError as error:
        _set_job(job_id, status="failed", error=str(error))
    except Exception as error:  # noqa: BLE001 - surface unexpected worker failures
        _set_job(job_id, status="failed", error=f"unexpected error: {error}")


@app.get("/")
def index() -> str:
    apply_saved_key()
    return render_template("index.html", key_ready=key_ready())


@app.get("/api/health")
def health():
    apply_saved_key()
    return jsonify(
        {
            "ok": True,
            "model": "MiniMax-H3-uncensored",
            "key_ready": key_ready(),
        }
    )


@app.get("/api/settings")
def get_settings():
    apply_saved_key()
    return jsonify({"key_ready": key_ready()})


@app.post("/api/settings/key")
def set_key():
    payload = request.get_json(silent=True) or {}
    api_key = (payload.get("api_key") or request.form.get("api_key") or "").strip()
    if not api_key:
        return jsonify({"error": "api_key is required"}), 400
    try:
        path = save_api_key(api_key)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    return jsonify({"ok": True, "key_ready": True, "saved_to": str(path)})


@app.get("/api/jobs")
def list_jobs():
    with _jobs_lock:
        jobs = sorted(_jobs.values(), key=lambda item: item["created_at"], reverse=True)
        return jsonify({"jobs": [_public_job(job) for job in jobs]})


@app.get("/api/jobs/<job_id>")
def get_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job:
            return jsonify({"error": "job not found"}), 404
        return jsonify(_public_job(job))


@app.get("/api/jobs/<job_id>/download")
def download_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if not job:
            return jsonify({"error": "job not found"}), 404
        output = job.get("output")
        if not output or not Path(output).is_file():
            return jsonify({"error": "video not ready"}), 409
        path = Path(output)
    return send_file(
        path,
        as_attachment=True,
        download_name=path.name,
        mimetype="video/mp4",
    )


@app.post("/api/jobs")
def create_job():
    apply_saved_key()
    if not key_ready():
        return jsonify({"error": "请先在页面保存 XIUAI_API_KEY"}), 400

    prompt = (request.form.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "prompt is required"}), 400

    try:
        duration = int(request.form.get("duration") or 5)
    except ValueError:
        return jsonify({"error": "duration must be an integer"}), 400
    if duration < 4 or duration > 15:
        return jsonify({"error": "duration must be between 4 and 15"}), 400

    resolution = (request.form.get("resolution") or "768P").strip() or "768P"
    ratio = (request.form.get("ratio") or "9:16").strip() or "9:16"
    image_role = (request.form.get("image_role") or "reference_image").strip()
    if image_role not in {"reference_image", "first_frame", "last_frame"}:
        return jsonify({"error": "invalid image_role"}), 400
    generate_audio = (request.form.get("generate_audio") or "true").lower() not in {
        "0",
        "false",
        "off",
        "no",
    }

    job_id = uuid.uuid4().hex[:12]
    folder = _job_dir(job_id)
    images_dir = folder / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    saved_images: list[str] = []
    uploads = request.files.getlist("images")
    for index, upload in enumerate(uploads):
        if not upload or not upload.filename:
            continue
        suffix = Path(upload.filename).suffix.lower() or ".jpg"
        if suffix not in ALLOWED_IMAGE_SUFFIXES:
            return jsonify({"error": f"unsupported image type: {suffix}"}), 400
        path = images_dir / f"ref_{index}{suffix}"
        upload.save(path)
        saved_images.append(str(path))

    if image_role in {"first_frame", "last_frame"} and len(saved_images) > 1:
        return jsonify({"error": f"{image_role} accepts at most one image"}), 400

    output = folder / "output.mp4"
    now = time.time()
    job = {
        "id": job_id,
        "status": "queued",
        "prompt": prompt,
        "images": saved_images,
        "image_count": len(saved_images),
        "output": str(output),
        "duration": duration,
        "resolution": resolution,
        "ratio": ratio,
        "generate_audio": generate_audio,
        "image_role": image_role,
        "created_at": now,
        "updated_at": now,
        "task_id": None,
        "error": None,
        "video_url": None,
    }
    with _jobs_lock:
        _jobs[job_id] = job

    thread = threading.Thread(target=_run_job, args=(job_id,), daemon=True)
    thread.start()
    return jsonify(_public_job(job)), 201


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_until_ready(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    last_error = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except Exception as error:  # noqa: BLE001
            last_error = str(error)
            time.sleep(0.1)
    raise RuntimeError(f"server did not become ready: {last_error}")


def start_background_server(host: str = "127.0.0.1", port: int | None = None) -> tuple[str, int]:
    """Start Flask in a daemon thread and return (url, port)."""
    apply_saved_key()
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)
    chosen = port or free_port()
    thread = threading.Thread(
        target=lambda: app.run(
            host=host,
            port=chosen,
            debug=False,
            threaded=True,
            use_reloader=False,
        ),
        daemon=True,
    )
    thread.start()
    url = f"http://{host}:{chosen}"
    wait_until_ready(f"{url}/api/health")
    return url, chosen


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the garsyn local web UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args(argv)

    apply_saved_key()
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)
    print(f"garsyn web UI → http://{args.host}:{args.port}")
    print(f"jobs dir → {JOBS_ROOT}")
    print(f"XIUAI_API_KEY → {'set' if key_ready() else 'missing'}")
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
