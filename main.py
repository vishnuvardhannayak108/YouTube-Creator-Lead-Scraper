"""
main.py
───────
YouTube Creator Lead Scraper — Production Entry Point

Workflow
────────
1.  Search YouTube for niche keywords → raw channel IDs
2.  Fetch channel statistics (batch API calls, 50/request)
3.  Save raw channel list to CSV
4.  Apply subscriber / activity filters
5.  Save filtered channel list to CSV
6.  Scrape About pages with async Playwright
7.  Export leads to CSV / Google Sheets / Airtable / n8n

Usage
─────
    python main.py                          # default keywords & subscriber range
    python main.py --min 5000 --max 100000  # custom subscriber range
    python main.py --keyword "map animation" "geo layer"
    python main.py --skip-scrape            # API-only run (no Playwright)
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time

from config import (
    YOUTUBE_API_KEY,
    SEARCH_KEYWORDS,
    MIN_SUBSCRIBERS,
    MAX_SUBSCRIBERS,
    LOG_LEVEL,
    DATA_DIR,
)
from search_channels    import search_channels_by_keywords
from fetch_channel_stats import fetch_channel_stats
from filters            import apply_all_filters
from scrape_about       import scrape_about_pages
from save_csv           import save_raw_channels, save_filtered_channels, export_all
from dashboard_sync     import (
    start_run,
    update_stage,
    update_counts,
    set_progress,
    append_lead,
    complete_run,
    fail_run,
)

# ── Logging setup ─────────────────────────────────────────────────────────────

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(DATA_DIR, "scraper.log"), encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")

os.makedirs(DATA_DIR, exist_ok=True)


# ── CLI ───────────────────────────────────────────────────────────────────────

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="YouTube Creator Lead Scraper",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--keywords", "-k",
        nargs="+",
        default=SEARCH_KEYWORDS,
        help="Niche keywords to search on YouTube",
    )
    parser.add_argument(
        "--min", dest="min_subs",
        type=int,
        default=MIN_SUBSCRIBERS,
        help="Minimum subscriber count",
    )
    parser.add_argument(
        "--max", dest="max_subs",
        type=int,
        default=MAX_SUBSCRIBERS,
        help="Maximum subscriber count",
    )
    parser.add_argument(
        "--min-videos",
        type=int,
        default=5,
        help="Minimum number of uploaded videos",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=3,
        help="Parallel Playwright browser tabs",
    )
    parser.add_argument(
        "--skip-scrape",
        action="store_true",
        help="Skip Playwright scraping (API-only run)",
    )
    return parser.parse_args()


# ── Main pipeline ─────────────────────────────────────────────────────────────

def run(args: argparse.Namespace) -> None:
    start_time = time.perf_counter()

    # ── Guard: API key ────────────────────────────────────────────────────────
    if not YOUTUBE_API_KEY:
        logger.error(
            "YOUTUBE_API_KEY is not set.\n"
            "Create a .env file with YOUTUBE_API_KEY=<your_key> and retry."
        )
        sys.exit(1)

    start_run(
        keywords=args.keywords,
        min_subs=args.min_subs,
        max_subs=args.max_subs,
        min_videos=args.min_videos,
        concurrency=args.concurrency,
        skip_scrape=args.skip_scrape,
    )

    logger.info("=" * 60)
    logger.info("YouTube Creator Lead Scraper — starting")
    logger.info("Keywords  : %s", args.keywords)
    logger.info("Subs range: %d – %d", args.min_subs, args.max_subs)
    logger.info("=" * 60)

    try:
        # ── Step 1: Search ────────────────────────────────────────────────────────
        update_stage("searching", "Searching YouTube for channels.")
        logger.info("STEP 1 — Searching YouTube for channels …")
        raw_records = search_channels_by_keywords(args.keywords)
        if not raw_records:
            logger.warning("No channels found. Check your keywords or API key.")
            fail_run("No channels found for the selected keywords.")
            sys.exit(0)

        # ── Step 2: Fetch statistics ──────────────────────────────────────────────
        update_stage("fetching", "Fetching channel statistics.")
        logger.info("STEP 2 — Fetching channel statistics …")
        channels_with_stats = fetch_channel_stats(raw_records)
        update_counts(raw_channels=len(channels_with_stats))

        # ── Step 3: Save raw ──────────────────────────────────────────────────────
        logger.info("STEP 3 — Saving raw channel list …")
        save_raw_channels(channels_with_stats)

        # ── Step 4: Filter ────────────────────────────────────────────────────────
        update_stage("filtering", "Applying channel filters.")
        logger.info("STEP 4 — Applying filters …")
        filtered = apply_all_filters(
            channels_with_stats,
            min_subs=args.min_subs,
            max_subs=args.max_subs,
            min_videos=args.min_videos,
        )
        update_counts(filtered_channels=len(filtered))
        if not filtered:
            logger.warning(
                "No channels remain after filtering. Try relaxing --min / --max."
            )
            fail_run("No channels remain after filtering.")
            sys.exit(0)

        # ── Step 5: Save filtered ─────────────────────────────────────────────────
        logger.info("STEP 5 — Saving filtered channel list …")
        save_filtered_channels(filtered)

        # ── Step 6: Scrape About pages ────────────────────────────────────────────
        leads: list[dict] = []
        if args.skip_scrape:
            update_stage("exporting", "Scraping skipped. Preparing export.")
            logger.info("STEP 6 — Scraping SKIPPED (--skip-scrape flag).")
            leads = filtered
            set_progress(len(leads), len(leads))
        else:
            update_stage("scraping", "Scraping About pages for live lead details.")
            logger.info("STEP 6 — Scraping About pages with Playwright …")

            def _on_lead(lead: dict) -> None:
                leads.append(lead)
                append_lead(lead)
                set_progress(len(leads), len(filtered))

            leads = scrape_about_pages(
                filtered,
                concurrency=args.concurrency,
                on_lead=_on_lead,
            )

        # ── Step 7: Export ────────────────────────────────────────────────────────
        update_stage("exporting", f"Exporting {len(leads)} leads.")
        logger.info("STEP 7 — Exporting %d leads …", len(leads))
        export_all(leads)
        complete_run(leads)

    except Exception as exc:
        fail_run(str(exc))
        raise

    elapsed = time.perf_counter() - start_time
    logger.info("=" * 60)
    logger.info(
        "Done. %d leads exported in %.1f seconds.", len(leads), elapsed
    )
    logger.info("=" * 60)


if __name__ == "__main__":
    run(_parse_args())
