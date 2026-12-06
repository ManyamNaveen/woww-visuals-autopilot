"""Render thumbnail / title-card text as a transparent PNG with correct Telugu shaping.

HarfBuzz (uharfbuzz) shapes the text exactly like browsers and Android do, and the glyph outlines are
drawn with Pillow. The result is identical on Windows and on the Linux GitHub runner (FFmpeg's
subtitle renderer shapes Telugu conjuncts differently there, which broke words like "వచ్చిన").
"""

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

FONTS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"
SS = 3  # supersampling factor for smooth edges

# Shorts UI (player buttons on top, title/channel at the bottom) covers the edges: keep text inside.
SAFE_TOP = {"short": 210, "long": 30}


@lru_cache(maxsize=None)
def font_path(family: str) -> Path:
    """Bundled .ttf whose family / full name matches `family` (falls back to Noto Sans Telugu Black)."""
    from fontTools.ttLib import TTFont

    wanted = family.lower()
    candidates = sorted(FONTS_DIR.glob("*.tt[fc]"))
    for path in candidates:
        try:
            names = TTFont(path, lazy=True)["name"]
            if wanted in {str(names.getDebugName(i) or "").lower() for i in (1, 4, 16)}:
                return path
        except Exception:
            continue
    fallback = FONTS_DIR / "NotoSansTelugu-Black.ttf"
    if fallback.exists():
        return fallback
    raise FileNotFoundError(f"Font {family!r} not found in {FONTS_DIR}")


@lru_cache(maxsize=None)
def _hb_font(path: Path):
    import uharfbuzz as hb

    face = hb.Face(hb.Blob.from_file_path(str(path)))
    font = hb.Font(face)
    return font, face.upem


class _PolygonPen:
    """Collects glyph contours as flattened point lists (font units, y up)."""

    def __init__(self, steps: int = 8):
        self.contours: list[list[tuple[float, float]]] = []
        self.current: list[tuple[float, float]] = []
        self.steps = steps

    def moveTo(self, p):
        self.current = [p]

    def lineTo(self, p):
        self.current.append(p)

    def qCurveTo(self, *points):
        # TrueType quadratic spline with implied on-curve points.
        start = self.current[-1]
        *offs, end = points
        if not offs:
            self.current.append(end)
            return
        ons = [start]
        for i in range(len(offs) - 1):
            ons.append(((offs[i][0] + offs[i + 1][0]) / 2, (offs[i][1] + offs[i + 1][1]) / 2))
        ons.append(end)
        for i, ctrl in enumerate(offs):
            p0, p2 = ons[i], ons[i + 1]
            for k in range(1, self.steps + 1):
                t = k / self.steps
                x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * ctrl[0] + t * t * p2[0]
                y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * ctrl[1] + t * t * p2[1]
                self.current.append((x, y))

    def curveTo(self, c1, c2, end):
        p0 = self.current[-1]
        for k in range(1, self.steps + 1):
            t = k / self.steps
            x = (1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t ** 3 * end[0]
            y = (1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t ** 3 * end[1]
            self.current.append((x, y))

    def closePath(self):
        if len(self.current) > 2:
            self.contours.append(self.current)
        self.current = []

    endPath = closePath


def shape(text: str, family: str) -> tuple[list[tuple[int, float, float]], float]:
    """HarfBuzz-shape `text`: [(glyph id, x, y) in em], total advance in em."""
    import uharfbuzz as hb

    font, upem = _hb_font(font_path(family))
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True, "liga": True})
    glyphs, x = [], 0.0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        glyphs.append((info.codepoint, (x + pos.x_offset) / upem, pos.y_offset / upem))
        x += pos.x_advance
    return glyphs, x / upem


def text_width(text: str, family: str, size: float) -> float:
    return shape(text, family)[1] * size


def text_mask(text: str, family: str, size: float) -> tuple[Image.Image, float]:
    """Antialiased L-mode mask of the shaped text; returns (mask, baseline y in px)."""
    font, upem = _hb_font(font_path(family))
    glyphs, advance = shape(text, family)
    scale = size * SS
    ascent, descent = 1.25 * scale, 0.55 * scale      # generous: Telugu marks go high and low
    pad = int(0.1 * scale)
    w = int(advance * scale) + 2 * pad
    h = int(ascent + descent) + 2 * pad
    mask = Image.new("L", (max(w, 1), max(h, 1)), 0)
    for gid, gx, gy in glyphs:
        pen = _PolygonPen()
        font.draw_glyph_with_pen(gid, pen)
        if not pen.contours:
            continue
        # Non-zero fill: contours wound like the biggest one are solid shapes (overlaps merge, as in
        # letters built from several strokes); contours wound the other way are holes.
        def area(c):
            return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(c, c[1:] + c[:1])) / 2

        areas = [area(c) for c in pen.contours]
        main_sign = 1 if areas[max(range(len(areas)), key=lambda i: abs(areas[i]))] > 0 else -1
        solid = Image.new("L", mask.size, 0)
        holes = Image.new("L", mask.size, 0)
        draw_solid, draw_holes = ImageDraw.Draw(solid), ImageDraw.Draw(holes)
        for contour, a in zip(pen.contours, areas):
            pts = [(pad + (gx + px / upem) * scale, pad + ascent - (gy + py / upem) * scale) for px, py in contour]
            (draw_solid if (a > 0) == (main_sign > 0) else draw_holes).polygon(pts, fill=255)
        mask = ImageChops.lighter(mask, ImageChops.subtract(solid, holes))
    mask = mask.resize((max(w // SS, 1), max(h // SS, 1)), Image.LANCZOS)
    return mask, (pad + ascent) / SS


def _trim(mask: Image.Image) -> tuple[Image.Image, int, int]:
    box = mask.getbbox() or (0, 0, 1, 1)
    return mask.crop(box), box[0], box[1]


def _dilate(mask: Image.Image, radius: int) -> Image.Image:
    out = mask
    while radius > 0:                      # repeated small max-filters = fast round-ish dilation
        step = min(radius, 3)
        out = out.filter(ImageFilter.MaxFilter(step * 2 + 1))
        radius -= step
    return out


def _stamp(canvas: Image.Image, mask: Image.Image, x: int, y: int, fill, outline: int, shadow: int) -> None:
    """Paste text mask at (x, y): soft drop shadow, black outline, coloured fill."""
    pad = outline + shadow * 2 + 6
    big = Image.new("L", (mask.width + 2 * pad, mask.height + 2 * pad), 0)
    big.paste(mask, (pad, pad))
    stroke = _dilate(big, outline) if outline else big
    if shadow:
        shade = stroke.filter(ImageFilter.GaussianBlur(shadow * 0.6)).point(lambda v: int(v * 0.75))
        canvas.paste((0, 0, 0, 255), (x - pad + shadow, y - pad + shadow), shade)
    canvas.paste((0, 0, 0, 255), (x - pad, y - pad), stroke)
    canvas.paste(fill, (x - pad, y - pad), big)


def render_cover_png(
    output: Path,
    top_text: str,
    big_text: str,
    tag_text: str = "",
    font: str = "Noto Sans Telugu Black",
    tag_font: str = "Anton",
    layout: str = "short",
    font_scale: float = 1.0,
    fade: bool = True,
) -> Path:
    """Transparent PNG with the full cover block (fade, white line, yellow line, red swoosh, tagline)."""
    width, height = (1080, 1920) if layout == "short" else (1280, 720)
    s = 1.0 if layout == "short" else 0.62
    usable = width * 0.90
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    def fit(text: str, wanted: float, minimum: float) -> float:
        em = text_width(text, font, 1.0) or 1.0
        return max(minimum, min(wanted, usable / em))

    top_size = fit(top_text, 140 * s * font_scale, 60 * s) if top_text else 0
    big_size = fit(big_text, 185 * s * font_scale, 80 * s) if big_text else 0
    if top_size and big_size and big_size < top_size * 1.05:
        top_size = big_size * 0.82          # the yellow line is always the biggest

    y = SAFE_TOP[layout]
    blocks_bottom = y

    if fade:
        fade_h = int(height * (0.40 if layout == "short" else 0.55))
        grad = Image.linear_gradient("L").resize((width, fade_h)).point(lambda v: int((255 - v) * 0.62))
        canvas.paste((0, 0, 0, 255), (0, 0), grad)

    def put_line(text: str, size: float, fill, outline: int, shadow: int) -> int:
        nonlocal y
        mask, _ = text_mask(text, font, size)
        mask, _, _ = _trim(mask)
        _stamp(canvas, mask, (width - mask.width) // 2, y, fill, outline, shadow)
        y += mask.height + int(0.16 * size)
        return mask.width

    if top_text:
        put_line(top_text, top_size, (255, 255, 255, 255), int(7 * s), int(7 * s))
    if big_text:
        line_w = put_line(big_text, big_size, (255, 228, 0, 255), int(8 * s), int(8 * s))
        # Red swoosh under the yellow line: tapered, slightly curved, thin black edge.
        bar_w = int(min(usable, line_w) * 0.72)
        x0, t = (width - bar_w) // 2, int(13 * s)
        pts = []
        for k in range(21):
            u = k / 20
            pts.append((x0 + u * bar_w, y + t * 0.2 - 6 * s * (1 - (2 * u - 1) ** 2)))
        for k in range(20, -1, -1):
            u = k / 20
            pts.append((x0 + u * bar_w, y + t * (0.25 + 1.6 * (1 - u)) - 6 * s * (1 - (2 * u - 1) ** 2)))
        swoosh = Image.new("L", (width, height), 0)
        ImageDraw.Draw(swoosh).polygon(pts, fill=255)
        canvas.paste((0, 0, 0, 255), (0, 0), _dilate(swoosh, int(3 * s)))
        canvas.paste((232, 28, 28, 255), (0, 0), swoosh)
        y += int(t * 2 + 26 * s)
    if tag_text:
        tag = tag_text.upper()
        mask, _ = text_mask(tag, tag_font, 54 * s)
        mask, _, _ = _trim(mask)
        # letter-spacing look: stretch slightly wider
        mask = mask.resize((int(mask.width * 1.08), mask.height), Image.LANCZOS)
        x = (width - mask.width) // 2
        _stamp(canvas, mask, x, y, (255, 255, 255, 255), int(3 * s), int(3 * s))
        line_len, gap, mid = int(90 * s), int(22 * s), y + mask.height // 2
        draw = ImageDraw.Draw(canvas)
        for x1, x2 in ((x - gap - line_len, x - gap), (x + mask.width + gap, x + mask.width + gap + line_len)):
            draw.rectangle((x1, mid - int(2 * s) - 2, x2, mid + int(2 * s) + 2), fill=(0, 0, 0, 255))
            draw.rectangle((x1, mid - int(2 * s), x2, mid + int(2 * s)), fill=(255, 255, 255, 255))
        y += mask.height
    blocks_bottom = y
    canvas.info["text_bottom"] = blocks_bottom
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output)
    return output
