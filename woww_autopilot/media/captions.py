
"""Build an ASS subtitle file with synchronized word-chunk captions."""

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

        if current and (
            len(current) >= max_words or len(candidate) > max_chars
        ):
            chunks.append(" ".join(current))
            current = [word]
        else:
            current.append(word)

    if current:
        chunks.append(" ".join(current))

    return chunks


def _make_timed_chunks(
    text: str,
    boundaries: list[dict],
    max_words: int,
    max_chars: int,
) -> list[tuple[float, float, str]]:
    """Group actual TTS word boundaries into readable timed captions."""

    if not boundaries:
        return []

    original_words = text.split()

    # Prefer original narration tokens so punctuation is retained.
    if len(original_words) == len(boundaries):
        words = original_words
    else:
        words = [
            str(item.get("text", "")).strip()
            for item in boundaries
        ]

    timed_chunks = []
    current_words = []
    current_boundaries = []

    for word, boundary in zip(words, boundaries):
        if not word:
            continue

        try:
            word_start = max(0.0, float(boundary["start"]))
            word_end = max(word_start, float(boundary["end"]))
        except (KeyError, TypeError, ValueError):
            continue

        candidate = " ".join(current_words + [word])

        if current_words and (
            len(current_words) >= max_words
            or len(candidate) > max_chars
        ):
            timed_chunks.append((
                current_boundaries[0]["start"],
                current_boundaries[-1]["end"],
                " ".join(current_words),
            ))
            current_words = []
            current_boundaries = []

        current_words.append(word)
        current_boundaries.append({
            "start": word_start,
            "end": word_end,
        })

    if current_words:
        timed_chunks.append((
            current_boundaries[0]["start"],
            current_boundaries[-1]["end"],
            " ".join(current_words),
        ))

    return timed_chunks


def build_captions(
    segments: list[tuple],
    output: Path,
    hook_text: str = "",
    hook_duration: float = 2.2,
    font: str = "Arial",
    size: int = 86,
    layout: str = "short",
    titles: list[tuple[float, float, str]] | None = None,
) -> Path:
    """
    Build ASS captions.

    Supports both:
      (start, duration, narration)
      (start, duration, narration, word_boundaries)

    Word boundaries contain dictionaries with:
      {"text": "...", "start": seconds, "end": seconds}

    When boundaries are unavailable, the previous estimated timing
    method is retained for backward compatibility.
    """

    width, height, margin_v, hook_margin, max_words, max_chars = LAYOUTS[layout]

    lines = [HEADER.format(
        width=width,
        height=height,
        font=font,
        size=size,
        hook_size=int(size * 1.12),
        margin_v=margin_v,
        hook_margin=hook_margin,
        outline=7 if layout == "short" else 5,
        hook_outline=8 if layout == "short" else 6,
    )]

    big_titles = list(titles or [])

    if hook_text:
        big_titles.insert(0, (0.0, hook_duration, hook_text))

    # Existing hook/title appearance is unchanged.
    for start, duration, text in big_titles:
        lines.append(
            f"Dialogue: 1,{_ts(start)},{_ts(start + duration)},Hook,,0,0,0,,"
            "{\\fad(0,250)\\fscx70\\fscy70\\t(0,160,\\fscx100\\fscy100)}"
            f"{_escape(text.upper())}\n"
        )

    for segment in segments:
        if len(segment) < 3:
            continue

        start, duration, text = segment[:3]
        boundaries = segment[3] if len(segment) >= 4 else None

        if not text or duration <= 0:
            continue

        # Use real word timings when available.
        timed_chunks = (
            _make_timed_chunks(
                text,
                boundaries,
                max_words,
                max_chars,
            )
            if boundaries
            else []
        )

        if timed_chunks:
            for relative_start, relative_end, chunk in timed_chunks:
                caption_start = start + relative_start
                caption_end = start + relative_end

                if caption_end <= caption_start:
                    continue

                lines.append(
                    f"Dialogue: 0,{_ts(caption_start)},{_ts(caption_end)},Caption,,0,0,0,,"
                    "{\\fscx88\\fscy88\\t(0,110,\\fscx100\\fscy100)}"
                    f"{_escape(chunk.upper())}\n"
                )

        else:
            # Backward-compatible fallback for segments without timings.
            chunks = chunk_words(text, max_words, max_chars)

            if not chunks:
                continue

            total_chars = sum(len(chunk) for chunk in chunks)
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


COVER_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CoverTop,{font},{top_size},{top_colour},&H000000FF,&H00000000,{shadow_colour},{bold},0,0,0,100,100,0,0,1,{top_outline},{shadow},8,50,50,{margin},1
Style: CoverBig,{font},{big_size},{big_colour},&H000000FF,&H00000000,{shadow_colour},{bold},0,0,0,100,100,0,0,1,{big_outline},{shadow},8,30,30,{margin},1
Style: CoverTag,{tag_font},{tag_size},{tag_colour},&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,{tag_spacing},0,1,{tag_outline},{tag_shadow},8,40,40,{margin},1
Style: CoverTopBack,{font},{top_size},&H00000000,&H000000FF,&H001E2CE6,&H00101060,{bold},0,0,0,100,100,0,0,1,{top_glow},{shadow},8,50,50,{margin},1
Style: CoverBigBack,{font},{big_size},&H00000000,&H000000FF,&H001E2CE6,&H00101060,{bold},0,0,0,100,100,0,0,1,{big_glow},{shadow},8,30,30,{margin},1
Style: Band,Arial,20,&H00000000,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

# Per style: text colours (ASS &HAABBGGRR) and stroke sizes.
COVER_STYLES = {
    # Clean: white heavy text, thin dark outline, soft shadow, dark band behind (modern Telugu thumbnails).
    "clean": dict(top_colour="&H00FFFFFF", big_colour="&H00FFFFFF", shadow_colour="&H64000000",
                  top_outline=5, big_outline=6, shadow=7, double_stroke=False, band=True),
    # Bold: yellow big line, black stroke + thick red outer stroke (sticker look).
    "bold": dict(top_colour="&H00FFFFFF", big_colour="&H0000E6FF", shadow_colour="&H00101060",
                 top_outline=8, big_outline=12, shadow=10, double_stroke=True, band=False),
}


def build_cover(
    output: Path,
    top_text: str,
    big_text: str,
    font: str = "Arial",
    duration: float = 1.7,
    layout: str = "short",
    still: bool = False,
    font_scale: float = 1.0,
    bold: bool = True,
    style: str = "clean",
    tag_text: str = "",
    tag_font: str = "Anton",
) -> Path:
    """Thumbnail-style title block: a Telugu setup line, a huge Telugu line and an optional small
    English tagline in caps (e.g. "THE MYSTERY OF SPACE" or "RAMAYANA • PART 4").

    Burned into the opening title card of a Short (its cover frame) or onto a still thumbnail
    (`still=True`). font_scale compensates for display fonts whose glyphs are small for their size."""
    if style == "clean":
        return build_cover_clean(output, top_text, big_text, font, tag_text=tag_text, tag_font=tag_font,
                                 duration=duration, still=still, font_scale=font_scale, bold=bold, layout=layout)
    look = COVER_STYLES.get(style, COVER_STYLES["clean"])
    width, height = (1080, 1920) if layout == "short" else (1280, 720)
    if layout == "short":
        top_size, big_size, tag_size, margin, band_h = 112, 200, 76, 200, 900
    else:
        top_size, big_size, tag_size, margin, band_h = 74, 124, 44, 25, 420
    # Shrink long phrases so the big line stays on one or two lines.
    big_size = big_size * min(1.0, 9 / max(len(big_text), 1) + 0.4)
    top_size, big_size = int(top_size * font_scale), int(big_size * font_scale)
    k = 1.0 if layout == "short" else 0.7
    lines = [COVER_HEADER.format(
        width=width, height=height, font=font, tag_font=tag_font,
        top_size=top_size, big_size=big_size, tag_size=int(tag_size * k / 0.7 if layout != "short" else tag_size),
        top_colour=look["top_colour"], big_colour=look["big_colour"], shadow_colour=look["shadow_colour"],
        tag_colour="&H0070E8FF" if style == "clean" else "&H00FFFFFF",
        bold=-1 if bold else 0, margin=margin,
        top_outline=int(look["top_outline"] * k), big_outline=int(look["big_outline"] * k),
        top_glow=int(18 * k), big_glow=int(26 * k), shadow=int(look["shadow"] * k),
        tag_outline=int(3 * k), tag_shadow=int(4 * k), tag_spacing=int(6 * k),
    )]
    end = 60 if still else duration
    fx = "" if still else "{\\fad(0,200)\\fscx50\\fscy50\\t(0,180,\\fscx106\\fscy106)\\t(180,280,\\fscx100\\fscy100)}"

    def block(big_style: str, tag_style: str | None) -> str:
        # One stacked block so a wrapped line pushes the next one down instead of overlapping.
        parts = [_escape(top_text)] if top_text else []
        if big_text:
            parts.append("{\\r" + big_style + "}" + _escape(big_text))
        if tag_text and tag_style:
            parts.append("{\\r" + tag_style + "}" + _escape(tag_text.upper()))
        return "\\N".join(parts)

    if look["band"]:
        # Soft dark band behind the text (vector rectangle, heavily blurred = gradient edge).
        band = (f"{{\\p1\\an7\\pos(0,0)\\1c&H000000&\\1a&H50&\\blur60\\bord0\\shad0}}"
                f"m 0 -80 l {width} -80 {width} {band_h} 0 {band_h}{{\\p0}}")
        lines.append(f"Dialogue: 0,{_ts(0)},{_ts(end)},Band,,0,0,0,,{band}\n")

    first = "CoverTop" if top_text else "CoverBig"
    if top_text or big_text:
        if look["double_stroke"]:
            back = "CoverTopBack" if top_text else "CoverBigBack"
            lines.append(f"Dialogue: 1,{_ts(0)},{_ts(end)},{back},,0,0,0,,{fx}{block('CoverBigBack', None)}"
                         + ("\\N{\\rCoverTag\\alpha&HFF&}" + _escape(tag_text.upper()) if tag_text else "") + "\n")
        lines.append(f"Dialogue: 2,{_ts(0)},{_ts(end)},{first},,0,0,0,,{fx}{block('CoverBig', 'CoverTag')}\n")
    output.write_text("".join(lines), encoding="utf-8")
    return output


# ----------------------------------------------------------------------------- clean thumbnail text

FONTS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"


def _font_file(family: str) -> Path | None:
    """Find the bundled .ttf whose family / full name matches (for measuring text width)."""
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return None
    for path in sorted(FONTS_DIR.glob("*.tt[fc]")):
        try:
            names = TTFont(path, lazy=True)["name"]
            if family.lower() in {str(names.getDebugName(i) or "").lower() for i in (1, 4, 16)}:
                return path
        except Exception:
            continue
    return None


def text_width_em(text: str, family: str) -> float:
    """Approximate rendered width of `text` in em (font-size units). Telugu conjuncts (letters after
    a virama) and vowel signs are mostly drawn below/around the base letter, so they count less."""
    path = _font_file(family)
    if not path:
        return len(text) * 0.62
    from fontTools.ttLib import TTFont
    font = TTFont(path, lazy=True)
    cmap, hmtx, upem = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
    width, after_virama = 0.0, False
    for ch in text:
        code = ord(ch)
        glyph = cmap.get(code)
        advance = hmtx[glyph][0] / upem if glyph else 0.6
        if code == 0x0C4D:                  # virama: next consonant becomes a small subscript
            after_virama = True
            continue
        if after_virama and 0x0C15 <= code <= 0x0C39:
            advance *= 0.25
        elif 0x0C3E <= code <= 0x0C56 or code in (0x0C01, 0x0C02, 0x0C03):
            advance *= 0.55                 # vowel signs / anusvara attach to the letter
        after_virama = False
        width += advance
    return width


WIDTH_CALIBRATION = 0.74   # measured: libass draws Telugu ~26% narrower than the raw advance sum


def _fit(text: str, family: str, max_width: float, wanted: float, minimum: float) -> int:
    em = text_width_em(text, family) * WIDTH_CALIBRATION
    return int(max(minimum, min(wanted, max_width / max(em, 0.1))))


def build_cover_clean(
    output: Path,
    top_text: str,
    big_text: str,
    font: str,
    tag_text: str = "",
    tag_font: str = "Anton",
    duration: float = 1.7,
    still: bool = False,
    font_scale: float = 1.0,
    bold: bool = False,
    layout: str = "short",
) -> Path:
    """Modern Telugu thumbnail text (like popular Telugu explainer channels):
    line 1 white, line 2 big yellow, each auto-fitted to ONE line edge to edge, black outline + hard
    shadow, a red underline swoosh, and an English tagline flanked by lines: ── THE MYSTERY ──."""
    width, height = (1080, 1920) if layout == "short" else (1280, 720)
    usable = width * 0.92
    s = 1.0 if layout == "short" else 0.62
    top_size = _fit(top_text, font, usable, 150 * s * font_scale, 70 * s) if top_text else 0
    big_size = _fit(big_text, font, usable, 190 * s * font_scale, 90 * s) if big_text else 0
    if top_size and big_size and big_size < top_size * 1.05:
        top_size = int(big_size * 0.82)          # the yellow line must always be the biggest
    tag_size = int(58 * s)
    cx = width // 2
    y = int((70 if layout == "short" else 22) * (1 if layout == "short" else 1))
    gap = 1.18                                   # line height factor for Telugu fonts
    b = -1 if bold else 0

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Top,{font},{top_size or 10},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,{b},0,0,0,100,100,0,0,1,{int(7 * s)},{int(6 * s)},8,0,0,0,1
Style: Big,{font},{big_size or 10},&H0000E8FF,&H000000FF,&H00000000,&H00000000,{b},0,0,0,100,100,0,0,1,{int(8 * s)},{int(7 * s)},8,0,0,0,1
Style: Tag,{tag_font},{tag_size},&H00FFFFFF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,{int(5 * s)},0,1,{int(3 * s)},{int(3 * s)},8,0,0,0,1
Style: Shape,Arial,20,&H00000000,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    end = _ts(60 if still else duration)
    pop = "" if still else "\\fad(0,180)\\fscx60\\fscy60\\t(0,160,\\fscx104\\fscy104)\\t(160,260,\\fscx100\\fscy100)"
    events = []
    fad = "" if still else "\\fad(0,180)"
    fad_tag = "" if still else "\\fad(150,180)"

    # Light fade at the top so white text stays readable on bright images (not a hard band).
    fade_h = int(height * (0.34 if layout == "short" else 0.5))
    steps = 12                                   # stacked translucent bands = smooth gradient
    for k in range(1, steps + 1):
        h = int(fade_h * k / steps)
        events.append(f"Dialogue: 0,{_ts(0)},{end},Shape,,0,0,0,,{{\\p1\\an7\\pos(0,0)\\1c&H000000&\\1a&HEC&}}"
                      f"m 0 0 l {width} 0 {width} {h} 0 {h}{{\\p0}}\n")

    if top_text:
        events.append(f"Dialogue: 2,{_ts(0)},{end},Top,,0,0,0,,{{\\an8\\pos({cx},{y}){pop}}}{_escape(top_text)}\n")
        y += int(top_size * gap)
    if big_text:
        events.append(f"Dialogue: 2,{_ts(0)},{end},Big,,0,0,0,,{{\\an8\\pos({cx},{y}){pop}}}{_escape(big_text)}\n")
        y += int(big_size * gap)
        # Red underline swoosh under the yellow line (tapered, slightly curved).
        bar_w = int(min(usable, text_width_em(big_text, font) * WIDTH_CALIBRATION * big_size) * 0.7)
        x0, t = cx - bar_w // 2, int(14 * s)
        swoosh = (f"m {x0} {y + t} b {x0 + bar_w * 0.3} {y - t * 0.2} {x0 + bar_w * 0.7} {y - t * 0.2} "
                  f"{x0 + bar_w} {y + t * 0.4} l {x0 + bar_w} {y + t * 1.1} "
                  f"b {x0 + bar_w * 0.7} {y + t * 0.9} {x0 + bar_w * 0.3} {y + t * 1.2} {x0} {y + t * 2}")
        events.append(f"Dialogue: 1,{_ts(0)},{end},Shape,,0,0,0,,{{\\p1\\an7\\pos(0,0)\\1c&H1C1CE8&\\bord{int(3 * s)}"
                      f"\\3c&H000000&\\shad0{fad}}}{swoosh}{{\\p0}}\n")
        y += int(t * 2 + 22 * s)
    if tag_text:
        tag = _escape(tag_text.upper())
        events.append(f"Dialogue: 2,{_ts(0)},{end},Tag,,0,0,0,,{{\\an8\\pos({cx},{y}){fad_tag}}}"
                      f"───  {tag}  ───\n")

    output.write_text(header + "".join(events), encoding="utf-8")
    return output
