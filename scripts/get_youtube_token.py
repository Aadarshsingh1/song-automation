"""One-time helper to generate a YouTube OAuth2 refresh token for `youtube.upload`.

Prerequisites:
1. Enable "YouTube Data API v3" in Google Cloud Console.
2. Configure OAuth consent screen and set Publishing Status to "In production"
   (prevents the 7-day refresh token expiration seen in "Testing" mode).
3. Create an OAuth Client ID of type "Desktop app" and save it as `client_secret.json`
   in the project root (gitignored).
4. Run: `python scripts/get_youtube_token.py`
"""
from __future__ import annotations

from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CLIENT_SECRET_PATH = Path(__file__).resolve().parent.parent / "client_secret.json"


def main() -> None:
    if not CLIENT_SECRET_PATH.exists():
        raise FileNotFoundError(
            f"Missing {CLIENT_SECRET_PATH}. Download your Desktop OAuth JSON from Google Cloud Console."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

    print("\n=== ADD THESE TO YOUR .env AND GITHUB SECRETS ===")
    print(f"YOUTUBE_CLIENT_ID={creds.client_id}")
    print(f"YOUTUBE_CLIENT_SECRET={creds.client_secret}")
    print(f"YOUTUBE_REFRESH_TOKEN={creds.refresh_token}")
    print("\nKeep these values private. Do NOT commit them to Git.")


if __name__ == "__main__":
    main()
