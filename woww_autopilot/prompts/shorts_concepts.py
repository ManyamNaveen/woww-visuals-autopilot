CAMERA_MOTIONS = ["zoom_in", "zoom_out", "pan_up", "pan_down", "pan_left", "pan_right"]

LANGUAGE_RULES = {
    "english": "",
    "telugu_bilingual": """
LANGUAGE RULES (very important — the audience is Telugu speakers):
- "narration": natural, spoken Telugu in Telugu script, like a grandparent or a gripping Telugu
  storyteller telling a కథ at night — simple everyday words, not bookish/Sanskritised Telugu.
  Common English words people actually say (e.g. "train", "phone") may stay, in Telugu script.
- "cover_top" + "cover_big": together ONE short curiosity question for the thumbnail, split in two
  lines of 2-3 words each (max 14 Telugu letters per line, so each fits on one line), e.g.
  top "హనుమంతుడు", big "ఎందుకు ఆగాడు?" or top "ఆ గుడిలో", big "రహస్యం ఏంటి?!".
- "youtube_title": ONE short Telugu line (max 45 characters) + optional 1 emoji. No English, no "|".
- "description": 2 sentences in Telugu, then 1 sentence in English.
- "tags": mix of Telugu and English keywords (include "telugu stories", "telugu kathalu", "telugu shorts").
- "visual_description", "motion_prompt", "framing", "visual_style", "main_subject", "main_character",
  "hook", "story", "title": ENGLISH (they are used by the image and video generators).
""",
}


def build_concept_prompt(
    count: int = 3,
    themes: list[str] | None = None,
    avoid_titles: list[str] | None = None,
    niche: str = "short cinematic stories",
    style: str = "cinematic, photorealistic, emotional, high contrast",
    avoid: list[str] | None = None,
    language_mode: str = "english",
    scenes: int = 6,
    extra: str = "",
) -> str:
    theme_block = ""
    if themes:
        lines = "\n".join(f"  {i}. {theme}" for i, theme in enumerate(themes, start=1))
        theme_block = f"\nUse exactly one of these story types per concept, in this order:\n{lines}\n"

    avoid_block = ""
    if avoid_titles:
        recent = "\n".join(f"- {title}" for title in avoid_titles)
        avoid_block = f"\nThese titles were already published. Do NOT repeat or imitate them:\n{recent}\n"

    avoid_rules = "\n".join(f"- No {item}." for item in (avoid or []))

    return f"""
You are the head storyteller of WOWW VISUALS, a Telugu YouTube Shorts channel of {niche}.
Visual style: {style}. Each Short is ONE tiny, complete story told in about 20 seconds, shown as
{scenes} short AI video clips (about 4 seconds each) with a narrator's voice. There are NO subtitles,
so the narration and the pictures must carry the whole story.

Write exactly {count} original stories.
{theme_block}{avoid_block}

STORY RULES (this is what makes people watch to the end and replay):
- One main character (a person or an animal) the viewer cares about, with a clear wish or problem.
- Scene 1 = the HOOK: viewers decide in 1 second whether to swipe. Open on the most dramatic
  instant. The first narration line is at most 7 words: a shocking fact or a burning question,
  e.g. "రావణుడు సీతను ఎందుకు ముట్టుకోలేదు?" or "ఈ గుడి తలుపులు రాత్రి ఎందుకు మూయరు?"
- Scenes 2 to {scenes - 2}: the mystery grows, every scene raises the stakes. Never explain too early.
- Scene {scenes - 1}: the turning point, when the character discovers or does something brave.
- Scene {scenes}: the TWIST or emotional payoff. It must surprise, but make sense looking back.
  End with a short line that makes viewers think, feel, or want to comment
  (e.g. "మీరైతే ఏం చేసేవారు?"). The last line should flow back into the first when the Short loops.
- Story types: devotional and mythological stories Telugu families love: lesser-known moments of
  the Ramayana, Mahabharata and Bhagavatam, stories of Hanuman, Shiva, Krishna, Ganesha,
  Venkateswara and Ayyappa, legends and mysteries of famous Telugu and Indian temples, great
  devotees and sages. Real, traditional stories only, told with devotion.
- NAME the real characters and the place (e.g. "చ్యవన మహర్షి", "భద్రాచలం రామదాసు") in the first two
  lines, and include at least one specific, surprising detail from the tradition, so the viewer
  learns something real and wants to share it. Vague stories ("ఒక రుషి...") are not allowed.
- EPIC / MYTHOLOGY stories: retell a real episode faithfully (no invented events), with reverence
  and grandeur, like a great storyteller. Pick a lesser-known or emotional moment and open on its
  most dramatic instant. Gods and heroes look divine, dignified and traditional; never comic,
  never altered. The final line gives the episode's meaning or a thought-provoking question.
  Settings feel Indian/Telugu (villages, rivers, temples' outer streets, markets, forests, Hyderabad
  streets, coastal towns), shown in a cinematic, magical-realism way.
- Original stories must feel like a story ("ఒక ఊరిలో..."), never like real news or a real event.

NARRATION:
- Exactly one narration line per scene, 8-12 words, so each one takes about 4 seconds to speak.
  Every word must earn its place: no slow introductions, no "ఒకప్పుడు..." openings.
- Storyteller tone: suspense, pauses ("..."), emotion. Present tense makes it feel live.
- Never say "subscribe" or "like".

VISUALS (each scene = one still image that a video model then animates for ~5 seconds):
- "main_character": a precise, reusable description (age, face, clothes, colours) so every image
  shows the SAME character. Repeat that description inside every visual_description.
- "visual_description": must show EXACTLY what that scene's narration says (if a sage becomes young,
  show him young). A single photorealistic, cinematic film frame: the character, what they
  do, the setting, the lighting. One clear subject, vertical 9:16, no text.
- "motion_prompt": what MOVES during the 5 seconds, in one sentence: the subject's action plus
  one camera move (e.g. "the boy slowly turns his head toward the glowing well, his lantern
  flickers, mist rolls in, slow camera push-in"). Simple, physical, continuous motion.
  Only gentle camera moves (slow push-in, slow pan, subtle orbit); never "camera follows" or fast
  tracking: every character and object in the image must stay in frame for the whole clip.
- Keep the same environment, palette and time-of-day flow so it feels like one film.
- No text, captions, typography, logos, gore, sexual content, real celebrities, brands or
  copyrighted (film/cartoon) characters.

{avoid_rules}
{LANGUAGE_RULES.get(language_mode, "")}
{extra}

YOUTUBE METADATA:
- youtube_title: curiosity-driven, honest, short. It should make people NEED the ending.
- description: as specified above.
- hashtags: 10 to 12, each starting with #, always including "#shorts"; the most relevant first
  (story/character names, Telugu story tags, topic). Never more.
- tags: 25 to 35 search keywords (plain words, no #): Telugu and English, character names, story
  names, spelling variants (e.g. ramayanam / ramayana), "telugu stories", "telugu kathalu".
- cover_tag: 2-4 ENGLISH words in caps that name the story's mystery, e.g. "THE SINGING GRAMOPHONE".
- on_screen_hook: same as cover_big.
- thumbnail_prompt (ENGLISH): ONE vertical 9:16 thumbnail image of the story's most dramatic instant:
  the main character's face in close-up showing shock, awe or determination, plus the key mysterious
  or powerful element, extreme contrast, glowing light, vivid saturated colours. The top third must be
  simple (dark sky, smoke, glow) because big text goes there.

camera_movement (fallback if video generation fails) must be one of: {", ".join(CAMERA_MOTIONS)}.

Return ONLY valid JSON:

{{
  "concepts": [
    {{
      "title": "Internal working title",
      "youtube_title": "Public YouTube title",
      "description": "...",
      "hashtags": ["#shorts", "#telugu", "#telugustories"],
      "tags": ["telugu stories", "telugu kathalu"],
      "cover_top": "ఆ బావిలో ఉన్నది",
      "cover_big": "బంగారం?!",
      "cover_tag": "THE GOLDEN WELL",
      "on_screen_hook": "బంగారం?!",
      "thumbnail_prompt": "Close-up of ... with ...; simple dark top third for text",
      "hook": "Opening moment that grabs attention",
      "story": "One-sentence summary of the whole story, including the twist",
      "visual_style": "Consistent lighting, palette and lens",
      "main_character": "Precise reusable description of the main character",
      "main_subject": "Same as main_character, or the key creature/object",
      "scenes": [
        {{
          "scene": 1,
          "visual_description": "Single cinematic frame with the character, action and setting",
          "motion_prompt": "What moves during the clip + one camera move",
          "framing": "e.g. medium shot, low angle",
          "camera_movement": "zoom_in",
          "narration": "One narration line in Telugu"
        }}
      ],
      "final_reveal": "The twist"
    }}
  ]
}}
"""
