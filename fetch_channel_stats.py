"""
fetch_channel_stats.py
──────────────────────
Batch-fetch channel statistics (subscribers, views, videoCount, country,
custom URL, description) from the YouTube Data API v3.

The API allows up to 50 channel IDs per request, so we chunk accordingly
to minimise quota consumption (each channels.list call costs 1 unit).
"""

from __future__ import annotations

import logging
import time
from typing import Any

import googleapiclient.discovery
import googleapiclient.errors

from config import (
    YOUTUBE_API_KEY,
    YOUTUBE_API_SERVICE_NAME,
    YOUTUBE_API_VERSION,
    DELAY_BETWEEN_REQUESTS,
    MAX_RETRIES,
    RETRY_BACKOFF,
)

logger = logging.getLogger(__name__)

_YT_CHANNEL_URL = "https://www.youtube.com/channel/{channel_id}"
_YT_CUSTOM_URL  = "https://www.youtube.com/@{handle}"


def _build_youtube_client():
    return googleapiclient.discovery.build(
        YOUTUBE_API_SERVICE_NAME,
        YOUTUBE_API_VERSION,
        developerKey=YOUTUBE_API_KEY,
        cache_discovery=False,
    )


def _chunks(lst: list, n: int):
    for i in range(0, len(lst), n):
        yield lst[i : i + n]


def _fetch_batch(client, channel_ids: list[str]) -> list[dict[str, Any]]:
    """
    Fetch statistics for up to 50 channel IDs in a single API call.
    Retries on transient HTTP errors.
    """
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = (
                client.channels()
                .list(
                    id=",".join(channel_ids),
                    part="snippet,statistics,brandingSettings",
                    maxResults=50,
                )
                .execute()
            )
            return response.get("items", [])
        except googleapiclient.errors.HttpError as exc:
            status = exc.resp.status
            if status == 403:
                logger.error("YouTube API quota exceeded while fetching stats.")
                raise
            wait = RETRY_BACKOFF ** attempt
            logger.warning(
                "HTTP %s fetching channel batch (attempt %d/%d). Retry in %.1fs …",
                status, attempt, MAX_RETRIES, wait,
            )
            time.sleep(wait)
    return []


def _parse_channel_item(item: dict) -> dict[str, Any]:
    """Parse a single channel item from the API response into a flat dict."""
    snippet  = item.get("snippet", {})
    stats    = item.get("statistics", {})
    branding = item.get("brandingSettings", {}).get("channel", {})

    channel_id  = item.get("id", "")
    custom_url  = snippet.get("customUrl", "")          # e.g. "@ChannelName"
    title       = snippet.get("title", "")
    description = snippet.get("description", "")
    country     = snippet.get("country", "")

    # Build the canonical channel URL
    if custom_url:
        handle = custom_url.lstrip("@")
        channel_url = _YT_CUSTOM_URL.format(handle=handle)
    else:
        channel_url = _YT_CHANNEL_URL.format(channel_id=channel_id)

    about_url = f"https://www.youtube.com/channel/{channel_id}/about"

    subscriber_count = int(stats.get("subscriberCount", 0) or 0)
    total_views      = int(stats.get("viewCount", 0) or 0)
    video_count      = int(stats.get("videoCount", 0) or 0)
    hidden_subs      = stats.get("hiddenSubscriberCount", False)

    keywords = branding.get("keywords", "")

    return {
        "channel_id":       channel_id,
        "channel_name":     title,
        "channel_url":      channel_url,
        "about_url":        about_url,
        "custom_url":       custom_url,
        "description":      description,
        "country":          country,
        "subscriber_count": subscriber_count,
        "total_views":      total_views,
        "video_count":      video_count,
        "hidden_subs":      hidden_subs,
        "keywords":         keywords,
    }


def fetch_channel_stats(channel_records: list[dict]) -> list[dict[str, Any]]:
    """
    Given a list of {"channel_id": ..., "niche": ...} records,
    return enriched records with full channel statistics.

    Parameters
    ----------
    channel_records : list[dict]
        Output from search_channels.search_channels_by_keywords()

    Returns
    -------
    list[dict]  – one dict per channel with statistics merged in.
    """
    if not channel_records:
        return []

    client = _build_youtube_client()

    # Build lookup: channel_id → niche (preserves niche labels from search)
    niche_map: dict[str, str] = {
        r["channel_id"]: r["niche"] for r in channel_records
    }
    all_ids = list(niche_map.keys())

    enriched: list[dict] = []

    for i, batch in enumerate(_chunks(all_ids, 50), start=1):
        logger.info(
            "Fetching stats batch %d (%d channels) …", i, len(batch)
        )
        items = _fetch_batch(client, batch)

        for item in items:
            parsed = _parse_channel_item(item)
            parsed["niche"] = niche_map.get(parsed["channel_id"], "")
            enriched.append(parsed)

        time.sleep(DELAY_BETWEEN_REQUESTS)

    logger.info("Stats fetched for %d channels.", len(enriched))
    return enriched
