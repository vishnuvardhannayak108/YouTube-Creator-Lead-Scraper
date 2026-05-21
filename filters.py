"""
filters.py
──────────
Filter enriched channel records by subscriber count, engagement,
and any other configurable criteria before scraping About pages.
"""

from __future__ import annotations

import logging
from typing import Any

from config import MIN_SUBSCRIBERS, MAX_SUBSCRIBERS

logger = logging.getLogger(__name__)


def filter_by_subscribers(
    channels: list[dict[str, Any]],
    min_subs: int = MIN_SUBSCRIBERS,
    max_subs: int = MAX_SUBSCRIBERS,
) -> list[dict[str, Any]]:
    """
    Keep only channels whose subscriber_count is within [min_subs, max_subs].
    Channels with hidden subscriber counts are excluded by default.
    """
    filtered = []
    for ch in channels:
        subs = ch.get("subscriber_count", 0)
        if ch.get("hidden_subs"):
            logger.debug("Skip '%s' – hidden subscriber count.", ch.get("channel_name"))
            continue
        if subs < min_subs:
            logger.debug(
                "Skip '%s' – %d subs < min %d.", ch.get("channel_name"), subs, min_subs
            )
            continue
        if subs > max_subs:
            logger.debug(
                "Skip '%s' – %d subs > max %d.", ch.get("channel_name"), subs, max_subs
            )
            continue
        filtered.append(ch)

    logger.info(
        "Subscriber filter [%d – %d]: %d/%d channels passed.",
        min_subs, max_subs, len(filtered), len(channels),
    )
    return filtered


def filter_by_video_count(
    channels: list[dict[str, Any]],
    min_videos: int = 5,
) -> list[dict[str, Any]]:
    """Remove channels with fewer than min_videos uploads (likely inactive)."""
    filtered = [ch for ch in channels if ch.get("video_count", 0) >= min_videos]
    logger.info(
        "Video-count filter (min %d): %d/%d channels passed.",
        min_videos, len(filtered), len(channels),
    )
    return filtered


def remove_duplicates(
    channels: list[dict[str, Any]],
    key: str = "channel_id",
) -> list[dict[str, Any]]:
    """Deduplicate a list of channel dicts by the given key."""
    seen: set = set()
    unique = []
    for ch in channels:
        val = ch.get(key)
        if val and val not in seen:
            seen.add(val)
            unique.append(ch)
    logger.info(
        "Deduplication on '%s': %d → %d channels.", key, len(channels), len(unique)
    )
    return unique


def apply_all_filters(
    channels: list[dict[str, Any]],
    min_subs: int = MIN_SUBSCRIBERS,
    max_subs: int = MAX_SUBSCRIBERS,
    min_videos: int = 5,
) -> list[dict[str, Any]]:
    """
    Apply the full filter pipeline:
      1. Deduplicate
      2. Subscriber range filter
      3. Minimum video count filter
    """
    channels = remove_duplicates(channels)
    channels = filter_by_subscribers(channels, min_subs, max_subs)
    channels = filter_by_video_count(channels, min_videos)
    logger.info("All filters applied → %d channels remain.", len(channels))
    return channels
