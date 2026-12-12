PHOTO_RENDER = """Photorealistic cinematic film still, dramatic but coherent lighting,
rich foreground, midground and background detail, professional
cinematography, sharp focus, high detail."""


def build_scene_image_prompt(
    concept: dict,
    scene: dict,
    aspect: str = "9:16",
    previous_scene: dict | None = None,
) -> str:
    """Build a cinematic image prompt with story and visual continuity."""

    framing = scene.get("framing") or "cinematic composition"
    subject = concept.get("main_character") or concept.get("main_subject") or "the main subject"
    visual_style = concept.get("visual_style", "cinematic, photorealistic")
    story = concept.get("story", "")
    scene_number = scene.get("scene", 1)

    if aspect == "16:9":
        composition = (
            "horizontal 16:9 widescreen cinematic composition, "
            "subject placed naturally within the frame"
        )
    else:
        composition = (
            "vertical 9:16 composition, strong cinematic depth, "
            "subject clearly visible within the frame"
        )

    if previous_scene:
        previous_description = previous_scene.get(
            "visual_description", ""
        )
        continuity = f"""
CONTINUITY FROM THE PREVIOUS SCENE:
The immediately preceding scene showed:
{previous_description}

This image is the NEXT MOMENT in that same story.
Continue the subject's movement and action naturally from that moment.
Preserve the recognizable environment, architecture, atmosphere,
lighting direction, colour palette, and spatial relationships.
Do not restart the story or create an unrelated location.
The current scene may change camera distance or angle only when
the change makes cinematic sense and preserves spatial continuity.
"""
    else:
        continuity = """
OPENING SCENE:
Establish the main subject and its environment clearly.
Create a strong visual foundation that later scenes can continue.
"""

    return f"""
Create scene {scene_number} of one continuous cinematic story.

CURRENT SCENE ACTION:
{scene.get("visual_description", "")}

MAIN SUBJECT — IDENTITY MUST REMAIN CONSISTENT:
{subject}

STORY CONTEXT:
{story}

{continuity}

FRAMING:
{framing}, {composition}.

VISUAL STYLE — KEEP CONSISTENT THROUGHOUT THE STORY:
{visual_style}

VISUAL CONTINUITY REQUIREMENTS:
- Keep the exact same recognizable main subject.
- Preserve its physical features, proportions, colours, markings,
  and distinctive appearance.
- Maintain a consistent environment unless the story explicitly
  shows the subject moving to another place.
- Preserve the established cinematic colour palette and atmosphere.
- Show a believable next moment in the same unfolding event.
- Avoid unrelated backgrounds, random time changes, or visual resets.
- Do not add new major subjects unless required by the scene.

{concept.get("render_style") or PHOTO_RENDER}

One coherent scene, not a collage.
No text, captions, typography, letters, inscriptions, carved writing, signs, logos or watermarks.
""".strip()


def build_motion_prompt(concept: dict, scene: dict) -> str:
    """Short prompt for the image-to-video model: what moves, in the established style."""
    motion = scene.get("motion_prompt") or "subtle natural movement, slow cinematic camera push-in"
    style = concept.get("visual_style", "cinematic, photorealistic")
    cartoon = "3d" in (concept.get("render_style") or "").lower()
    smooth = "Smooth expressive 3D animation" if cartoon else "Smooth realistic motion"
    return (f"{motion}. {style}. {smooth}, steady gentle camera, all characters and objects "
            f"stay in frame, consistent character, no text.")


def build_thumbnail_image_prompt(prompt: str) -> str:
    """Prompt for the long-video thumbnail hero image (text is added later)."""
    return f"""
{prompt}

YouTube thumbnail style: one huge, instantly readable subject, extreme close-up or bold scale contrast,
very high contrast, vivid saturated colours, dramatic rim lighting, glowing highlights, shallow depth of field,
clean uncluttered background on the left third (space for text), photorealistic, ultra detailed.
No text, letters, logos or watermarks.
""".strip()


def build_short_thumbnail_prompt(concept: dict) -> str:
    """Vertical thumbnail / title-card image for a Short (big Telugu text is added later)."""
    idea = concept.get("thumbnail_prompt") or concept.get("hook") or concept.get("story", "")
    character = concept.get("main_character") or concept.get("main_subject") or ""
    return f"""
{idea}

Main character (keep exactly this look): {character}
Style: {concept.get("visual_style", "cinematic, photorealistic")}

Viral YouTube thumbnail, vertical 9:16, ONE iconic subject: the character (or the key object) large
and centred in the LOWER 60% of the frame, a BIG readable emotion (shock, awe, mischief, joy),
the key funny, sweet or powerful element right next to them. Hyper-saturated, punchy colours,
strong rim light and glow, very high contrast, crisp detail, clean uncluttered background,
{concept.get("render_style") or "epic cinematic photorealism"}.
The TOP 35% is open sky, cosmic glow, smoke or soft light with NO faces or important details,
because big text goes there.
No text, letters, inscriptions, signs, logos or watermarks.
""".strip()
