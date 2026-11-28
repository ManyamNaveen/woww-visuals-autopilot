"""Build an ASS subtitle file with word-chunk captions (Shorts 9:16 or long 16:9)."""

from pathlib import Path

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font},{size},&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{outline},3,2,90,90,{margin_v},1
Style: Hook,{font},{hook_size},&H0000E1FF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{hook_outline},4,8,80,80,{hook_margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

# Layout presets: (width, height, caption margin from bottom, title margin from top, words/chunk, chars/chunk)
LAYOUTS = {
    "short": (1080, 1920, 620, 300, 3, 18),
    "long": (1920, 1080, 70, 90, 5, 34),
}


def _ts(seconds: float) -> str:
    seconds = max(seconds, 0)
    hours = int(seconds // 3600)
    minutes = int(seconds % 3600 // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def _escape(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def chunk_words(text: str, max_words: int = 3, max_chars: int = 18) -> list[str]:
    chunks, current = [], []
    for word in text.split():
        candidate = " ".join(current + [word])
        if current and (len(current) >= max_words or len(candidate) > max_chars):
            chunks.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        chunks.append(" ".join(current))
    return chunks


def build_captions(
    segments: list[tuple[float, float, str]],
    output: Path,
    hook_text: str = "",
    hook_duration: float = 2.2,
    font: str = "Arial",
    size: int = 86,
    layout: str = "short",
    titles: list[tuple[float, float, str]] | None = None,
) -> Path:
    """segments: (start, duration, narration). titles: extra (start, duration, text) in the big Hook style."""

    width, height, margin_v, hook_margin, max_words, max_chars = LAYOUTS[layout]
    lines = [HEADER.format(
        width=width, height=height, font=font, size=size,
        hook_size=int(size * 1.12), margin_v=margin_v, hook_margin=hook_margin,
        outline=7 if layout == "short" else 5, hook_outline=8 if layout == "short" else 6,
    )]

    big_titles = list(titles or [])
    if hook_text:
        big_titles.insert(0, (0.0, hook_duration, hook_text))

    for start, duration, text in big_titles:
        lines.append(
            f"Dialogue: 1,{_ts(start)},{_ts(start + duration)},Hook,,0,0,0,,"
            "{\\fad(0,250)\\fscx70\\fscy70\\t(0,160,\\fscx100\\fscy100)}"
            f"{_escape(text.upper())}\n"
        )

    for start, duration, text in segments:
        chunks = chunk_words(text, max_words, max_chars)
        if not chunks:
            continue
        total_chars = sum(len(c) for c in chunks)
        cursor = start
        for chunk in chunks:
            length = duration * len(chunk) / total_chars
            lines.append(
                f"Dialogue: 0,{_ts(cursor)},{_ts(cursor + length)},Caption,,0,0,0,,"
                "{\\fscx88\\fscy88\\t(0,110,\\fscx100\\fscy100)}"
                f"{_escape(chunk.upper())}\n"
            )
            cursor += length

    output.write_text("".join(lines), encoding="utf-8")
    return output
