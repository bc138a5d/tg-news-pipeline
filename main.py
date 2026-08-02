"""
Entry point. Runs the Telethon parser and the Aiogram approval bot concurrently.

Usage:
    python main.py
"""

import asyncio
import logging
import os
import sys

from config import validate_config, LOG_PATH
from database import init_db
from parser import NewsParser
from bot import start_bot, send_to_admin
from database import get_conn


# ──────────────────────────────────────────────
# Logging
# ──────────────────────────────────────────────

def setup_logging() -> None:
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
    ]

    logging.basicConfig(
        level=logging.INFO,
        format=fmt,
        handlers=handlers,
    )

    # Silence verbose logs from third-party libraries
    logging.getLogger("telethon").setLevel(logging.WARNING)
    logging.getLogger("aiogram").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)


logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# Background task: send new queue items to admin
# ──────────────────────────────────────────────

async def queue_watcher_loop() -> None:
    """
    Every 10 seconds, checks for new pending posts
    and sends them to the admin via the bot.

    Uses a 'notified' flag to avoid double-sending.
    """
    # Add column at runtime if missing (lightweight migration)
    with get_conn() as conn:
        try:
            conn.execute("ALTER TABLE queue ADD COLUMN notified INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass  # column already exists

    logger.info("Queue watcher started")

    while True:
        try:
            with get_conn() as conn:
                rows = conn.execute(
                    "SELECT id FROM queue WHERE status = 'pending' AND notified = 0"
                ).fetchall()

            for row in rows:
                queue_id = row["id"]
                await send_to_admin(queue_id)
                with get_conn() as conn:
                    conn.execute(
                        "UPDATE queue SET notified = 1 WHERE id = ?", (queue_id,)
                    )

        except Exception as e:
            logger.error("Error in queue_watcher_loop: %s", e)

        await asyncio.sleep(10)


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

async def main() -> None:
    setup_logging()
    logger.info("═══════════════════════════════════")
    logger.info("  Telegram AI News Bot — starting")
    logger.info("═══════════════════════════════════")

    # Validate configuration
    errors = validate_config()
    if errors:
        for err in errors:
            logger.error("Configuration error: %s", err)
        sys.exit(1)

    # Initialize database
    init_db()
    logger.info("Database ready")

    # Create parser instance
    parser = NewsParser()

    # Run all components concurrently
    try:
        await asyncio.gather(
            parser.start(),         # Telethon — reads source channels
            start_bot(),            # Aiogram — admin approval bot
            queue_watcher_loop(),   # Sends news cards to admin
        )
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("Shutdown signal received")
    finally:
        await parser.stop()
        logger.info("System stopped")


if __name__ == "__main__":
    asyncio.run(main())
