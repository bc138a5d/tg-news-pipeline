"""
Configuration — loaded from .env file.
Edit .env (or set environment variables) to customize for your niche.
"""

import os
from dotenv import load_dotenv

load_dotenv()


# === Telegram API (for Telethon-based parser) ===
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")

# === Telegram Bot (Aiogram — admin approval flow) ===
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
# Target channel where approved posts are published (e.g. @my_news_channel or -100xxxxxxxxxx)
CHANNEL_ID = os.getenv("CHANNEL_ID", "")

# === OpenAI / compatible API ===
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
# Defaults to OpenAI; swap to OpenRouter, Groq, DeepSeek, or any v1-compatible endpoint
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# === Paths ===
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "news.db")
SESSION_PATH = os.path.join(BASE_DIR, "data", "session")
LOG_PATH = os.path.join(BASE_DIR, "logs", "app.log")

# === Parsing parameters ===
PARSE_INTERVAL_SECONDS = int(os.getenv("PARSE_INTERVAL_SECONDS", "120"))  # every 2 minutes
MAX_MESSAGE_AGE_HOURS = int(os.getenv("MAX_MESSAGE_AGE_HOURS", "6"))      # skip messages older than N hours
DUPLICATE_WINDOW = int(os.getenv("DUPLICATE_WINDOW", "100"))              # compare against last N published posts

# === Source channels (comma-separated, without @) ===
# Customize in .env: SOURCE_CHANNELS=channel_one,channel_two,channel_three
SOURCE_CHANNELS = [
    ch.strip()
    for ch in os.getenv("SOURCE_CHANNELS", "").split(",")
    if ch.strip()
]

# Fallback demo channels — replace with your own in .env
DEFAULT_SOURCE_CHANNELS = [
    "durov",
    "telegram",
]

# === Delayed publishing (minutes) ===
DELAY_MINUTES = int(os.getenv("DELAY_MINUTES", "30"))


def validate_config() -> list[str]:
    """Validates required variables. Returns a list of error messages (empty = all good)."""
    errors = []
    if not API_ID:
        errors.append("API_ID is not set")
    if not API_HASH:
        errors.append("API_HASH is not set")
    if not BOT_TOKEN:
        errors.append("BOT_TOKEN is not set")
    if not ADMIN_ID:
        errors.append("ADMIN_ID is not set")
    if not CHANNEL_ID:
        errors.append("CHANNEL_ID is not set")
    if not OPENAI_API_KEY:
        errors.append("OPENAI_API_KEY is not set")
    return errors
