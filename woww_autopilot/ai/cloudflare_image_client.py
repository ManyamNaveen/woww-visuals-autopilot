
import base64
import json
import os
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from woww_autopilot import config  # noqa: F401  (loads .env)

DEFAULT_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class CloudflareImageClient:
    def __init__(self):
        self.account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
        self.api_token = os.getenv("CLOUDFLARE_API_TOKEN")
        self.model = os.getenv("CLOUDFLARE_IMAGE_MODEL", DEFAULT_MODEL)

        if not self.account_id or not self.api_token:
            raise ValueError(
                "Cloudflare credentials are missing from .env"
            )

        self.endpoint = (
            f"https://api.cloudflare.com/client/v4/accounts/"
            f"{self.account_id}/ai/run/{self.model}"
        )

    def _request(self, prompt: str, width: int, height: int) -> dict:
        boundary = f"----WOWWBoundary{uuid.uuid4().hex}"

        fields = {
            "prompt": prompt,
            "width": str(width),
            "height": str(height),
        }

        body_parts = [
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n'
                f"\r\n"
                f"{value}\r\n"
            ).encode("utf-8")
            for name, value in fields.items()
        ]
        body_parts.append(f"--{boundary}--\r\n".encode("utf-8"))

        request = Request(
            self.endpoint,
            data=b"".join(body_parts),
            headers={
                "Authorization": f"Bearer {self.api_token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )

        with urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))

    def generate_image(
        self,
        prompt: str,
        output_path: str | Path,
        width: int = 720,
        height: int = 1280,
        max_retries: int = 3,
    ) -> Path:

        if not prompt.strip():
            raise ValueError("Image prompt cannot be empty")

        if not (256 <= width <= 1920 and 256 <= height <= 1920):
            raise ValueError("Image dimensions must be between 256 and 1920")

        delays = [5, 15, 40]
        result = None

        for attempt in range(max_retries + 1):
            try:
                result = self._request(prompt, width, height)
                break
            except HTTPError as error:
                details = error.read().decode("utf-8", errors="replace")
                if "flagged" in details.lower() and attempt < 2:
                    # The safety filter judges the OUTPUT: a new attempt (new random seed) usually
                    # passes; the second retry also softens the prompt.
                    if attempt == 1:
                        prompt = (prompt + "\nCalm, gentle, reverent, family-friendly devotional art; "
                                  "peaceful expressions, no violence.")
                    continue
                if error.code in RETRYABLE_STATUS and attempt < max_retries:
                    time.sleep(delays[min(attempt, len(delays) - 1)])
                    continue
                raise RuntimeError(
                    f"Cloudflare API error ({error.code}): {details}"
                ) from error
            except (URLError, TimeoutError) as error:
                if attempt < max_retries:
                    time.sleep(delays[min(attempt, len(delays) - 1)])
                    continue
                raise RuntimeError(
                    f"Could not connect to Cloudflare: {getattr(error, 'reason', error)}"
                ) from error

        if not result or not result.get("success"):
            raise RuntimeError(
                f"Cloudflare generation failed: {result.get('errors') if result else 'no result'}"
            )

        image_data = result.get("result", {}).get("image")

        if not image_data:
            raise RuntimeError("Cloudflare returned no image data")

        image_bytes = base64.b64decode(image_data, validate=True)

        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(image_bytes)

        return destination


def get_cloudflare_image_client() -> CloudflareImageClient:
    return CloudflareImageClient()
