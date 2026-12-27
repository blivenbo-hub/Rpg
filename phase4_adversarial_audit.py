"""Phase 4 adversarial audit & expanded smoke suite for Pocket Party RPG."""

from __future__ import annotations

import datetime
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from architecture_bridge import (
    apply_farm_payout_to_save_payload,
    can_claim_daily_lock,
    should_run_offline_catchup,
    utc_day_state,
)
from combat_phase3_adapter import (
    SummonState,
    apply_party_heal,
    build_starting_loadout,
    can_use_in_combat_action,
    promote_frontline_on_kill,
    resolve_targets,
    trigger_offline_catchup_on_load,
)
from farm import credit_wallet_from_farm, sell_fish_for_rpg_currency
from modules import record_module_exp_isolated
from modules.game import GauntletSession, reward_tier_for_kills
from modules.maze import MazeExplorationSession
from modules.train import consume_training_daily_lock, sync_training_exhaustion
from save_load import (
    _normalize_cauldron,
    _normalize_daily_locks,
    _normalize_module_ledger,
    load_daily_locks,
    load_dragon_cauldron,
    load_module_exp_ledger,
)
from slots_shop_save_patch import migrate_legacy_shop_save
from world_quests_phase3 import (
    MutableWorldMap,
    QuestLineTracker,
    uncapped_enemy_power,
    uncapped_xp_to_next_level,
)


def audit_save_corruption_and_migration() -> list[str]:
    findings: list[str] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        base = Path(tmpdir)

        # 1. Truncated / invalid JSON must fail closed to safe defaults.
        bad_save = base / "corrupt_save.json"
        bad_save.write_text("{not valid json", encoding="utf-8")
        assert load_dragon_cauldron(bad_save) == {"silver": 0, "gold": 0, "platinum": 0, "gem": 0}
        assert load_module_exp_ledger(bad_save) == {"maze": 0, "gauntlet": 0, "train": 0}
        assert load_daily_locks(bad_save) == {}

        # 2. Adversarial types (booleans, negatives, non-dict payloads) must normalize cleanly.
        assert _normalize_cauldron({"silver": True, "gold": -50, "platinum": "10", "gem": 3}) == {
            "silver": 0,
            "gold": 0,
            "platinum": 0,
            "gem": 3,
        }
        assert _normalize_module_ledger({"maze": -5, "gauntlet": False, "train": 42}) == {
            "maze": 0,
            "gauntlet": 0,
            "train": 42,
        }
        assert _normalize_daily_locks(["invalid"]) == {}

        # 3. Legacy shop migration survives missing/corrupt files and preserves stock.
        assert migrate_legacy_shop_save(base / "missing_shop.json") == {}
        legacy_shop = base / "pocket_party_shop.json"
        legacy_shop.write_text(
            json.dumps({"version": 1, "city_stock": {"Oakhaven": ["iron_sword"]}}),
            encoding="utf-8",
        )
        migrated = migrate_legacy_shop_save(legacy_shop)
        assert migrated["schema_version"] == 2
        assert migrated["city_stock"]["Oakhaven"] == ["iron_sword"]

        # 4. Farm/casino currency merge must clamp/coerce non-positive or missing fields safely.
        merged = apply_farm_payout_to_save_payload({"wallet": {"silver": 10}}, {"silver": 25, "gold": 2})
        assert merged["wallet"]["silver"] == 35 and merged["wallet"]["gold"] == 2
        findings.append("save_corruption_and_migration: OK")
    return findings


def audit_daily_locks_and_offline_catchup() -> list[str]:
    findings: list[str] = []
    # UTC-midnight boundary across a negative-offset timezone (19:30 EST == 00:30 UTC next day).
    zoned_dt = datetime.datetime(
        2026,
        12,
        27,
        19,
        30,
        0,
        tzinfo=datetime.timezone(datetime.timedelta(hours=-5)),
    )
    assert utc_day_state(zoned_dt)["day_key"] == "2026-12-28"
    assert can_claim_daily_lock("2026-12-27", now=zoned_dt) is True
    assert can_claim_daily_lock("2026-12-28", now=zoned_dt) is False

    # Gauntlet 1x/day lock + kill-streak reward escalation.
    locks: dict[str, str] = {}
    ledger: dict[str, int] = {}
    day1 = datetime.datetime(2026, 12, 27, 15, 0, tzinfo=datetime.timezone.utc)
    day2 = datetime.datetime(2026, 12, 28, 0, 10, tzinfo=datetime.timezone.utc)

    run = GauntletSession()
    assert run.can_start(locks, now=day1) is True
    for _ in range(16):
        run.record_kill(module_ledger=ledger)
    finished = run.finish_run(locks, module_ledger=ledger, now=day1)
    assert finished.allowed is True and finished.tier == "MYTHIC"
    assert GauntletSession().finish_run(locks, module_ledger=ledger, now=day1).allowed is False
    assert GauntletSession().can_start(locks, now=day2) is True

    # Training exhaustion syncs with UTC day locks.
    player = SimpleNamespace(exhausted=False, daily_locks=locks, module_exp_ledger=ledger)
    assert sync_training_exhaustion(player, locks, now=day1) is False
    consume_training_daily_lock(player, locks, ledger, exp_gain=20, now=day1)
    assert player.exhausted is True
    assert sync_training_exhaustion(player, locks, now=day2) is False

    # Offline catch-up runs unconditionally when a saved party exists.
    assert should_run_offline_catchup(True, 120.0) is True
    assert should_run_offline_catchup(False, 99999.0) is False
    calls: list[float] = []
    trigger_offline_catchup_on_load(True, 600.0, calls.append)
    assert calls == [600.0]

    # Farm currency isolation & wallet crediting.
    wallet = SimpleNamespace(silver=0, gold=0, platinum=0, gem=0)
    credit_wallet_from_farm(wallet, sell_fish_for_rpg_currency("COMMON", 2, base_silver=15))
    credit_wallet_from_farm(wallet, sell_fish_for_rpg_currency("LEGENDARY", 4, base_silver=50))
    assert wallet.silver == 30 and wallet.gold >= 1
    assert record_module_exp_isolated(ledger, "maze", 10) == ledger["maze"]
    assert reward_tier_for_kills(0)[0] == "COMMON"
    findings.append("daily_locks_and_offline_catchup: OK")
    return findings


def audit_combat_world_and_scaling_edges() -> list[str]:
    findings: list[str] = []
    # Empty/all-dead enemy lists and out-of-range target indices must not crash.
    assert resolve_targets([], "all") == []
    dead = [SimpleNamespace(name="Dead", hp=0)]
    assert resolve_targets(dead, "single", 99) == []
    assert promote_frontline_on_kill(dead) == []

    # Camp rest/heal is blocked in combat; summon caps are strictly enforced.
    assert can_use_in_combat_action("rest") is False
    assert can_use_in_combat_action("REST/HEAL") is False
    assert can_use_in_combat_action("spell") is True

    summons = SummonState()
    summons.set_golem("Stone Golem")
    summons.set_golem("Runed Golem")
    assert summons.active_golem == "Runed Golem"
    for idx in range(5):
        summons.add_spirit_guardian(f"Spirit_{idx}")
    assert len(summons.spirit_guardians) == 3

    alch = build_starting_loadout("alchemist")
    sham = build_starting_loadout("shaman")
    assert alch.aura == "Golem Aura" and sham.aura == "Spirit Guide Aura"

    # Party heal returns actual HP restored, not raw post-heal sum.
    party = [SimpleNamespace(current_hp=95, max_hp=100), SimpleNamespace(current_hp=50, max_hp=100)]
    assert apply_party_heal(party, 20, targets="all") == 25

    # Non-main questline lock blocks second side line while keeping bounties open.
    tracker = QuestLineTracker(active_main_quest_ids=["MQ_1"])
    assert tracker.start_side_questline("SIDE_1")[0] is True
    assert tracker.start_side_questline("SIDE_2")[0] is False
    assert tracker.can_accept_bounty() is True
    assert tracker.complete_side_questline("SIDE_1") is True
    assert tracker.start_side_questline("SIDE_2")[0] is True

    # Mutable world cycles finished quest lairs while leaving cities intact.
    world = MutableWorldMap(seed=99)
    loc = world.spawn_mutable_location(party_level=5, kind="encampment", quest_id="Q_DONE")
    assert world.retire_finished_quest_locations(set()) == 1
    assert loc.location_id not in world.nodes

    # Uncapped scaling remains monotonic at high levels.
    assert uncapped_enemy_power(15, 250) > uncapped_enemy_power(15, 100) > uncapped_enemy_power(15, 1)
    assert uncapped_xp_to_next_level(250) > uncapped_xp_to_next_level(100)
    findings.append("combat_world_and_scaling_edges: OK")
    return findings


def main() -> int:
    results = [
        *audit_save_corruption_and_migration(),
        *audit_daily_locks_and_offline_catchup(),
        *audit_combat_world_and_scaling_edges(),
    ]
    for item in results:
        print(f"[PASS] {item}")

    # Maze smoke check for dead-end chest grants and danger cadence.
    maze = MazeExplorationSession(area_name="Deep Crypt", danger_level=7, seed=11)
    chests = 0
    for i in range(30):
        step = maze.step(["left", "right", "straight"][i % 3])
        if step.chest_found:
            chests += 1
    assert chests >= 2
    print("[PASS] maze_dead_end_chests: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
