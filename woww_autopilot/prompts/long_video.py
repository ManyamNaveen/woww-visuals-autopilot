"""Prompt for the daily long-form (16:9) video script built from the day's concepts."""

import json


def build_long_video_prompt(concepts: list[dict], language_mode: str = "telugu_bilingual") -> str:
    brief = [
        {
            "chapter": i,
            "title": c.get("title"),
            "story": c.get("story"),
            "final_reveal": c.get("final_reveal"),
            "scenes": [s.get("visual_description") for s in c.get("scenes", [])],
        }
        for i, c in enumerate(concepts, start=1)
    ]
    scene_counts = [len(c.get("scenes", [])) for c in concepts]

    if language_mode == "telugu_bilingual":
        language = """
LANGUAGE:
- All narration, chapter_title and thumbnail_text in natural, conversational spoken Telugu (Telugu script),
  like a gripping Telugu storyteller — simple everyday words, not bookish Telugu.
- youtube_title: bilingual "<Telugu phrase> | <English phrase>", max 95 characters.
- description: 2-3 sentences in Telugu, then 2 sentences in English.
- chapter_title_en: short English chapter title.
- thumbnail_prompt: ENGLISH (used by the image generator).
"""
    else:
        language = "\nLANGUAGE: everything in English.\n"

    return f"""
You are the head writer of WOWW VISUALS, a channel about surreal, impossible visual worlds.
Write the script for today's LONG YouTube video (16:9, about 4-6 minutes) titled like
"5 impossible worlds" — each chapter is one of the concepts below (same order).

CONCEPTS:
{json.dumps(brief, ensure_ascii=False, indent=1)}

RULES:
- intro_narration: 2-3 sentences that hook the viewer in the first 10 seconds and tease the most
  impossible world (without spoiling it). Ask them to watch till the end for the final world.
- For each chapter: chapter_title (2-5 words) and scene_narrations with EXACTLY these counts per chapter:
  {scene_counts}. Each scene narration is 1-2 vivid sentences (12-25 words) describing what the viewer
  sees and why it is impossible, building curiosity scene by scene. End each chapter with a mini cliffhanger
  that leads into the next chapter.
- outro_narration: 2 sentences wrapping up; invite viewers to comment which world they would visit and to
  subscribe for a new video every day.
- Fictional content must never be presented as real news or real science.
- youtube_title: curiosity-driven, honest, max 1 emoji, framed as imagination ("What if", "Imagine").
- thumbnail_text: 2-4 BIG punchy words that create curiosity, specific to TODAY's most impossible world
  (name the thing: e.g. a giant turtle, a glass wave). Must be different every day; do NOT use generic
  phrases like "ఇది నిజమా" or "అద్భుతం".
- thumbnail_prompt: ONE striking image combining the most impossible element of the day — a single huge
  subject, extreme scale contrast, dramatic lighting.
- tags: 12-15 keywords (Telugu and English mixed).
{language}
Return ONLY valid JSON:
{{
  "youtube_title": "...",
  "description": "...",
  "tags": ["..."],
  "thumbnail_text": "...",
  "thumbnail_prompt": "...",
  "intro_narration": "...",
  "chapters": [
    {{"chapter_title": "...", "chapter_title_en": "...", "scene_narrations": ["...", "..."]}}
  ],
  "outro_narration": "..."
}}
"""
