"""Prompts for story series: the ordered episode outline, and the per-part instructions."""

import json


def build_outline_prompt(item: dict) -> str:
    parts = int(item.get("parts", 30))
    return f"""
You are planning a Telugu YouTube Shorts series: "{item.get('name_en')}" ({item.get('name_te', '')}).
Source / tradition to follow faithfully: {item.get('source', item.get('name_en'))}.

Split the whole story into about {parts} consecutive parts, in the traditional story order, from the
very beginning to the end. Each part is ONE 30-second Short about ONE dramatic, emotional or wise
moment, so it must work on its own for a new viewer, yet lead naturally into the next part.
Do not invent events that are not part of the tradition. Keep it respectful.

Also write a character sheet: for every recurring character, ONE precise visual description in English
(age, face, skin tone, hair, clothes, colours, ornaments, weapons) in a traditional Indian style, so an
AI image model draws them the same way in every part.

Return ONLY valid JSON:
{{
  "characters": {{"Name": "precise visual description", "...": "..."}},
  "parts": [
    {{"part": 1, "title_te": "short Telugu title", "title_en": "short English title",
      "summary": "2-3 English sentences: exactly what happens in this moment",
      "characters": ["Name", "..."]}}
  ]
}}
"""


def build_episode_brief(ep: dict) -> str:
    """Extra rules appended to the normal story prompt to turn it into 'Part N' of a series."""
    item, part, total = ep["series"], ep["part"], ep["total"]
    episode = ep["episode"]
    names = episode.get("characters") or list(ep["characters"])[:4]
    sheet = {n: ep["characters"][n] for n in names if n in ep["characters"]}
    previous = ep.get("previous")
    nxt = ep.get("next")
    name_te = item.get("name_te", item.get("name_en"))

    if nxt:
        ending = (
            f'The LAST narration line ends on a cliffhanger that leads into the next part '
            f'("{nxt.get("title_en")}") and then says, in Telugu: '
            f'"తర్వాత ఏం జరిగిందో Part {part + 1} లో... Follow అవ్వండి!" (keep the whole line under 20 words).'
        )
    else:
        next_series = ep.get("next_series") or {}
        ending = (
            f'This is the FINAL part. The LAST narration line closes the whole {name_te} with its meaning, '
            f'then says: "{name_te} సమాప్తం! తర్వాత {next_series.get("name_te", "కొత్త కథ")}... Follow అవ్వండి!"'
        )

    return f"""
SERIES MODE — this Short is PART {part} of {total} of "{item.get('name_en')}" ({name_te}).
Tell exactly this episode, faithfully: {episode.get('title_en')} — {episode.get('summary')}
{f"Previous part (do not retell it, at most one short reminder): {previous.get('summary')}" if previous else "This is the first part: open the whole series with a powerful hook."}
Characters in this part — use these EXACT looks in every visual_description and in main_character:
{json.dumps(sheet, ensure_ascii=False, indent=1)}
- Scene 1 must hook a viewer who never saw the earlier parts.
- {ending}
- "youtube_title": ONLY the hook (max 40 characters, Telugu, optional 1 emoji); the code adds
  "{name_te} Part {part}" in front.
- "cover_top" + "cover_big": a curiosity question about THIS moment (no part number).
- Respectful, devotional grandeur; gods and heroes look divine and traditional.
"""
