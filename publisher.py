"""
Publishes approved posts to the target Telegram channel via Bot API.
"""

import logging
from typing import Optional

import httpx

from config import BOT_TOKEN, CHANNEL_ID

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"
REQUEST_TIMEOUT = 15
MAX_RETRIES = 3


async def publish_post(text: str) -> Optional[int]:
    """
    Publishes text to the target channel.

    Returns telegram_message_id on success, or None on error.
    """
    url = f"{TELEGRAM_API_BASE}/sendMessage"
    payload = {
        "chat_id": CHANNEL_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()

                if data.get("ok"):
                    msg_id = data["result"]["message_id"]
                    logger.info("Published to channel, message_id=%d", msg_id)
                    return msg_id
                else:
                    logger.error("Telegram returned ok=false: %s", data)
                    return None

            except httpx.HTTPStatusError as e:
                logger.warning(
                    "HTTP %d during publish (attempt %d/%d)",
                    e.response.status_code, attempt, MAX_RETRIES,
                )
                if e.response.status_code < 500:
                    # 4xx — no point retrying
                    return None

            except httpx.RequestError as e:
                logger.warning("Network error during publish (attempt %d/%d): %s", attempt, MAX_RETRIES, e)

    logger.error("Failed to publish after %d attempts", MAX_RETRIES)
    return None
