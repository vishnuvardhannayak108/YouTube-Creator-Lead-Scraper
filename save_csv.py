"""
save_csv.py
───────────
Persist leads to:
  • Local CSV files   (always)
  • Google Sheets     (optional, GOOGLE_SHEETS_ENABLED=true)
  • Airtable          (optional, AIRTABLE_ENABLED=true)
  • n8n webhook       (optional, N8N_WEBHOOK_ENABLED=true)
  • AI lead scoring   (optional, OPENAI_ENABLED=true)
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import pandas as pd
import requests

from config import (
    DATA_DIR,
    RAW_CHANNELS_CSV,
    FILTERED_CHANNELS_CSV,
    LEADS_CSV,
    GOOGLE_SHEETS_ENABLED,
    GOOGLE_SHEETS_CREDENTIALS,
    GOOGLE_SHEETS_SPREADSHEET_ID,
    GOOGLE_SHEETS_WORKSHEET,
    AIRTABLE_ENABLED,
    AIRTABLE_API_KEY,
    AIRTABLE_BASE_ID,
    AIRTABLE_TABLE_NAME,
    N8N_WEBHOOK_ENABLED,
    N8N_WEBHOOK_URL,
    OPENAI_ENABLED,
    OPENAI_API_KEY,
    OPENAI_MODEL,
)

logger = logging.getLogger(__name__)

# ── Column order for the final leads CSV ─────────────────────────────────────
LEAD_COLUMNS = [
    "channel_name",
    "channel_url",
    "subscriber_count",
    "total_views",
    "video_count",
    "country",
    "niche",
    "email",
    "website",
    "instagram",
    "twitter",
    "linkedin",
    "tiktok",
    "facebook",
    "lead_score",
    "lead_tier",
    "about_url",
    "channel_id",
]

os.makedirs(DATA_DIR, exist_ok=True)


# ── Local CSV ─────────────────────────────────────────────────────────────────

def _to_df(records: list[dict[str, Any]], columns: list[str] | None = None) -> pd.DataFrame:
    df = pd.DataFrame(records)
    if columns:
        for col in columns:
            if col not in df.columns:
                df[col] = ""
        df = df[[c for c in columns if c in df.columns]]
    return df


def save_raw_channels(channels: list[dict[str, Any]]) -> None:
    df = _to_df(channels)
    df.to_csv(RAW_CHANNELS_CSV, index=False)
    logger.info("Saved %d raw channels → %s", len(df), RAW_CHANNELS_CSV)


def save_filtered_channels(channels: list[dict[str, Any]]) -> None:
    df = _to_df(channels)
    df.to_csv(FILTERED_CHANNELS_CSV, index=False)
    logger.info("Saved %d filtered channels → %s", len(df), FILTERED_CHANNELS_CSV)


def save_leads(leads: list[dict[str, Any]]) -> None:
    df = _to_df(leads, LEAD_COLUMNS)
    df.to_csv(LEADS_CSV, index=False)
    logger.info("Saved %d leads → %s", len(df), LEADS_CSV)


# ── AI Lead Scoring ───────────────────────────────────────────────────────────

def _score_lead(lead: dict[str, Any]) -> tuple[int, str]:
    """
    Heuristic scoring (0-100).
    If OPENAI_ENABLED, delegates to GPT for nuanced scoring.
    """
    if OPENAI_ENABLED and OPENAI_API_KEY:
        return _gpt_score_lead(lead)
    return _heuristic_score(lead)


def _heuristic_score(lead: dict) -> tuple[int, str]:
    score = 0
    if lead.get("email"):
        score += 40
    if lead.get("website"):
        score += 15
    if lead.get("instagram") or lead.get("twitter"):
        score += 10
    if lead.get("linkedin"):
        score += 10
    subs = int(lead.get("subscriber_count", 0) or 0)
    if subs >= 100_000:
        score += 25
    elif subs >= 50_000:
        score += 20
    elif subs >= 20_000:
        score += 10

    tier = "Hot" if score >= 70 else ("Warm" if score >= 40 else "Cold")
    return score, tier


def _gpt_score_lead(lead: dict) -> tuple[int, str]:
    import openai
    client = openai.OpenAI(api_key=OPENAI_API_KEY)
    prompt = (
        "You are a lead quality analyst. Score this YouTube channel lead from 0-100 "
        "based on outreach potential, then output JSON only: "
        '{"score": <int>, "tier": "<Hot|Warm|Cold>", "reason": "<short>"}\n\n'
        f"Lead data:\n{json.dumps(lead, ensure_ascii=False)}"
    )
    try:
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=100,
            temperature=0,
        )
        raw = resp.choices[0].message.content.strip()
        data = json.loads(raw)
        return int(data.get("score", 0)), data.get("tier", "Cold")
    except Exception as exc:
        logger.warning("GPT scoring failed: %s — falling back to heuristic.", exc)
        return _heuristic_score(lead)


def enrich_with_scores(leads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for lead in leads:
        score, tier = _score_lead(lead)
        lead["lead_score"] = score
        lead["lead_tier"] = tier
    return leads


# ── Google Sheets ─────────────────────────────────────────────────────────────

def export_to_google_sheets(leads: list[dict[str, Any]]) -> None:
    if not GOOGLE_SHEETS_ENABLED:
        return
    try:
        import gspread
        from google.oauth2.service_account import Credentials

        scopes = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ]
        creds = Credentials.from_service_account_file(
            GOOGLE_SHEETS_CREDENTIALS, scopes=scopes
        )
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(GOOGLE_SHEETS_SPREADSHEET_ID)
        worksheet = sh.worksheet(GOOGLE_SHEETS_WORKSHEET)

        df = _to_df(leads, LEAD_COLUMNS).fillna("")
        worksheet.clear()
        worksheet.update(
            [df.columns.tolist()] + df.values.tolist()
        )
        logger.info(
            "Exported %d leads to Google Sheets (ID=%s, sheet=%s).",
            len(leads), GOOGLE_SHEETS_SPREADSHEET_ID, GOOGLE_SHEETS_WORKSHEET,
        )
    except ImportError:
        logger.error("gspread/google-auth not installed. Run: pip install gspread google-auth")
    except Exception as exc:
        logger.error("Google Sheets export failed: %s", exc)


# ── Airtable ──────────────────────────────────────────────────────────────────

def export_to_airtable(leads: list[dict[str, Any]]) -> None:
    if not AIRTABLE_ENABLED:
        return
    url = f"https://api.airtable.com/v0/{AIRTABLE_BASE_ID}/{AIRTABLE_TABLE_NAME}"
    headers = {
        "Authorization": f"Bearer {AIRTABLE_API_KEY}",
        "Content-Type": "application/json",
    }
    # Airtable batch limit: 10 records per request
    batch_size = 10
    total_pushed = 0
    for i in range(0, len(leads), batch_size):
        batch = leads[i : i + batch_size]
        records = [{"fields": {k: str(v) for k, v in lead.items() if v}} for lead in batch]
        try:
            resp = requests.post(url, headers=headers, json={"records": records}, timeout=15)
            resp.raise_for_status()
            total_pushed += len(batch)
        except Exception as exc:
            logger.error("Airtable batch %d failed: %s", i // batch_size + 1, exc)
    logger.info("Pushed %d/%d leads to Airtable.", total_pushed, len(leads))


# ── n8n Webhook ───────────────────────────────────────────────────────────────

def send_to_n8n_webhook(leads: list[dict[str, Any]]) -> None:
    if not N8N_WEBHOOK_ENABLED or not N8N_WEBHOOK_URL:
        return
    try:
        resp = requests.post(
            N8N_WEBHOOK_URL,
            json={"leads": leads, "count": len(leads)},
            timeout=30,
        )
        resp.raise_for_status()
        logger.info("Sent %d leads to n8n webhook (%s).", len(leads), N8N_WEBHOOK_URL)
    except Exception as exc:
        logger.error("n8n webhook failed: %s", exc)


# ── Master export ─────────────────────────────────────────────────────────────

def export_all(leads: list[dict[str, Any]]) -> None:
    """
    Run every enabled export:
      1. AI lead scoring
      2. Local CSV
      3. Google Sheets
      4. Airtable
      5. n8n webhook
    """
    leads = enrich_with_scores(leads)
    save_leads(leads)
    export_to_google_sheets(leads)
    export_to_airtable(leads)
    send_to_n8n_webhook(leads)
    logger.info("All exports complete.")
