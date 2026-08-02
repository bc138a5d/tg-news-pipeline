# Telegram AI News Bot

An open-source, production-ready pipeline that monitors Telegram channels, filters and rewrites posts using any OpenAI-compatible LLM, and publishes approved content to your own channel — with an admin approval flow built in.

**Plug in your API keys, source channels, and topic keywords — you're live in minutes.**

---

## What It Does

1. **Monitor** — watches multiple Telegram channels in real-time via [Telethon](https://github.com/LonamiWebs/Telethon) (MTProto client).
2. **Filter** — keyword-based relevance check + hash/semantic deduplication.
3. **Rewrite** — sends raw posts to an LLM (OpenAI, DeepSeek, OpenRouter, Groq, or any v1-compatible API) for summarization and style normalization.
4. **Approve** — each rewritten post is sent as a card to an admin via [Aiogram](https://github.com/aiogram/aiogram) bot with inline buttons: Publish / Delete / Edit / Postpone.
5. **Publish** — approved posts go to your target Telegram channel via Bot API.

---

## Architecture

```
Source Telegram Channels
         │
         ▼  (Telethon MTProto)
     parser.py           ← reads new messages in real-time
         │
         ▼
     filters.py          ← relevance keywords, hash dedup, semantic similarity
         │
         ▼
     ai_rewriter.py      ← rewrites via OpenAI-compatible API
         │
         ▼
     database.py         ← SQLite: sources / posts_raw / queue / published
         │
         ▼
     bot.py              ← Aiogram: sends approval cards to admin
         │
   [ ✅ Publish ]
         │
         ▼
     publisher.py        ← sends the post to your target channel via Bot API
```

### Tech Stack

| Layer | Technology |
|---|---|
| Channel reader | **Telethon** (MTProto Telegram client) |
| Admin bot | **Aiogram 3.x** (Telegram Bot API framework) |
| AI rewrite | **OpenAI-compatible API** (any provider) |
| HTTP client | **httpx** (async) |
| Database | **SQLite** (WAL mode, zero-config) |
| Config | **python-dotenv** (.env file) |
| Runtime | **Python 3.10+**, **asyncio** |

---

## Quick Start

### 1. Clone & install dependencies

```bash
git clone https://github.com/YOUR_USERNAME/telegram-ai-news-bot.git /opt/news_bot
cd /opt/news_bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
nano .env   # fill in ALL required fields
```

**Required credentials:**

| Variable | Where to get it |
|---|---|
| `API_ID` / `API_HASH` | [my.telegram.org/apps](https://my.telegram.org/apps) |
| `BOT_TOKEN` | [@BotFather](https://t.me/BotFather) — create a new bot |
| `ADMIN_ID` | [@userinfobot](https://t.me/userinfobot) — your Telegram user ID |
| `CHANNEL_ID` | Your target channel (e.g. `@my_news_channel` or `-100xxxxxxxxxx`) |
| `OPENAI_API_KEY` | [platform.openai.com](https://platform.openai.com) (or your provider's dashboard) |

### 3. First run

```bash
source venv/bin/activate
python main.py
```

On first launch, Telethon will ask for your **phone number** and a **verification code** — this is a one-time authorization. The session is saved to `data/session.session` and reused thereafter.

> **Important:** The phone number you use must have access to Telegram's MTProto API. Use a spare account if needed — it's only used to read public channels, nothing is posted from it.

### 4. Run as a systemd service

```bash
# Copy and edit the service file
sudo cp news_bot.service /etc/systemd/system/
sudo nano /etc/systemd/system/news_bot.service   # update User, WorkingDirectory, ExecStart paths

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable news_bot
sudo systemctl start news_bot

# Check status
sudo systemctl status news_bot

# Follow logs
journalctl -u news_bot -f
```

---

## Customization Guide

### A. Change the topic / niche

Edit **`filters.py`** — replace the `RELEVANT_KEYWORDS` list with words specific to your topic:

```python
# Crypto niche example
RELEVANT_KEYWORDS = [
    "bitcoin", "btc", "ethereum", "eth", "defi", "nft",
    "blockchain", "web3", "token", "dao", "mining", "staking"
]

# City / local news example
RELEVANT_KEYWORDS = [
    "city hall", "mayor", "downtown", "construction",
    "road closure", "public transit", "school board",
    "hospital", "police", "weather alert", "power outage",
    "community event", "town hall", "city council", "election"
]
```

Also update `IGNORE_KEYWORDS` to filter out spam and off-topic content for your niche.

### B. Change the AI writing style

Edit **`ai_rewriter.py`** — modify `SYSTEM_PROMPT` and `USER_PROMPT_TEMPLATE`:

- **Persona:** swap "news channel editor" → "crypto analyst" / "sports journalist" / "tech blogger"
- **Tone:** "dry news wire" → "excited and engaging" / "analytical and deep"
- **Filtering:** change "not relevant to a news channel" → "not about cryptocurrency" / "not sports-related"
- **Format:** add emojis, hashtags, or adjust paragraph structure
- **Language:** translate both prompts to your language (Russian, Spanish, etc.)

### C. Add source channels

In your `.env` file:

```env
SOURCE_CHANNELS=durov,telegram,channel_three,channel_four
```

Or programmatically via Python:

```python
from database import upsert_source
upsert_source(name="Channel Name", username="channel_username")
```

### D. Switch AI provider

The system works with any OpenAI-compatible API. Examples:

```env
# DeepSeek
OPENAI_BASE_URL=https://api.deepseek.com/v1
OPENAI_MODEL=deepseek-chat

# OpenRouter
OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENAI_MODEL=meta-llama/llama-3.1-8b-instruct:free

# Groq
OPENAI_BASE_URL=https://api.groq.com/openai/v1
OPENAI_MODEL=llama-3.1-8b-instant
```

### E. Tune parsing behavior

In `.env`:

```env
PARSE_INTERVAL_SECONDS=120    # poll interval (default: 120s)
MAX_MESSAGE_AGE_HOURS=6       # skip posts older than this
DUPLICATE_WINDOW=100          # dedup window size
DELAY_MINUTES=30              # "Postpone" button delay
```

---

## Project Structure

```
news_bot/
├── main.py              # entry point — asyncio.gather(parser, bot, watcher)
├── parser.py            # Telethon client — reads source channels
├── bot.py               # Aiogram admin approval bot
├── publisher.py         # sends approved posts to target channel via Bot API
├── ai_rewriter.py       # LLM-based rewriting (OpenAI-compatible)
├── filters.py           # keyword relevance + hash/semantic deduplication
├── database.py          # SQLite CRUD (sources, posts_raw, queue, published)
├── config.py            # configuration loaded from .env
├── requirements.txt     # Python dependencies
├── .env.example         # environment variable template
├── news_bot.service     # systemd unit file
├── data/                # auto-created: news.db + session.session
│   ├── news.db
│   └── session.session
└── logs/                # auto-created: application logs
    └── app.log
```

---

## Admin Bot Workflow

When a new post is detected, the admin receives a card:

```
📰 New post:

<b>OpenAI announced GPT-5 with significant reasoning improvements.</b>

The new model will be available via API starting next month.

🔗 Source: tech_news
```

**Buttons:**
- **✅ Publish** — immediately publishes to the target channel
- **🗑 Delete** — rejects the post
- **✏️ Edit** — prompts for new text, then returns to approval flow
- **⏰ Postpone** — automatically publishes after `DELAY_MINUTES`

Commands available in admin chat:
- `/start` — confirms the bot is running
- `/status` — health check

---

## Migrating to PostgreSQL

The default database is SQLite (zero-config, single file). To scale up:

1. Install `asyncpg` and `SQLAlchemy[asyncio]`:
   ```bash
   pip install asyncpg sqlalchemy[asyncio]
   ```
2. Replace `sqlite3` calls in `database.py` with asyncpg / SQLAlchemy async engine.
3. Add `DATABASE_URL=postgresql+asyncpg://user:pass@localhost/news_bot` to `.env`.
4. Update `config.py` to read `DATABASE_URL` instead of `DB_PATH`.

---

## Logs

```bash
# File logs
tail -f logs/app.log

# systemd journal
journalctl -u news_bot -f --since "1 hour ago"
```

---

## License

MIT — use it, fork it, ship it.

---

## Contributing

Pull requests are welcome. For major changes, open an issue first to discuss what you'd like to change.

---

*Built with ❤️ for the open-source community. If this project saves you time, consider giving it a ⭐ on GitHub.*
