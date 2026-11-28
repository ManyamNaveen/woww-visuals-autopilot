"""Central configuration: project root, settings.yaml and .env loading."""

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

load_dotenv(ROOT / ".env")


@lru_cache(maxsize=1)
def settings() -> dict:
    path = ROOT / "config" / "settings.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Missing settings file: {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def project_path(value: str | Path) -> Path:
    """Resolve a path relative to the project root unless it is absolute."""
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def setting_path(key: str) -> Path:
    return project_path(settings()["paths"][key])


def env_path(name: str, default: str) -> Path:
    return project_path(os.getenv(name, default))


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default
