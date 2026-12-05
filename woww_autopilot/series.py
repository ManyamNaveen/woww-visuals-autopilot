"""Story series (Ramayana, Mahabharata, ...) told in order, one part per Short.

Each series gets an ordered episode outline (written once by Gemini, then kept in
data/series/<id>.json) plus a shared character sheet so every part looks consistent.
Progress lives in data/series/progress.json; the daily GitHub run commits data/, so the
next day continues with the next part. When a series ends, the next one in
config `series.order` starts; after the last one it starts again from the first
("season 2"), so posting never stops.
"""

import json

from woww_autopilot.config import ROOT, settings

SERIES_DIR = ROOT / "data" / "series"
PROGRESS = SERIES_DIR / "progress.json"


def series_config() -> dict:
    return settings().get("series") or {}


def catalog() -> list[dict]:
    return [s for s in series_config().get("order") or [] if s.get("id")]


def per_day() -> int:
    cfg = series_config()
    return int(cfg.get("per_day", 0)) if cfg.get("enabled", True) and catalog() else 0


def load_progress() -> dict:
    if PROGRESS.exists():
        try:
            return json.loads(PROGRESS.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {"index": 0, "next_part": 1, "season": 1, "published": []}


def save_progress(progress: dict) -> None:
    SERIES_DIR.mkdir(parents=True, exist_ok=True)
    PROGRESS.write_text(json.dumps(progress, indent=2, ensure_ascii=False), encoding="utf-8")


def _generate_outline(item: dict) -> dict:
    from woww_autopilot.ai.concept_generator import _clean_json
    from woww_autopilot.ai.gemini_client import get_gemini_client
    from woww_autopilot.prompts.series_prompts import build_outline_prompt

    client = get_gemini_client()
    wanted = int(item.get("parts", 30))
    last_error = None
    for _ in range(3):
        try:
            data = _clean_json(client.generate_text(build_outline_prompt(item), json_mode=True, temperature=0.6))
            parts = [p for p in data.get("parts") or [] if isinstance(p, dict) and p.get("summary")]
            if len(parts) < max(5, int(wanted * 0.7)):
                raise ValueError(f"outline has {len(parts)} parts, expected about {wanted}")
            from woww_autopilot.ai.concept_generator import to_telugu_script
            for number, part in enumerate(parts, start=1):
                part["part"] = number
                part["title_te"] = to_telugu_script(part.get("title_te", ""))
            return {"id": item["id"], "characters": data.get("characters") or {}, "parts": parts}
        except ValueError as error:
            last_error = error
            print(f"  Series outline invalid, regenerating: {error}")
    raise RuntimeError(f"Could not create the {item['id']} outline: {last_error}")


def outline(item: dict) -> dict:
    """The ordered episode list of a series (created once, then reused)."""
    path = SERIES_DIR / f"{item['id']}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    print(f"  Writing the {item.get('name_en', item['id'])} episode outline ...")
    data = _generate_outline(item)
    SERIES_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def next_episodes(count: int, advance: bool = True) -> list[dict]:
    """The next `count` parts in story order. advance=False only peeks (for test renders)."""
    items = catalog()
    if not items or count < 1:
        return []
    progress = load_progress()
    episodes = []
    for _ in range(count):
        index = progress["index"] % len(items)
        item = items[index]
        data = outline(item)
        parts = data["parts"]
        number = min(max(progress["next_part"], 1), len(parts))
        episodes.append({
            "series": item,
            "characters": data.get("characters") or {},
            "part": number,
            "total": len(parts),
            "season": progress.get("season", 1),
            "episode": parts[number - 1],
            "previous": parts[number - 2] if number > 1 else None,
            "next": parts[number] if number < len(parts) else None,
            "next_series": items[(index + 1) % len(items)] if number >= len(parts) else None,
        })
        if number >= len(parts):            # series finished -> next series, part 1
            progress["index"] = index + 1
            progress["next_part"] = 1
            if progress["index"] % len(items) == 0:
                progress["season"] = progress.get("season", 1) + 1
        else:
            progress["next_part"] = number + 1
    if advance:
        save_progress(progress)
    return episodes


def record_published(concept: dict, video_id: str | None) -> None:
    meta = concept.get("series") or {}
    if not meta:
        return
    progress = load_progress()
    progress.setdefault("published", []).append(
        {"series": meta.get("id"), "part": meta.get("part"), "video_id": video_id}
    )
    progress["published"] = progress["published"][-300:]
    save_progress(progress)
