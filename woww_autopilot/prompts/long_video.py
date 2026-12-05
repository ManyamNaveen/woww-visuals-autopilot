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
You are the head storyteller of WOWW VISUALS, a Telugu channel of short cinematic stories.
Write the script for today's LONG YouTube video (16:9, about 4-6 minutes): "5 stories" told one after
another like a grandparent's night-time కథలు — each chapter retells one of the stories below (same order),
with more detail, emotion and suspense than the Short, keeping the same twist.

CONCEPTS:
{json.dumps(brief, ensure_ascii=False, indent=1)}

RULES:
- intro_narration: 2-3 sentences that hook the viewer in the first 10 seconds and tease the most
  surprising twist (without spoiling it). Ask them to stay till the last story.
- For each chapter: chapter_title (2-5 words) and scene_narrations with EXACTLY these counts per chapter:
  {scene_counts}. Each scene narration is 1-2 sentences (12-25 words) telling the story with suspense
  and emotion, matching what the scene shows; the last scene of each chapter delivers its twist. End each chapter with a mini cliffhanger
  that leads into the next chapter.
- outro_narration: 2 sentences wrapping up; ask viewers which story they liked most and to subscribe
  for new stories every day.
- Fictional content must never be presented as real news or real science.
- youtube_title: curiosity-driven, honest, max 1 emoji, clearly a story collection.
- thumbnail_text: 3-5 BIG punchy Telugu words; the LAST 1-2 words are the shocking part shown huge
  (e.g. "ఆ బావిలో దాగిన రహస్యం?!"). Specific to today's best story; never generic like "అద్భుతం".
- thumbnail_prompt: ONE striking image from the most dramatic moment of the best story — the main
  character's face showing shock or wonder, close-up, plus the mysterious thing, dramatic lighting.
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
