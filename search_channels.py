"""
search_channels.py
──────────────────
Search YouTube for channels matching niche keywords via the Data API v3.
Returns a deduplicated list of channel IDs with their associated niche label.
"""

from __future__ import annotations

import logging
import time
from typing import Generator

import googleapiclient.discovery
import googleapiclient.errors

from config import (
    YOUTUBE_API_KEY,
    YOUTUBE_API_SERVICE_NAME,
    YOUTUBE_API_VERSION,
    SEARCH_KEYWORDS,
    MAX_RESULTS_PER_KEYWORD,
    DELAY_BETWEEN_REQUESTS,
    MAX_RETRIES,
    RETRY_BACKOFF,
)

logger = logging.getLogger(__name__)


def _build_youtube_client():
    """Build and return an authenticated YouTube API client."""
    return googleapiclient.discovery.build(
        YOUTUBE_API_SERVICE_NAME,
        YOUTUBE_API_VERSION,
        developerKey=YOUTUBE_API_KEY,
        cache_discovery=False,
    )


def _search_page(
    client,
    keyword: str,
    page_token: str | None = None,
) -> tuple[list[dict], str | None]:
    """
    Fetch one page of YouTube channel search results.

    Returns
    -------
    (items, next_page_token)
    """
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            request = client.search().list(
                q=keyword,
                type="channel",
                part="snippet",
                maxResults=min(MAX_RESULTS_PER_KEYWORD, 50),
                pageToken=page_token,
            )
            response = request.execute()
            items = response.get("items", [])
            next_token = response.get("nextPageToken")
            return items, next_token
        except googleapiclient.errors.HttpError as exc:
            status = exc.resp.status
            if status == 403:
                logger.error("YouTube API quota exceeded. Stopping search.")
                raise
            wait = RETRY_BACKOFF ** attempt
            logger.warning(
                "HTTP %s on attempt %d/%d for keyword '%s'. Retrying in %.1fs …",
                status, attempt, MAX_RETRIES, keyword, wait,
            )
            time.sleep(wait)
    return [], None


def search_channels_by_keywords(
    keywords: list[str] | None = None,
) -> list[dict]:
    """
    Search YouTube for channels matching each keyword.

    Returns
    -------
    List of dicts: {"channel_id": str, "niche": str}
    """
    if not YOUTUBE_API_KEY:
        raise EnvironmentError(
            "YOUTUBE_API_KEY is not set. Check your .env file."
        )

    keywords = keywords or SEARCH_KEYWORDS
    client = _build_youtube_client()
    seen: set[str] = set()
    results: list[dict] = []

    for keyword in keywords:
        logger.info("Searching keyword: '%s'", keyword)
        collected = 0
        page_token: str | None = None

        while collected < MAX_RESULTS_PER_KEYWORD:
            items, page_token = _search_page(client, keyword, page_token)

            for item in items:
                channel_id: str = item.get("snippet", {}).get("channelId", "")
                if not channel_id or channel_id in seen:
                    continue
                seen.add(channel_id)
                results.append({"channel_id": channel_id, "niche": keyword})
                collected += 1

            logger.debug(
                "  '%s' → %d channels so far (page_token=%s)",
                keyword, collected, page_token,
            )

            time.sleep(DELAY_BETWEEN_REQUESTS)

            if not page_token:
                break

        logger.info("  '%s' → %d unique channels found", keyword, collected)

    logger.info("Total unique channels discovered: %d", len(results))
    return results


def iter_channel_ids(
    keywords: list[str] | None = None,
) -> Generator[dict, None, None]:
    """Generator version of search_channels_by_keywords."""
    yield from search_channels_by_keywords(keywords)
