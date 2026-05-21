"""
scrape_about.py
───────────────
Async Playwright-based scraper that visits each channel's About page,
extracts raw text / links, then calls extract_emails.extract_all() to
parse emails, websites, and social links.

Design decisions
────────────────
• async_playwright with a single persistent browser context to reuse cookies
  and reduce fingerprinting noise.
• Rotating User-Agent per page visit.
• Configurable delay + retry per page.
• Returns enriched channel dicts — never modifies the originals.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any, Callable

from playwright.async_api import (
    async_playwright,
    Browser,
    BrowserContext,
    Page,
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError,
)

from config import (
    PLAYWRIGHT_HEADLESS,
    PLAYWRIGHT_TIMEOUT,
    ROTATING_USER_AGENTS,
    DELAY_BETWEEN_PAGES,
    MAX_RETRIES,
    RETRY_BACKOFF,
)
from extract_emails import extract_all

logger = logging.getLogger(__name__)

# Selector that YouTube renders the About / description section inside
_ABOUT_SELECTORS = [
    "#description-container",
    "ytd-channel-about-metadata-renderer",
    "#channel-description",
    "#about-description",
    "yt-formatted-string#description",
]

_LINKS_SELECTOR = "a[href]"


async def _get_page_text_and_links(page: Page, url: str) -> str:
    """
    Navigate to *url*, wait for the About section to load, and return
    the concatenated text + all href values found on the page.
    """
    await page.goto(url, wait_until="domcontentloaded", timeout=PLAYWRIGHT_TIMEOUT)

    # Give JS-rendered content time to hydrate
    await asyncio.sleep(2)

    # Try to grab the About text block
    raw_text = ""
    for selector in _ABOUT_SELECTORS:
        try:
            el = await page.query_selector(selector)
            if el:
                raw_text = await el.inner_text()
                break
        except Exception:
            continue

    # Fallback: grab ALL visible text from the page body
    if not raw_text:
        raw_text = await page.inner_text("body")

    # Collect all href links (social / website links live here)
    anchors = await page.query_selector_all(_LINKS_SELECTOR)
    hrefs: list[str] = []
    for a in anchors:
        href = await a.get_attribute("href")
        if href:
            # YouTube wraps external links: /redirect?q=<encoded_url>
            if "/redirect" in href and "q=" in href:
                from urllib.parse import unquote, urlparse, parse_qs
                qs = parse_qs(urlparse(href).query)
                decoded = qs.get("q", [""])[0]
                if decoded:
                    hrefs.append(unquote(decoded))
            else:
                hrefs.append(href)

    combined = raw_text + "\n" + "\n".join(hrefs)
    return combined


async def _scrape_channel(
    context: BrowserContext,
    channel: dict[str, Any],
    on_lead: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Open the About page for one channel; return enriched dict."""
    about_url: str = channel.get("about_url", "")
    if not about_url:
        logger.warning("No about_url for '%s'", channel.get("channel_name"))
        return channel

    page: Page = await context.new_page()

    # Rotate User-Agent per tab
    ua = random.choice(ROTATING_USER_AGENTS)
    await page.set_extra_http_headers({"User-Agent": ua})

    enriched = dict(channel)  # shallow copy – don't mutate original
    enriched.update({
        "email": "", "website": "", "instagram": "",
        "twitter": "", "linkedin": "", "tiktok": "", "facebook": "",
    })

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            text = await _get_page_text_and_links(page, about_url)
            extracted = extract_all(text)
            enriched.update({
                "email":     extracted["email"],
                "website":   extracted["website"],
                "instagram": extracted["instagram"],
                "twitter":   extracted["twitter"],
                "linkedin":  extracted["linkedin"],
                "tiktok":    extracted["tiktok"],
                "facebook":  extracted["facebook"],
            })
            logger.info(
                "✓ '%s' | email=%s | website=%s",
                channel.get("channel_name", about_url),
                extracted["email"] or "—",
                extracted["website"] or "—",
            )
            break
        except PlaywrightTimeoutError:
            wait = RETRY_BACKOFF ** attempt
            logger.warning(
                "Timeout scraping '%s' (attempt %d/%d). Waiting %.1fs …",
                about_url, attempt, MAX_RETRIES, wait,
            )
            await asyncio.sleep(wait)
        except PlaywrightError as exc:
            logger.warning("Playwright disconnected while scraping '%s': %s", about_url, exc)
            break
        except Exception as exc:
            logger.error("Error scraping '%s': %s", about_url, exc)
            break

    try:
        await page.close()
    except PlaywrightError as exc:
        logger.warning("Ignoring page close failure for '%s': %s", about_url, exc)
    except Exception as exc:
        logger.warning("Ignoring unexpected page close failure for '%s': %s", about_url, exc)
    if on_lead:
        on_lead(enriched)
    await asyncio.sleep(DELAY_BETWEEN_PAGES + random.uniform(0, 1))
    return enriched


async def _scrape_all_async(
    channels: list[dict[str, Any]],
    concurrency: int = 3,
    on_lead: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    """
    Launch a browser and scrape all channels with bounded concurrency.
    """
    results: list[dict[str, Any]] = []

    async with async_playwright() as pw:
        browser: Browser = await pw.chromium.launch(headless=PLAYWRIGHT_HEADLESS)
        context: BrowserContext = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            java_script_enabled=True,
            ignore_https_errors=True,
        )

        semaphore = asyncio.Semaphore(concurrency)

        async def _guarded(ch: dict) -> dict:
            async with semaphore:
                try:
                    return await _scrape_channel(context, ch, on_lead=on_lead)
                except PlaywrightError as exc:
                    logger.warning(
                        "Skipping '%s' after Playwright driver error: %s",
                        ch.get("channel_name") or ch.get("about_url"),
                        exc,
                    )
                    return dict(ch)
                except Exception as exc:
                    logger.error(
                        "Skipping '%s' after unexpected scrape error: %s",
                        ch.get("channel_name") or ch.get("about_url"),
                        exc,
                    )
                    return dict(ch)

        tasks = [_guarded(ch) for ch in channels]
        results = await asyncio.gather(*tasks)

        try:
            await context.close()
        except PlaywrightError as exc:
            logger.warning("Ignoring browser context close failure: %s", exc)
        try:
            await browser.close()
        except PlaywrightError as exc:
            logger.warning("Ignoring browser close failure: %s", exc)

    return list(results)


def scrape_about_pages(
    channels: list[dict[str, Any]],
    concurrency: int = 3,
    on_lead: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    """
    Synchronous entry point.

    Parameters
    ----------
    channels    : filtered channel dicts from filters.apply_all_filters()
    concurrency : max parallel browser tabs

    Returns
    -------
    Enriched channel dicts with contact/social fields added.
    """
    if not channels:
        logger.warning("scrape_about_pages() received empty channel list.")
        return []

    logger.info(
        "Scraping About pages for %d channels (concurrency=%d) …",
        len(channels), concurrency,
    )
    return asyncio.run(_scrape_all_async(channels, concurrency, on_lead=on_lead))
