
CAMERA_MOTIONS = ["zoom_in", "zoom_out", "pan_up", "pan_down", "pan_left", "pan_right"]

LANGUAGE_RULES = {
    "english": "",
    "telugu_bilingual": """
LANGUAGE RULES (very important — the audience is Telugu speakers):
- "narration": natural, conversational spoken Telugu in Telugu script (తెలుగు లిపి), like a curious
  Telugu storyteller — simple everyday words, not bookish/Sanskritised Telugu. 4-9 words per scene (short, punchy).
  Common English words people actually say in Telugu (e.g. "train", "city") may stay in Telugu script.
- "on_screen_hook": 2-4 words in Telugu script.
- "youtube_title": bilingual format "<Telugu phrase> | <English phrase>", max 90 characters total,
  e.g. "ఆకాశం గాజుగా మారితే? | What If the Sky Turned to Glass".
- "description": first sentence in Telugu, second sentence in English.
- "tags": mix of Telugu and English keywords (include e.g. "telugu shorts", "telugu facts").
- "visual_description", "framing", "visual_style", "main_subject", "hook", "story", "title": ENGLISH
  (they are used by the image generator).
""",
}


def build_concept_prompt(
    count: int = 3,
    themes: list[str] | None = None,
    avoid_titles: list[str] | None = None,
    niche: str = "surreal impossible visual experiences",
    style: str = "cinematic, photorealistic, surprising, high contrast",
    avoid: list[str] | None = None,
    language_mode: str = "english",
    scenes: int = 7,
) -> str:
    theme_block = ""
    if themes:
        lines = "\n".join(f"  {i}. {theme}" for i, theme in enumerate(themes, start=1))
        theme_block = (
            "\nUse exactly one of these themes per concept, in this order:\n"
            f"{lines}\n"
        )

    avoid_block = ""
    if avoid_titles:
        recent = "\n".join(f"- {title}" for title in avoid_titles)
        avoid_block = (
            "\nThese titles were already published. Do NOT repeat or closely "
            f"imitate them:\n{recent}\n"
        )

    avoid_rules = "\n".join(f"- No {item}." for item in (avoid or []))

    return f"""
You are the creative director of WOWW VISUALS, a YouTube Shorts channel about
{niche}. Visual style: {style}.

Generate exactly {count} original YouTube Shorts concepts.
{theme_block}{avoid_block}
RETENTION RULES (this is what decides reach on Shorts):
- Scene 1 = the MOST visually shocking, impossible image of the whole story (show the payoff first),
  a close, bold, high-contrast composition with one clear subject. Viewers decide in 1 second.
- Exactly {scenes} scenes per concept, ~15-20 seconds total: fast cuts, each scene a NEW striking image
  (different angle/scale/location), escalating to the biggest reveal in the last scene.
- Narration: very short, punchy lines (4-9 words each), energetic and mysterious, like telling a friend
  something unbelievable. Scene 1 line is a question or shocking statement that creates instant curiosity.
- LOOP: the last scene's narration must flow naturally back into scene 1's line, so the video replays
  seamlessly (e.g. last line ends with "...and that's why", first line continues the thought).
- Never say "subscribe" or "like".
- One consistent main subject and visual identity across all scenes.
- Every scene must be a single still image an AI image model can render (no text, logos or UI in the image).
- Fictional/surreal content must not be presented as real news or real scientific fact.
- No copyrighted characters, brands, real celebrities, gore, or sexual content.
{avoid_rules}
{LANGUAGE_RULES.get(language_mode, "")}
YOUTUBE METADATA RULES:
- youtube_title: max 60 characters, curiosity-driven, honest, no hashtags, no emojis spam (max 1 emoji).
  Frame it as imagination ("What if...", "If...", "Imagine...", "A world where...") — never as a real
  discovery or news event (avoid "discovered", "found", "scientists", "breaking", "real").
- description: 2 sentences describing the video.
- hashtags: 3 to 5 relevant hashtags, each starting with #, always including "#shorts".
- tags: 8 to 12 search keywords (plain words, no #).
- on_screen_hook: 2-5 words shown on screen in the first 2 seconds (uppercase-friendly).

camera_movement must be one of: {", ".join(CAMERA_MOTIONS)}. Vary them between scenes.

Return ONLY valid JSON with this exact structure:

{{
  "concepts": [
    {{
      "title": "Internal working title",
      "youtube_title": "Public YouTube title",
      "description": "Two sentence description",
      "hashtags": ["#shorts", "#surreal", "#aiart"],
      "tags": ["surreal", "impossible visuals"],
      "on_screen_hook": "THIS SHOULDN'T EXIST",
      "hook": "Opening visual that grabs attention",
      "story": "One-sentence story summary",
      "visual_style": "Consistent visual direction (lighting, palette, lens)",
      "main_subject": "Precise description of the recurring subject",
      "scenes": [
        {{
          "scene": 1,
          "visual_description": "Detailed description of the still image",
          "framing": "e.g. extreme wide shot, low angle",
          "camera_movement": "zoom_in",
          "narration": "One short narration sentence"
        }}
      ],
      "final_reveal": "The surprising ending"
    }}
  ]
}}
"""
