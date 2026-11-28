
import json
import random

from woww_autopilot.ai.gemini_client import get_gemini_client
from woww_autopilot.config import settings
from woww_autopilot.prompts.shorts_concepts import CAMERA_MOTIONS, build_concept_prompt


def pick_themes(count: int) -> list[str]:
    themes = list(settings()["content"].get("themes") or [])
    if not themes:
        return []
    random.shuffle(themes)
    while len(themes) < count:
        themes += themes
    return themes[:count]


def _clean_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as error:
        raise ValueError(f"Gemini returned invalid JSON: {error}") from error


def _normalise(concept: dict) -> dict:
    title = (concept.get("youtube_title") or concept.get("title") or "").strip()
    title = title.replace("<", "").replace(">", "")
    if not title:
        raise ValueError("Concept is missing a title")
    concept["youtube_title"] = title[:90]
    concept.setdefault("title", title)

    concept["description"] = (concept.get("description") or concept.get("story") or "").replace("<", "").replace(">", "")

    hashtags = [
        "#" + tag.strip().lstrip("#").replace(" ", "")
        for tag in concept.get("hashtags") or []
        if tag and tag.strip().lstrip("#")
    ]
    required = settings()["content"].get("required_hashtags") or ["#shorts"]
    required_lower = {r.lower() for r in required}
    extra = [h for h in hashtags if h.lower() not in required_lower]
    concept["hashtags"] = (required + extra)[:max(5, len(required))]

    tags, total = [], 0
    for tag in concept.get("tags") or []:
        tag = str(tag).strip().lstrip("#").replace("<", "").replace(">", "")
        telugu_or_ascii = all(ord(c) < 128 or 0x0C00 <= ord(c) <= 0x0C7F or c in "‌‍" for c in tag)
        if tag and telugu_or_ascii and total + len(tag) + 2 < 450:
            tags.append(tag)
            total += len(tag) + 2
    concept["tags"] = tags

    concept["on_screen_hook"] = (concept.get("on_screen_hook") or "").strip()[:40]

    wanted = int(settings()["production"].get("scenes_per_short", 7))
    scenes = concept.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < min(5, wanted):
        raise ValueError(f"Concept '{title}' must contain {wanted} scenes")
    scenes = concept["scenes"] = scenes[:wanted]

    for index, scene in enumerate(scenes, start=1):
        scene["scene"] = index
        if not scene.get("visual_description"):
            raise ValueError(f"Scene {index} of '{title}' has no visual_description")
        if scene.get("camera_movement") not in CAMERA_MOTIONS:
            scene["camera_movement"] = CAMERA_MOTIONS[index % len(CAMERA_MOTIONS)]
        scene["narration"] = (scene.get("narration") or "").strip()

    return concept


def generate_concepts(
    count: int = 3,
    themes: list[str] | None = None,
    avoid_titles: list[str] | None = None,
) -> list[dict]:
    """Generate and validate original WOWW VISUALS concepts."""

    if count < 1:
        raise ValueError("Concept count must be at least 1")

    content = settings()["content"]
    if themes is None:
        themes = pick_themes(count)

    prompt = build_concept_prompt(
        count,
        themes=themes,
        avoid_titles=avoid_titles,
        niche=content.get("niche", ""),
        style=content.get("style", ""),
        avoid=content.get("avoid"),
        language_mode=content.get("language_mode", "english"),
        scenes=int(settings()["production"].get("scenes_per_short", 7)),
    )

    client = get_gemini_client()
    last_error: Exception | None = None

    for _ in range(3):
        try:
            data = _clean_json(client.generate_text(prompt, json_mode=True, temperature=1.0))
            concepts = data.get("concepts") if isinstance(data, dict) else data
            if not isinstance(concepts, list) or len(concepts) < count:
                raise ValueError(f"Expected {count} concepts in Gemini response")
            concepts = [_normalise(c) for c in concepts[:count]]
            for concept, theme in zip(concepts, themes or []):
                concept["theme"] = theme
            return concepts
        except ValueError as error:
            last_error = error
            print(f"Concept validation failed, regenerating: {error}")

    raise RuntimeError(f"Could not get valid concepts from Gemini: {last_error}")
