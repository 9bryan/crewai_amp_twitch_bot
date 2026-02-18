import asyncio
import logging
import os

from dotenv import load_dotenv
from twitchio.ext import commands

import db
import crew_client
import twitch_auth

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("bot")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
load_dotenv()

BOT_NICK = os.environ.get("BOT_NICK", "bot_nick").lower()
CHANNEL = os.environ.get("CHANNEL", "some_channel")
CONTEXT_SIZE = int(os.environ.get("CONTEXT_SIZE", "10"))
MAX_MSG_LEN = 500  # Twitch hard limit


# ---------------------------------------------------------------------------
# Bot
# ---------------------------------------------------------------------------
class Bot(commands.Bot):
    def __init__(self, token: str):
        super().__init__(
            token=token,
            prefix="!",
            initial_channels=[CHANNEL],
        )
        self._pending_crews: set[asyncio.Task] = set()

    async def event_ready(self):
        log.info("Logged in as %s (id=%s) in #%s", self.nick, self.user_id, CHANNEL)
        db.init_db()
        log.info("Database initialised")

    async def event_message(self, message):
        if message.echo:
            return

        author = message.author.name
        content = message.content
        channel = message.channel.name

        log.info("#%s %s: %s", channel, author, content)

        # 1. Store every message
        db.store_message(channel, author, content)

        # 2. If we're mentioned, kick off crew in background
        if BOT_NICK in content.lower():
            log.info("Mentioned by %s - launching crew", author)
            task = asyncio.create_task(self._handle_mention(message))
            self._pending_crews.add(task)
            task.add_done_callback(self._pending_crews.discard)

        await self.handle_commands(message)

    async def _handle_mention(self, message):
        """Gather context, call the crew, and reply."""
        ctx = await self.get_context(message)

        # Build context string from recent messages
        recent = db.get_recent_messages(CONTEXT_SIZE)
        context_lines = [
            f"{m['author']}: {m['content']}" for m in recent
        ]
        context_str = "\n".join(context_lines)

        log.info("Sending %d messages as context to crew", len(recent))

        try:
            result = await crew_client.kickoff(context_str)
        except crew_client.CrewError:
            log.exception("Crew execution failed")
            await ctx.reply("Sorry, something went wrong with my brain.")
            return

        # Truncate to Twitch limit
        reply = result[:MAX_MSG_LEN] if len(result) > MAX_MSG_LEN else result
        log.info("Replying: %s", reply[:120])
        await ctx.reply(reply)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    token = loop.run_until_complete(twitch_auth.get_access_token())
    bot = Bot(token)
    bot.run()
