#!/usr/bin/env python3
"""One-time helper to obtain Twitch OAuth tokens via the Authorization Code flow.

Run this locally (not inside Docker) to authorize your bot account:

    pip install aiohttp python-dotenv
    python setup_twitch_auth.py

It will:
1. Open your browser to the Twitch authorization page.
2. Start a tiny local HTTP server to capture the redirect.
3. Exchange the auth code for access + refresh tokens.
4. Save them to a JSON file that the bot reads on startup.

You only need to do this once.  After that the bot refreshes tokens
automatically.
"""

import asyncio
import json
import os
import pathlib
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import aiohttp
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ.get("TWITCH_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("TWITCH_CLIENT_SECRET", "")
TOKEN_FILE = pathlib.Path(os.environ.get("TOKEN_FILE", "./twitch_tokens.json"))

REDIRECT_URI = "http://localhost:3000"
SCOPES = "chat:read chat:edit"

TOKEN_URL = "https://id.twitch.tv/oauth2/token"

# Will be set by the callback handler.
_auth_code = None


class _CallbackHandler(BaseHTTPRequestHandler):
    """Handles the OAuth redirect from Twitch."""

    def do_GET(self):  # noqa: N802
        global _auth_code
        qs = parse_qs(urlparse(self.path).query)
        _auth_code = qs.get("code", [None])[0]

        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if _auth_code:
            self.wfile.write(
                b"<h1>Success!</h1><p>You can close this tab and return to the terminal.</p>"
            )
        else:
            error = qs.get("error", ["unknown"])[0]
            self.wfile.write(
                f"<h1>Error</h1><p>{error}</p>".encode()
            )

    def log_message(self, format, *args):
        pass  # silence request logs


async def _exchange_code(code: str) -> dict:
    payload = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(TOKEN_URL, data=payload) as resp:
            resp.raise_for_status()
            data = await resp.json()
    return {
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
    }


def main():
    if not CLIENT_ID or not CLIENT_SECRET:
        print("Error: TWITCH_CLIENT_ID and TWITCH_CLIENT_SECRET must be set in .env")
        sys.exit(1)

    auth_url = (
        f"https://id.twitch.tv/oauth2/authorize"
        f"?client_id={CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}"
        f"&response_type=code"
        f"&scope={SCOPES.replace(' ', '+')}"
    )

    # Start local server before opening browser
    server = HTTPServer(("localhost", 3000), _CallbackHandler)

    print("Opening browser for Twitch authorization...")
    print(f"If it doesn't open automatically, visit:\n  {auth_url}\n")
    webbrowser.open(auth_url)

    # Handle a single request (the redirect)
    server.handle_request()
    server.server_close()

    if not _auth_code:
        print("Error: Did not receive an authorization code.")
        sys.exit(1)

    print("Exchanging code for tokens...")
    tokens = asyncio.run(_exchange_code(_auth_code))

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(tokens, indent=2))
    print(f"Tokens saved to {TOKEN_FILE}")

    # If running from the project root, also copy into the Docker volume path
    docker_path = pathlib.Path("/data/twitch_tokens.json")
    if docker_path.parent.exists():
        docker_path.write_text(json.dumps(tokens, indent=2))
        print(f"Also saved to {docker_path}")

    print("\nDone! You can now start the bot with: docker compose up -d")


if __name__ == "__main__":
    main()
