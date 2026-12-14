"""Local config helpers for the desktop app."""

from __future__ import annotations

import os
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("GARSYN_HOME", Path.home() / ".garsyn"))
CONFIG_ENV = CONFIG_DIR / "config.env"
KEY_NAME = "XIUAI_API_KEY"


def ensure_config_dir() -> Path:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    return CONFIG_DIR


def load_env_file(path: Path = CONFIG_ENV) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def apply_saved_key() -> str:
    """Load key from ~/.garsyn/config.env into the process environment."""
    ensure_config_dir()
    current = os.environ.get(KEY_NAME, "").strip()
    if current:
        return current
    saved = load_env_file().get(KEY_NAME, "").strip()
    if saved:
        os.environ[KEY_NAME] = saved
    return saved


def save_api_key(api_key: str) -> Path:
    ensure_config_dir()
    key = api_key.strip()
    if not key:
        raise ValueError("api key is empty")
    os.environ[KEY_NAME] = key
    CONFIG_ENV.write_text(f"{KEY_NAME}={key}\n", encoding="utf-8")
    try:
        CONFIG_ENV.chmod(0o600)
    except OSError:
        pass
    return CONFIG_ENV


def key_ready() -> bool:
    return bool(apply_saved_key())
