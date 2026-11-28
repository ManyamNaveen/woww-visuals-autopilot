"""Free neural voiceover via Microsoft Edge TTS (no API key)."""

import asyncio
from pathlib import Path


async def _synthesize(text: str, voice: str, rate: str, output: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(output))


def synthesize(text: str, output: Path, voice: str, rate: str = "+0%", retries: int = 2) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None
    for _ in range(retries + 1):
        try:
            asyncio.run(_synthesize(text, voice, rate, output))
            if output.exists() and output.stat().st_size > 1000:
                return output
            last_error = RuntimeError("TTS produced an empty file")
        except Exception as error:  # network / service errors
            last_error = error
    raise RuntimeError(f"Voiceover failed: {last_error}")
