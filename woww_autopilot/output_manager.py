
import json
from datetime import datetime
from pathlib import Path

from woww_autopilot.config import setting_path


def save_concepts(concepts: list[dict]) -> Path:
    """Save generated concepts as a timestamped JSON file."""

    output_dir = setting_path("output_dir") / "concepts"
    output_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = output_dir / f"concepts_{timestamp}.json"

    data = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "channel": "WOWW VISUALS",
        "concept_count": len(concepts),
        "concepts": concepts,
    }

    with file_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)

    return file_path
