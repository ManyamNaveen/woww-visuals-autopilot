"""Background music: a royalty-free track from assets/music, or a generated ambient pad."""

import random
from pathlib import Path

from woww_autopilot.config import ROOT
from woww_autopilot.ffmpeg_tools import run_ffmpeg

MUSIC_DIR = ROOT / "assets" / "music"

# Root frequencies (Hz) for a few moody minor / suspended chords.
CHORDS = [
    [55.0, 110.0, 130.81, 164.81, 220.0],      # A minor
    [49.0, 98.0, 116.54, 146.83, 196.0],       # G minor
    [43.65, 87.31, 103.83, 130.81, 174.61],    # F minor
    [61.74, 123.47, 146.83, 185.0, 246.94],    # B minor
    [65.41, 130.81, 155.56, 196.0, 261.63],    # C minor
    [51.91, 103.83, 138.59, 155.56, 207.65],   # Ab sus
]


def _library_tracks() -> list[Path]:
    if not MUSIC_DIR.exists():
        return []
    return [p for p in MUSIC_DIR.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"}]


def build_music(duration: float, output: Path, seed: int | None = None) -> Path:
    rng = random.Random(seed)
    output.parent.mkdir(parents=True, exist_ok=True)

    tracks = _library_tracks()
    if tracks:
        track = rng.choice(tracks)
        run_ffmpeg([
            "-stream_loop", "-1", "-i", str(track),
            "-t", f"{duration:.3f}",
            "-af", f"afade=t=in:d=0.5,afade=t=out:st={max(duration - 1.5, 0):.3f}:d=1.5",
            "-ar", "44100", "-ac", "2", str(output),
        ])
        return output

    chord = rng.choice(CHORDS)
    partials = []
    for index, freq in enumerate(chord):
        amp = 0.16 / (1 + index * 0.35)
        lfo = rng.uniform(0.05, 0.22)
        phase = rng.uniform(0, 6.28)
        detune = freq * rng.uniform(1.002, 1.006)
        partials.append(
            f"{amp:.3f}*(0.65+0.35*sin(2*PI*{lfo:.3f}*t+{phase:.2f}))"
            f"*(sin(2*PI*{freq:.2f}*t)+0.5*sin(2*PI*{detune:.2f}*t))"
        )
    # Slow swell plus a gentle rising tension.
    expr = "(" + "+".join(partials) + f")*(0.55+0.45*min(1,t/{duration:.2f}))"

    run_ffmpeg([
        "-f", "lavfi", "-i", f"aevalsrc=exprs='{expr}|{expr}':s=44100:d={duration:.3f}",
        "-f", "lavfi", "-i", f"anoisesrc=color=brown:amplitude=0.06:d={duration:.3f}:r=44100",
        "-filter_complex",
        "[0:a]lowpass=f=1800,aecho=0.8:0.7:120|240:0.35|0.25[pad];"
        "[1:a]lowpass=f=400,aformat=channel_layouts=stereo[air];"
        "[pad][air]amix=inputs=2:normalize=0,"
        f"afade=t=in:d=1,afade=t=out:st={max(duration - 1.5, 0):.3f}:d=1.5[out]",
        "-map", "[out]", "-ac", "2", str(output),
    ])
    return output


def _sfx_assets(folder: Path) -> tuple[Path, Path]:
    """Synthesise a whoosh (filtered noise swell) and a boom (falling sine with decay)."""
    whoosh = folder / "sfx_whoosh.wav"
    boom = folder / "sfx_boom.wav"
    if not whoosh.exists():
        run_ffmpeg([
            "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.9:d=0.55:r=44100",
            "-af", "highpass=f=350,lowpass=f=7000,afade=t=in:d=0.3:curve=exp,afade=t=out:st=0.3:d=0.25,volume=0.9",
            "-ac", "2", str(whoosh),
        ])
    if not boom.exists():
        run_ffmpeg([
            "-f", "lavfi", "-i", "aevalsrc=exprs='0.95*sin(2*PI*(62-30*t)*t)*exp(-2.6*t)':s=44100:d=1.8",
            "-af", "lowpass=f=900,volume=1.4",
            "-ac", "2", str(boom),
        ])
    return whoosh, boom


def build_sfx(duration: float, whoosh_times: list[float], boom_times: list[float], output: Path) -> Path:
    """Render a full-length sound-effects track: whooshes on cuts, booms on reveals."""
    output.parent.mkdir(parents=True, exist_ok=True)
    whoosh, boom = _sfx_assets(output.parent)
    events = [(whoosh, t) for t in whoosh_times if 0 <= t < duration] + \
             [(boom, t) for t in boom_times if 0 <= t < duration]

    inputs = ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={duration:.3f}"]
    graph, labels = [], ["[0:a]"]
    for i, (path, at) in enumerate(events, start=1):
        inputs += ["-i", str(path)]
        delay = int(at * 1000)
        graph.append(f"[{i}:a]adelay={delay}|{delay}[e{i}]")
        labels.append(f"[e{i}]")
    graph.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=first[out]")

    run_ffmpeg([*inputs, "-filter_complex", ";".join(graph), "-map", "[out]",
                "-t", f"{duration:.3f}", "-ac", "2", str(output)])
    return output
