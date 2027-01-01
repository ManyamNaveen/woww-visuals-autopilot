"""Daily publishing slots, per-day run state and title history."""

import json
import shutil
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from woww_autopilot.config import ROOT, setting_path, settings


def channel_tz() -> ZoneInfo:
    return ZoneInfo(settings()["channel"].get("timezone", "Asia/Kolkata"))


def today() -> date:
    return datetime.now(channel_tz()).date()


def slots_for(day: date) -> list[dict]:
    tz = channel_tz()
    result = []
    for slot in settings()["schedule"]["slots"]:
        hour, minute = (int(p) for p in str(slot["time"]).split(":"))
        result.append({
            "label": slot.get("label", ""),
            "time": datetime.combine(day, time(hour, minute), tzinfo=tz),
        })
    return sorted(result, key=lambda s: s["time"])


def plan_publish_times(slot_times: list[datetime], now: datetime | None = None) -> list[datetime]:
    """Keep each slot, but push slots that are already too close/past into the future."""
    schedule = settings()["schedule"]
    lead = timedelta(minutes=int(schedule.get("min_lead_minutes", 20)))
    gap = timedelta(minutes=int(schedule.get("late_gap_minutes", 60)))
    now = now or datetime.now(channel_tz())

    planned, earliest = [], now + lead
    for slot in slot_times:
        when = max(slot, earliest)
        planned.append(when)
        earliest = when + gap if when != slot else max(earliest, when + timedelta(minutes=30))
    return planned


# --------------------------------------------------------------------------- state

def runs_dir() -> Path:
    return setting_path("output_dir") / "runs"


def day_dir(day: date) -> Path:
    return runs_dir() / day.isoformat()


def state_path(day: date) -> Path:
    # Tracked by git (data/) so laptop and cloud runs never double-upload a day.
    return ROOT / "data" / "runs" / f"{day.isoformat()}.json"


def load_state(day: date) -> dict:
    path = state_path(day)
    legacy = day_dir(day) / "state.json"
    for candidate in (path, legacy):
        if candidate.exists():
            return json.loads(candidate.read_text(encoding="utf-8"))
    return {"date": day.isoformat(), "slots": []}


def save_state(day: date, state: dict) -> None:
    path = state_path(day)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(path)


# --------------------------------------------------------------------------- history

def history_path() -> Path:
    # Lives in data/ (tracked by git) so cloud runs remember previous titles.
    return ROOT / "data" / "history.json"


def recent_titles(limit: int = 60) -> list[str]:
    path = history_path()
    if not path.exists():
        return []
    items = json.loads(path.read_text(encoding="utf-8"))
    return [item["title"] for item in items[-limit:]]


def recent_ideas(days: int = 45) -> list[str]:
    """One-line story summaries (English) of the Shorts planned in the last `days` daily runs,
    so the same idea is not told again under a new title (e.g. "rooster dieting" twice)."""
    ideas = []
    for path in sorted((ROOT / "data" / "runs").glob("*.json"))[-days:]:
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for slot in state.get("slots", []):
            concept = slot.get("concept") or {}
            idea = concept.get("idea_key") or concept.get("story")
            if idea:
                ideas.append(idea)
    return ideas


def add_history(title: str, video_id: str | None, day: date) -> None:
    path = history_path()
    items = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    items.append({"title": title, "video_id": video_id, "date": day.isoformat()})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items[-500:], indent=2, ensure_ascii=False), encoding="utf-8")


def cleanup_old_runs(keep_days: int) -> list[Path]:
    """Delete heavy media from old run folders (state.json/concepts are kept)."""
    removed = []
    if keep_days <= 0 or not runs_dir().exists():
        return removed
    cutoff = today() - timedelta(days=keep_days)
    for folder in runs_dir().iterdir():
        try:
            folder_day = date.fromisoformat(folder.name)
        except ValueError:
            continue
        if folder_day < cutoff:
            for video in folder.iterdir():
                if video.is_dir():
                    shutil.rmtree(video, ignore_errors=True)
                    removed.append(video)
    return removed
