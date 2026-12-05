"""Locate and run FFmpeg / FFprobe."""

import json
import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path


def _find_binary(name: str) -> str | None:
    override = os.getenv(f"{name.upper()}_PATH")
    if override and Path(override).exists():
        return override

    found = shutil.which(name)
    if found:
        return found

    # winget installs are not on PATH until a new shell starts.
    local = os.getenv("LOCALAPPDATA")
    if local:
        winget = Path(local) / "Microsoft" / "WinGet"
        link = winget / "Links" / f"{name}.exe"
        if link.exists():
            return str(link)
        packages = winget / "Packages"
        if packages.exists():
            for candidate in sorted(packages.glob(f"*FFmpeg*/*/bin/{name}.exe")):
                return str(candidate)
    return None


@lru_cache(maxsize=None)
def find_binary(name: str) -> str | None:
    return _find_binary(name)


def ffmpeg_bin() -> str:
    path = find_binary("ffmpeg")
    if not path:
        raise RuntimeError(
            "FFmpeg not found. Install it (winget install Gyan.FFmpeg) "
            "or set FFMPEG_PATH in .env"
        )
    return path


def ffprobe_bin() -> str:
    path = find_binary("ffprobe")
    if not path:
        raise RuntimeError("FFprobe not found (it ships with FFmpeg).")
    return path


def run_ffmpeg(args: list[str], cwd: Path | None = None) -> None:
    command = [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y", *args]
    result = subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"FFmpeg failed (exit {result.returncode}): {result.stderr.strip()[-3000:]}"
        )


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            ffprobe_bin(), "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(f"FFprobe failed for {path}: {result.stderr.strip()}")
    return float(json.loads(result.stdout)["format"]["duration"])


@lru_cache(maxsize=None)
def has_filter(name: str) -> bool:
    try:
        result = subprocess.run(
            [ffmpeg_bin(), "-hide_banner", "-filters"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    except RuntimeError:
        return False
    return any(
        len(parts) > 1 and parts[1] == name
        for parts in (line.split() for line in result.stdout.splitlines())
    )


def subtitles_filter(ass_name: str, cwd: Path) -> str:
    """subtitles filter that also loads the bundled fonts in assets/fonts (thumbnail fonts)."""
    fonts = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    if fonts.exists():
        try:
            rel = os.path.relpath(fonts, Path(cwd).resolve()).replace("\\", "/")
            return f"subtitles={ass_name}:fontsdir={rel}"
        except ValueError:  # different drive on Windows
            pass
    return f"subtitles={ass_name}"
