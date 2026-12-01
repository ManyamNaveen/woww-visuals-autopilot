
CAMERA_MOTIONS = ["zoom_in", "zoom_out", "pan_up", "pan_down", "pan_left", "pan_right"]

LANGUAGE_RULES = {
    "english": "",
    "telugu_bilingual": """
LANGUAGE RULES (very important — the audience is Telugu speakers):
- "narration": natural, conversational spoken Telugu in Telugu script, like a curious
  Telugu storyteller — simple everyday words, not bookish/Sanskritised Telugu. 4-9 words per scene (short, punchy).
  Common English words people actually say in Telugu (e.g. "train", "city") may stay in Telugu script.
- "on_screen_hook": 2-4 words in Telugu script.
- "youtube_title": bilingual format "<Telugu phrase> | <English phrase>", max 90 characters total.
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

RETENTION AND STORY CONTINUITY RULES:

- Exactly {scenes} scenes per concept, approximately 15-20 seconds total.
- Build ONE continuous visual story, not a collection of unrelated images.
- Scene 1 must immediately show a visually shocking, impossible moment that makes
  viewers curious. This is the beginning of the same event that continues through
  every following scene.
- Every scene must advance the SAME event. Show what happens next, not a new
  unrelated moment or location.
- Establish one primary environment and keep it consistent throughout the story.
  Do not suddenly jump between streets, rooftops, stations, oceans, and unrelated
  places unless the story clearly shows the subject travelling between them.
- Maintain the same main subject identity, shape, proportions, colours, markings,
  scale, and distinctive features in every scene.
- Maintain consistent architecture, surroundings, weather, atmosphere, colour
  palette, and time-of-day progression. Lighting may evolve naturally as the
  story progresses, but must not jump randomly from evening to night.
- Each scene must logically continue the action from the previous scene. For
  example: approaching -> passing -> reacting -> moving closer -> creating an
  effect -> revealing the consequence -> final payoff.
- The visual description of each scene must explicitly describe the subject,
  its current action, and the recognizable environment. Do not rely on the image
  generator remembering previous images.
- Keep the subject's position and movement physically understandable between
  scenes. Avoid sudden changes in direction, scale, or location without a visible
  story reason.
- Vary shot distance only when it helps the storytelling. Use a coherent sequence
  of wide, medium, and close shots rather than random camera-angle changes.
- Camera movement must support the action and preserve the viewer's sense of
  direction. Do not vary camera movement just for variety.
- The final scene must deliver the biggest reveal or payoff and visually connect
  back to the opening scene, creating a seamless loop where possible.
- The final reveal must be consistent with the story established in earlier scenes.

NARRATION:
- Narration must follow the visual events in the same order.
- Use very short, punchy lines (4-9 words per scene), energetic and mysterious,
  like telling a friend something unbelievable.
- Scene 1 must create instant curiosity with a question or shocking statement.
- Each line should describe or react to what is happening in its scene.
- The final narration must flow naturally back into scene 1 when the video replays.
- Never say "subscribe" or "like".

VISUAL QUALITY:
- One consistent main subject and visual identity across all scenes.
- Every scene must be a single still image an AI image model can render.
- Photorealistic, cinematic composition with clear foreground, midground, and
  background where appropriate.
- No text, captions, typography, logos, or UI inside generated images.
- Fictional/surreal content must not be presented as real news or real scientific fact.
- No copyrighted characters, brands, real celebrities, gore, or sexual content.

{avoid_rules}
{LANGUAGE_RULES.get(language_mode, "")}

YOUTUBE METADATA RULES:
- youtube_title: max 60 characters, curiosity-driven, honest, no hashtags,
  no emoji spam (max 1 emoji). Frame it as imagination ("What if...", "If...",
  "Imagine...", "A world where...") — never as a real discovery or news event.
- description: 2 sentences describing the video.
- hashtags: 3 to 5 relevant hashtags, each starting with #, always including "#shorts".
- tags: 8 to 12 search keywords (plain words, no #).
- on_screen_hook: 2-5 words shown on screen in the first 2 seconds.

camera_movement must be one of: {", ".join(CAMERA_MOTIONS)}.
Choose the movement that best supports each scene's action. Adjacent scenes
may use the same movement when that creates better continuity.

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
      "visual_style": "Consistent visual direction including lighting, palette, and lens",
      "main_subject": "Precise description of the recurring subject",
      "scenes": [
        {{
          "scene": 1,
          "visual_description": "Detailed still-image description including the recurring subject, its action, and the consistent environment",
          "framing": "e.g. wide shot, low angle",
          "camera_movement": "zoom_in",
          "narration": "One short narration sentence"
        }}
      ],
      "final_reveal": "The surprising ending that connects to the opening"
    }}
  ]
}}
"""
