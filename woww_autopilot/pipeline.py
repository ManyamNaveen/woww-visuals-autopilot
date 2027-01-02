"""Produce finished videos: daily Shorts (9:16) and the daily long video (16:9) with a thumbnail."""

import json
import os
import random
import re
import shutil
import sys
from pathlib import Path

from rich import print

from woww_autopilot.ai.cloudflare_image_client import get_cloudflare_image_client
from woww_autopilot.config import settings
from woww_autopilot.ffmpeg_tools import probe_duration, run_ffmpeg, subtitles_filter
from woww_autopilot.media.captions import build_captions, build_cover
from woww_autopilot.media.text_render import render_cover_png
from woww_autopilot.media.music import build_music, build_sfx
from woww_autopilot.media.renderer import (
    LONG_SPEC, SHORT_SPEC, Scene, compose_blurfill, render_video, scene_starts, total_duration,
)
from woww_autopilot.media.voice import synthesize_with_boundaries
from woww_autopilot.prompts.scene_prompts import (
    build_motion_prompt, build_scene_image_prompt, build_short_thumbnail_prompt, build_thumbnail_image_prompt,
)

MIN_SCENE_SECONDS = 2.2
SILENT_SCENE_SECONDS = 3.0
LONG_MIN_SCENE_SECONDS = 4.0


def slugify(text: str, limit: int = 48) -> str:
    slug = "".join(c.lower() if c.isascii() and c.isalnum() else "_" for c in text)
    while "__" in slug:
        slug = slug.replace("__", "_")
    return slug.strip("_")[:limit] or "short"


def caption_font() -> str:
    production = settings()["production"]
    fonts = production.get("caption_fonts") or {}
    key = "windows" if sys.platform.startswith("win") else "linux"
    return os.getenv("CAPTION_FONT") or fonts.get(key) or production.get("caption_font", "Arial")


def cover_font() -> dict:
    """Display font for thumbnails / title cards (bundled in assets/fonts) and its size scale."""
    production = settings()["production"]
    return {
        "font": production.get("thumbnail_font") or caption_font(),
        "font_scale": float(production.get("thumbnail_font_scale", 1.0)),
        "bold": bool(production.get("thumbnail_font_bold", False)),
        "style": production.get("thumbnail_style", "clean"),
    }


def _clean_text(text: str) -> str:
    return (text or "").replace("<", "").replace(">", "").strip()


def allowed_script(text: str) -> bool:
    """Only English (ASCII) and Telugu characters — drops stray Tamil/Hindi/etc. from the AI."""
    return all(ord(c) < 128 or 0x0C00 <= ord(c) <= 0x0C7F or c in "‌‍" for c in text)


def _clean_tags(tags: list) -> list[str]:
    result, total = [], 0
    for tag in tags or []:
        tag = _clean_text(str(tag)).lstrip("#")
        if tag and allowed_script(tag) and total + len(tag) + 2 < 450:
            result.append(tag)
            total += len(tag) + 2
    return result


def build_metadata(concept: dict) -> dict:
    from woww_autopilot.ai.concept_generator import _fit_tags

    yt = settings().get("youtube", {})
    title = concept["youtube_title"]
    if yt.get("add_shorts_tag_to_title", True) and "#shorts" not in title.lower():
        if len(title) + 8 <= 100:
            title = f"{title} #shorts"

    meta = concept.get("series") or {}
    fmt_footer = next((f.get("description_footer") for f in settings()["content"].get("formats") or []
                       if f.get("id") == concept.get("format")), None)
    footer = (yt.get("description_footer_series") if meta else None) or fmt_footer or yt.get("description_footer", "")
    footer = footer.strip()
    series_line = ""
    if meta:
        series_line = f"📖 {meta.get('name_te')} | {meta.get('name_en')} — Part {meta.get('part')} / {meta.get('total')}"
        if meta.get("next_title"):
            series_line += f"\n⏭️ తర్వాతి భాగం (Part {meta['part'] + 1}): {meta['next_title']} — Follow అవ్వండి!"
    description = "\n\n".join(
        part for part in [
            concept.get("description", "").strip(),
            series_line,
            " ".join(concept.get("hashtags", [])),
            footer,
        ] if part
    )[:4900]

    return {
        "title": title[:100],
        "description": description,
        "tags": _fit_tags(concept.get("tags", [])),   # final guard: YouTube rejects >500 chars
        "category_id": str(yt.get("category_id", "24")),
    }


def _voice_name(rng: random.Random, key: str = "voices") -> str:
    voice_cfg = settings().get("voice", {})
    return rng.choice(voice_cfg.get(key) or voice_cfg.get("voices") or ["en-US-ChristopherNeural"])


def _narrate(
    text: str,
    path: Path,
    voice: str,
    rate: str,
) -> tuple[Path | None, float, list[dict]]:
    """Return audio path, duration, and Edge TTS word timings."""
    if not text or not settings().get("voice", {}).get("enabled", True):
        return None, 0.0, []

    timing_path = path.with_suffix(".words.json")
    temporary_path = path.with_name(f"{path.stem}.timing.mp3")

    try:
        # Reuse audio and timing metadata when both are already cached.
        if path.exists() and timing_path.exists():
            try:
                boundaries = json.loads(timing_path.read_text(encoding="utf-8"))
                if isinstance(boundaries, list):
                    return path, probe_duration(path), boundaries
            except (OSError, ValueError, TypeError):
                pass

        # If audio is cached but timing metadata is missing, synthesize to a
        # temporary file first. This protects the existing audio if TTS fails.
        target_path = temporary_path if path.exists() else path
        generated_path, boundaries = synthesize_with_boundaries(
            text, target_path, voice, rate
        )

        if generated_path != path:
            generated_path.replace(path)

        timing_path.write_text(
            json.dumps(boundaries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        return path, probe_duration(path), boundaries

    except Exception as error:
        # Keep an existing cached recording usable with legacy estimated
        # captions if boundary collection or metadata writing fails.
        if path.exists():
            try:
                print(
                    f"  [yellow]Word timings unavailable for {path.name}; "
                    f"using fallback caption timing: {error}[/yellow]"
                )
                return path, probe_duration(path), []
            except Exception:
                pass

        print(f"  [yellow]Voiceover skipped ({path.name}): {error}[/yellow]")
        return None, 0.0, []
    finally:
        temporary_path.unlink(missing_ok=True)


# =============================================================================== Shorts

def _speakable(text: str) -> str:
    """Narration as one flowing phrase. Edge TTS stops ~0.9 s at every "." / "!" / "...", which
    sounded like the voice breaking; a comma gives a natural ~0.35 s breath instead ("?" is kept
    for the question tone)."""
    text = re.sub(r"\s*(\.\s*){2,}|\s*…\s*", ", ", text or "")
    text = re.sub(r"\s*[.!।]+(?=\s|$)", ",", text)
    return re.sub(r"\s+", " ", text).strip(" ,")


def _line_starts(lines: list[str], boundaries: list[dict], seconds: float) -> list[float]:
    """When each line starts inside the single narration take, from Edge's word timings.
    Falls back to splitting the take by character count if the word counts don't line up."""
    counts = [len([w for w in line.split() if re.search(r"\w", w)]) for line in lines]
    if boundaries and sum(counts) == len(boundaries):
        starts, index = [], 0
        for count in counts:
            starts.append(boundaries[min(index, len(boundaries) - 1)]["start"] if index else 0.0)
            index += count
        return starts
    print(f"  [yellow]Word timings ({len(boundaries)}) don't match the script ({sum(counts)} words);"
          " estimating scene cuts[/yellow]")
    sizes = [max(len(line), 1) for line in lines]
    starts, done = [], 0
    for size in sizes:
        starts.append(seconds * done / sum(sizes))
        done += size
    return starts

def generate_scene_images(concept: dict, video_dir: Path) -> list[Path]:
    """Create (or reuse) images/scene_XX.png for every scene of the concept."""
    production = settings()["production"]
    image_client = get_cloudflare_image_client()
    width, height = production.get("image_width", 720), production.get("image_height", 1280)
    images_dir = Path(video_dir).resolve() / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    total = len(concept["scenes"])
    image_paths, previous_scene = [], None
    for scene in concept["scenes"]:
        path = images_dir / f"scene_{scene['scene']:02d}.png"
        if not path.exists():
            print(f"  Generating image {scene['scene']}/{total} ...")
            if concept.get("kind") == "explainer":
                from woww_autopilot.prompts.explainer_prompts import build_explainer_image_prompt

                prompt = build_explainer_image_prompt(concept, scene)
            else:
                prompt = build_scene_image_prompt(concept, scene, previous_scene=previous_scene)
            try:
                image_client.generate_image(prompt, path, width, height)
            except RuntimeError as error:
                if "flagged" not in str(error).lower() or not image_paths:
                    raise
                # The image filter keeps rejecting this scene: reuse the previous picture rather
                # than losing the whole Short (the clip still animates it differently).
                print(f"  [yellow]Image {scene['scene']} flagged by the filter; reusing the previous image[/yellow]")
                shutil.copy(image_paths[-1], path)
        image_paths.append(path)
        previous_scene = scene
    return image_paths


def kaggle_video_batch(items: list[tuple[dict, Path]]) -> dict:
    """Animate every scene of every (concept, folder) in ONE free Kaggle GPU run.
    Clips land in <folder>/clips/scene_XX.mp4, which produce_short then uses. Returns a summary."""
    from woww_autopilot.ai import kaggle_video

    if not kaggle_video.available():
        print("  [yellow]Kaggle credentials missing: skipping the Kaggle video batch[/yellow]")
        return {"status": "no Kaggle credentials"}
    jobs = []
    for n, (concept, folder) in enumerate(items):
        try:
            images = generate_scene_images(concept, folder)
        except Exception as error:
            print(f"  [yellow]Images failed for {folder.name}: {error}[/yellow]")
            continue
        for scene, image in zip(concept["scenes"], images):
            clip = Path(folder).resolve() / "clips" / f"scene_{scene['scene']:02d}.mp4"
            if not clip.exists():
                jobs.append({"id": f"s{n:02d}_{scene['scene']:02d}", "image": image,
                             "prompt": build_motion_prompt(concept, scene), "output": clip})
    if not jobs:
        return {"status": "nothing to animate"}
    print(f"[bold]Kaggle video: {len(jobs)} scene clips for {len(items)} Shorts[/bold]")
    batch = kaggle_video.KaggleVideoBatch()
    batch.run(jobs)
    return batch.summary


def produce_short(concept: dict, video_dir: Path, seed: int | None = None) -> dict:
    """Create the Short for a concept. Re-running resumes from existing files."""

    cfg = settings()
    production = cfg["production"]
    voice_cfg = cfg.get("voice", {})
    rng = random.Random(seed)
    spec = SHORT_SPEC

    video_dir = video_dir.resolve()
    images_dir = video_dir / "images"
    audio_dir = video_dir / "audio"
    work_dir = video_dir / "work"
    for d in (images_dir, audio_dir, work_dir):
        d.mkdir(parents=True, exist_ok=True)

    (video_dir / "concept.json").write_text(json.dumps(concept, indent=2, ensure_ascii=False), encoding="utf-8")

    final_path = video_dir / "short.mp4"
    metadata = build_metadata(concept)
    (video_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    if final_path.exists() and final_path.stat().st_size > 100_000:
        print(f"  [dim]Video already rendered: {final_path.name}[/dim]")
        return {"video_path": str(final_path), "metadata": metadata}

    if concept.get("kind") == "explainer":
        return produce_explainer(concept, video_dir, metadata, rng)

    # 1. Images
    image_client = get_cloudflare_image_client()
    width, height = production.get("image_width", 720), production.get("image_height", 1280)
    total = len(concept["scenes"])
    image_paths = generate_scene_images(concept, video_dir)

    # 1b. Animate each still into a real video clip (free Hugging Face Spaces).
    video_paths: list[Path | None] = [None] * total
    if production.get("visual_mode", "stills") == "video":
        from woww_autopilot.ai.video_client import VideoUnavailable, get_video_client

        clips_dir = video_dir / "clips"
        video_client = get_video_client()
        seconds = float(production.get("clip_seconds", 5))
        # The free Hugging Face quota covers only 1-3 clips a day: spend it on the chosen scenes
        # (default: the opening scene, which decides whether viewers keep watching). Clips made
        # elsewhere (e.g. a Kaggle batch in clips/) are used for every scene that has one.
        wanted = production.get("free_video_scenes", [1])
        free_scenes = {s["scene"] for s in concept["scenes"]} if wanted == "all" else set(wanted or [])
        for i, scene in enumerate(concept["scenes"]):
            clip = clips_dir / f"scene_{scene['scene']:02d}.mp4"
            if not clip.exists() and scene["scene"] not in free_scenes:
                continue
            if not clip.exists():
                print(f"  Animating scene {scene['scene']}/{total} ...")
                try:
                    video_client.animate(image_paths[i], build_motion_prompt(concept, scene), clip, seconds)
                except VideoUnavailable as error:
                    print(f"  [yellow]Video unavailable, using animated still: {error}[/yellow]")
                    continue
            video_paths[i] = clip
        made = sum(1 for v in video_paths if v)
        min_clips = int(production.get("min_video_clips", 0))
        if made < min_clips:
            raise RuntimeError(f"Only {made}/{total} video clips generated (need {min_clips}); retry later")

    # 1c. Thumbnail: a dedicated dramatic image + big Telugu text (thumbnail.jpg), also used as the
    #     opening title card so the Short's cover frame looks like the thumbnail.
    cover_on = production.get("cover_text", True) and (concept.get("cover_big") or concept.get("cover_top"))
    thumb_hero = images_dir / "thumbnail_hero.png"
    if cover_on and not thumb_hero.exists():
        try:
            print("  Generating thumbnail image ...")
            image_client.generate_image(build_short_thumbnail_prompt(concept), thumb_hero, width, height)
        except Exception as error:
            print(f"  [yellow]Thumbnail image failed, using scene 1: {error}[/yellow]")
    hero_source = thumb_hero if thumb_hero.exists() else image_paths[0]
    thumb_path = video_dir / "thumbnail.jpg"
    if cover_on:
        build_short_thumbnail(hero_source, concept.get("cover_top", ""), concept.get("cover_big", ""), thumb_path,
                              tag=concept.get("cover_tag", ""))

    # 2. Voiceover: the whole story in ONE continuous take (no gaps or restarts between lines)
    voice = _voice_name(rng)
    lines = [_speakable(scene.get("narration", "")) for scene in concept["scenes"]]
    narration_path, narration_seconds, boundaries = _narrate(
        ", ".join(line for line in lines if line).replace("?,", "?"), audio_dir / "narration_full.mp3",
        voice, voice_cfg.get("rate", "+12%"))
    line_starts = _line_starts(lines, boundaries, narration_seconds) if narration_path else []

    # 3. Scene cuts follow the voice: each scene starts just before its own line is spoken
    scenes: list[Scene] = []
    card_seconds = float(production.get("cover_seconds", 0.9)) if cover_on else 0.0
    if card_seconds:
        scenes.append(Scene(hero_source, "hook", card_seconds + spec.transition))
    lead = len(scenes)  # 1 when the title card opens the video
    voice_offset = 0.15
    if narration_path:
        # Cut points on the narration's timeline; a cut sits mid-dissolve, a beat before the line.
        cuts = [0.0] + [max(t + voice_offset - 0.2, 0.0) for t in line_starts[1:]]
        ends = cuts[1:] + [narration_seconds + voice_offset + 0.8]
        bodies = [max(end - start, 1.0) for start, end in zip(cuts, ends)]
    else:
        bodies = [SILENT_SCENE_SECONDS] * total
    for i, scene in enumerate(concept["scenes"]):
        body = bodies[i] + (0 if i == total - 1 else spec.transition)
        motion = "hook" if i == 0 and not lead else scene["camera_movement"]
        audio = narration_path if i == 0 else None
        scenes.append(Scene(image_paths[i], motion, body, audio, narration_offset=voice_offset,
                            video=video_paths[i]))
    last = len(scenes) - 1

    duration = total_duration(scenes, spec)
    max_seconds = production.get("max_duration_seconds", 58)
    if duration > max_seconds:
        raise RuntimeError(f"Video would be {duration:.1f}s, above the {max_seconds}s limit")
    starts = scene_starts(scenes, spec)

    # 4. Music, sound effects, captions
    music = build_music(duration, audio_dir / "music.wav", seed=rng.randint(0, 10**9), mood=concept.get("format"))
    sfx = None
    if production.get("sound_effects", True):
        sfx = build_sfx(duration, [max(s - 0.2, 0) for s in starts[1:]], [starts[last]], audio_dir / "sfx.wav")

    captions = None
    if production.get("captions", True):
        segments = [(starts[lead] + voice_offset, narration_seconds, " ".join(lines), boundaries)] \
            if narration_path else []
        captions = build_captions(
            segments, video_dir / "captions.ass",
            hook_text=concept.get("on_screen_hook", ""), hook_duration=1.8,
            font=caption_font(), size=int(production.get("caption_font_size", 86)), layout="short",
        )
    overlay = None
    if cover_on and not captions and production.get("cover_in_video", False):
        # No subtitles: only the thumbnail-style title on the opening title card (the Short's cover).
        overlay = render_cover_png(
            video_dir / "cover.png", concept.get("cover_top", ""), concept.get("cover_big", ""),
            concept.get("cover_tag", ""), font=cover_font()["font"], font_scale=cover_font()["font_scale"],
        )

    # 5. Render
    print(f"  Rendering {duration:.1f}s Short ...")
    render_video(
        scenes, music, captions, work_dir, final_path, spec, sfx,
        music_volume=float(cfg.get("music", {}).get("volume", 0.2)), seed=rng.randint(0, 10**9),
        overlay=overlay, overlay_until=(card_seconds + spec.transition * 0.5) if card_seconds else 1.7,
    )
    shutil.rmtree(work_dir, ignore_errors=True)

    result = {"video_path": str(final_path), "metadata": metadata, "duration": round(duration, 2),
              "video_clips": sum(1 for v in video_paths if v), "scenes": total}
    if thumb_path.exists():
        result["thumbnail_path"] = str(thumb_path)
    return result


def explainer_words(scenes: list[dict], lines: list[str], boundaries: list[dict], starts: list[float],
                    seconds: float, offset: float) -> list[dict]:
    """Caption words in Tenglish, timed to the narration: Edge's word timings when they line up with
    the script, else each line's words spread evenly over its time."""
    from woww_autopilot.media.translit import tenglish

    english = {"ఫాలో": "Follow"}
    for scene in scenes:
        english.update(scene.get("english") or {})
    punct = " ,.!?\"'“”‘’"

    def spell(word: str) -> str:
        core = word.strip(punct)
        tail = word[len(word.rstrip(",.!?")):] if word.rstrip(",.!?") != word else ""
        return (english.get(core) or tenglish(core)) + tail[:1]

    def is_key(word: str, line: int) -> bool:
        core = word.strip(punct)
        return any(core and (core == h or core.startswith(h) or h.startswith(core) and len(core) > 2)
                   for phrase in scenes[line].get("highlight") or [] for h in phrase.split())

    script = [[w for w in line.split() if re.search(r"\w", w)] for line in lines]
    words = []
    if boundaries and sum(len(s) for s in script) == len(boundaries):
        k = 0
        for i, line_words in enumerate(script):
            for w in line_words:
                b = boundaries[k]
                k += 1
                words.append({"text": spell(w), "start": b["start"] + offset, "end": b["end"] + offset,
                              "hl": is_key(w, i), "line": i})
    else:
        ends = starts[1:] + [seconds + offset]
        for i, line_words in enumerate(script):
            step = (ends[i] - starts[i]) / max(len(line_words), 1)
            for j, w in enumerate(line_words):
                words.append({"text": spell(w), "start": starts[i] + j * step, "end": starts[i] + (j + 1) * step,
                              "hl": is_key(w, i), "line": i})
    return words


def produce_explainer(concept: dict, video_dir: Path, metadata: dict, rng: random.Random) -> dict:
    """Facts explainer Short: camera moves + glowing ring + pop-in labels + Tenglish word captions
    over 3D-rendered stills, one continuous male Telugu voice, light music."""
    from woww_autopilot.media.explainer import render_explainer

    cfg = settings()
    production = cfg["production"]
    audio_dir, work_dir = video_dir / "audio", video_dir / "work"
    final_path = video_dir / "short.mp4"
    image_paths = generate_scene_images(concept, video_dir)

    # Thumbnail (big Telugu question on a dramatic 3D render)
    thumb_path = video_dir / "thumbnail.jpg"
    if production.get("cover_text", True) and (concept.get("cover_big") or concept.get("cover_top")):
        hero = video_dir / "images" / "thumbnail_hero.png"
        if not hero.exists():
            try:
                print("  Generating thumbnail image ...")
                get_cloudflare_image_client().generate_image(
                    build_short_thumbnail_prompt(concept), hero,
                    production.get("image_width", 720), production.get("image_height", 1280))
            except Exception as error:
                print(f"  [yellow]Thumbnail image failed, using scene 1: {error}[/yellow]")
        build_short_thumbnail(hero if hero.exists() else image_paths[0], concept.get("cover_top", ""),
                              concept.get("cover_big", ""), thumb_path, tag=concept.get("cover_tag", ""))

    # One continuous narration take; line timings from Edge's word boundaries
    lines = [_speakable(scene.get("narration", "")) for scene in concept["scenes"]]
    voice = concept.get("voice") or _voice_name(rng)
    narration, seconds, boundaries = _narrate(
        ", ".join(line for line in lines if line).replace("?,", "?"), audio_dir / "narration_full.mp3",
        voice, concept.get("voice_rate") or cfg.get("voice", {}).get("rate", "+10%"))
    if not narration:
        raise RuntimeError("Narration failed: an explainer needs its voice")
    offset = 0.3
    starts = [s + offset for s in _line_starts(lines, boundaries, seconds)]
    total = seconds + offset + 1.4
    max_seconds = float(concept.get("max_seconds") or production.get("explainer_max_seconds", 58))
    if total > max_seconds:
        raise RuntimeError(f"Explainer would be {total:.1f}s, above the {max_seconds:.0f}s limit")

    words = explainer_words(concept["scenes"], lines, boundaries, starts, seconds, offset)

    print(f"  Rendering {total:.1f}s explainer ...")
    silent = render_explainer(concept["scenes"], image_paths, starts, total, work_dir / "video.mp4",
                              words, watermark=cfg["channel"].get("name", ""))
    music = build_music(total, audio_dir / "music.wav", seed=rng.randint(0, 10**9), mood="village_comedy")
    delay = int(offset * 1000)
    music_volume = float(production.get("explainer_music_volume", 0.35))
    run_ffmpeg(["-i", str(silent), "-i", str(narration), "-i", str(music), "-filter_complex",
                f"[1]adelay={delay}|{delay},volume=1.6[v];[2]volume={music_volume}[m];"
                "[v][m]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                "-t", f"{total:.2f}", str(final_path)])
    shutil.rmtree(work_dir, ignore_errors=True)

    result = {"video_path": str(final_path), "metadata": metadata, "duration": round(total, 2),
              "video_clips": 0, "scenes": len(concept["scenes"])}
    if thumb_path.exists():
        result["thumbnail_path"] = str(thumb_path)
    return result


# =============================================================================== Long video

def generate_long_script(concepts: list[dict]) -> dict:
    from woww_autopilot.ai.concept_generator import _clean_json
    from woww_autopilot.ai.gemini_client import get_gemini_client
    from woww_autopilot.prompts.long_video import build_long_video_prompt

    language_mode = settings()["content"].get("language_mode", "english")
    prompt = build_long_video_prompt(concepts, language_mode)
    client = get_gemini_client()
    last_error = None
    for _ in range(3):
        try:
            script = _clean_json(client.generate_text(prompt, json_mode=True, temperature=0.9))
            chapters = script.get("chapters") or []
            if len(chapters) < len(concepts):
                raise ValueError(f"expected {len(concepts)} chapters, got {len(chapters)}")
            for chapter, concept in zip(chapters, concepts):
                lines = [str(x).strip() for x in chapter.get("scene_narrations") or []]
                wanted = len(concept["scenes"])
                if len(lines) < wanted:
                    lines += [concept["scenes"][k].get("narration", "") for k in range(len(lines), wanted)]
                chapter["scene_narrations"] = lines[:wanted]
            script["chapters"] = chapters[:len(concepts)]
            for key in ("youtube_title", "thumbnail_text", "thumbnail_prompt", "intro_narration"):
                if not script.get(key):
                    raise ValueError(f"missing {key}")
            return script
        except ValueError as error:
            last_error = error
            print(f"  [yellow]Long script invalid, regenerating: {error}[/yellow]")
    raise RuntimeError(f"Could not generate the long-video script: {last_error}")


def _ts_label(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60}:{seconds % 60:02d}"


def _compose_thumbnail(hero: Path, overlay: Path, output: Path, width: int, height: int) -> Path:
    vf = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height},"
        "eq=contrast=1.14:saturation=1.38:brightness=0.02,unsharp=5:5:0.9,vignette=PI/6[bg];[bg][1:v]overlay=0:0"
    )
    run_ffmpeg(["-i", str(hero.resolve()), "-i", str(overlay.resolve()), "-filter_complex", vf,
                "-frames:v", "1", "-q:v", "2", str(output.resolve())])
    return output


def build_thumbnail(hero: Path, text: str, output: Path) -> Path:
    """1280x720 long-video thumbnail: white line + big yellow line (the last 1-2 words)."""
    words = (text or "").split()
    top, big = (" ".join(words[:-2]), " ".join(words[-2:])) if len(words) > 2 else ("", " ".join(words))
    font = cover_font()
    overlay = render_cover_png(output.with_name("thumbnail_text.png"), top, big, font=font["font"],
                               layout="long", font_scale=font["font_scale"])
    return _compose_thumbnail(hero, overlay, output, 1280, 720)


def build_short_thumbnail(hero: Path, top: str, big: str, output: Path, tag: str = "") -> Path:
    """1080x1920 Short thumbnail (set as the custom thumbnail after upload)."""
    font = cover_font()
    overlay = render_cover_png(output.with_name("thumbnail_text.png"), top, big, tag, font=font["font"],
                               font_scale=font["font_scale"])
    return _compose_thumbnail(hero, overlay, output, 1080, 1920)


def produce_long_video(items: list[tuple[dict, Path | None]], video_dir: Path, seed: int | None = None) -> dict:
    """items: (concept, folder of that concept's Short). Builds a 16:9 chaptered video + thumbnail."""

    cfg = settings()
    long_cfg = cfg.get("long_video", {})
    production = cfg["production"]
    voice_cfg = cfg.get("voice", {})
    rng = random.Random(seed)
    spec = LONG_SPEC

    video_dir = video_dir.resolve()
    images_dir, audio_dir, work_dir = video_dir / "images", video_dir / "audio", video_dir / "work"
    for d in (images_dir, audio_dir, work_dir):
        d.mkdir(parents=True, exist_ok=True)

    concepts = [c for c, _ in items]
    final_path = video_dir / "long.mp4"
    thumb_path = video_dir / "thumbnail.jpg"

    # 1. Script (cached)
    script_path = video_dir / "script.json"
    if script_path.exists():
        script = json.loads(script_path.read_text(encoding="utf-8"))
    else:
        print("  Writing long-video script ...")
        script = generate_long_script(concepts)
        script_path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")

    if final_path.exists() and thumb_path.exists() and (video_dir / "metadata.json").exists():
        print("  [dim]Long video already rendered.[/dim]")
        metadata = json.loads((video_dir / "metadata.json").read_text(encoding="utf-8"))
        return {"video_path": str(final_path), "thumbnail_path": str(thumb_path), "metadata": metadata}

    # 2. Images: fresh 16:9 images, falling back to blurred versions of the Shorts' images
    image_client = get_cloudflare_image_client()
    width, height = long_cfg.get("image_width", 1280), long_cfg.get("image_height", 720)
    fresh = long_cfg.get("image_mode", "fresh") == "fresh"

    # Thumbnail hero image FIRST, so it gets the image budget before the 35 scene images.
    hero = images_dir / "hero.png"
    hero_error = None
    if not hero.exists():
        try:
            print("  Generating thumbnail hero image ...")
            image_client.generate_image(build_thumbnail_image_prompt(script["thumbnail_prompt"]), hero, 1344, 768)
        except Exception as error:
            hero_error = error
            fresh = False  # out of image budget: don't waste time on scene images either

    chapter_images: list[list[Path]] = []
    sharp_images: list[Path] = []  # real 16:9 images (not blurred fallbacks), best for the thumbnail
    for ci, (concept, short_dir) in enumerate(items, start=1):
        paths = []
        previous_scene = None

        for scene in concept["scenes"]:
            path = images_dir / f"c{ci}_s{scene['scene']:02d}.png"

            if not path.exists():
                made = False
                if fresh:
                    try:
                        print(f"  Long video image: chapter {ci} scene {scene['scene']} ...")
                        prompt = build_scene_image_prompt(
                            concept,
                            scene,
                            "16:9",
                            previous_scene=previous_scene,
                        )
                        image_client.generate_image(prompt, path, width, height)
                        made = True
                        sharp_images.append(path)
                    except Exception as error:
                        print(f"  [yellow]16:9 image failed, using blurred Short image instead: {error}[/yellow]")
                        fresh = False

                if not made:
                    source = short_dir / "images" / f"scene_{scene['scene']:02d}.png" if short_dir else None
                    if not source or not source.exists():
                        raise RuntimeError(f"No image available for chapter {ci} scene {scene['scene']}")
                    compose_blurfill(source, path, spec.width, spec.height)

            paths.append(path)
            previous_scene = scene

        chapter_images.append(paths)

    if not hero.exists():
        print(f"  [yellow]Hero image failed, using a scene image: {hero_error}[/yellow]")
        first_short = items[0][1] / "images" / "scene_01.png" if items[0][1] else None
        if sharp_images:
            shutil.copy(sharp_images[0], hero)         # a real 16:9 image
        elif first_short and first_short.exists():
            shutil.copy(first_short, hero)             # the most shocking Short image (cropped to 16:9)
        else:
            shutil.copy(chapter_images[0][0], hero)

    # 3. Narration (relaxed storytelling pace)
    voice = _voice_name(rng, "long_voices")
    rate = voice_cfg.get("long_rate", "+4%")
    plan: list[tuple[Path, str, str, str]] = []  # (image, motion, text, audio name)
    plan.append((hero, "zoom_in", script.get("intro_narration", ""), "intro"))
    chapter_first_index = []
    for ci, (concept, chapter) in enumerate(zip(concepts, script["chapters"]), start=1):
        chapter_first_index.append(len(plan))
        for k, scene in enumerate(concept["scenes"]):
            plan.append((chapter_images[ci - 1][k], scene["camera_movement"],
                         chapter["scene_narrations"][k], f"c{ci}_s{k + 1:02d}"))
    plan.append((hero, "zoom_out", script.get("outro_narration", ""), "outro"))

    scenes: list[Scene] = []
    lengths: list[float] = []
    word_timings: list[list[dict]] = []
    for i, (image, motion, text, name) in enumerate(plan):
        path, seconds, boundaries = _narrate(
            text, audio_dir / f"{name}.mp3", voice, rate
        )
        body = max(LONG_MIN_SCENE_SECONDS, seconds + 0.5) if path else LONG_MIN_SCENE_SECONDS
        body += 1.2 if i == len(plan) - 1 else spec.transition
        scenes.append(Scene(image, motion, body, path, narration_offset=0.3))
        lengths.append(seconds)
        word_timings.append(boundaries)

    duration = total_duration(scenes, spec)
    starts = scene_starts(scenes, spec)

    # 4. Music, sfx, captions with chapter titles
    music = build_music(duration, audio_dir / "music.wav", seed=rng.randint(0, 10**9))
    sfx = build_sfx(duration, [max(starts[i] - 0.3, 0) for i in chapter_first_index] + [max(starts[-1] - 0.3, 0)],
                    [starts[chapter_first_index[-1]]], audio_dir / "sfx.wav")

    chapter_titles = [
        (starts[idx], 2.8, f"{n}. {ch.get('chapter_title', '')}")
        for n, (idx, ch) in enumerate(zip(chapter_first_index, script["chapters"]), start=1)
    ]
    segments = [
        (starts[i] + sc.narration_offset, lengths[i], plan[i][2], word_timings[i])
        for i, sc in enumerate(scenes)
        if sc.narration and lengths[i] > 0
    ]
    captions = build_captions(
        segments, video_dir / "captions.ass", font=caption_font(),
        size=int(long_cfg.get("caption_font_size", 58)), layout="long", titles=chapter_titles,
    ) if production.get("captions", True) else None

    # 5. Render video + thumbnail
    print(f"  Rendering {duration / 60:.1f} min long video ({len(scenes)} scenes) ...")
    render_video(scenes, music, captions, work_dir, final_path, spec, sfx,
                 music_volume=float(cfg.get("music", {}).get("volume", 0.2)) * 0.8, seed=rng.randint(0, 10**9))
    shutil.rmtree(work_dir, ignore_errors=True)
    build_thumbnail(hero, script.get("thumbnail_text", ""), thumb_path)

    # 6. Metadata with YouTube chapters
    chapter_lines = ["0:00 " + ("పరిచయం | Intro" if cfg["content"].get("language_mode") == "telugu_bilingual" else "Intro")]
    for idx, ch in zip(chapter_first_index, script["chapters"]):
        label = ch.get("chapter_title", "")
        if ch.get("chapter_title_en"):
            label = f"{label} | {ch['chapter_title_en']}"
        chapter_lines.append(f"{_ts_label(starts[idx])} {_clean_text(label)}")
    chapter_lines.append(f"{_ts_label(starts[-1])} " + ("ముగింపు | Outro" if cfg["content"].get("language_mode") == "telugu_bilingual" else "Outro"))

    footer = cfg.get("youtube", {}).get("description_footer", "").strip()
    description = "\n\n".join(p for p in [
        _clean_text(script.get("description", "")),
        "Chapters:\n" + "\n".join(chapter_lines),
        " ".join(long_cfg.get("hashtags", [])),
        footer,
    ] if p)[:4900]

    metadata = {
        "title": _clean_text(script["youtube_title"])[:100],
        "description": description,
        "tags": _clean_tags(script.get("tags", [])),
        "category_id": str(long_cfg.get("category_id", "24")),
    }
    (video_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    return {"video_path": str(final_path), "thumbnail_path": str(thumb_path),
            "metadata": metadata, "duration": round(duration, 1)}
