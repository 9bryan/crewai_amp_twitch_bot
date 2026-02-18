"""Twitch OAuth token management with automatic refresh.

Stores tokens in a JSON file so they survive container restarts.
On each call to ``get_access_token()``, the saved access token is validated
against Twitch.  If it has expired the refresh token is used to obtain a
new pair transparently.
"""

import json
import logging
import os
import pathlib

import aiohttp

log = logging.getLogger(__name__)

TWITCH_CLIENT_ID: str = os.environ.get("TWITCH_CLIENT_ID", "")
TWITCH_CLIENT_SECRET: str = os.environ.get("TWITCH_CLIENT_SECRET", "")

# Default lives next to the SQLite DB on the Docker volume.
_TOKEN_PATH = pathlib.Path(os.environ.get("TOKEN_FILE", "/data/twitch_tokens.json"))

VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"


def _load_tokens() -> dict:
    if _TOKEN_PATH.exists():
        return json.loads(_TOKEN_PATH.read_text())
    return {}


def _save_tokens(data: dict) -> None:
    _TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    _TOKEN_PATH.write_text(json.dumps(data, indent=2))


async def _validate(session: aiohttp.ClientSession, access_token: str) -> bool:
    """Return True if *access_token* is still valid."""
    headers = {"Authorization": f"OAuth {access_token}"}
    async with session.get(VALIDATE_URL, headers=headers) as resp:
        if resp.status == 200:
            return True
        log.info("Token validation returned %s", resp.status)
        return False


async def _refresh(session: aiohttp.ClientSession, refresh_token: str) -> dict:
    """Use *refresh_token* to obtain a fresh access + refresh token pair."""
    payload = {
        "client_id": TWITCH_CLIENT_ID,
        "client_secret": TWITCH_CLIENT_SECRET,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with session.post(TOKEN_URL, data=payload) as resp:
        resp.raise_for_status()
        data = await resp.json()
    return {
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
    }


async def get_access_token() -> str:
    """Return a valid Twitch access token, refreshing if necessary.

    Raises ``RuntimeError`` when no usable credentials are available.
    """
    tokens = _load_tokens()
    access_token = tokens.get("access_token", "")
    refresh_token = tokens.get("refresh_token", "")

    if not access_token and not refresh_token:
        raise RuntimeError(
            "No Twitch tokens found. Run setup_twitch_auth.py first "
            "to perform the initial OAuth flow."
        )

    async with aiohttp.ClientSession() as session:
        if access_token and await _validate(session, access_token):
            log.info("Twitch access token is valid")
            return access_token

        if not refresh_token:
            raise RuntimeError(
                "Access token expired and no refresh token available. "
                "Run setup_twitch_auth.py again."
            )

        log.info("Access token expired — refreshing")
        new_tokens = await _refresh(session, refresh_token)
        _save_tokens(new_tokens)
        log.info("Tokens refreshed and saved")
        return new_tokens["access_token"]
