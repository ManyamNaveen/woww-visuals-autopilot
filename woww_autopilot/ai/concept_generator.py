
import json
import random

from woww_autopilot.ai.gemini_client import get_gemini_client
from woww_autopilot.config import settings
from woww_autopilot.prompts.shorts_concepts import CAMERA_MOTIONS, build_concept_prompt


def pick_themes(count: int, fmt: dict | None = None) -> list[str]:
    themes = list((fmt or settings()["content"]).get("themes") or [])
    if not themes:
        return []
    random.shuffle(themes)
    while len(themes) < count:
        themes += themes
    return themes[:count]


def content_formats() -> list[dict]:
    """The channel's content formats (content.formats in settings); empty = one default format."""
    return [f for f in settings()["content"].get("formats") or [] if f.get("per_day", 1) > 0]


def format_by_id(format_id: str | None) -> dict | None:
    return next((f for f in content_formats() if f.get("id") == format_id), None)


def daily_formats(count: int) -> list[dict | None]:
    """Which format each of the day's standalone Shorts uses, interleaved (A, B, A, B)."""
    formats = content_formats()
    if not formats:
        return [None] * count
    queues = [[f] * int(f.get("per_day", 1)) for f in formats]
    order = []
    while any(queues):
        for queue in queues:
            if queue:
                order.append(queue.pop())
    while len(order) < count:
        order += order
    return order[:count]


def _clean_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as error:
        # Flash-lite sometimes writes slightly broken JSON (a stray comma or quote): repair it.
        try:
            from json_repair import repair_json

            repaired = repair_json(cleaned, return_objects=True)
            if isinstance(repaired, (dict, list)) and repaired:
                return repaired
        except ImportError:
            pass
        raise ValueError(f"Gemini returned invalid JSON: {error}") from error


def to_telugu_script(text: str) -> str:
    """Gemini sometimes slips letters of other Indian scripts (Hindi, Kannada, Malayalam, Tamil...)
    into Telugu text. All Indic Unicode blocks (U+0900-U+0DFF, 128 code points each) share one layout,
    so each letter maps to its Telugu twin at the same position in the Telugu block."""
    out = []
    for ch in text or "":
        code = ord(ch)
        if code in (0x0964, 0x0965):                       # danda -> full stop
            out.append(".")
        elif 0x0900 <= code <= 0x0DFF and not 0x0C00 <= code <= 0x0C7F:
            mapped = chr(0x0C00 + (code - 0x0900) % 0x80)
            out.append(mapped if mapped.isprintable() else "")
        else:
            out.append(ch)
    return "".join(out)


def _normalise(concept: dict, fmt: dict | None = None) -> dict:
    for key in ("youtube_title", "description", "cover_top", "cover_big", "on_screen_hook"):
        if isinstance(concept.get(key), str):
            concept[key] = to_telugu_script(concept[key])
    for scene in concept.get("scenes") or []:
        if isinstance(scene, dict) and isinstance(scene.get("narration"), str):
            scene["narration"] = to_telugu_script(scene["narration"])
    explainer = (fmt or {}).get("kind") == "explainer"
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
    required = (fmt or {}).get("required_hashtags") or settings()["content"].get("required_hashtags") or ["#shorts"]
    required_lower = {r.lower() for r in required}
    extra = [h for h in hashtags if h.lower() not in required_lower]
    # YouTube ignores ALL hashtags on a video that has more than 60; 15 is the useful maximum.
    limit = int(settings()["content"].get("max_hashtags", 15))
    seen, merged = set(), []
    for tag in required + extra:
        if tag.lower() not in seen and allowed_tag(tag):
            seen.add(tag.lower())
            merged.append(tag)
    concept["hashtags"] = merged[:max(limit, len(required))]

    concept["tags"] = _fit_tags(concept.get("tags") or [])

    concept["on_screen_hook"] = (concept.get("on_screen_hook") or "").strip()[:40]
    concept["cover_top"] = (concept.get("cover_top") or "").strip()[:40]
    concept["cover_big"] = (concept.get("cover_big") or concept["on_screen_hook"]).strip()[:30]
    concept["cover_tag"] = "".join(c for c in (concept.get("cover_tag") or "") if ord(c) < 128).strip().upper()[:32]
    if concept.get("main_character") and not concept.get("main_subject"):
        concept["main_subject"] = concept["main_character"]
    concept["idea_key"] = "".join(c for c in str(concept.get("idea_key") or "").lower() if ord(c) < 128).strip()[:60]
    if fmt:
        concept["format"] = fmt.get("id")
        concept["render_style"] = fmt.get("render_style", "")
        # The format's look always wins over whatever style wording Gemini wrote.
        concept["visual_style"] = f"{fmt.get('style', '')}. {concept.get('visual_style', '')}".strip(" .")
        concept["kind"] = fmt.get("kind", "story")
        if fmt.get("voice"):
            concept["voice"] = fmt["voice"]
        if fmt.get("voice_rate"):
            concept["voice_rate"] = fmt["voice_rate"]
    if explainer:
        concept["subject"] = str(concept.get("subject") or concept.get("main_subject") or "").strip()
        concept.setdefault("main_subject", concept["subject"])
        if not concept["subject"]:
            raise ValueError(f"Explainer '{title}' has no subject")

    wanted = int((fmt or {}).get("scenes") or settings()["production"].get("scenes_per_short", 7))
    scenes = concept.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < min(5, wanted):
        raise ValueError(f"Concept '{title}' must contain {wanted} scenes")
    scenes = concept["scenes"] = scenes[:wanted]

    words = sum(len((s.get("narration") or "").split()) for s in scenes if isinstance(s, dict))
    if words < (5 if explainer else 6) * len(scenes):   # thin scripts with vague lines
        raise ValueError(f"Concept '{title}' narration too thin ({words} words)")

    for index, scene in enumerate(scenes, start=1):
        scene["scene"] = index
        if not scene.get("visual_description"):
            raise ValueError(f"Scene {index} of '{title}' has no visual_description")
        if scene.get("camera_movement") not in CAMERA_MOTIONS:
            scene["camera_movement"] = CAMERA_MOTIONS[index % len(CAMERA_MOTIONS)]
        scene["narration"] = (scene.get("narration") or "").strip()
        scene["motion_prompt"] = (scene.get("motion_prompt") or "").strip() or (
            "subtle natural movement, slow cinematic camera push-in"
        )
        if explainer:
            highlight = scene.get("highlight") or []
            scene["highlight"] = [to_telugu_script(str(w)).strip(" ,.!?") for w in
                                  (highlight if isinstance(highlight, list) else [highlight]) if str(w).strip()][:3]
            english = scene.get("english") if isinstance(scene.get("english"), dict) else {}
            scene["english"] = {to_telugu_script(str(k)).strip(" ,.!?"): "".join(
                c for c in str(v) if ord(c) < 128).strip() for k, v in english.items() if str(v).strip()}
            scene["label"] = "".join(c for c in str(scene.get("label") or "") if ord(c) < 128).strip().upper()[:18]
            info = "".join(c for c in str(scene.get("info") or "") if ord(c) < 128).strip()[:22]
            scene["info"] = info if any(c.isdigit() for c in info) else ""   # number/date cards only
            scene["ring"] = bool(scene.get("ring"))

    return concept


def allowed_tag(tag: str) -> bool:
    return len(tag) > 1 and all(ord(c) < 128 or 0x0C00 <= ord(c) <= 0x0C7F or c in "‌‍" for c in tag)


def _series_concept(ep: dict, concept: dict) -> dict:
    """Stamp a generated concept as 'Part N' of its series: title, tagline, hashtags, metadata."""
    item, part = ep["series"], ep["part"]
    name_te = item.get("name_te", item.get("name_en"))
    hook = concept["youtube_title"].split("|")[0].strip()
    limit = int(settings()["series"].get("hook_max_chars", 42)) if settings().get("series") else 42
    if len(hook) > limit:  # cut at a word boundary, keep a trailing emoji if there was one
        emoji = hook.split()[-1] if hook.split() and not any(c.isalnum() for c in hook.split()[-1]) else ""
        words, cut = hook.split(), ""
        for word in words:
            if len(cut) + len(word) + 1 > limit:
                break
            cut = f"{cut} {word}".strip()
        hook = f"{cut.rstrip('.,!?…')}... {emoji}".strip()
    concept["youtube_title"] = f"{name_te} Part {part} | {hook}"[:95]
    concept["cover_tag"] = f"{item.get('name_en', '').upper()} • PART {part}"
    extra = ["#" + h.lstrip("#") for h in item.get("hashtags") or []]
    concept["hashtags"] = list(dict.fromkeys(concept["hashtags"][:3] + extra + concept["hashtags"][3:]))[
        :int(settings()["content"].get("max_hashtags", 15))]
    tags = [t for t in item.get("tags") or [] if t not in concept["tags"]]
    concept["tags"] = _fit_tags(tags + concept["tags"])
    concept["series"] = {
        "id": item["id"], "name_te": name_te, "name_en": item.get("name_en"), "part": part,
        "total": ep["total"], "season": ep.get("season", 1),
        "next_title": (ep.get("next") or {}).get("title_te"),
    }
    concept["theme"] = f"series:{item['id']}"
    return concept


def tag_cost(tag: str) -> int:
    """Characters YouTube counts for one tag: a tag with spaces is counted with quotes, plus a comma."""
    return len(tag) + (2 if " " in tag else 0) + 1


def _fit_tags(tags: list, budget: int = 470) -> list[str]:
    """Clean tags and keep as many as fit YouTube's 500-character limit (with a safety margin).
    One character over makes the whole upload fail with 400 invalidTags (Dec 8)."""
    result, total = [], 0
    for tag in tags:
        tag = " ".join(str(tag).replace("<", "").replace(">", "").replace(",", " ").split()).lstrip("#")
        if tag and allowed_tag(tag) and tag not in result and len(tag) <= 100 and total + tag_cost(tag) <= budget:
            result.append(tag)
            total += tag_cost(tag)
    return result


def generate_series_concepts(episodes: list[dict]) -> list[dict]:
    """One concept per series episode (Part N), keeping story order and character looks."""
    from woww_autopilot.prompts.series_prompts import build_episode_brief

    content = settings()["content"]
    client = get_gemini_client()
    concepts = []
    for ep in episodes:
        theme = f"Part {ep['part']} of {ep['series'].get('name_en')}: {ep['episode'].get('title_en')}"
        prompt = build_concept_prompt(
            1, themes=[theme], niche=content.get("niche", ""), style=content.get("style", ""),
            avoid=content.get("avoid"), language_mode=content.get("language_mode", "english"),
            scenes=int(settings()["production"].get("scenes_per_short", 6)),
            extra=build_episode_brief(ep),
        )
        last_error = None
        for _ in range(3):
            try:
                data = _clean_json(client.generate_text(prompt, json_mode=True, temperature=0.8))
                items = data.get("concepts") if isinstance(data, dict) else data
                if not isinstance(items, list) or not items:
                    raise ValueError("no concept in Gemini response")
                concepts.append(_series_concept(ep, _normalise(items[0])))
                break
            except ValueError as error:
                last_error = error
                print(f"Series concept invalid, regenerating: {error}")
        else:
            raise RuntimeError(f"Could not write {theme}: {last_error}")
    return concepts


def _title_key(title: str) -> str:
    """Title without hashtags, emoji, punctuation or the series prefix, for duplicate checks."""
    import re

    title = re.sub(r"#\S+", "", title.split("|")[-1])
    return "".join(ch for ch in title if ch.isalnum() or 0x0C00 <= ord(ch) <= 0x0C7F).lower()


def _similar_title(title: str, others: list[str], threshold: float = 0.6) -> str | None:
    """The earlier title this one repeats (near-identical wording), or None."""
    from difflib import SequenceMatcher

    key = _title_key(title)
    if not key:
        return None
    for other in others:
        other_key = _title_key(other)
        if other_key and SequenceMatcher(None, key, other_key).ratio() >= threshold:
            return other
    return None


_FILLER = {"a", "an", "the", "of", "to", "and", "in", "on", "at", "for", "with", "his", "her", "its",
            "goes", "gets", "tries", "trying", "little", "baby", "funny", "cute", "village"}


def _idea_words(text: str) -> set[str]:
    import re

    words = set(re.findall(r"[a-z]+", (text or "").lower())) - _FILLER
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words}   # kites -> kite


def _similar_idea(idea: str, others: list[str]) -> str | None:
    """An earlier idea key this one repeats: most of the same content words (e.g. "rooster goes on
    a diet" vs "rooster dieting troubles"). Long story sentences from old runs are compared
    against the short key only by the key's own words."""
    mine = _idea_words(idea)
    if len(mine) < 2:
        return None
    my_stems = {w[:4] for w in mine}            # "diet" / "dieting" share a stem
    for other in others:
        theirs = _idea_words(other)
        shared = len(my_stems & {w[:4] for w in theirs})
        if len(theirs) <= 6:                    # another short idea key
            if shared >= max(2, round(0.6 * len(my_stems))):
                return other
        elif shared >= max(3, len(my_stems)):   # an old full story sentence: every key word in it
            return other
    return None


def generate_concepts(
    count: int = 3,
    themes: list[str] | None = None,
    avoid_titles: list[str] | None = None,
    fmt: dict | None = None,
    avoid_ideas: list[str] | None = None,
) -> list[dict]:
    """Generate and validate original concepts (all in one format, if given). Gemini writes a few
    spare stories ordered strongest first; the first ones that repeat no title or idea are kept."""

    if count < 1:
        raise ValueError("Concept count must be at least 1")

    content = settings()["content"]
    source = {**content, **(fmt or {})}
    if themes is None:
        themes = pick_themes(count, fmt)

    # Ask for 2 spare stories: Gemini often repeats a popular idea, and one repeat used to fail the
    # whole batch 3 times in a row and so the whole day (Dec 18).
    spare = 2
    if themes:
        themes = list(themes) + pick_themes(spare, fmt)
    if (fmt or {}).get("kind") == "explainer":
        from woww_autopilot.prompts.explainer_prompts import build_explainer_prompt

        prompt = build_explainer_prompt(
            count + spare, themes=themes, avoid_titles=avoid_titles, avoid_ideas=avoid_ideas,
            channel=settings()["channel"].get("name", "Bujji Kathalu"), style=source.get("style", ""),
            avoid=source.get("avoid"), scenes=int(fmt.get("scenes", 8)),
        )
    else:
        prompt = build_concept_prompt(
            count + spare,
            themes=themes,
            avoid_titles=avoid_titles,
            avoid_ideas=avoid_ideas,
            channel=settings()["channel"].get("name", "WOWW VISUALS"),
            niche=source.get("niche", ""),
            style=source.get("style", ""),
            avoid=source.get("avoid"),
            language_mode=content.get("language_mode", "english"),
            scenes=int(settings()["production"].get("scenes_per_short", 7)),
            rules=source.get("rules", "devotional"),
            extra="Order the stories from the funniest / most lovable to the weakest.",
        )

    client = get_gemini_client()
    last_error: Exception | None = None
    repeats: list[dict] = []   # valid but repeated ideas: better to post one than to post nothing

    for attempt in range(4):
        try:
            data = _clean_json(client.generate_text(prompt, json_mode=True, temperature=1.0))
            items = data.get("concepts") if isinstance(data, dict) else data
            if not isinstance(items, list) or not items:
                raise ValueError("No concepts in Gemini response")
            fresh, seen, seen_ideas = [], list(avoid_titles or []), list(avoid_ideas or [])
            for item, theme in zip(items, (themes or []) + [None] * len(items)):
                try:
                    concept = _normalise(item, fmt)
                except (ValueError, AttributeError, TypeError) as error:
                    print(f"Concept skipped: {error}")
                    continue
                if theme:
                    concept["theme"] = theme
                clash = _similar_title(concept["youtube_title"], seen) or _similar_idea(
                    concept.get("idea_key", ""), seen_ideas)
                if clash:
                    print(f"Concept skipped: '{concept['youtube_title']}' ({concept.get('idea_key')}) repeats '{clash}'")
                    repeats.append(concept)
                    continue
                seen.append(concept["youtube_title"])
                if concept.get("idea_key"):
                    seen_ideas.append(concept["idea_key"])
                fresh.append(concept)
                if len(fresh) == count:
                    return fresh
            raise ValueError(f"only {len(fresh)}/{count} new concepts")
        except ValueError as error:
            last_error = error
            print(f"Concept generation attempt {attempt + 1} failed, regenerating: {error}")

    if len(repeats) >= count:
        print(f"[yellow]Using {count} repeated idea(s): no fresh concept after 4 attempts[/yellow]")
        return repeats[:count]
    raise RuntimeError(f"Could not get valid concepts from Gemini: {last_error}")


def generate_daily_concepts(count: int, avoid_titles: list[str] | None = None,
                            avoid_ideas: list[str] | None = None, day=None) -> list[dict]:
    """The day's standalone Shorts, format by format, in interleaved slot order (A, B, A, B).
    The starting format rotates by date, so with 1 Short a day the formats alternate daily."""
    from datetime import date as _date

    plan = daily_formats(max(count, len(content_formats()) or 1))
    shift = (day or _date.today()).toordinal() % len(plan)
    plan = (plan[shift:] + plan[:shift])[:count]
    seen = list(avoid_titles or [])
    ideas = list(avoid_ideas or [])
    by_format: dict = {}
    for fmt in plan:
        key = (fmt or {}).get("id")
        if key not in by_format:
            wanted = sum(1 for f in plan if (f or {}).get("id") == key)
            by_format[key] = generate_concepts(wanted, avoid_titles=seen, fmt=fmt, avoid_ideas=ideas)
            seen += [c["youtube_title"] for c in by_format[key]]
            ideas += [c["idea_key"] for c in by_format[key] if c.get("idea_key")]
    return [by_format[(fmt or {}).get("id")].pop(0) for fmt in plan]
