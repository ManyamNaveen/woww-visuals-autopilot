
import json
from pathlib import Path

from woww_autopilot.prompts.scene_prompts import build_scene_image_prompt


OUTPUT_DIR = Path("outputs") / "image_prompts"


def save_scene_prompts(concepts: list[dict]) -> list[Path]:
    """Build and save image prompts for every scene in every concept."""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    saved_files = []

    for concept_index, concept in enumerate(concepts, start=1):
        concept_name = (
            f"{concept_index:02d}_"
            + "".join(
                character.lower() if character.isalnum() else "_"
                for character in concept["title"]
            ).strip("_")
        )

        concept_dir = OUTPUT_DIR / concept_name
        concept_dir.mkdir(parents=True, exist_ok=True)

        prompts = []

        previous_scene = None

        for scene in concept["scenes"]:
            prompt = build_scene_image_prompt(
                concept,
                scene,
                previous_scene=previous_scene,
            )

            prompts.append(
                {
                    "scene": scene["scene"],
                    "duration_seconds": scene.get("duration_seconds"),
                    "prompt": prompt.strip(),
                }
            )

            previous_scene = scene

        file_path = concept_dir / "scene_prompts.json"

        with file_path.open("w", encoding="utf-8") as file:
            json.dump(prompts, file, indent=2, ensure_ascii=False)

        saved_files.append(file_path)

    return saved_files
