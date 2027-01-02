"""Render a "facts explainer" Short: slow camera moves into each image's centre, a glowing ring on
the detail being explained, pop-in labels and fact cards, 2-word Tenglish captions with yellow
keywords, a "+ FOLLOW" button at the end. Frames are drawn with Pillow and piped to FFmpeg."""

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from woww_autopilot.ffmpeg_tools import ffmpeg_bin

W, H, FPS = 1080, 1920, 30
YELLOW, RED, GREEN, WHITE, ORANGE = (255, 204, 40), (255, 50, 50), (60, 220, 110), (255, 255, 255), (255, 120, 20)
ROOT = Path(__file__).resolve().parents[2]
FONT = str(ROOT / "assets" / "fonts" / "HindGuntur-Bold.ttf")
LABEL_COLOURS = [(YELLOW, (25, 25, 25)), (GREEN, WHITE), (RED, WHITE)]
# zoom from, zoom to, centre drift (x, y) — always ending on the image centre, where the detail is
CAMERAS = [(1.05, 1.32, (0.0, 0.04)), (1.12, 1.4, (0.04, 0.0)), (1.38, 1.12, (0.0, -0.03)),
           (1.08, 1.36, (-0.04, 0.0)), (1.1, 1.3, (0.0, -0.04))]


def _ease(x: float) -> float:
    """Ease-out-back: 0 -> 1 with a small overshoot (a 'pop')."""
    x = max(0.0, min(1.0, x))
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


class _Fonts:
    def __init__(self):
        self.cache = {}

    def __call__(self, size: int) -> ImageFont.FreeTypeFont:
        if size not in self.cache:
            self.cache[size] = ImageFont.truetype(FONT, size)
        return self.cache[size]


FONTS = _Fonts()


def _camera(img: Image.Image, t: float, dur: float, cam) -> tuple[Image.Image, tuple[float, float]]:
    z0, z1, (dx, dy) = cam
    p = min(max(t / max(dur, 0.1), 0), 1)
    p = p * p * (3 - 2 * p)
    z = z0 + (z1 - z0) * p
    if t < 0.35:                      # quick punch-in on every cut
        z *= 1 + 0.07 * (1 - t / 0.35) ** 2
    cx, cy = 0.5 + dx * (1 - p), 0.5 + dy * (1 - p)
    iw, ih = img.size
    cw = iw / z
    ch = cw * H / W
    if ch > ih / z:
        ch = ih / z
        cw = ch * W / H
    x = min(max(cx * iw - cw / 2, 0), iw - cw)
    y = min(max(cy * ih - ch / 2, 0), ih - ch)
    frame = img.resize((W, H), Image.BILINEAR, box=(x, y, x + cw, y + ch)).convert("RGBA")
    return frame, ((0.5 * iw - x) * W / cw, (0.5 * ih - y) * H / ch)


def _ring(frame: Image.Image, cx: float, cy: float, r: float, t: float, colour=RED) -> None:
    r = r * (1 + 0.05 * math.sin(t * 7)) * _ease(t / 0.35)
    if r < 3:
        return
    pad = 60
    size = int(2 * (r + pad))
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = size / 2
    d.ellipse((c - r, c - r, c + r, c + r), outline=colour + (255,), width=26)
    layer = layer.filter(ImageFilter.GaussianBlur(14))
    d = ImageDraw.Draw(layer)
    d.ellipse((c - r, c - r, c + r, c + r), outline=WHITE + (255,), width=7)
    frame.alpha_composite(layer, (int(cx - c), int(cy - c)))


def _chip(frame, text, x, y, t, fill=YELLOW, fg=(25, 25, 25), size=54, pointer=None) -> None:
    s = _ease(t / 0.3)
    if s <= 0.01 or not text:
        return
    font = FONTS(size)
    d = ImageDraw.Draw(frame)
    w2 = (d.textlength(text, font=font) + 52) * s / 2
    h2 = (size + 30) * s / 2
    if pointer and s > 0.5:
        d.line((x, y + h2, *pointer), fill=fill + (255,), width=6)
        d.ellipse((pointer[0] - 11, pointer[1] - 11, pointer[0] + 11, pointer[1] + 11), fill=fill + (255,))
    d.rounded_rectangle((x - w2 + 5, y - h2 + 8, x + w2 + 5, y + h2 + 8), radius=20 * s, fill=(0, 0, 0, 90))
    d.rounded_rectangle((x - w2, y - h2, x + w2, y + h2), radius=20 * s, fill=fill + (255,))
    if s > 0.6:
        d.text((x, y + 3), text, font=font, fill=fg + (255,), anchor="mm")


def _info_card(frame, text, t) -> None:
    s = _ease(t / 0.3)
    if s <= 0.01 or not text:
        return
    font = FONTS(58)
    d = ImageDraw.Draw(frame)
    w2 = (d.textlength(text, font=font) + 80) / 2
    top = 180 - 60 * (1 - s)
    d.rounded_rectangle((W / 2 - w2, top, W / 2 + w2, top + 110), radius=24, fill=(20, 28, 44, int(225 * min(s, 1))))
    d.rounded_rectangle((W / 2 - w2 + 30, top + 88, W / 2 + w2 - 30, top + 96), radius=4, fill=ORANGE + (255,))
    if s > 0.5:
        d.text((W / 2, top + 46), text, font=font, fill=WHITE + (255,), anchor="mm")


def caption_chunks(words: list[dict]) -> list[dict]:
    """words: [{text, start, end, hl, line}] -> on-screen chunks of up to 2 words, never crossing a
    line, each shown from its first word until the next chunk starts (or a beat after it ends)."""
    groups, cur = [], []
    for word in words:
        if cur and (len(cur) == 2 or word["line"] != cur[-1]["line"] or cur[-1]["text"].endswith(("?", "!", ",", "."))):
            groups.append(cur)
            cur = []
        cur.append(word)
    if cur:
        groups.append(cur)
    chunks = []
    for k, group in enumerate(groups):
        nxt = groups[k + 1][0]["start"] if k + 1 < len(groups) else group[-1]["end"] + 1.0
        same_line = k + 1 < len(groups) and groups[k + 1][0]["line"] == group[0]["line"]
        end = nxt if same_line else min(nxt, group[-1]["end"] + 0.6)
        chunks.append({"start": group[0]["start"], "end": max(end, group[0]["start"] + 0.2),
                       "parts": [(w["text"], YELLOW if w.get("hl") else WHITE) for w in group]})
    return chunks


def _caption(frame, chunks: list[dict], t: float) -> None:
    chunk = next((c for c in chunks if c["start"] <= t < c["end"]), None)
    if not chunk:
        return
    pop = _ease((t - chunk["start"]) / 0.15)
    font = FONTS(int(80 * (0.85 + 0.15 * pop)))
    d = ImageDraw.Draw(frame)
    parts = chunk["parts"]

    def width(f):
        return sum(d.textlength(p + " ", font=f) for p, _ in parts) - d.textlength(" ", font=f)

    total = width(font)
    while total > W - 100 and font.size > 44:
        font = FONTS(font.size - 6)
        total = width(font)
    x = W / 2 - total / 2
    for text, colour in parts:
        d.text((x, 1470), text, font=font, fill=colour + (255,), stroke_width=7,
               stroke_fill=(0, 0, 0, 255), anchor="lm")
        x += d.textlength(text + " ", font=font)


def render_explainer(scenes: list[dict], images: list[Path], starts: list[float], total: float,
                     output: Path, words: list[dict], watermark: str = "") -> Path:
    """scenes: [{label, ring, info}]; starts: when each scene's line starts on the video timeline;
    words: [{text, start, end, hl, line}] caption words on the video timeline. Writes a silent MP4."""
    chunks = caption_chunks(words)
    pictures = [Image.open(p).convert("RGB") for p in images]
    cuts = [0.0] + [max(s - 0.1, 0) for s in starts[1:]]
    ends = cuts[1:] + [total]
    output.parent.mkdir(parents=True, exist_ok=True)
    encoder = subprocess.Popen(
        [ffmpeg_bin(), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", str(output)], stdin=subprocess.PIPE)
    last = len(scenes) - 1
    try:
        for n in range(int(total * FPS)):
            t_abs = n / FPS
            i = max(k for k, c in enumerate(cuts) if c <= t_abs)
            scene, t, dur = scenes[i], t_abs - cuts[i], ends[i] - cuts[i]
            frame, (cx, cy) = _camera(pictures[i], t, dur, CAMERAS[i % len(CAMERAS)])
            fill, fg = LABEL_COLOURS[i % len(LABEL_COLOURS)]
            if scene.get("ring"):
                _ring(frame, cx, cy, 150, t - 0.4, GREEN if fill == GREEN else RED)
            if scene.get("info"):
                _info_card(frame, scene["info"], t - 0.2)
            if scene.get("label"):
                label_y = 400 if scene.get("info") else 330
                _chip(frame, scene["label"], W / 2, label_y, t - 0.9, fill, fg,
                      pointer=(cx, cy - 150) if scene.get("ring") and cy - 150 > label_y + 80 else None)
            _caption(frame, chunks, t_abs)
            if i == last:
                _chip(frame, "+ FOLLOW", W / 2, 1700, t - 1.2, fill=ORANGE, fg=WHITE)
            if watermark:
                ImageDraw.Draw(frame).text((W / 2, 1855), watermark, font=FONTS(34), fill=(255, 255, 255, 170),
                                           anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0, 120))
            encoder.stdin.write(frame.convert("RGB").tobytes())
    finally:
        encoder.stdin.close()
        encoder.wait()
    if encoder.returncode:
        raise RuntimeError(f"FFmpeg failed while encoding {output.name}")
    return output
