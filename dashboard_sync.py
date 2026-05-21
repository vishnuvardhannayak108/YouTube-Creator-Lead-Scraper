"""
dashboard_sync.py
─────────────────
Lightweight runtime state file for the Node.js dashboard.

The scraper updates this file as the automation runs so the dashboard can
show live progress, current leads, and run status without parsing logs.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

from config import DATA_DIR

os.makedirs(DATA_DIR, exist_ok=True)

DASHBOARD_STATE_FILE = os.path.join(DATA_DIR, "dashboard_state.json")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _default_state() -> dict[str, Any]:
    return {
        "status": "idle",
        "step": "idle",
        "message": "Waiting for a run to start.",
        "started_at": "",
        "updated_at": _now(),
        "finished_at": "",
        "keywords": [],
        "options": {},
        "counts": {
            "raw_channels": 0,
            "filtered_channels": 0,
            "leads": 0,
        },
        "progress": {
            "total": 0,
            "completed": 0,
        },
        "leads": [],
        "error": "",
    }


def _read_state() -> dict[str, Any]:
    if not os.path.exists(DASHBOARD_STATE_FILE):
        return _default_state()
    try:
        with open(DASHBOARD_STATE_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            state = _default_state()
            state.update(data)
            state.setdefault("counts", _default_state()["counts"].copy())
            state.setdefault("progress", _default_state()["progress"].copy())
            state.setdefault("leads", [])
            return state
    except Exception:
        pass
    return _default_state()


def _write_state(state: dict[str, Any]) -> None:
    state["updated_at"] = _now()
    tmp_file = f"{DASHBOARD_STATE_FILE}.tmp"
    with open(tmp_file, "w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2, ensure_ascii=False)
    os.replace(tmp_file, DASHBOARD_STATE_FILE)


def start_run(
    *,
    keywords: list[str],
    min_subs: int,
    max_subs: int,
    min_videos: int,
    concurrency: int,
    skip_scrape: bool,
) -> None:
    state = _default_state()
    state.update(
        {
            "status": "running",
            "step": "initializing",
            "message": "Starting automation run.",
            "started_at": _now(),
            "keywords": keywords,
            "options": {
                "min_subscribers": min_subs,
                "max_subscribers": max_subs,
                "min_videos": min_videos,
                "concurrency": concurrency,
                "skip_scrape": skip_scrape,
            },
        }
    )
    _write_state(state)


def update_stage(step: str, message: str, **extra: Any) -> None:
    state = _read_state()
    state["step"] = step
    state["message"] = message
    state.update(extra)
    _write_state(state)


def update_counts(**counts: int) -> None:
    state = _read_state()
    state["counts"].update({k: int(v) for k, v in counts.items() if v is not None})
    _write_state(state)


def set_progress(completed: int, total: int) -> None:
    state = _read_state()
    state["progress"] = {"completed": int(completed), "total": int(total)}
    _write_state(state)


def append_lead(lead: dict[str, Any]) -> None:
    state = _read_state()
    leads = state.setdefault("leads", [])
    leads.append(lead)
    state["counts"]["leads"] = len(leads)
    _write_state(state)


def complete_run(leads: list[dict[str, Any]]) -> None:
    state = _read_state()
    state.update(
        {
            "status": "done",
            "step": "exported",
            "message": f"Completed run with {len(leads)} leads.",
            "finished_at": _now(),
            "error": "",
            "leads": leads,
        }
    )
    state["counts"]["leads"] = len(leads)
    state["progress"] = {"completed": len(leads), "total": len(leads)}
    _write_state(state)


def fail_run(message: str) -> None:
    state = _read_state()
    state.update(
        {
            "status": "error",
            "step": "error",
            "message": message,
            "finished_at": _now(),
            "error": message,
        }
    )
    _write_state(state)


def get_state() -> dict[str, Any]:
    return _read_state()
