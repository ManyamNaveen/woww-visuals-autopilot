"""YouTube OAuth (installed-app flow). The token is cached in secrets/."""

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from woww_autopilot.config import env_path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def client_secrets_path():
    return env_path("YOUTUBE_CLIENT_SECRETS_FILE", "secrets/client_secret.json")


def token_path():
    return env_path("YOUTUBE_TOKEN_FILE", "secrets/youtube_token.json")


def _save(creds: Credentials) -> None:
    path = token_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(creds.to_json(), encoding="utf-8")


def get_credentials(interactive: bool = False) -> Credentials:
    path = token_path()
    creds = None

    if path.exists():
        creds = Credentials.from_authorized_user_file(str(path), SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save(creds)
            return creds
        except RefreshError as error:
            if not interactive:
                raise RuntimeError(
                    "YouTube token expired or was revoked. Run: python -m woww_autopilot auth"
                ) from error

    if not interactive:
        raise RuntimeError("Not authorised with YouTube yet. Run: python -m woww_autopilot auth")

    secrets = client_secrets_path()
    if not secrets.exists():
        raise RuntimeError(
            f"OAuth client file not found at {secrets}. Download the Desktop OAuth "
            "client JSON from Google Cloud Console and save it there."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES)
    creds = flow.run_local_server(
        port=0,
        prompt="consent",
        access_type="offline",
        open_browser=True,
        authorization_prompt_message="Opening browser for YouTube sign-in: {url}",
    )
    _save(creds)
    return creds


def youtube_service(interactive: bool = False):
    return build("youtube", "v3", credentials=get_credentials(interactive), cache_discovery=False)


def my_channel(service=None) -> dict:
    service = service or youtube_service()
    response = service.channels().list(part="snippet,statistics", mine=True).execute()
    items = response.get("items") or []
    if not items:
        raise RuntimeError("The authorised Google account has no YouTube channel.")
    item = items[0]
    return {
        "id": item["id"],
        "title": item["snippet"]["title"],
        "handle": item["snippet"].get("customUrl", ""),
        "subscribers": item.get("statistics", {}).get("subscriberCount"),
        "videos": item.get("statistics", {}).get("videoCount"),
    }
