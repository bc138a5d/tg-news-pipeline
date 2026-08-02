import asyncio
import logging
from datetime import datetime, timezone, timedelta

from telethon import TelegramClient, events
from telethon.tl.types import Message, MessageMediaPhoto, MessageMediaDocument

import config
from config import API_ID, API_HASH, SESSION_PATH, MAX_MESSAGE_AGE_HOURS
from database import (
    get_all_sources,
    upsert_source,
    insert_raw_post,
    mark_post_processed,
    add_to_queue,
)
from filters import compute_hash, is_duplicate_hash, is_duplicate_semantic, is_relevant
from ai_rewriter import rewrite


# ──────────────────────────────────────────────
# LOGGING
# ──────────────────────────────────────────────

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

logger = logging.getLogger("parser")


class NewsParser:
    def __init__(self) -> None:
        self.client = TelegramClient(SESSION_PATH, API_ID, API_HASH)
        self._running = False

    async def start(self) -> None:
        await self.client.start()
        logger.info("✅ Telethon connected")

        # DEBUG: check available dialogs
        dialogs = await self.client.get_dialogs()
        logger.info("📂 Dialogs found: %d", len(dialogs))
        for d in dialogs[:20]:
            logger.debug("DIALOG: %s | id=%s", d.name, d.id)

        await self._sync_sources()

        sources = get_all_sources()
        logger.info("📡 Sources from DB: %s", sources)

        channel_usernames = [s["username"] for s in sources]

        # DEBUG: resolve entities
        entities = []
        for username in channel_usernames:
            try:
                entity = await self.client.get_entity(username)
                logger.info("✅ ENTITY OK: @%s -> id=%s", username, entity.id)
                entities.append(entity)
            except Exception as e:
                logger.error("❌ ENTITY FAIL: @%s -> %s", username, e)

        # ─────────────────────────
        # DEBUG: catch ALL events
        # ─────────────────────────
        @self.client.on(events.NewMessage)
        async def debug_all(event):
            chat = await event.get_chat()
            logger.debug(
                "🔥 EVENT: chat_id=%s username=%s title=%s msg_id=%s",
                event.chat_id,
                getattr(chat, "username", None),
                getattr(chat, "title", None),
                event.message.id
            )

        # ─────────────────────────
        # MAIN HANDLER
        # ─────────────────────────
        @self.client.on(events.NewMessage)
        async def handler(event):
            chat = await event.get_chat()

            username = getattr(chat, "username", None)
            chat_id = str(event.chat_id)

            logger.info(
                "📩 INCOMING: chat_id=%s username=%s msg_id=%s",
                chat_id,
                username,
                event.message.id
            )

            sources = get_all_sources()
            source_map = {s["username"]: s for s in sources}

            # match by username
            source = source_map.get(username)

            if not source:
                logger.debug("⛔ SKIP: not our source (%s)", username)
                return

            logger.info("✅ MATCH SOURCE: %s", username)

            await self._handle_message(event.message, username)
        async def handler(event):
            chat = await event.get_chat()

            logger.info(
                "📩 MATCHED EVENT: chat_id=%s username=%s msg_id=%s",
                event.chat_id,
                getattr(chat, "username", None),
                event.message.id
            )

            await self._handle_message(
                event.message,
                getattr(chat, "username", None) or str(event.chat_id)
            )

        # backfill after handler registration
        await self.backfill(hours=6)

        self._running = True
        logger.info("🚀 Parser started")

        await self.client.run_until_disconnected()

    async def backfill(self, hours: int = 3, limit: int = 50) -> None:
        sources = get_all_sources()
        if not sources:
            logger.warning("No sources for backfill")
            return

        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        logger.info("🔄 Backfill for last %d hours", hours)

        for source in sources:
            try:
                async for message in self.client.iter_messages(
                    source["username"],
                    limit=limit,
                ):
                    if not isinstance(message, Message):
                        continue

                    if message.date < cutoff:
                        break

                    logger.debug(
                        "BACKFILL: @%s id=%s",
                        source["username"],
                        message.id
                    )

                    await self._process_message(
                        message,
                        source["username"],
                        source["id"]
                    )

            except Exception as e:
                logger.error("❌ BACKFILL ERROR @%s: %s", source["username"], e)

        logger.info("✅ Backfill complete")

    async def _sync_sources(self) -> None:
        channels = config.SOURCE_CHANNELS or config.DEFAULT_SOURCE_CHANNELS

        for username in channels:
            username = username.lstrip("@").strip()
            if not username:
                continue

            try:
                entity = await self.client.get_entity(username)
                name = getattr(entity, "title", username)

                upsert_source(name=name, username=username)

                logger.info("📌 SOURCE SYNC: @%s (%s)", username, name)

            except Exception as e:
                logger.error("❌ SOURCE FAIL @%s: %s", username, e)

    async def _handle_message(self, message: Message, channel_username: str) -> None:
        logger.debug("➡️ HANDLE MESSAGE: %s id=%s", channel_username, message.id)

        sources = get_all_sources()
        source_map = {s["username"]: s for s in sources}

        source = source_map.get(channel_username)

        if not source:
            logger.warning("⚠️ UNKNOWN SOURCE: %s", channel_username)
            return

        await self._process_message(message, channel_username, source["id"])

    async def _process_message(self, message, channel_username, source_id):
        text = message.text or message.message or ""

        logger.debug("📝 TEXT LEN: %d", len(text))

        if not text.strip():
            logger.debug("⛔ Empty message")
            return

        text_hash = compute_hash(text)

        if is_duplicate_hash(text_hash):
            logger.debug("⛔ DUPLICATE HASH")
            return

        msg_date = message.date.replace(tzinfo=timezone.utc) if message.date.tzinfo is None else message.date
        age_hours = (datetime.now(timezone.utc) - msg_date).total_seconds() / 3600

        logger.debug("⏱ AGE: %.2f hours", age_hours)

        if age_hours > MAX_MESSAGE_AGE_HOURS:
            logger.debug("⛔ TOO OLD")
            return

        if not is_relevant(text):
            logger.debug("⛔ NOT RELEVANT")
            return

        has_media = message.media is not None and isinstance(
            message.media, (MessageMediaPhoto, MessageMediaDocument)
        )

        source_url = f"https://t.me/{channel_username}/{message.id}"

        raw_id = insert_raw_post(
            source_id=source_id,
            message_id=message.id,
            text=text,
            text_hash=text_hash,
            has_media=has_media,
            source_url=source_url,
            created_at=message.date.isoformat(),
        )

        logger.debug("💾 RAW SAVED id=%s", raw_id)

        try:
            rewritten = await rewrite(text)
        except Exception as e:
            logger.error("❌ AI ERROR: %s", e)
            mark_post_processed(raw_id)
            return

        if rewritten is None:
            logger.debug("⛔ AI SKIP")
            mark_post_processed(raw_id)
            return

        if is_duplicate_semantic(rewritten):
            logger.debug("⛔ DUPLICATE SEMANTIC")
            mark_post_processed(raw_id)
            return

        queue_id = add_to_queue(
            post_raw_id=raw_id,
            text=rewritten,
            source_name=channel_username,
            source_url=source_url,
        )

        mark_post_processed(raw_id)

        logger.info("✅ QUEUED #%s", queue_id)