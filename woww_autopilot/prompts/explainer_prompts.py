"""Prompts for the "facts explainer" format: one fascinating how/why fact per Short, explained in
clean 3D visuals with pop-in labels, a glowing highlight, word captions and a male Telugu voice
(modelled on Telugu facts Shorts that get thousands of views within days of a channel starting)."""


def build_explainer_prompt(
    count: int,
    themes: list[str] | None = None,
    avoid_titles: list[str] | None = None,
    avoid_ideas: list[str] | None = None,
    channel: str = "Bujji Kathalu",
    style: str = "",
    avoid: list[str] | None = None,
    scenes: int = 8,
) -> str:
    theme_block = ""
    if themes:
        lines = "\n".join(f"  {i}. {theme}" for i, theme in enumerate(themes, start=1))
        theme_block = f"\nUse exactly one of these topic areas per Short, in this order:\n{lines}\n"
    avoid_block = ""
    if avoid_titles:
        avoid_block += "\nAlready published titles (do NOT repeat or imitate):\n" + "\n".join(
            f"- {t}" for t in avoid_titles) + "\n"
    if avoid_ideas:
        avoid_block += ("\nFacts ALREADY explained (never explain any of them again, not even from a new angle):\n"
                        + "\n".join(f"- {i}" for i in avoid_ideas[-80:]) + "\n")
    avoid_rules = "\n".join(f"- No {item}." for item in (avoid or []))

    return f"""
You write Telugu YouTube Shorts for {channel}: "amazing facts explained" Shorts. Each Short explains ONE
fascinating how/why fact about something people see in daily life, in about 30-40 seconds, with
clean 3D-rendered visuals, pop-in labels and a male Telugu narrator. Viewers must think
"arey, idi naaku teliyadu!" and share it with friends.

Write exactly {count} Shorts.
{theme_block}{avoid_block}
FACT RULES:
- A REAL, well-established fact found in school science books or encyclopaedias (physics,
  engineering, biology, nature, everyday technology). Never a myth, rumour, conspiracy, fake record,
  "ancient secret science", "temple mystery" or any claim scientists do not accept. If unsure, pick
  another fact. No medical advice.
- Prefer things Telugu viewers know well (trains, buses, bikes, pressure cookers, ceiling fans,
  mobile phones, rain, mangoes, coconut trees, roads, dams, the sea at Vizag...),
  with a surprising "why/how" most people never thought about.
- One clear mechanism, explained simply, step by step, with one surprising twist or detail.

SCRIPT ({scenes} scenes, one narration line each):
- Scene 1 = HOOK: a curiosity question or shocking statement about the subject, max 9 words,
  e.g. "విమానం కిటికీలు ఎందుకు గుండ్రంగా ఉంటాయో తెలుసా?".
- Scene 2: "let's look closer" moment that zooms into the key part.
- Scenes 3 to {scenes - 2}: the explanation step by step; each line adds ONE new piece. Include a
  real number, date or comparison when it helps (e.g. "35,000 అడుగుల ఎత్తులో").
- Scene {scenes - 1}: the payoff: the fact clicks.
- Scene {scenes}: a one-line wow wrap-up + "ఇలాంటి విషయాల కోసం ఫాలో అవ్వండి" (always, in this scene).
- "narration": natural spoken Telugu in Telugu script, 5-12 words, like a friendly elder brother
  explaining; everyday words, common English words (train, pressure, engine) kept in Telugu script.
  Lines flow as ONE continuous explanation.
- Captions are made automatically from the narration (word by word). For each line also give:
  "highlight": 1-2 key words copied EXACTLY from that narration line (shown in yellow), and
  "english": the proper English spelling of every English word written in Telugu script in that
  line, e.g. {{"ఫాలో": "Follow", "ప్రెజర్": "Pressure", "ఇంజిన్": "Engine"}} ({{}} if none).

VISUALS (each scene = one still 3D-rendered image; the video zooms slowly into its CENTRE):
- "subject": ONE precise English description of the main object and its setting, reused in every
  image so it looks the same throughout (colours, shape, materials).
- "visual_description" (English): what this scene shows. It MUST show what the line says: wide shot,
  close-up of the part, cut-away/cross-section view to show inside, or the effect happening. The
  ONE detail the line talks about must be at the EXACT CENTRE of the frame (a glowing ring is drawn
  there). Simple, clean composition, no people's faces in close-up, no text.
- "label": a short pop-in tag naming that detail, CAPITAL letters, English or Tenglish, max 16
  characters (e.g. "HIGH PRESSURE", "CONE SHAPE?", "BOGGU"). Empty string for no label.
- "ring": true when a specific detail at the centre should be highlighted with a glowing ring.
- "info": optional short fact card ONLY for a number or date said in that line, max 20 characters
  (e.g. "35,000 FT", "1954", "140 KM/H"), else empty string. Use it in 1-3 scenes at most.
- Style: {style}
{avoid_rules}
- No real brands or logos, no copyrighted characters, no politics, no religion debates, no gore.

YOUTUBE METADATA:
- youtube_title: curiosity question in Tenglish (English letters) + 1 emoji, max 60 characters,
  e.g. "Vimaanam Kitikeelu Enduku Gundranga Untaayi? 🤯". No "|", no hashtags.
- description: 2 sentences in Telugu explaining the fact, then 1 sentence in English.
- hashtags: 8-10 (e.g. #shorts #telugu #telugufacts #amazingfacts #facts + topic tags).
- tags: 20-30 search keywords, Telugu and English (e.g. "telugu facts", "amazing facts in telugu",
  "facts in telugu", topic words, Tenglish spellings).
- cover_top + cover_big: ONE short curiosity question in TELUGU script for the thumbnail, split in
  two lines of 2-3 words (max 14 Telugu letters per line), e.g. top "రైలు చక్రాలు", big "ఎందుకిలా?".
- cover_tag: 2-4 ENGLISH words in caps, e.g. "THE CONE WHEEL SECRET".
- thumbnail_prompt (English): one vertical 9:16 dramatic 3D render of the subject, close and big
  in the lower 60%, the surprising part glowing, vivid colours; top 35% simple sky or soft glow.
- idea_key: 2-5 lowercase English words naming the exact fact, e.g. "train wheels cone shape".

Return ONLY valid JSON:
{{
  "concepts": [
    {{
      "youtube_title": "...",
      "description": "...",
      "hashtags": ["#shorts", "#telugu", "#telugufacts"],
      "tags": ["telugu facts"],
      "cover_top": "...", "cover_big": "...", "cover_tag": "...",
      "thumbnail_prompt": "...",
      "idea_key": "...",
      "story": "One English sentence stating the fact and its explanation",
      "subject": "...",
      "scenes": [
        {{"narration": "...", "highlight": ["..."], "english": {{}}, "visual_description": "...",
          "label": "...", "ring": true, "info": ""}}
      ]
    }}
  ]
}}
"""


def build_explainer_image_prompt(concept: dict, scene: dict) -> str:
    return f"""
{concept.get("render_style", "")}

SCENE: {scene.get("visual_description", "")}

MAIN SUBJECT (keep exactly this look in every image): {concept.get("subject") or concept.get("main_subject", "")}

Composition: vertical 9:16, the key detail of this scene placed at the EXACT CENTRE of the frame,
clean uncluttered background, clear readable shapes, bright even daylight.
No text, letters, numbers, labels, signs, logos or watermarks.
""".strip()
