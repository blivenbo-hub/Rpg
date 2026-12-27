"""Shared UTC midnight and unconditional offline catch-up helpers for Phase 1."""

from __future__ import annotations

import datetime
from typing import Any

from shop_system import current_midnight_key, next_midnight_iso


def utc_day_state(now: datetime.datetime | None = None) -> dict[str, str]:
    """Return canonical UTC day key and next UTC midnight ISO timestamp."""
    return {
        "day_key": current_midnight_key(now),
        "next_reset_iso": next_midnight_iso(now),
    }


def can_claim_daily_lock(last_day_key: str | None, now: datetime.datetime | None = None) -> bool:
    """Return True if a once-per-UTC-day activity (gauntlet/training) is available."""
    today_key = current_midnight_key(now)
    return (last_day_key or "") != today_key


def should_run_offline_catchup(has_saved_party: bool, elapsed_seconds: float, min_seconds: float = 60.0) -> bool:
    """Offline adventuring triggers unconditionally when a saved party exists and time elapsed."""
    return bool(has_saved_party) and float(elapsed_seconds) >= float(min_seconds)


def apply_farm_payout_to_save_payload(payload: dict[str, Any], payout: dict[str, int]) -> dict[str, Any]:
    """Merge farm/fishing/casino currency deltas into a save payload wallet dict."""
    wallet = payload.setdefault("wallet", {})
    for key in ("silver", "gold", "platinum", "gem"):
        wallet[key] = int(wallet.get(key, 0) or 0) + int(payout.get(key, 0) or 0)
    return payload
