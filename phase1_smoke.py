"""Focused verification for Phase 1 bridges without touching core save/shop tests."""

import datetime
from types import SimpleNamespace

from architecture_bridge import (
    apply_farm_payout_to_save_payload,
    can_claim_daily_lock,
    should_run_offline_catchup,
    utc_day_state,
)
from farm import credit_wallet_from_farm, sell_fish_for_rpg_currency
from modules import record_module_exp_isolated


def main() -> None:
    # Farm -> RPG currency (Silver for common, Gold for rare+)
    common_payout = sell_fish_for_rpg_currency("COMMON", 3, base_silver=10)
    assert common_payout["silver"] == 30 and common_payout["gold"] == 0

    rare_payout = sell_fish_for_rpg_currency("RARE", 5, base_silver=20)
    assert rare_payout["gold"] == 4 and rare_payout["silver"] == 0

    wallet = SimpleNamespace(silver=5, gold=0, platinum=0, gem=0)
    credit_wallet_from_farm(wallet, common_payout)
    credit_wallet_from_farm(wallet, rare_payout)
    assert wallet.silver == 35 and wallet.gold == 4

    # Module EXP stays isolated from RPG LevelTrack
    ledger: dict[str, int] = {}
    assert record_module_exp_isolated(ledger, "maze", 50) == 50
    assert record_module_exp_isolated(ledger, "gauntlet", 120) == 120

    # UTC midnight lock & unconditional offline catch-up
    day_before = datetime.datetime(2026, 12, 26, 23, 0, tzinfo=datetime.timezone.utc)
    day_after = datetime.datetime(2026, 12, 27, 1, 0, tzinfo=datetime.timezone.utc)
    assert can_claim_daily_lock("2026-12-26", now=day_after) is True
    assert can_claim_daily_lock("2026-12-27", now=day_after) is False
    assert utc_day_state(day_before)["day_key"] == "2026-12-26"
    assert should_run_offline_catchup(True, 120.0) is True
    assert should_run_offline_catchup(False, 9999.0) is False

    merged = apply_farm_payout_to_save_payload({"wallet": {"silver": 10}}, {"silver": 15, "gold": 1})
    assert merged["wallet"]["silver"] == 25 and merged["wallet"]["gold"] == 1
    print("[PASS] Phase 1 bridges verified.")


if __name__ == "__main__":
    main()
