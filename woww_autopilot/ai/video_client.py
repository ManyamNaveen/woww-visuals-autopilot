"""Free image-to-video through public Hugging Face ZeroGPU Spaces (Wan 2.2, LTX-Video).

No API key is needed. An optional HF_TOKEN (free account) gives a larger daily GPU quota;
a PRO account gives a much larger one. When every Space fails (quota, outage) a
VideoUnavailable error is raised and the pipeline falls back to an animated still.
"""

import os
import shutil
import time
from pathlib import Path

from woww_autopilot import config  # noqa: F401  (loads .env)

NEGATIVE = (
    "static, frozen, still image, blurry, low quality, distorted, deformed, extra limbs, "
    "text, subtitles, watermark, logo, jittery, flicker"
)


class VideoUnavailable(RuntimeError):
    pass


def _video_path(result) -> str:
    first = result[0] if isinstance(result, (list, tuple)) else result
    if isinstance(first, dict):
        first = first.get("video") or first.get("path")
    if not first or not Path(first).exists():
        raise RuntimeError(f"Space returned no video: {result!r}")
    return first


def _wan(client, image: Path, prompt: str, seconds: float):
    from gradio_client import handle_file
    return client.predict(
        handle_file(str(image)), prompt, 6, NEGATIVE, seconds, 1, 1, 42, True,
        api_name="/generate_video",
    )


def _ltx(client, image: Path, prompt: str, seconds: float):
    from gradio_client import handle_file
    return client.predict(
        prompt, NEGATIVE, handle_file(str(image)), None, 832, 480, "image-to-video",
        min(seconds, 5.0), 9, 42, True, 1, True,
        api_name="/image_to_video",
    )


# (space id, caller). Override the order with VIDEO_SPACES="id1,id2".
SPACES = {
    "zerogpu-aoti/wan2-2-fp8da-aoti-faster": _wan,
    "Lightricks/ltx-video-distilled": _ltx,
}


class FreeVideoClient:
    def __init__(self):
        wanted = [s.strip() for s in os.getenv("VIDEO_SPACES", "").split(",") if s.strip()]
        self.spaces = [s for s in wanted if s in SPACES] or list(SPACES)
        self.token = os.getenv("HF_TOKEN") or None
        self._clients: dict = {}
        self.exhausted: set[str] = set()   # Spaces whose quota ran out during this run

    def _client(self, space: str):
        if space not in self._clients:
            from gradio_client import Client
            kwargs = {"verbose": False}
            if self.token:
                kwargs["hf_token"] = self.token
            try:
                self._clients[space] = Client(space, **kwargs)
            except TypeError:  # older gradio_client uses a different keyword
                self._clients[space] = Client(space, verbose=False)
        return self._clients[space]

    def animate(self, image: Path, prompt: str, output: Path, seconds: float = 5.0, retries: int = 1) -> Path:
        """Turn a still image into a short clip that follows `prompt`."""
        errors = []
        for space in self.spaces:
            if space in self.exhausted:
                continue
            for attempt in range(retries + 1):
                try:
                    result = SPACES[space](self._client(space), image, prompt, seconds)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(_video_path(result), output)
                    return output
                except Exception as error:  # gradio raises AppError / generic exceptions
                    text = str(error)
                    errors.append(f"{space}: {text[:200]}")
                    if "quota" in text.lower() or "exceeded" in text.lower():
                        self.exhausted.add(space)
                        break
                    if attempt < retries:
                        time.sleep(10)
        raise VideoUnavailable("; ".join(errors) or "no video Space available")


_CLIENT: FreeVideoClient | None = None


def get_video_client() -> FreeVideoClient:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = FreeVideoClient()
    return _CLIENT
