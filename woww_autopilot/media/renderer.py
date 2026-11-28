"""Turn still images + narration into finished videos with FFmpeg (9:16 Shorts or 16:9 long)."""

import random
from dataclasses import dataclass
from pathlib import Path

from woww_autopilot.ffmpeg_tools import has_filter, run_ffmpeg


@dataclass(frozen=True)
class RenderSpec:
    width: int
    height: int
    fps: int = 30
    transition: float = 0.35
    prescale: float = 2.0
    crf: int = 19
    preset: str = "medium"
    transitions: tuple = ("fade", "smoothup", "smoothleft", "circleopen", "slideup", "zoomin", "fadeblack", "radial")


SHORT_SPEC = RenderSpec(1080, 1920, transition=0.3)
LONG_SPEC = RenderSpec(1920, 1080, transition=0.6, prescale=1.5, crf=21,
                       transitions=("fade", "dissolve", "smoothleft", "fadeblack"))

# Kept for backwards compatibility with older imports.
TRANSITION = SHORT_SPEC.transition

# zoompan expressions: (zoom, x, y). "on" = output frame index, {n} = last frame index.
MOTIONS = {
    # Fast punch-in for the very first scene: grabs attention in the first second.
    "hook": ("1+0.32*(1-exp(-on/9))", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "zoom_in": ("1+0.06*min(on/6,1)+0.18*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "zoom_out": ("1.28-0.06*min(on/6,1)-0.2*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "pan_up": ("1.22", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/{n})"),
    "pan_down": ("1.22", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*on/{n}"),
    "pan_left": ("1.22", "(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)"),
    "pan_right": ("1.22", "(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),
}


@dataclass
class Scene:
    image: Path
    motion: str
    duration: float           # visible length incl. transition overlap
    narration: Path | None = None
    narration_offset: float = 0.15


def compose_blurfill(image: Path, output: Path, width: int, height: int) -> Path:
    """Place an image of another aspect ratio on a blurred copy of itself (e.g. portrait in 16:9)."""
    run_ffmpeg([
        "-i", str(image),
        "-filter_complex",
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"boxblur=28:4,eq=brightness=-0.07:saturation=1.1[bg];"
        f"[0:v]scale=-2:{height}:flags=lanczos[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,format=rgb24",
        "-frames:v", "1", str(output),
    ])
    return output


def render_clip(scene: Scene, output: Path, spec: RenderSpec = SHORT_SPEC) -> Path:
    frames = max(int(round(scene.duration * spec.fps)), 2)
    zoom, x, y = MOTIONS.get(scene.motion, MOTIONS["zoom_in"])
    n = frames - 1
    pw = int(spec.width * spec.prescale) // 2 * 2
    ph = int(spec.height * spec.prescale) // 2 * 2
    zoompan = (
        f"zoompan=z='{zoom.format(n=n)}':x='{x.format(n=n)}':y='{y.format(n=n)}'"
        f":d={frames}:s={spec.width}x{spec.height}:fps={spec.fps}"
    )
    # Upscale before zoompan to avoid the classic zoompan jitter.
    vf = (
        f"scale={pw}:{ph}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={pw}:{ph},{zoompan},"
        "eq=contrast=1.06:saturation=1.12,setsar=1,format=yuv420p"
    )
    run_ffmpeg([
        "-i", str(scene.image),
        "-vf", vf,
        "-frames:v", str(frames),
        "-r", str(spec.fps),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
        str(output),
    ])
    return output


def scene_starts(scenes: list[Scene], spec: RenderSpec = SHORT_SPEC) -> list[float]:
    starts, cursor = [], 0.0
    for scene in scenes:
        starts.append(cursor)
        cursor += scene.duration - spec.transition
    return starts


def total_duration(scenes: list[Scene], spec: RenderSpec = SHORT_SPEC) -> float:
    return sum(s.duration for s in scenes) - spec.transition * (len(scenes) - 1)


def render_video(
    scenes: list[Scene],
    music: Path,
    captions: Path | None,
    work_dir: Path,
    output: Path,
    spec: RenderSpec = SHORT_SPEC,
    sfx: Path | None = None,
    music_volume: float = 0.2,
    seed: int | None = None,
) -> Path:
    rng = random.Random(seed)
    work_dir.mkdir(parents=True, exist_ok=True)
    transitions = list(spec.transitions)

    clips = [render_clip(scene, work_dir / f"clip_{i:03d}.mp4", spec) for i, scene in enumerate(scenes)]
    starts = scene_starts(scenes, spec)
    duration = total_duration(scenes, spec)

    inputs: list[str] = []
    for clip in clips:
        inputs += ["-i", str(clip)]
    music_index = len(inputs) // 2
    inputs += ["-i", str(music)]
    sfx_index = None
    if sfx:
        sfx_index = len(inputs) // 2
        inputs += ["-i", str(sfx)]

    narration_inputs = []
    for scene, start in zip(scenes, starts):
        if scene.narration:
            narration_inputs.append((len(inputs) // 2, start + scene.narration_offset))
            inputs += ["-i", str(scene.narration)]

    graph = []
    label = "0:v"
    for i in range(1, len(clips)):
        out = f"v{i}"
        graph.append(
            f"[{label}][{i}:v]xfade=transition={rng.choice(transitions)}:duration={spec.transition}"
            f":offset={starts[i]:.3f}[{out}]"
        )
        label = out

    video_tail = "format=yuv420p"
    if captions and has_filter("subtitles"):
        video_tail = f"subtitles={captions.name},format=yuv420p"
    graph.append(f"[{label}]{video_tail}[vout]")

    graph.append(
        f"[{music_index}:a]aresample=44100,aformat=channel_layouts=stereo,volume={music_volume}[music]"
    )
    mix_labels = ["[music]"]
    if sfx_index is not None:
        graph.append(f"[{sfx_index}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.55[sfx]")
        mix_labels.append("[sfx]")
    for n, (index, start) in enumerate(narration_inputs):
        delay = int(start * 1000)
        graph.append(
            f"[{index}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"adelay={delay}|{delay},volume=1.0[n{n}]"
        )
        mix_labels.append(f"[n{n}]")
    graph.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:normalize=0:duration=first,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[aout]"
    )

    run_ffmpeg(
        [
            *inputs,
            "-filter_complex", ";".join(graph),
            "-map", "[vout]", "-map", "[aout]",
            "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", spec.preset, "-crf", str(spec.crf),
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(spec.fps),
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            "-movflags", "+faststart",
            str(output.resolve()),
        ],
        cwd=captions.parent if captions else work_dir,
    )

    for clip in clips:
        clip.unlink(missing_ok=True)
    return output


def render_short(scenes, music, captions, work_dir, output, music_volume=0.2, seed=None, sfx=None):
    return render_video(scenes, music, captions, work_dir, output, SHORT_SPEC, sfx, music_volume, seed)
