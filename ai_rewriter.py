"""
AI-powered news rewriting via OpenAI-compatible API.
Turns raw Telegram posts into concise, channel-ready news blurbs.

CUSTOMIZATION GUIDE — edit the prompts below to fit your niche:
──────────────────────────────────────────────────────────────
1. SYSTEM_PROMPT — defines the persona and tone.
   - "news channel editor" → "crypto analyst", "sports reporter", "tech blogger", etc.
   - Tone: "dry news wire" → "excited and engaging", "analytical and deep", "casual and friendly"

2. USER_PROMPT_TEMPLATE — defines the output format and filters.
   - Change "not relevant to a news channel" to YOUR filtering criteria
     (e.g. "not about cryptocurrency", "not sports-related", "not tech news")
   - Adjust the formatting instructions to match your channel's style
   - Modify or remove the <b>...</b> bold-first-sentence rule

3. SKIP_MARKER — the magic word the model returns to skip irrelevant content.
   - The prompt tells the model when to use it; customize the criteria in USER_PROMPT_TEMPLATE

4. REQUEST_TIMEOUT / MAX_RETRIES — tune for your API provider's latency/limits
──────────────────────────────────────────────────────────────
"""

import logging
from typing import Optional

import httpx

from config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL

logger = logging.getLogger(__name__)

# Magic word the model returns for irrelevant content
SKIP_MARKER = "SKIP"

# ─────────────────────────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────────────────────────
# TIP: Change this to match YOUR channel's persona.
#   "You are a crypto news editor..."   → for crypto channels
#   "You are a sports journalist..."     → for sports channels
#   "You are a tech startup blogger..."  → for tech/IT channels
#   "You are a local news editor..."     → for local/city news
SYSTEM_PROMPT = (
    "You are a Telegram news channel editor. "
    "You write strictly factual, concise, and to the point. "
    "No fluff, no emotions, no emojis. "
    "Style: dry news wire, like Reuters or AP. "
    "Output only the final text — no explanations, no preambles."
)

# ─────────────────────────────────────────────────────────────
# USER PROMPT TEMPLATE
# ─────────────────────────────────────────────────────────────
# TIP: Customize the filtering instruction and output format below.
#
#   FILTERING:
#     "If the text is not relevant to city/local news — return SKIP"
#     → replace "city/local news" with YOUR topic:
#       "cryptocurrency and blockchain"
#       "sports and fitness"
#       "technology and startups"
#       "fashion and lifestyle"
#
#   FORMAT:
#     Current: first sentence bold (<b>...</b>) + blank line + detail
#     Alternatives:
#       - Remove <b> for plain text: "Write the entire post as plain text."
#       - Add hashtags: "End with 2-3 relevant hashtags."
#       - Add emojis: "Start with one relevant emoji."
#       - Longer format: increase max_tokens in the payload below.
#
#   LANGUAGE:
#     The prompts below are in English for global reach.
#     To rewrite in Russian (or any other language), translate both
#     SYSTEM_PROMPT and this template to that language.
USER_PROMPT_TEMPLATE = (
    "Rewrite the text below as a short Telegram-channel news post. "
    "First sentence — the core news, wrap it in <b>...</b>. "
    "After the first sentence, add a blank line. "
    "Second sentence — a brief supporting detail, no HTML tags. "
    "No fluff. No emotions. No emojis. "
    "If the text is not relevant to a news channel — return only the word SKIP.\n\n"
    "Source text:\n{text}"
)

# Request timeout (seconds)
REQUEST_TIMEOUT = 30

# Retry attempts on transient errors (429, 5xx, network)
MAX_RETRIES = 3


async def rewrite(text: str) -> Optional[str]:
    """
    Rewrites text via the LLM API.

    Returns:
        None  — the model returned SKIP (irrelevant content)
        str   — the rewritten text
        raises RuntimeError on unrecoverable API errors
    """
    prompt = USER_PROMPT_TEMPLATE.format(text=text[:3000])  # truncate very long texts

    payload = {
        "model": OPENAI_MODEL,
        "max_tokens": 300,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    last_error: Optional[Exception] = None

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = await client.post(
                    f"{OPENAI_BASE_URL}/chat/completions",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
                data = response.json()

                result = data["choices"][0]["message"]["content"].strip()
                logger.debug("AI response (attempt %d): %r", attempt, result[:80])

                if result.upper() == SKIP_MARKER:
                    return None

                return result

            except httpx.HTTPStatusError as e:
                logger.warning(
                    "HTTP %d during rewrite (attempt %d/%d): %s",
                    e.response.status_code, attempt, MAX_RETRIES, e,
                )
                last_error = e
                # 429 — rate limit, 5xx — server error. Retry only those.
                if e.response.status_code < 429:
                    raise RuntimeError(f"Unrecoverable API error: {e}") from e

            except (httpx.RequestError, KeyError) as e:
                logger.warning("Request error to AI (attempt %d/%d): %s", attempt, MAX_RETRIES, e)
                last_error = e

    raise RuntimeError(f"AI API unavailable after {MAX_RETRIES} attempts: {last_error}")
