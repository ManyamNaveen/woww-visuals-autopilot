"""Resumable YouTube uploads with optional scheduled publishing (publishAt)."""

import random
import socket
import time
from datetime import datetime, timezone
from pathlib import Path

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from woww_autopilot.youtube.auth import youtube_service

RETRYABLE_STATUS = {500, 502, 503, 504}


class QuotaExceededError(RuntimeError):
    pass


def _error_reason(error: HttpError) -> str:
    try:
        return error.error_details[0].get("reason", "") if error.error_details else ""
    except Exception:
        return ""


def upload_video(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    category_id: str = "24",
    privacy: str = "private",
    publish_at: datetime | None = None,
    language: str = "en",
    synthetic_media: bool = True,
    notify_subscribers: bool = True,
    max_retries: int = 6,
) -> dict:
    status = {
        "privacyStatus": privacy,
        "selfDeclaredMadeForKids": False,
        "embeddable": True,
        "license": "youtube",
        "containsSyntheticMedia": synthetic_media,
    }
    if publish_at is not None:
        # YouTube requires private status for scheduled videos.
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": category_id,
            "defaultLanguage": language,
            "defaultAudioLanguage": language,
        },
        "status": status,
    }

    service = youtube_service()
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = service.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
        notifySubscribers=notify_subscribers,
    )

    response = None
    attempt = 0
    while response is None:
        try:
            _, response = request.next_chunk()
        except HttpError as error:
            reason = _error_reason(error)
            if error.resp.status == 403 and reason in ("quotaExceeded", "uploadLimitExceeded"):
                raise QuotaExceededError(
                    f"YouTube quota/upload limit reached ({reason}). Try again after midnight Pacific Time."
                ) from error
            if error.resp.status not in RETRYABLE_STATUS or attempt >= max_retries:
                raise RuntimeError(f"YouTube upload failed ({error.resp.status} {reason}): {error}") from error
        except (ConnectionError, socket.timeout, TimeoutError, OSError) as error:
            if attempt >= max_retries:
                raise RuntimeError(f"YouTube upload failed after retries: {error}") from error
        else:
            continue
        attempt += 1
        time.sleep(min(2 ** attempt + random.random(), 64))

    video_id = response["id"]
    return {
        "video_id": video_id,
        "url": f"https://youtube.com/shorts/{video_id}",
        "privacy": response.get("status", {}).get("privacyStatus"),
        "publish_at": response.get("status", {}).get("publishAt"),
        "upload_status": response.get("status", {}).get("uploadStatus"),
    }


def video_status(video_id: str) -> dict:
    service = youtube_service()
    items = service.videos().list(part="status,snippet", id=video_id).execute().get("items") or []
    if not items:
        return {}
    item = items[0]
    return {"title": item["snippet"]["title"], **item["status"]}


def wait_until_processed(video_id: str, timeout: int = 900, poll: int = 20) -> bool:
    """YouTube applies a Short's custom thumbnail only after processing has finished."""
    service = youtube_service()
    deadline = time.time() + timeout
    while time.time() < deadline:
        items = service.videos().list(part="processingDetails,status", id=video_id).execute().get("items") or []
        if items:
            details = items[0].get("processingDetails", {})
            status = details.get("processingStatus")
            if status == "succeeded" or items[0].get("status", {}).get("uploadStatus") == "processed":
                return True
            if status in ("failed", "terminated"):
                return False
        time.sleep(poll)
    return False


def set_thumbnail(video_id: str, image_path: Path, max_retries: int = 3) -> None:
    """Upload a custom thumbnail (channel must be phone-verified). Costs 50 quota units."""
    service = youtube_service()
    for attempt in range(max_retries + 1):
        try:
            service.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(str(image_path), mimetype="image/jpeg"),
            ).execute()
            return
        except HttpError as error:
            if error.resp.status in RETRYABLE_STATUS and attempt < max_retries:
                time.sleep(2 ** (attempt + 1))
                continue
            raise RuntimeError(f"Thumbnail upload failed ({error.resp.status} {_error_reason(error)}): {error}") from error
