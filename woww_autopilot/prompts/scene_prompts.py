
def build_scene_image_prompt(concept: dict, scene: dict, aspect: str = "9:16") -> str:
    """Build a cinematic image-generation prompt for a single scene."""

    framing = scene.get("framing") or "cinematic composition"
    subject = concept.get("main_subject") or ""
    if aspect == "16:9":
        composition = "horizontal 16:9 widescreen cinematic composition, subject placed on the rule of thirds"
    else:
        composition = "vertical 9:16 composition with the subject centred and filling the frame"

    return f"""
{scene["visual_description"]}

Main subject (keep consistent): {subject}
Framing: {framing}, {composition}.
Visual style: {concept.get("visual_style", "cinematic, photorealistic")}.
Context: {concept.get("story", "")}

Photorealistic, cinematic lighting, dramatic contrast, vivid saturated colours, rich foreground,
midground and background detail, sharp focus, high detail, professional film still.
One coherent scene, not a collage. No text, captions, typography, logos or watermarks.
""".strip()


def build_thumbnail_image_prompt(prompt: str) -> str:
    """Prompt for the long-video thumbnail hero image (text is added later)."""
    return f"""
{prompt}

YouTube thumbnail style: one huge, instantly readable subject, extreme close-up or bold scale contrast,
very high contrast, vivid saturated colours, dramatic rim lighting, glowing highlights, shallow depth of field,
clean uncluttered background on the left third (space for text), photorealistic, ultra detailed.
No text, letters, logos or watermarks.
""".strip()
