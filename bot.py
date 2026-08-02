"""
Admin approval bot — Aiogram 3.x.
Sends each news card to the admin with buttons: Publish / Delete / Edit / Postpone.
"""

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import BOT_TOKEN, ADMIN_ID, DELAY_MINUTES
from database import (
    get_queue_item,
    update_queue_status,
    update_queue_text,
    save_published,
    get_pending_for_publish,
)
from publisher import publish_post

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# Initialization
# ──────────────────────────────────────────────

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# ──────────────────────────────────────────────
# FSM: text editing
# ──────────────────────────────────────────────

class EditState(StatesGroup):
    waiting_for_new_text = State()


# ──────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────

def _make_keyboard(queue_id: int) -> InlineKeyboardMarkup:
    """Builds the inline keyboard for a news approval card."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Publish",
                    callback_data=f"publish:{queue_id}",
                ),
                InlineKeyboardButton(
                    text="🗑 Delete",
                    callback_data=f"delete:{queue_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="✏️ Edit",
                    callback_data=f"edit:{queue_id}",
                ),
                InlineKeyboardButton(
                    text="⏰ Postpone 30 min",
                    callback_data=f"delay:{queue_id}",
                ),
            ],
        ]
    )


def _format_card(item) -> str:
    """Formats a news card for the admin."""
    lines = [
        "📰 <b>New post:</b>",
        "",
        item["text"],
        "",
        f"🔗 Source: [{item['source_name']}]({item['source_url'] or '#'})",
    ]
    return "\n".join(lines)


async def send_to_admin(queue_id: int) -> None:
    """Sends a news card to the admin."""
    item = get_queue_item(queue_id)
    if not item:
        logger.error("queue_id=%d not found in DB", queue_id)
        return

    try:
        await bot.send_message(
            chat_id=ADMIN_ID,
            text=_format_card(item),
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=_make_keyboard(queue_id),
        )
        logger.info("Card #%d sent to admin", queue_id)
    except Exception as e:
        logger.error("Failed to send card #%d: %s", queue_id, e)


# ──────────────────────────────────────────────
# Command handlers
# ──────────────────────────────────────────────

@dp.message(Command("start"))
async def cmd_start(message: Message) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer(
        "🤖 <b>News Approval Bot</b> is running.\n\n"
        "News cards will arrive here automatically.\n"
        "Use the buttons below each card to manage posts.",
        parse_mode="HTML",
    )


@dp.message(Command("status"))
async def cmd_status(message: Message) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer("✅ Bot is running normally.")


# ──────────────────────────────────────────────
# Callback handlers (inline buttons)
# ──────────────────────────────────────────────

@dp.callback_query(F.data.startswith("publish:"))
async def cb_publish(callback: CallbackQuery) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Access denied", show_alert=True)
        return

    queue_id = int(callback.data.split(":")[1])
    item = get_queue_item(queue_id)

    if not item or item["status"] != "pending":
        await callback.answer("Post already processed", show_alert=True)
        await callback.message.edit_reply_markup(reply_markup=None)
        return

    msg_id = await publish_post(item["text"])

    if msg_id:
        update_queue_status(queue_id, "published")
        save_published(queue_id, item["text"], msg_id)
        await callback.answer("✅ Published!")
        await callback.message.edit_text(
            callback.message.text + "\n\n✅ *Published*",
            parse_mode="HTML",
            reply_markup=None,
        )
    else:
        await callback.answer("❌ Publish error", show_alert=True)


@dp.callback_query(F.data.startswith("delete:"))
async def cb_delete(callback: CallbackQuery) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Access denied", show_alert=True)
        return

    queue_id = int(callback.data.split(":")[1])
    update_queue_status(queue_id, "deleted")
    await callback.answer("🗑 Deleted")
    await callback.message.edit_text(
        callback.message.text + "\n\n🗑 *Deleted*",
        parse_mode="HTML",
        reply_markup=None,
    )


@dp.callback_query(F.data.startswith("delay:"))
async def cb_delay(callback: CallbackQuery) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Access denied", show_alert=True)
        return

    queue_id = int(callback.data.split(":")[1])
    publish_at = (
        datetime.now(timezone.utc) + timedelta(minutes=DELAY_MINUTES)
    ).strftime("%Y-%m-%d %H:%M:%S")

    update_queue_status(queue_id, "delayed")

    # Persist the scheduled publish time
    from database import get_conn
    with get_conn() as conn:
        conn.execute(
            "UPDATE queue SET publish_at = ? WHERE id = ?",
            (publish_at, queue_id),
        )

    await callback.answer(f"⏰ Postponed {DELAY_MINUTES} min")
    await callback.message.edit_text(
        callback.message.text + f"\n\n⏰ *Postponed {DELAY_MINUTES} min*",
        parse_mode="HTML",
        reply_markup=None,
    )


@dp.callback_query(F.data.startswith("edit:"))
async def cb_edit(callback: CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Access denied", show_alert=True)
        return

    queue_id = int(callback.data.split(":")[1])
    await state.set_state(EditState.waiting_for_new_text)
    await state.update_data(queue_id=queue_id, original_message_id=callback.message.message_id)

    await callback.answer()
    await callback.message.reply(
        "✏️ Enter the new text for this post.\n\n"
        "Send /cancel to abort.",
    )


@dp.message(EditState.waiting_for_new_text, F.text)
async def process_edit(message: Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return

    if message.text.strip() == "/cancel":
        await state.clear()
        await message.answer("Edit cancelled.")
        return

    data = await state.get_data()
    queue_id = data["queue_id"]

    update_queue_text(queue_id, message.text.strip())
    await state.clear()
    await message.answer("✅ Text updated. You can now publish.\n\nPost updated. Click *Publish* on the original card.", parse_mode="HTML")


# ──────────────────────────────────────────────
# Background task: delayed publishing
# ──────────────────────────────────────────────

async def delayed_publish_loop() -> None:
    """
    Every 60 seconds, checks the queue for postponed posts whose
    timer has expired and publishes them automatically.
    """
    logger.info("Delayed publish loop started")
    while True:
        try:
            items = get_pending_for_publish()
            for item in items:
                msg_id = await publish_post(item["text"])
                if msg_id:
                    update_queue_status(item["id"], "published")
                    save_published(item["id"], item["text"], msg_id)
                    logger.info("Delayed post #%d published", item["id"])
                    try:
                        await bot.send_message(
                            ADMIN_ID,
                            f"⏰ Delayed post #*{item['id']}* auto-published.",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
        except Exception as e:
            logger.error("Error in delayed_publish_loop: %s", e)

        await asyncio.sleep(60)


# ──────────────────────────────────────────────
# Startup
# ──────────────────────────────────────────────

async def start_bot() -> None:
    """Starts the approval bot and the delayed-publish background loop."""
    asyncio.create_task(delayed_publish_loop())
    logger.info("Approval bot started (admin_id=%d)", ADMIN_ID)
    await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
