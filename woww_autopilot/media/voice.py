
"""Free neural voiceover via Microsoft Edge TTS (no API key)."""

import asyncio
from pathlib import Path


TICKS_PER_SECOND = 10_000_000


async def _synthesize_with_boundaries(
    text: str,
    voice: str,
    rate: str,
    output: Path,
) -> list[dict]:
    """Generate audio and collect actual word-level speech timings."""
    import edge_tts

    communicate = edge_tts.Communicate(
        text,
        voice,
        rate=rate,
        boundary="WordBoundary",
    )

    boundaries = []

    with output.open("wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])

            elif chunk["type"] == "WordBoundary":
                offset = chunk.get("offset", 0)
                duration = chunk.get("duration", 0)

                boundaries.append({
                    "text": chunk.get("text", ""),
                    "start": offset / TICKS_PER_SECOND,
                    "end": (offset + duration) / TICKS_PER_SECOND,
                })

    return boundaries


def synthesize_with_boundaries(
    text: str,
    output: str | Path,
    voice: str,
    rate: str = "+0%",
    retries: int = 2,
) -> tuple[Path, list[dict]]:
    """Generate audio and return its actual word timings."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    last_error = None

    for _ in range(retries + 1):
        try:
            output.unlink(missing_ok=True)

            boundaries = asyncio.run(
                _synthesize_with_boundaries(
                    text,
                    voice,
                    rate,
                    output,
                )
            )

            if output.exists() and output.stat().st_size > 1000:
                return output, boundaries

            last_error = RuntimeError("TTS produced an empty file")

        except Exception as error:
            last_error = error
            output.unlink(missing_ok=True)

    raise RuntimeError(f"Voiceover failed: {last_error}")


def synthesize(
    text: str,
    output: str | Path,
    voice: str,
    rate: str = "+0%",
    retries: int = 2,
) -> Path:
    """Backward-compatible audio synthesis function."""
    path, _ = synthesize_with_boundaries(
        text,
        output,
        voice,
        rate,
        retries,
    )
    return path
