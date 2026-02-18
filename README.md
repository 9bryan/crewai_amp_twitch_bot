# CrewAI AMP Twitch Bot

A Twitch chat bot that records messages and uses [CrewAI Enterprise (AMP)](https://www.crewai.com/) to generate replies when mentioned.

## How it works

1. The bot joins a Twitch channel and silently records every message to a local SQLite database.
2. When someone mentions the bot by name, it grabs the most recent chat messages and sends them as context to a CrewAI crew deployed via AMP.
3. The crew processes the context and returns a response. The bot replies to the mentioning message with the result.

The crew itself is authored in CrewAI Studio -- this project only handles the Twitch side and the API integration.

## Setup

### 1. Create a Twitch Application

1. Go to the [Twitch Developer Console](https://dev.twitch.tv/console/apps) and log in with your **bot's** Twitch account (or your own account if the bot will chat as you).
2. Click **Register Your Application**.
3. Fill in:
   - **Name**: Whatever you like (e.g. "My CrewAI Bot")
   - **OAuth Redirect URLs**: `http://localhost:3000`
   - **Category**: Chat Bot
4. Click **Create**, then click **Manage** on the new app.
5. Copy the **Client ID** and generate a new **Client Secret**.

### 2. Create your `.env` file

```bash
cp .env.example .env
```

Then fill in the values:

| Variable | Description | Default |
|---|---|---|
| `TWITCH_CLIENT_ID` | Client ID from your Twitch app | *required* |
| `TWITCH_CLIENT_SECRET` | Client Secret from your Twitch app | *required* |
| `BOT_NICK` | Bot's Twitch username | *required* |
| `CHANNEL` | Twitch channel to join | *required* |
| `CREW_BASE_URL` | Your deployed crew's AMP URL (e.g. `https://your-crew.crewai.com`) | *required* |
| `CREW_TOKEN` | Bearer token for your AMP crew | *required* |
| `CREW_INPUT_VAR` | The input variable name your crew expects | `twitch_input` |
| `CREW_POLL_INTERVAL` | Seconds between status polls | `3` |
| `CREW_POLL_TIMEOUT` | Max seconds to wait for crew completion | `120` |
| `CONTEXT_SIZE` | Number of recent messages to send as context | `10` |
| `SQL_FILE` | Path to the SQLite database file | `/data/messages.db` |
| `TOKEN_FILE` | Path to the saved Twitch tokens JSON | `/data/twitch_tokens.json` |

### 3. Authorize the bot (one time)

Run the setup script from the project root:

```bash
pip install aiohttp python-dotenv
python setup_twitch_auth.py
```

This opens your browser to Twitch's authorization page. Log in with the **bot account** and approve the permissions. The script saves the resulting tokens to `twitch_tokens.json` in the project root.

You only need to do this once. The `docker-compose.yml` bind-mounts this file into the container, and the bot automatically refreshes the token on every startup.

### 4. Deploy with Docker Compose

```bash
docker compose up -d
```

This builds the image, mounts a persistent volume for the database and tokens, and starts the bot.

### 5. Running locally (without Docker)

```bash
cd app
pip install -r requirements.txt
TOKEN_FILE=./twitch_tokens.json python bot.py
```

When running locally, set `SQL_FILE` to a local path like `./messages.db`.

## CrewAI Studio integration

The bot sends a single input to your crew with the key defined by `CREW_INPUT_VAR` (default: `twitch_input`). The value is a newline-separated string of recent chat messages formatted as:

```
user1: hey everyone
user2: what's up
user3: @bot_nick tell us a joke
```

Design your crew in Studio to accept this input and return a response suitable for a Twitch chat message (500 character limit).

## Architecture

```
app/
├── bot.py            # TwitchIO bot - entry point
├── crew_client.py    # Async CrewAI AMP client (kickoff + poll)
├── db.py             # SQLite message storage
├── twitch_auth.py    # OAuth token management with auto-refresh
└── requirements.txt
setup_twitch_auth.py  # One-time OAuth setup script (run locally)
```

- **bot.py** -- Connects to Twitch via TwitchIO. Stores every message. On mention, spawns an async task to call the crew and reply.
- **crew_client.py** -- Handles the CrewAI AMP REST API lifecycle: kickoff, poll for status, return result. Fully async with `aiohttp`.
- **db.py** -- Thin SQLite wrapper. Stores messages with author, channel, content, and timestamp. Retrieves recent messages for context.
- **twitch_auth.py** -- Loads tokens from disk, validates the access token with Twitch on startup, and uses the refresh token to get a new one if it has expired. Tokens are persisted to a JSON file on the Docker volume.
- **setup_twitch_auth.py** -- One-time helper you run locally. Opens a browser for the Twitch OAuth Authorization Code flow, captures the redirect, exchanges the code for tokens, and saves them.
