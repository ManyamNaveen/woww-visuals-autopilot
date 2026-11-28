
import os
import time

from google import genai
from google.genai import types

from woww_autopilot import config  # noqa: F401  (loads .env)

DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GeminiClient:
    def __init__(self):
        api_key = os.getenv("AI_API_KEY")

        if not api_key:
            raise ValueError("AI_API_KEY is missing from .env")

        self.model = os.getenv("AI_MODEL", DEFAULT_MODEL)
        self.client = genai.Client(api_key=api_key)

    def generate_text(
        self,
        prompt: str,
        max_retries: int = 4,
        json_mode: bool = False,
        temperature: float | None = None,
    ) -> str:
        delays = [5, 15, 30, 60]

        generation_config = None
        if json_mode or temperature is not None:
            generation_config = types.GenerateContentConfig(
                response_mime_type="application/json" if json_mode else None,
                temperature=temperature,
            )

        for attempt in range(max_retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=generation_config,
                )

                if not response.text:
                    raise RuntimeError("Gemini returned an empty response")

                return response.text.strip()

            except Exception as error:
                status_code = getattr(error, "code", None)

                if status_code is None:
                    status_code = getattr(error, "status_code", None)

                retryable = status_code in (429, 500, 502, 503, 504) or (
                    status_code is None and "empty response" in str(error)
                )

                if not retryable or attempt >= max_retries:
                    raise RuntimeError(
                        f"Gemini generation failed: {error}"
                    ) from error

                delay = delays[min(attempt, len(delays) - 1)]

                print(
                    f"Gemini temporarily unavailable ({status_code}). "
                    f"Retrying in {delay} seconds..."
                )

                time.sleep(delay)


def get_gemini_client() -> GeminiClient:
    return GeminiClient()
