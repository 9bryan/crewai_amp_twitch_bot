import asyncio
import logging
import os

import aiohttp

log = logging.getLogger(__name__)

CREW_BASE_URL = os.environ.get("CREW_BASE_URL", "")
CREW_TOKEN = os.environ.get("CREW_TOKEN", "")
CREW_INPUT_VAR = os.environ.get("CREW_INPUT_VAR", "twitch_input")
CREW_POLL_INTERVAL = int(os.environ.get("CREW_POLL_INTERVAL", "3"))
CREW_POLL_TIMEOUT = int(os.environ.get("CREW_POLL_TIMEOUT", "120"))


class CrewError(Exception):
    """Raised when the crew execution fails or times out."""


async def kickoff(input_text: str) -> str:
    """Kick off a CrewAI crew and poll until it finishes.

    Returns the final result string.
    Raises CrewError on failure or timeout.
    """
    if not CREW_BASE_URL or not CREW_TOKEN:
        raise CrewError("CREW_BASE_URL and CREW_TOKEN must be set")

    headers = {
        "Authorization": f"Bearer {CREW_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "inputs": {CREW_INPUT_VAR: input_text},
    }

    async with aiohttp.ClientSession(headers=headers) as session:
        # --- kickoff ---
        async with session.post(
            f"{CREW_BASE_URL}/kickoff", json=payload
        ) as resp:
            resp.raise_for_status()
            data = await resp.json()

        kickoff_id = data.get("kickoff_id")
        if not kickoff_id:
            raise CrewError(f"No kickoff_id in response: {data}")

        log.info("Crew kicked off: %s", kickoff_id)

        # --- poll ---
        elapsed = 0
        while elapsed < CREW_POLL_TIMEOUT:
            await asyncio.sleep(CREW_POLL_INTERVAL)
            elapsed += CREW_POLL_INTERVAL

            async with session.get(
                f"{CREW_BASE_URL}/status/{kickoff_id}"
            ) as status_resp:
                status_resp.raise_for_status()
                status_data = await status_resp.json()

            state = status_data.get("state")
            log.info("Crew %s state: %s", kickoff_id, state)

            if state == "SUCCESS":
                result = status_data.get("result", "")
                log.info("Crew finished: %s", result[:120])
                return str(result)

            if state in ("FAILED", "failed"):
                raise CrewError(
                    f"Crew failed: {status_data.get('result', status_data)}"
                )

        raise CrewError(
            f"Crew timed out after {CREW_POLL_TIMEOUT}s (last state: {state})"
        )
