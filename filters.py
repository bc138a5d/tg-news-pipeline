"""
Content filtering: relevance checks, hash-based & semantic deduplication.

CUSTOMIZATION GUIDE — edit the keyword lists below for YOUR niche:
──────────────────────────────────────────────────────────────
1. RELEVANT_KEYWORDS — words that MAKE a post worth processing.
   Replace with keywords specific to your topic. Examples:

   Crypto/Blockchain niche:
       ["bitcoin", "btc", "ethereum", "eth", "defi", "nft", "crypto",
        "blockchain", "web3", "token", "dao", "mining", "staking",
        "solana", "binance", "coinbase", "sec", "halving"]

   Tech/IT niche:
       ["ai", "ml", "openai", "github", "startup", "saas", "api",
        "python", "rust", "aws", "cloud", "devops", "kubernetes",
        "llm", "gpt", "claude", "launch", "funding", "ipo", "acquisition"]

   Sports niche:
       ["premier league", "nba", "champions league", "transfer",
        "goal", "match", "season", "playoffs", "contract", "injury",
        "fc ", "united", "lakers", "tournament", "world cup"]

   City/Local news:
       ["city council", "mayor", "downtown", "construction",
        "road closure", "public transit", "school board", "hospital",
        "police department", "weather alert", "power outage",
        "community event", "new restaurant", "real estate"]

   IMPORTANT: Use lowercase only. Multi-word phrases are fine.

2. IGNORE_KEYWORDS — words that instantly REJECT a post.
   Spam, ads, off-topic, NSFW — customize for your feed.
   The defaults below are a reasonable starting point for most niches.

3. MIN_TEXT_LENGTH — minimum characters to even consider a post.
   Increase to skip one-liner chats; decrease to catch short alerts.

4. SIMILARITY_THRESHOLD — 0..1; higher = stricter duplicate detection.
   0.65 is a good default; use 0.80+ for very strict deduplication.
──────────────────────────────────────────────────────────────
"""

import hashlib
import logging
import re
from difflib import SequenceMatcher

from database import get_recent_published_texts, post_hash_exists

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════
# RELEVANCE KEYWORDS
# ═════════════════════════════════════════════════════════════
# TIP: This is the MOST important customization — replace these
# keywords with words that describe YOUR channel's topic.
# A post MUST contain at least ONE of these to pass the filter.

RELEVANT_KEYWORDS = [
    # ── Example: General news / world events ──
    "breaking", "announced", "revealed", "confirmed",
    "launch", "update", "release", "partnership",

    # ── Example: Tech / AI ──
    "ai", "artificial intelligence", "machine learning",
    "open source", "api", "startup", "funding",

    # ── Example: Crypto ──
    "blockchain", "crypto", "bitcoin", "ethereum", "defi",

    # ── Example: City / local news (uncomment and customize) ──
    # "city hall", "downtown", "mayor", "governor",
    # "construction", "road closure", "grand opening", "shutdown",
    # "protest", "weather alert", "power outage", "festival",
    # "police", "fire department", "public hearing", "election",
]

# ═════════════════════════════════════════════════════════════
# IGNORE KEYWORDS (spam, ads, off-topic — tune for your feed)
# ═════════════════════════════════════════════════════════════

IGNORE_KEYWORDS = [
    # Spam / ads
    "casino", "gambling", "bet", "betting",
    "earn money", "make money", "get rich",
    "click here", "subscribe", "follow us",
    "advertisement", "sponsored", "promo",
    "free download", "limited offer",
    # NSFW
    "18+", "nsfw", "escort",
    # Off-topic (customize)
    "horoscope", "astrology",
]

# Minimum text length (characters) for processing
MIN_TEXT_LENGTH = 30

# Similarity threshold for semantic duplicate detection (0..1)
SIMILARITY_THRESHOLD = 0.65


# ─────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────

def compute_hash(text: str) -> str:
    """SHA-256 hash of normalized text — for exact duplicate detection."""
    normalized = _normalize(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def is_relevant(text: str) -> bool:
    """
    Returns True if the text:
    - is long enough (>= MIN_TEXT_LENGTH)
    - does NOT contain any IGNORE_KEYWORDS
    - contains at least ONE RELEVANT_KEYWORD
    """
    if len(text.strip()) < MIN_TEXT_LENGTH:
        logger.debug("Text too short (%d chars)", len(text))
        return False

    lower = text.lower()

    for kw in IGNORE_KEYWORDS:
        if kw in lower:
            logger.debug("Ignore keyword found: %r", kw)
            return False

    for kw in RELEVANT_KEYWORDS:
        if kw in lower:
            return True

    logger.debug("No relevant keywords found")
    return False


def is_duplicate_hash(text_hash: str) -> bool:
    """Checks exact duplicate via hash in posts_raw table."""
    if post_hash_exists(text_hash):
        logger.debug("Hash duplicate: %s", text_hash[:12])
        return True
    return False


def is_duplicate_semantic(text: str, window: int = 100) -> bool:
    """
    Checks similarity against recently published posts.
    If ratio >= SIMILARITY_THRESHOLD → treated as duplicate.
    """
    recent_texts = get_recent_published_texts(limit=window)
    norm_new = _normalize(text)

    for existing in recent_texts:
        ratio = SequenceMatcher(None, norm_new, _normalize(existing)).ratio()
        if ratio >= SIMILARITY_THRESHOLD:
            logger.debug("Similar post found (ratio=%.2f)", ratio)
            return True

    return False


# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def _normalize(text: str) -> str:
    """Normalizes text: lowercases, collapses whitespace, strips symbols."""
    text = text.lower().strip()
    text = re.sub(r"\s+", " ", text)
    # Keep only word characters, whitespace, and basic punctuation
    text = re.sub(r"[^\w\s.,!?;:—–-]", "", text)
    return text
