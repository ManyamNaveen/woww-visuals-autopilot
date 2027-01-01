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


AUDIO = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}

# Happy major-key progressions (I-V-vi-IV style), 4 notes per chord: (root Hz, arpeggio notes).
PLAYFUL_KEYS = [
    [(130.81, [261.63, 329.63, 392.00, 523.25]), (98.00, [196.00, 246.94, 293.66, 392.00]),
     (110.00, [220.00, 261.63, 329.63, 440.00]), (87.31, [174.61, 220.00, 261.63, 349.23])],   # C G Am F
    [(146.83, [293.66, 369.99, 440.00, 587.33]), (110.00, [220.00, 277.18, 329.63, 440.00]),
     (123.47, [246.94, 293.66, 369.99, 493.88]), (98.00, [196.00, 246.94, 293.66, 392.00])],   # D A Bm G
    [(98.00, [196.00, 246.94, 293.66, 392.00]), (146.83, [293.66, 369.99, 440.00, 587.33]),
     (130.81, [261.63, 329.63, 392.00, 523.25]), (146.83, [293.66, 369.99, 440.00, 587.33])],  # G D C D
]


def _library_tracks(mood: str | None = None) -> list[Path]:
    """Royalty-free tracks: assets/music/<mood>/ (e.g. village_comedy/) first, then assets/music/."""
    for folder in ([MUSIC_DIR / mood] if mood else []) + [MUSIC_DIR]:
        if folder.is_dir():
            tracks = [p for p in folder.iterdir() if p.suffix.lower() in AUDIO]
            if tracks:
                return tracks
    return []


def _playful(duration: float, output: Path, rng: random.Random) -> Path:
    """A light, bouncy plucked arpeggio with a soft bass: cheerful bed for cute / comedy Shorts."""
    key = rng.choice(PLAYFUL_KEYS)
    rate = rng.choice([3.5, 4.0])            # notes per second
    bar = 4 / rate                           # one chord = 4 notes
    chord = f"mod(floor(t/{bar:.4f}),4)"
    step = f"mod(floor(t*{rate}),4)"
    freq = "+".join(f"eq({chord},{c})*eq({step},{n})*{f:.2f}"
                    for c, (_, notes) in enumerate(key) for n, f in enumerate(notes))
    bass = "+".join(f"eq({chord},{c})*{root:.2f}" for c, (root, _) in enumerate(key))
    m = f"mod(t,{1 / rate:.4f})"
    pluck = f"exp(-9*{m})*(1-exp(-300*{m}))*(sin(2*PI*({freq})*t)+0.3*sin(4*PI*({freq})*t))"
    mb = f"mod(t,{bar:.4f})"
    low = f"0.7*exp(-1.5*{mb})*(1-exp(-80*{mb}))*sin(2*PI*({bass})*t)"
    expr = f"0.55*({pluck})+0.45*({low})"
    run_ffmpeg([
        "-f", "lavfi", "-i", f"aevalsrc=exprs='{expr}|{expr}':s=44100:d={duration:.3f}",
        "-af", f"lowpass=f=5000,aecho=0.8:0.5:90:0.25,"
               f"afade=t=in:d=0.3,afade=t=out:st={max(duration - 1.2, 0):.3f}:d=1.2",
        "-ac", "2", str(output),
    ])
    return output


def build_music(duration: float, output: Path, seed: int | None = None, mood: str | None = None) -> Path:
    """mood = the concept's format id: cute / comedy formats get a cheerful tune, the rest a soft pad."""
    rng = random.Random(seed)
    output.parent.mkdir(parents=True, exist_ok=True)

    tracks = _library_tracks(mood)
    if not tracks and mood in ("cute_devotional", "village_comedy"):
        return _playful(duration, output, rng)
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
