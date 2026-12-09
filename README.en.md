# Telegram News Pipeline

[Русский](README.md) · **English**

The bot collects news from selected Telegram channels and sends drafts to an admin for review. You can edit, publish, schedule, or reject each draft. Approved posts go to your channel.

## How it works

[Telethon](https://github.com/LonamiWebs/Telethon) listens for new messages. At startup, the bot also checks the previous six hours of posts, up to 50 messages per channel. It skips old posts, filters by keyword, and catches duplicates by hash. A model behind an OpenAI-compatible API then condenses and rewrites the remaining posts. Before queuing a draft, the bot compares its text with recently published posts to catch near-duplicates.

SQLite stores the queue and publication history. [Aiogram](https://github.com/aiogram/aiogram) sends review cards to the admin, and the bot publishes through the Telegram Bot API.

## Quick start

You'll need Python 3.10 or later. These commands are for Linux and macOS.

```bash
git clone https://github.com/bc138a5d/tg-news-pipeline.git
cd tg-news-pipeline
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Fill in `.env` using [`.env.example`](.env.example) as a template.

| Variable | What to enter |
| --- | --- |
| `API_ID`, `API_HASH` | Telegram app credentials from [my.telegram.org/apps](https://my.telegram.org/apps). |
| `BOT_TOKEN` | The bot token from [@BotFather](https://t.me/BotFather). |
| `ADMIN_ID` | The numeric Telegram user ID of the person who will review drafts. |
| `CHANNEL_ID` | The destination channel, such as `@my_news_channel` or `-100xxxxxxxxxx`. |
| `OPENAI_API_KEY` | The API key for your model provider. |
| `SOURCE_CHANNELS` | A comma-separated list of source channel usernames, such as `durov,telegram`. |

Add the bot to your destination channel as an admin with permission to post. Open a private chat with the bot and send `/start`.

```bash
python main.py
```

On the first run, Telethon asks for your phone number and a verification code. It saves the session in `data/session.session` and reuses it on later runs.

## Reviewing drafts

| Button | Action |
| --- | --- |
| Publish | Publish the draft immediately. |
| Delete | Reject the draft. |
| Edit | Send revised text and return the draft to review. |
| Postpone | Publish automatically after `DELAY_MINUTES`. The default is 30 minutes. |

Send `/status` to check the bot's status.

## Adapting the bot to your channel

- To cover a different topic, update `RELEVANT_KEYWORDS` and `IGNORE_KEYWORDS` in [`filters.py`](filters.py). The first list selects relevant messages. The second filters out ads and off-topic posts.
- To change the language or format of posts, edit `SYSTEM_PROMPT` and `USER_PROMPT_TEMPLATE` in [`ai_rewriter.py`](ai_rewriter.py).
- To switch models or providers, set `OPENAI_BASE_URL`, `OPENAI_MODEL`, and `OPENAI_API_KEY` in `.env` using your provider's documentation.
- `MAX_MESSAGE_AGE_HOURS` sets how old a source message can be. `DUPLICATE_WINDOW` sets how many recent publications to compare with a new draft.

## Project files

| File | Purpose |
| --- | --- |
| [`main.py`](main.py) | Starts message processing, the bot, and the scheduled-post checker. |
| [`parser.py`](parser.py) | Reads Telegram channels and queues processed messages. |
| [`filters.py`](filters.py) | Checks keywords and looks for duplicates. |
| [`ai_rewriter.py`](ai_rewriter.py) | Sends text to the model API. |
| [`bot.py`](bot.py) | Sends review cards and handles admin actions. |
| [`publisher.py`](publisher.py) | Publishes posts to the destination channel. |
| [`database.py`](database.py) | Reads and writes SQLite data. |
| [`config.py`](config.py) | Loads settings from `.env`. |

The database lives at `data/news.db`. To follow the application log, run `tail -f logs/app.log`. To run the bot under systemd, create a unit that points to the project directory and the Python executable in your virtual environment.

## Contributing

Pull requests are welcome. For larger changes, open an issue to discuss them first.

## License

The project is released under the [MIT License](LICENSE).
