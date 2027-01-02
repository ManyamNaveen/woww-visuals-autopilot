import json
import os
import random
import traceback
from datetime import date, datetime
from pathlib import Path

import typer
from rich import print
from rich.table import Table

from woww_autopilot.config import ROOT, setting_path, settings

app = typer.Typer(
    help="WOWW VISUALS Shorts automation",
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
)


@app.callback()
def main():
    """WOWW VISUALS automation commands."""
    os.chdir(ROOT)


# ----------------------------------------------------------------------------- doctor

@app.command(name="doctor", rich_help_panel="Environment")
def doctor():
    """Check prerequisites, keys (without showing them) and YouTube auth."""
    from woww_autopilot.ffmpeg_tools import find_binary, has_filter
    from woww_autopilot.youtube.auth import client_secrets_path, token_path

    cfg = settings()
    ok = True
    table = Table(title="WOWW VISUALS Autopilot — Environment Check")
    table.add_column("Check")
    table.add_column("Status")

    def row(name, good, text_ok, text_bad, required=True):
        nonlocal ok
        if not good and required:
            ok = False
        colour = "green" if good else ("red" if required else "yellow")
        table.add_row(name, f"[{colour}]{text_ok if good else text_bad}[/{colour}]")

    ffmpeg = find_binary("ffmpeg")
    row("FFmpeg", bool(ffmpeg), ffmpeg or "", "Not found (winget install Gyan.FFmpeg)")
    if ffmpeg:
        row("FFmpeg subtitles (libass)", has_filter("subtitles"), "Available", "Missing - captions disabled", required=False)
        row("FFmpeg zoompan/xfade", has_filter("zoompan") and has_filter("xfade"), "Available", "Missing")

    for key in ("AI_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"):
        value = os.getenv(key, "")
        good = bool(value) and not value.startswith("test-")
        row(key, good, "Set", "Missing or placeholder")

    try:
        import edge_tts  # noqa: F401
        row("Voiceover (edge-tts)", True, "Installed", "")
    except ImportError:
        row("Voiceover (edge-tts)", False, "", "pip install edge-tts", required=False)

    row("YouTube OAuth client", client_secrets_path().exists(), str(client_secrets_path().relative_to(ROOT)), f"Missing: {client_secrets_path()}")
    row("YouTube token", token_path().exists(), "Present", "Not authorised yet (run: auth)")

    slots = ", ".join(f"{s['time']}" for s in cfg["schedule"]["slots"])
    table.add_row("Daily slots", f"{slots} ({cfg['channel']['timezone']})")
    table.add_row("Publishing mode", cfg["production"]["publishing_mode"])
    table.add_row("Channel", cfg["channel"]["handle"])
    print(table)

    if not ok:
        print("\n[red]Some required checks failed.[/red]")
        raise typer.Exit(code=1)
    print("\n[green]Environment check passed.[/green]")


# ----------------------------------------------------------------------------- content

@app.command(name="generate", rich_help_panel="Content")
def generate(count: int = typer.Option(3, help="Number of concepts")):
    """Generate and save original YouTube Shorts concepts (no rendering)."""
    from woww_autopilot.ai.concept_generator import generate_concepts
    from woww_autopilot.output_manager import save_concepts
    from woww_autopilot.scheduler import recent_titles

    print("\n[bold cyan]Generating WOWW VISUALS concepts...[/bold cyan]")
    try:
        concepts = generate_concepts(count, avoid_titles=recent_titles())
        file_path = save_concepts(concepts)
    except Exception as error:
        print(f"\n[red]Concept generation failed: {error}[/red]")
        raise typer.Exit(code=1)

    print(f"\n[green]Generated {len(concepts)} concepts → {file_path}[/green]")
    for index, concept in enumerate(concepts, start=1):
        print(f"{index}. [bold yellow]{concept['youtube_title']}[/bold yellow]  [dim]({concept.get('theme', '')})[/dim]")


@app.command(name="make", rich_help_panel="Content")
def make(
    count: int = typer.Option(1, help="Number of Shorts to produce"),
    concept_file: Path = typer.Option(None, help="Reuse a concepts JSON instead of calling Gemini"),
):
    """Produce finished Shorts locally (no upload) into outputs/test/."""
    from woww_autopilot.ai.concept_generator import generate_daily_concepts
    from woww_autopilot.pipeline import produce_short, slugify
    from woww_autopilot.scheduler import recent_ideas, recent_titles

    if concept_file:
        data = json.loads(concept_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("concepts") or [data]   # a concepts file, or a single concept.json
        concepts = data[:count]
    else:
        print("[cyan]Generating concepts with Gemini...[/cyan]")
        concepts = generate_daily_concepts(count, avoid_titles=recent_titles(), avoid_ideas=recent_ideas())

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    for index, concept in enumerate(concepts, start=1):
        folder = setting_path("output_dir") / "test" / f"{stamp}_{index:02d}_{slugify(concept['youtube_title'])}"
        print(f"\n[bold]{index}/{len(concepts)} {concept['youtube_title']}[/bold]")
        result = produce_short(concept, folder, seed=random.randint(0, 10**9))
        print(f"[green]✔ {result['video_path']}[/green] ({result.get('duration', '?')}s)")


# ----------------------------------------------------------------------------- youtube

@app.command(name="auth", rich_help_panel="YouTube")
def auth():
    """Sign in to YouTube (opens a browser once) and verify the channel."""
    from woww_autopilot.youtube.auth import get_credentials, my_channel, youtube_service

    get_credentials(interactive=True)
    channel = my_channel(youtube_service())
    print(f"[green]Authorised:[/green] {channel['title']} ({channel['handle']}) id={channel['id']}")
    expected = settings()["channel"]["handle"].lower()
    if channel["handle"].lower() != expected:
        print(
            f"[yellow]Warning: expected {expected} but got {channel['handle']}. "
            "Re-run auth and pick the correct channel/brand account.[/yellow]"
        )


@app.command(name="channel", rich_help_panel="YouTube")
def channel():
    """Show the authorised channel."""
    from woww_autopilot.youtube.auth import my_channel

    print(my_channel())


def _upload_folder(folder: Path, privacy: str, publish_at: datetime | None, video_name: str = "short.mp4") -> dict:
    from woww_autopilot.youtube.uploader import upload_video

    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    yt = settings().get("youtube", {})
    return upload_video(
        folder / video_name,
        title=metadata["title"],
        description=metadata["description"],
        tags=metadata["tags"],
        category_id=metadata.get("category_id", "24"),
        privacy=privacy,
        publish_at=publish_at,
        language=settings()["channel"].get("language", "en"),
        synthetic_media=yt.get("contains_synthetic_media", True),
        notify_subscribers=yt.get("notify_subscribers", True),
    )


@app.command(name="upload", rich_help_panel="YouTube")
def upload(
    folder: Path = typer.Argument(..., help="A produced video folder (contains short.mp4 + metadata.json)"),
    privacy: str = typer.Option("private", help="private | unlisted | public"),
    publish_at: str = typer.Option(None, help="ISO time to auto-publish, e.g. 2026-11-28T19:00+05:30"),
):
    """Upload one produced Short."""
    when = datetime.fromisoformat(publish_at) if publish_at else None
    result = _upload_folder(folder, privacy, when)
    print(f"[green]Uploaded:[/green] {result}")


@app.command(name="test-upload", rich_help_panel="YouTube")
def test_upload(
    folder: Path = typer.Option(None, help="Existing produced folder; if omitted, a new Short is made"),
    privacy: str = typer.Option("private", help="Visibility for the test video"),
):
    """End-to-end test: make one Short (or reuse one) and upload it as PRIVATE."""
    from woww_autopilot.youtube.auth import my_channel
    from woww_autopilot.youtube.uploader import video_status

    channel_info = my_channel()
    print(f"Uploading to: [bold]{channel_info['title']}[/bold] ({channel_info['handle']})")

    if folder is None:
        test_dir = setting_path("output_dir") / "test"
        existing = sorted(test_dir.glob("*/short.mp4")) if test_dir.exists() else []
        if existing:
            folder = existing[-1].parent
            print(f"Reusing latest test video: {folder.name}")
        else:
            make(count=1, concept_file=None)
            folder = sorted(test_dir.glob("*/short.mp4"))[-1].parent

    result = _upload_folder(folder, privacy, None)
    print(f"[green]✔ Uploaded[/green] {result['url']}  privacy={result['privacy']} status={result['upload_status']}")
    print(video_status(result["video_id"]))


# ----------------------------------------------------------------------------- daily

@app.command(name="slots", rich_help_panel="Automation")
def slots(day: str = typer.Option(None, "--date", help="YYYY-MM-DD (default: today)")):
    """Show the publishing slots for a day."""
    from woww_autopilot.scheduler import plan_publish_times, slots_for, today

    target = date.fromisoformat(day) if day else today()
    slot_list = slots_for(target)
    planned = plan_publish_times([s["time"] for s in slot_list])
    table = Table(title=f"Slots for {target}")
    table.add_column("#")
    table.add_column("Label")
    table.add_column("Slot")
    table.add_column("Would publish at")
    for i, (slot, when) in enumerate(zip(slot_list, planned), start=1):
        table.add_row(str(i), slot["label"], slot["time"].strftime("%H:%M %Z"), when.strftime("%Y-%m-%d %H:%M %Z"))
    print(table)


@app.command(name="daily", rich_help_panel="Automation")
def daily(
    day: str = typer.Option(None, "--date", help="YYYY-MM-DD (default: today in channel timezone)"),
    no_upload: bool = typer.Option(False, "--no-upload", help="Produce videos but skip uploading"),
):
    """Full daily run: concepts → 5 Shorts → upload & schedule at the best slots. Safe to re-run."""
    from woww_autopilot.ai.concept_generator import (
        format_by_id, generate_concepts, generate_daily_concepts, pick_themes,
    )
    from woww_autopilot.pipeline import produce_short, slugify
    from woww_autopilot.scheduler import (
        add_history, channel_tz, cleanup_old_runs, day_dir, load_state,
        plan_publish_times, recent_ideas, recent_titles, save_state, slots_for, today,
    )
    from woww_autopilot.youtube.uploader import QuotaExceededError

    cfg = settings()
    mode = cfg["production"]["publishing_mode"]
    target = date.fromisoformat(day) if day else today()
    slot_list = slots_for(target)
    state = load_state(target)

    print(f"[bold cyan]{cfg['channel'].get('name', 'Shorts')} daily run — {target} — mode={mode}[/bold cyan]")

    if not no_upload:
        from woww_autopilot.youtube.auth import my_channel
        info = my_channel()
        print(f"Channel: {info['title']} ({info['handle']})")

    # 1. Concepts (generated once per day, reused on re-runs)
    if len(state["slots"]) < len(slot_list):
        from woww_autopilot.ai.concept_generator import generate_series_concepts
        from woww_autopilot import series

        needed = len(slot_list) - len(state["slots"])
        planned_series = sum(1 for s in state["slots"] if s["concept"].get("series"))
        n_series = max(min(series.per_day() - planned_series, needed), 0)
        n_single = needed - n_series
        print(f"Generating {n_single} stories + {n_series} series parts...")
        concepts = generate_daily_concepts(n_single, avoid_titles=recent_titles(), avoid_ideas=recent_ideas(),
                                           day=target) if n_single else []
        if n_series:
            # Series parts go last = evening / night prime-time slots.
            concepts += generate_series_concepts(series.next_episodes(n_series))
        for concept in concepts:
            state["slots"].append({"status": "planned", "concept": concept, "attempts": 0})
        save_state(target, state)

    quota_hit = False
    failures = 0

    # 1b. Free Kaggle GPU: animate every scene of every Short still to be made, in one notebook run.
    production_cfg = cfg["production"]
    if production_cfg.get("visual_mode") == "video" and production_cfg.get("video_provider") == "kaggle":
        from woww_autopilot.pipeline import kaggle_video_batch

        pending = []
        for index, (slot, entry) in enumerate(zip(slot_list, state["slots"]), start=1):
            if entry["status"] in ("uploaded", "rendered") or entry["concept"].get("kind") == "explainer":
                continue   # explainers are animated stills + overlays: no AI video clips needed
            folder = day_dir(target) / f"{index:02d}_{slugify(entry['concept']['youtube_title'])}"
            pending.append((entry["concept"], folder))
        # A backup run with nothing left to make keeps the first run's Kaggle result in the state.
        if pending:
            try:
                state["kaggle"] = kaggle_video_batch(pending)   # kept in data/runs/ for troubleshooting
                print(f"Kaggle video: {state['kaggle']}")
                save_state(target, state)
            except Exception as error:  # never block the daily posts
                print(f"[yellow]Kaggle video batch failed: {error}[/yellow]")
                state["kaggle"] = {"error": str(error)[:300]}

    # Produce series parts first: they get the scarce free AI video clips (slot times don't change).
    order = sorted(enumerate(zip(slot_list, state["slots"]), start=1),
                   key=lambda item: 0 if item[1][1]["concept"].get("series") else 1)
    for index, (slot, entry) in order:
        entry["slot_time"] = slot["time"].isoformat()
        entry["label"] = slot["label"]
        if entry["status"] == "uploaded":
            print(f"[dim]Slot {index} already uploaded: {entry.get('url')}[/dim]")
            continue

        title = entry["concept"]["youtube_title"]
        print(f"\n[bold]Slot {index} ({slot['label']} {slot['time']:%H:%M}) — {title}[/bold]")

        # 2. Produce (one retry with a fresh concept if production keeps failing)
        if entry["status"] == "rendered" and not Path(entry.get("video_path", "")).exists():
            entry["status"] = "planned"  # rendered on another machine; render again here
        if entry["status"] != "rendered":
            try:
                folder = day_dir(target) / f"{index:02d}_{slugify(title)}"
                entry["folder"] = str(folder)
                result = produce_short(entry["concept"], folder, seed=random.randint(0, 10**9))
                entry.update(status="rendered", video_path=result["video_path"], duration=result.get("duration"),
                             thumbnail_path=result.get("thumbnail_path"),
                             video_clips=f"{result.get('video_clips', '?')}/{result.get('scenes', '?')}")
                print(f"  Real AI video clips: {entry['video_clips']}")
                entry.pop("error", None)
            except Exception as error:
                entry["attempts"] = entry.get("attempts", 0) + 1
                entry["status"] = "failed"
                entry["error"] = str(error)
                print(f"[red]Production failed: {error}[/red]")
                traceback.print_exc()
                if entry["concept"].get("series"):
                    entry["status"] = "planned"  # keep story order: retry the same part next run
                    print("[yellow]Series part kept; it will be retried on the next run.[/yellow]")
                elif entry["attempts"] < 2:
                    try:
                        fmt = format_by_id(entry["concept"].get("format"))
                        entry["concept"] = generate_concepts(1, themes=pick_themes(1, fmt), avoid_titles=recent_titles(),
                                                             fmt=fmt, avoid_ideas=recent_ideas())[0]
                        entry["status"] = "planned"
                        print("[yellow]Replaced the concept; it will be retried on the next run.[/yellow]")
                    except Exception as concept_error:
                        print(f"[red]Could not replace concept: {concept_error}[/red]")
                failures += 1
                save_state(target, state)
                continue
            save_state(target, state)

        if no_upload or quota_hit:
            continue

        # 3. Upload
        planned = plan_publish_times([s["time"] for s in slot_list])
        publish_at = None
        privacy = "private"
        if mode == "scheduled":
            publish_at = planned[index - 1]
        elif mode == "public":
            privacy = "public"

        try:
            result = _upload_folder(Path(entry["folder"]), privacy, publish_at)
            entry.update(
                status="uploaded",
                video_id=result["video_id"],
                url=result["url"],
                publish_at=publish_at.isoformat() if publish_at else None,
                uploaded_at=datetime.now(channel_tz()).isoformat(),
            )
            add_history(title, result["video_id"], target)
            from woww_autopilot.series import record_published
            record_published(entry["concept"], result["video_id"])
            when = f"publishes {publish_at:%Y-%m-%d %H:%M %Z}" if publish_at else privacy
            print(f"[green]✔ Uploaded {result['url']} ({when})[/green]")
        except QuotaExceededError as error:
            quota_hit = True
            failures += 1
            entry["error"] = str(error)
            print(f"[red]{error}[/red]")
        except Exception as error:
            failures += 1
            entry["error"] = str(error)
            print(f"[red]Upload failed: {error}[/red]")
        save_state(target, state)

    # 3b. Custom thumbnails for the Shorts (YouTube accepts them once processing has finished)
    if not no_upload and settings()["production"].get("set_short_thumbnails", True):
        from woww_autopilot.youtube.uploader import set_thumbnail, wait_until_processed
        for entry in state["slots"]:
            thumb = entry.get("thumbnail_path")
            if entry.get("status") != "uploaded" or entry.get("thumbnail_set") or not thumb or not Path(thumb).exists():
                continue
            try:
                print(f"Setting thumbnail for {entry.get('url')} ...")
                if not wait_until_processed(entry["video_id"], timeout=900):
                    print("[yellow]  Still processing; thumbnail skipped.[/yellow]")
                    continue
                set_thumbnail(entry["video_id"], Path(thumb))
                entry["thumbnail_set"] = True
                print("[green]  ✔ Thumbnail set[/green]")
            except Exception as error:
                print(f"[yellow]  Thumbnail not set: {error}[/yellow]")
            save_state(target, state)

    # 4. Daily long video (after the Shorts, so it can never block them)
    if cfg.get("long_video", {}).get("enabled", False):
        failures += _run_long_video(target, state, upload=not (no_upload or quota_hit), mode=mode)

    removed = cleanup_old_runs(int(cfg["production"].get("keep_media_days", 7)))
    if removed:
        print(f"[dim]Cleaned media from {len(removed)} old video folders.[/dim]")

    table = Table(title=f"Summary {target}")
    for column in ("#", "Slot", "Status", "Title", "URL"):
        table.add_column(column)
    for index, entry in enumerate(state["slots"], start=1):
        table.add_row(
            str(index), entry.get("slot_time", "")[11:16], entry["status"],
            entry["concept"]["youtube_title"][:40], entry.get("url", entry.get("error", ""))[:60],
        )
    if "long" in state:
        long_entry = state["long"]
        table.add_row("L", cfg["long_video"].get("publish_time", ""), long_entry.get("status", ""),
                      long_entry.get("title", "")[:40], long_entry.get("url", long_entry.get("error", ""))[:60])
    print(table)

    if failures:
        raise typer.Exit(code=1)


# ----------------------------------------------------------------------------- long video

def _long_publish_time(target: date) -> datetime:
    from datetime import time as dtime

    from woww_autopilot.scheduler import channel_tz, plan_publish_times

    hour, minute = (int(p) for p in str(settings()["long_video"].get("publish_time", "18:00")).split(":"))
    slot = datetime.combine(target, dtime(hour, minute), tzinfo=channel_tz())
    return plan_publish_times([slot])[0]


def _run_long_video(target: date, state: dict, upload: bool, mode: str) -> int:
    """Produce (and optionally upload) the day's long video. Returns the number of failures (0/1)."""
    from woww_autopilot.pipeline import produce_long_video
    from woww_autopilot.scheduler import channel_tz, day_dir, save_state
    from woww_autopilot.youtube.uploader import QuotaExceededError, set_thumbnail

    entry = state.setdefault("long", {"status": "planned"})
    if entry.get("status") == "uploaded":
        print(f"[dim]Long video already uploaded: {entry.get('url')}[/dim]")
        return 0

    items = [
        (slot["concept"], Path(slot["folder"]) if slot.get("folder") else None)
        for slot in state["slots"] if slot["status"] in ("rendered", "uploaded")
    ]
    if len(items) < 3:
        print("[yellow]Long video skipped: fewer than 3 Shorts were produced today.[/yellow]")
        return 0

    print("\n[bold]Long video[/bold]")
    folder = day_dir(target) / "long_video"
    try:
        if entry.get("status") != "rendered" or not Path(entry.get("video_path", "")).exists():
            result = produce_long_video(items, folder, seed=random.randint(0, 10**9))
            entry.update(status="rendered", folder=str(folder), video_path=result["video_path"],
                         thumbnail_path=result["thumbnail_path"], title=result["metadata"]["title"],
                         duration=result.get("duration"))
            entry.pop("error", None)
            save_state(target, state)
            print(f"[green]✔ Long video rendered ({entry.get('duration')}s): {entry['title']}[/green]")
    except Exception as error:
        entry.update(status="failed", error=str(error))
        save_state(target, state)
        print(f"[red]Long video production failed: {error}[/red]")
        traceback.print_exc()
        return 1

    if not upload:
        return 0

    publish_at = _long_publish_time(target) if mode == "scheduled" else None
    privacy = "public" if mode == "public" else "private"
    try:
        result = _upload_folder(folder, privacy, publish_at, video_name="long.mp4")
        entry.update(status="uploaded", video_id=result["video_id"],
                     url=f"https://youtu.be/{result['video_id']}",
                     publish_at=publish_at.isoformat() if publish_at else None,
                     uploaded_at=datetime.now(channel_tz()).isoformat())
        save_state(target, state)
        print(f"[green]✔ Long video uploaded {entry['url']}[/green]")
    except QuotaExceededError as error:
        entry["error"] = str(error)
        save_state(target, state)
        print(f"[red]{error}[/red]")
        return 1
    except Exception as error:
        entry["error"] = str(error)
        save_state(target, state)
        print(f"[red]Long video upload failed: {error}[/red]")
        return 1

    try:
        set_thumbnail(entry["video_id"], Path(entry["thumbnail_path"]))
        entry["thumbnail_set"] = True
        print("[green]✔ Custom thumbnail set[/green]")
    except Exception as error:
        entry["thumbnail_set"] = False
        entry["error"] = f"thumbnail: {error}"
        print(f"[yellow]Thumbnail not set (video is fine): {error}[/yellow]")
    save_state(target, state)
    return 0


@app.command(name="make-long", rich_help_panel="Content")
def make_long(day: str = typer.Option(None, "--date", help="Day whose Shorts/concepts to use (YYYY-MM-DD)")):
    """Build the long video + thumbnail for a day locally (no upload)."""
    from woww_autopilot.scheduler import load_state, today

    target = date.fromisoformat(day) if day else today()
    state = load_state(target)
    if not state["slots"]:
        print(f"[red]No Shorts state for {target}. Run: daily --date {target} --no-upload[/red]")
        raise typer.Exit(code=1)
    state.pop("long", None) if state.get("long", {}).get("status") == "failed" else None
    failures = _run_long_video(target, state, upload=False, mode="private_review")
    if failures:
        raise typer.Exit(code=1)
    print(f"Video: {state['long']['video_path']}\nThumbnail: {state['long']['thumbnail_path']}")
