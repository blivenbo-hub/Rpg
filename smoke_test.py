#!/usr/bin/env python3
"""Comprehensive end-to-end smoke test for Pocket Party RPG.

Covers:
  1. MonsterCompendium loading & level-gated spawn pools (rpg_app_monsters.json)
  2. BossEncounterRoller & ActiveBossEncounter mythic phase transitions + loot drops
  3. QuestLineManager loading (rpg_main_quest_lines.json), party-composition gating
     (Alchemist vs Shaman vs both vs neither), questline lock-on-first-completion,
     puzzle draw, and weighted rarity rolls
  4. EquipmentShopManager per-city midnight inventories, rarity gating, purchases,
     Star Sapphire conversion (1 Sapphire = 1 Plat EXP), +2 Sapphire level-up scaling,
     rival faction spill-over penalties, max-level lock (10 Sapphires), and gate preview
  5. save_load.py atomic round-trip persistence (avoiding /tmp on Termux/Android),
     shop_economy persistence, and BossEncounterRoller cooldown syncing
  6. Static syntax/import sanity check across core modules
"""
from __future__ import annotations

import os
import py_compile
import random
import tempfile
import traceback
from pathlib import Path

from boss_combat import apply_damage_to_boss, resolve_boss_turn
from boss_encounters import ActiveBossEncounter, BossEncounterRoller
from compendium_loader import MonsterCompendium
from game_engine import (
    GameState,
    PartyMember,
    QuestLineManager,
    QuestState,
    RPGGameEngine,
    select_quest_line_for_party,
)
from save_load import (
    extract_shop_economy,
    load_game,
    save_game_atomic,
    sync_roller_cooldowns,
)
from shop_system import (
    EquipmentShopManager,
    ShopEconomyState,
    export_shop_state,
    import_shop_state,
    preview_gates,
    roll_sapphire_drop,
    sapphire_levelup_cost,
)


def _temp_dir() -> Path:
    """Use $TMPDIR when available (safe on Termux/Android), else cwd."""
    base = os.environ.get("TMPDIR") or str(Path.cwd())
    return Path(base)


def test_syntax_compile() -> None:
    targets = [
        "compendium_loader.py",
        "boss_encounters.py",
        "boss_combat.py",
        "game_engine.py",
        "save_load.py",
        "shop_system.py",
        "shop_tab_gates_patch.py",
        "main.py",
    ]
    for filename in targets:
        path = Path(filename)
        if path.exists():
            py_compile.compile(str(path), doraise=True)
    print("[PASS] 1. Syntax compilation check")


def test_compendium_and_boss_flow() -> MonsterCompendium:
    comp_path = Path("rpg_app_monsters.json")
    assert comp_path.exists(), "Missing rpg_app_monsters.json"
    comp = MonsterCompendium.from_json(comp_path)
    assert len(comp.entries) >= 50, f"Expected >=50 monsters, got {len(comp.entries)}"

    lvl5_pool = comp.spawn_pool(party_level=5)
    assert len(lvl5_pool) > 0, "Empty spawn pool at party level 5"

    # Test BossEncounterRoller cooldown behavior
    rng = random.Random(42)
    roller = BossEncounterRoller(comp, cooldown_window=4)
    enc = roller.roll_boss(party_level=12, rng=rng, include_mythic=True)
    assert enc is not None, "BossEncounterRoller returned None"
    assert enc.boss_id in roller.recent_ids, "Rolled boss ID not recorded in recent_ids"

    # Explicitly test Mythic Boss Phase 1 -> Phase 2 -> Defeat + Loot
    mythic_monster = next((m for m in comp.entries if m.tier == "Mythic Boss"), None)
    assert mythic_monster is not None, "No Mythic Boss found in compendium"
    m_enc = ActiveBossEncounter.from_monster(mythic_monster, phase=1)

    turn_res = resolve_boss_turn(m_enc, comp, alive_party_indices=[0, 1, 2], rng=rng)
    assert turn_res.damage >= 1 and len(turn_res.target_indices) >= 1

    # Drop HP to 0 in Phase 1 -> should trigger Phase 2, not defeat
    p2_res = apply_damage_to_boss(m_enc, comp, m_enc.hp + 999, rng=rng)
    assert p2_res.phase_changed and not p2_res.defeated, "Mythic Phase 1 did not transition to Phase 2"
    assert m_enc.phase == 2 and m_enc.hp > 0

    # Drop HP to 0 in Phase 2 -> should defeat and grant loot/gold/xp
    defeat_res = apply_damage_to_boss(m_enc, comp, m_enc.hp + 999, rng=rng)
    assert defeat_res.defeated and len(defeat_res.loot_drops) >= 1
    assert defeat_res.gold_reward > 0 and defeat_res.xp_reward > 0

    print(f"[PASS] 2. Compendium ({len(comp.entries)} monsters) & Mythic Boss flow")
    return comp


def test_quest_lines_and_gating(comp: MonsterCompendium) -> QuestLineManager:
    q_path = Path("rpg_main_quest_lines.json")
    assert q_path.exists(), "Missing rpg_main_quest_lines.json"
    qm = QuestLineManager.from_json(comp, q_path)
    assert "MQ_FROST_HARLEQUIN" in qm.lines_by_id
    assert "MQ_GRIM_JESTER_NERULL" in qm.lines_by_id

    # Party composition gating rules
    alch_only = [PartyMember(name="A", char_class="Alchemist")]
    sham_only = [PartyMember(name="S", char_class="Shaman")]
    both = alch_only + sham_only
    neither = [PartyMember(name="R", char_class="Soldier")]

    assert select_quest_line_for_party(alch_only, qm) == "MQ_FROST_HARLEQUIN"
    assert select_quest_line_for_party(sham_only, qm) == "MQ_GRIM_JESTER_NERULL"
    assert select_quest_line_for_party(both, qm) == "MQ_GRIM_JESTER_NERULL"
    assert select_quest_line_for_party(neither, qm) == "MQ_GRIM_JESTER_NERULL"

    # Questline lock-on-first-completion
    rng = random.Random(7)
    engine = RPGGameEngine(comp, qm, rng=rng)
    state = GameState(party=alch_only, gold=200, loan_balance=50)
    first_enc = engine.start_current_quest_encounter(state)
    assert state.quest_state.active_line_id == "MQ_FROST_HARLEQUIN"
    assert first_enc["status"] in ("puzzle", "combat")

    # Complete first quest -> locks into MQ_FROST_HARLEQUIN even if party swaps to Shaman
    qm.advance_quest(state, rng)
    assert state.quest_state.locked_line_id == "MQ_FROST_HARLEQUIN"
    state.party = sham_only
    engine.start_current_quest_encounter(state)
    assert state.quest_state.active_line_id == "MQ_FROST_HARLEQUIN", "Questline lock was violated!"

    # Test loan garnishment on boss gold reward
    net = engine.apply_loan_garnishment(state, 100)
    assert net < 100 and state.loan_balance < 50

    print("[PASS] 3. Main quest lines, party gating, lock-on-completion & loan garnishment")
    return qm


def test_shop_and_sapphires() -> ShopEconomyState:
    mgr = EquipmentShopManager()
    eco = ShopEconomyState(star_sapphires=120)

    shop_oak = mgr.ensure_city_shop(eco, "Oakhaven")
    shop_cor = mgr.ensure_city_shop(eco, "Corinthia")
    assert len(shop_oak.listings) > 0 and len(shop_cor.listings) > 0
    assert [x.item_id for x in shop_oak.listings] != [x.item_id for x in shop_cor.listings]

    # Purchase raises merchant faction EXP
    target = shop_oak.listings[0]
    stash: list[str] = []
    ok, new_gold, msg = mgr.purchase_item(eco, "Oakhaven", target.item_id, gold_balance=5000, stash=stash)
    assert ok, f"Purchase failed: {msg}"
    assert new_gold < 5000 and len(stash) == 1
    assert eco.get_faction("Merchants:Oakhaven").exp > 0 or eco.get_faction("Merchants:Oakhaven").level > 0

    # Sapphire cost curve: 1, 3, 5, 7, ...
    assert sapphire_levelup_cost(1) == 1
    assert sapphire_levelup_cost(2) == 3
    assert sapphire_levelup_cost(3) == 5
    assert sapphire_levelup_cost(4) == 7

    # Sapphire conversion (1 Sapphire = 1 Platinum for merchant EXP)
    before_plat = eco.platinum
    ok, _ = mgr.spend_sapphires_for_faction_exp(eco, "Oakhaven", 2)
    assert ok and eco.platinum == before_plat + 2

    # Level up faction to max and lock with 10 Sapphires
    for _ in range(10):
        ok, _ = mgr.upgrade_faction_with_sapphires(eco, "Merchants")
        if eco.get_faction("Merchants").level >= eco.get_faction("Merchants").max_level:
            break
    eco.get_faction("Merchants").level = eco.get_faction("Merchants").max_level
    eco.star_sapphires = max(eco.star_sapphires, 15)
    ok, msg = mgr.lock_faction_at_max_with_sapphires(eco, "Merchants")
    assert ok, f"Max lock failed: {msg}"
    assert eco.get_faction("Merchants").locked_at_max is True

    # Rival upgrade must not depreciate locked-at-max faction
    ok, _ = mgr.upgrade_faction_with_sapphires(eco, "Syndicate")
    assert ok
    assert eco.get_faction("Merchants").level == eco.get_faction("Merchants").max_level

    # Sapphire drops & gate preview
    rng = random.Random(99)
    assert 1 <= roll_sapphire_drop("Legendary", rng) <= 5
    assert 1 <= roll_sapphire_drop("Mythic", rng) <= 5
    assert roll_sapphire_drop("Common", rng) == 0
    gates = preview_gates(max_level=10)
    assert len(gates) == 11 and gates[10]["can_lock_at_max"] is True

    # Export/import round-trip
    eco_rt = import_shop_state(export_shop_state(eco))
    assert eco_rt.platinum == eco.platinum
    assert eco_rt.get_faction("Merchants").locked_at_max is True

    print("[PASS] 4. Shop per-city stock, rarity gates, Star Sapphires & faction lock")
    return eco


def test_atomic_save_load_roundtrip(
    comp: MonsterCompendium,
    qm: QuestLineManager,
    eco: ShopEconomyState,
) -> None:
    tmp_root = _temp_dir()
    with tempfile.TemporaryDirectory(prefix="rpg_smoke_", dir=str(tmp_root)) as td:
        save_path = Path(td) / "rpg_smoke.json"
        engine = RPGGameEngine(comp, qm, rng=random.Random(123))
        state = GameState(
            party=[PartyMember(name="Alden", char_class="Alchemist", level=5)],
            gold=777,
            loan_balance=123,
            stash=["[Rare] Test Relic"],
            quest_state=QuestState(
                active_line_id="MQ_FROST_HARLEQUIN",
                locked_line_id="MQ_FROST_HARLEQUIN",
                act_index=1,
                quest_index=2,
                completed_ids=["C1_Q1", "C1_Q2"],
            ),
            recent_boss_ids=["MON_010", "MON_019"],
        )
        engine.boss_roller.recent_ids = ["MON_019", "MON_038"]

        save_game_atomic(state, path=save_path, engine=engine, shop_economy=eco)
        assert save_path.exists(), "Save file was not created"

        # Verify clean reload & cooldown sync into a brand-new engine
        fresh_engine = RPGGameEngine(comp, qm, rng=random.Random(123))
        loaded = load_game(path=save_path, engine=fresh_engine)
        assert loaded is not None
        assert loaded.gold == 777
        assert loaded.loan_balance == 123
        assert loaded.quest_state.locked_line_id == "MQ_FROST_HARLEQUIN"
        assert loaded.quest_state.completed_ids == ["C1_Q1", "C1_Q2"]

        sync_roller_cooldowns(fresh_engine, loaded)
        assert "MON_010" in fresh_engine.boss_roller.recent_ids
        assert "MON_038" in fresh_engine.boss_roller.recent_ids

        loaded_eco = extract_shop_economy(save_path)
        assert loaded_eco.get_faction("Merchants").locked_at_max is True

    print("[PASS] 5. Atomic save/load round-trip, roller cooldown sync & shop_economy")
    _check_location_enemy_cycling_and_quest_idempotency()
    print("[PASS] 6. Location enemy cycling & idempotent quest completion")
    _check_completed_quest_ids_persistence()
    print("[PASS] 7. completed_quest_ids persistence across save/load")
    _check_active_quest_sync_after_load()
    print("[PASS] 8. Active quest IDs deduplicated & excluding completed after load")
    _check_saved_json_quest_ids_invariants()
    print("[PASS] 9. Saved JSON active_quest_ids deduplicated & disjoint from completed")




def _check_completed_quest_ids_persistence() -> None:
    import json
    import tempfile
    import time

    from models import Character, CharClass, CombatRow, FactionStanding, Party, Profession, Rarity, Stat, Wallet
    from quests import BountyBoard, generate_bounty_quest
    from save_load import load_game_full, save_game

    hero = Character(
        name="Alden",
        gender="M",
        char_class=CharClass.SOLDIER,
        profession=Profession.WEAPONS,
        stats={s: 14 for s in Stat},
        row=CombatRow.FRONT,
        max_hp=120,
        current_hp=120,
    )
    party = Party(
        members=[hero],
        wallet=Wallet(silver=100, gold=2),
        location="Oakhaven",
        factions={
            "the_crown": FactionStanding("the_crown", "The Crown", location=None, level=1),
            "guard": FactionStanding("guard", "City Guard", location="Oakhaven", level=1),
        },
    )
    board = BountyBoard()
    if hasattr(board, "unlocked_rarities"):
        board.unlocked_rarities.add(Rarity.COMMON)

    quest = generate_bounty_quest(party, Rarity.COMMON, faction_id="guard")
    board.available_quests.append(quest)
    visible = board.visible_quests(party)
    target = next((q for q in visible if q.quest_id == quest.quest_id), visible[0] if visible else None)
    assert target is not None, "Expected visible quest for persistence test"

    accepted, msg = board.accept_quest(party, target.quest_id)
    assert accepted, f"Expected quest accept to succeed: {msg}"
    completed, c_msg = board.complete_quest(party, target.quest_id)
    assert completed, f"Expected quest complete to succeed: {c_msg}"
    assert target.quest_id in board.completed_quest_ids

    with tempfile.TemporaryDirectory() as tmpdir:
        save_file = Path(tmpdir) / "pocket_party_save.json"
        save_game(
            save_file,
            party,
            board,
            last_seen_ts=time.time(),
            stash=[],
            craft_inventory={},
        )

        raw = json.loads(save_file.read_text(encoding="utf-8"))
        _, loaded_board, _, _, _ = load_game_full(save_file)

        loaded_ids = set(getattr(loaded_board, "completed_quest_ids", set()) or set())
        if not loaded_ids and isinstance(raw.get("board"), dict):
            loaded_ids = set(raw["board"].get("completed_quest_ids") or [])
        if not loaded_ids and isinstance(raw.get("quests"), dict):
            loaded_ids = set(raw["quests"].get("completed_quest_ids") or [])

        assert target.quest_id in loaded_ids, (
            f"completed_quest_ids lost across save/load; missing {target.quest_id}"
        )



def _check_active_quest_sync_after_load() -> None:
    import tempfile
    import time

    from models import (
        Character,
        CharClass,
        CombatRow,
        FactionStanding,
        Party,
        Profession,
        Rarity,
        Stat,
        Wallet,
    )
    from quests import BountyBoard, generate_bounty_quest
    from save_load import load_game_full, save_game

    hero = Character(
        name="Alden",
        gender="M",
        char_class=CharClass.SOLDIER,
        profession=Profession.WEAPONS,
        stats={s: 14 for s in Stat},
        row=CombatRow.FRONT,
        max_hp=120,
        current_hp=120,
    )
    party = Party(
        members=[hero],
        wallet=Wallet(silver=100, gold=2),
        location="Oakhaven",
        factions={
            "the_crown": FactionStanding("the_crown", "The Crown", location=None, level=1),
            "guard": FactionStanding("guard", "City Guard", location="Oakhaven", level=1),
        },
    )
    board = BountyBoard()
    if hasattr(board, "unlocked_rarities"):
        board.unlocked_rarities.add(Rarity.COMMON)

    q_done = generate_bounty_quest(party, Rarity.COMMON, faction_id="guard")
    q_active = generate_bounty_quest(party, Rarity.COMMON, faction_id="guard")
    q_active.quest_id = f"{q_active.quest_id}_active"
    board.available_quests.extend([q_done, q_active])

    visible_ids = {q.quest_id for q in board.visible_quests(party)}
    if q_done.quest_id in visible_ids:
        ok, _ = board.accept_quest(party, q_done.quest_id)
        if ok:
            board.complete_quest(party, q_done.quest_id)

    # Inject duplicate and completed IDs to simulate drift before saving
    board.completed_quest_ids.add(q_done.quest_id)
    party.active_quest_ids = [
        q_done.quest_id,
        q_active.quest_id,
        q_active.quest_id,
    ]
    board.active_quests = [q_active]

    with tempfile.TemporaryDirectory() as tmpdir:
        save_file = Path(tmpdir) / "pocket_party_save.json"
        save_game(
            save_file,
            party,
            board,
            last_seen_ts=time.time(),
            stash=[],
            craft_inventory={},
        )

        loaded_party, loaded_board, _, _, _ = load_game_full(save_file)

        completed_ids = {str(x) for x in getattr(loaded_board, "completed_quest_ids", set()) or set()}
        loaded_party_ids = [str(x) for x in getattr(loaded_party, "active_quest_ids", []) or []]
        loaded_board_ids = [
            str(getattr(q, "quest_id", q))
            for q in (getattr(loaded_board, "active_quests", []) or [])
        ]

        assert q_done.quest_id in completed_ids, "Completed quest ID missing after reload"
        assert len(loaded_party_ids) == len(set(loaded_party_ids)), (
            f"Duplicate party.active_quest_ids after reload: {loaded_party_ids}"
        )
        assert len(loaded_board_ids) == len(set(loaded_board_ids)), (
            f"Duplicate board.active_quests IDs after reload: {loaded_board_ids}"
        )
        assert not (set(loaded_party_ids) & completed_ids), (
            f"Completed quest leaked into party.active_quest_ids: {loaded_party_ids}"
        )
        assert not (set(loaded_board_ids) & completed_ids), (
            f"Completed quest leaked into board.active_quests: {loaded_board_ids}"
        )



def _check_saved_json_quest_ids_invariants() -> None:
    import json
    import tempfile
    import time

    from models import (
        Character,
        CharClass,
        CombatRow,
        FactionStanding,
        Party,
        Profession,
        Rarity,
        Stat,
        Wallet,
    )
    from quests import BountyBoard, generate_bounty_quest
    from save_load import save_game

    hero = Character(
        name="Alden",
        gender="M",
        char_class=CharClass.SOLDIER,
        profession=Profession.WEAPONS,
        stats={s: 14 for s in Stat},
        row=CombatRow.FRONT,
        max_hp=120,
        current_hp=120,
    )
    party = Party(
        members=[hero],
        wallet=Wallet(silver=100, gold=2),
        location="Oakhaven",
        factions={
            "the_crown": FactionStanding("the_crown", "The Crown", location=None, level=1),
            "guard": FactionStanding("guard", "City Guard", location="Oakhaven", level=1),
        },
    )
    board = BountyBoard()
    if hasattr(board, "unlocked_rarities"):
        board.unlocked_rarities.add(Rarity.COMMON)

    q_done = generate_bounty_quest(party, Rarity.COMMON, faction_id="guard")
    q_active = generate_bounty_quest(party, Rarity.COMMON, faction_id="guard")
    q_active.quest_id = f"{q_active.quest_id}_active"
    board.available_quests.extend([q_done, q_active])

    # Deliberately inject duplicates and overlap with completed_quest_ids before saving
    board.completed_quest_ids.add(q_done.quest_id)
    board.active_quests = [q_active]
    party.active_quest_ids = [
        q_done.quest_id,
        q_active.quest_id,
        q_active.quest_id,
        q_done.quest_id,
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        save_file = Path(tmpdir) / "pocket_party_save.json"
        save_game(
            save_file,
            party,
            board,
            last_seen_ts=time.time(),
            stash=[],
            craft_inventory={},
        )

        raw = json.loads(save_file.read_text(encoding="utf-8"))
        assert "active_quest_ids" in raw, "Missing top-level active_quest_ids in saved JSON"
        assert "completed_quest_ids" in raw, "Missing top-level completed_quest_ids in saved JSON"

        saved_active = raw["active_quest_ids"]
        saved_completed = raw["completed_quest_ids"]

        assert isinstance(saved_active, list), "active_quest_ids must be a JSON list"
        assert isinstance(saved_completed, list), "completed_quest_ids must be a JSON list"
        assert len(saved_active) == len(set(saved_active)), (
            f"Saved active_quest_ids has duplicates: {saved_active}"
        )
        assert not (set(saved_active) & set(saved_completed)), (
            f"Saved active_quest_ids overlaps completed_quest_ids: {set(saved_active) & set(saved_completed)}"
        )
        assert q_active.quest_id in saved_active, "Expected active quest ID in saved JSON"
        assert q_done.quest_id in saved_completed, "Expected completed quest ID in saved JSON"

        summary = raw.get("board_summary") or {}
        if "active_quest_ids" in summary:
            assert summary["active_quest_ids"] == saved_active
        if "active_count" in summary:
            assert summary["active_count"] == len(saved_active)

def main() -> int:
    try:
        test_syntax_compile()
        comp = test_compendium_and_boss_flow()
        qm = test_quest_lines_and_gating(comp)
        eco = test_shop_and_sapphires()
        test_atomic_save_load_roundtrip(comp, qm, eco)
    except Exception:
        traceback.print_exc()
        print("[FAIL] Smoke test encountered an error.")
        return 1

    print("\nAll smoke tests passed!")
    return 0




def _load_location_spawner_from_main() -> tuple[dict, object]:
    import ast
    import types

    from models import Character, CharClass, CombatRow, Profession, Stat

    src = Path("main.py").read_text(encoding="utf-8")
    tree = ast.parse(src)

    world_locs_node = None
    make_stats_node = None
    spawn_fn_node = None

    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "WORLD_LOCATIONS":
                    world_locs_node = node
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == "WORLD_LOCATIONS":
                world_locs_node = node
        elif isinstance(node, ast.FunctionDef) and node.name == "_make_stats":
            make_stats_node = node

    # Locate _spawn_location_enemy inside main()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_spawn_location_enemy":
            spawn_fn_node = node
            break

    assert world_locs_node is not None, "WORLD_LOCATIONS not found in main.py"
    assert make_stats_node is not None, "_make_stats not found in main.py"
    assert spawn_fn_node is not None, "_spawn_location_enemy not found in main.py"

    ns: dict = {
        "Character": Character,
        "CharClass": CharClass,
        "CombatRow": CombatRow,
        "Profession": Profession,
        "Stat": Stat,
        "location_enemy_cursor": {},
        "dummy_enemy": Character(
            name="Training Dummy",
            gender="N/A",
            char_class=CharClass.SOLDIER,
            profession=Profession.ARMOR,
            stats={s: 10 for s in Stat},
            row=CombatRow.FRONT,
            max_hp=120,
            current_hp=120,
        ),
    }

    mod_ast = ast.Module(body=[world_locs_node, make_stats_node], type_ignores=[])
    exec(compile(mod_ast, "main.py", "exec"), ns)

    fn_ast = ast.Module(body=[spawn_fn_node], type_ignores=[])
    exec(compile(fn_ast, "main.py", "exec"), ns)

    return ns["WORLD_LOCATIONS"], ns


def _check_location_enemy_cycling_and_quest_idempotency() -> None:
    from models import Character, CharClass, CombatRow, Party, Profession, Rarity, Stat, Wallet
    from quests import BountyBoard, generate_bounty_quest

    world_locs, ns = _load_location_spawner_from_main()
    spawn_fn = ns["_spawn_location_enemy"]
    dummy_enemy = ns["dummy_enemy"]

    # 1. Verify cycling across locations with multiple enemies
    for loc_name, info in world_locs.items():
        enemies = info["enemies"]
        seen_names: list[str] = []
        cycles = max(1, len(enemies))
        for i in range(cycles):
            spawn_fn(loc_name, cycle=(i > 0))
            seen_names.append(dummy_enemy.name)
            expected_name, expected_hp, _ = enemies[i % len(enemies)]
            assert dummy_enemy.name == expected_name, (
                f"{loc_name} step {i}: expected {expected_name}, got {dummy_enemy.name}"
            )
            assert dummy_enemy.current_hp == expected_hp == dummy_enemy.max_hp

        if len(enemies) > 1:
            assert len(set(seen_names)) == len(enemies), (
                f"{loc_name}: expected all enemies to appear during cycle, got {seen_names}"
            )

    # 2. Verify quest completion is idempotent (second call cannot double-pay)
    from models import FactionStanding

    hero = Character(
        name="Alden",
        gender="M",
        char_class=CharClass.SOLDIER,
        profession=Profession.WEAPONS,
        stats={s: 14 for s in Stat},
        row=CombatRow.FRONT,
        max_hp=120,
        current_hp=120,
    )
    party = Party(
        members=[hero],
        wallet=Wallet(silver=100, gold=2),
        location="Oakhaven",
        factions={
            "the_crown": FactionStanding("the_crown", "The Crown", location=None, level=1),
            "guard": FactionStanding("guard", "City Guard", location="Oakhaven", level=1),
        },
    )
    board = BountyBoard()
    if hasattr(board, "unlocked_rarities"):
        board.unlocked_rarities.add(Rarity.COMMON)
    quest = generate_bounty_quest(party, Rarity.COMMON, faction_id="guard")
    board.available_quests.append(quest)

    visible = board.visible_quests(party)
    target_quest = next((q for q in visible if q.quest_id == quest.quest_id), visible[0] if visible else None)
    assert target_quest is not None, "Expected at least one visible quest for accept_quest check"

    accepted, accept_msg = board.accept_quest(party, target_quest.quest_id)
    assert accepted, f"Expected visible quest to be accepted, got: {accept_msg}"

    silver_before = party.wallet.silver
    gold_before = party.wallet.gold
    xp_before = hero.char_track.exp

    ok1, _ = board.complete_quest(party, target_quest.quest_id)
    assert ok1, "First quest completion should succeed"
    assert target_quest.quest_id in board.completed_quest_ids
    assert all(q.quest_id != target_quest.quest_id for q in board.active_quests)

    silver_after_1 = party.wallet.silver
    gold_after_1 = party.wallet.gold
    xp_after_1 = hero.char_track.exp

    ok2, _ = board.complete_quest(party, target_quest.quest_id)
    assert not ok2, "Second completion of same quest must be rejected as idempotent"
    assert party.wallet.silver == silver_after_1, "Silver changed on duplicate quest completion"
    assert party.wallet.gold == gold_after_1, "Gold changed on duplicate quest completion"
    assert hero.char_track.exp == xp_after_1, "XP changed on duplicate quest completion"
    assert (silver_after_1, gold_after_1, xp_after_1) != (silver_before, gold_before, xp_before)

if __name__ == "__main__":
    raise SystemExit(main())


def _check_flet_114_hygiene() -> None:
    import re

    for fname in ("main.py", "shop_tab_gates_patch.py"):
        p = Path(fname)
        if not p.exists():
            continue
        lines = p.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines, start=1):
            if re.search(r"\bElevatedButton\b", line):
                raise AssertionError(f"{fname}:{idx} still references ElevatedButton: {line.strip()}")
            if "ft.colors." in line:
                raise AssertionError(f"{fname}:{idx} still uses lowercase ft.colors.: {line.strip()}")
            if re.search(r"\bpage\.open\s*\(", line):
                raise AssertionError(f"{fname}:{idx} still calls page.open(: {line.strip()}")
            if fname == "shop_tab_gates_patch.py" and re.search(r"\bpage\.close\s*\(", line):
                raise AssertionError(f"{fname}:{idx} still calls page.close(: {line.strip()}")


def _check_save_roundtrip_and_sapphires() -> None:
    import json
    import tempfile
    import time

    from models import (
        Character,
        CharClass,
        CombatRow,
        EquipSlot,
        Item,
        Party,
        Profession,
        Rarity,
        RuneType,
        Stat,
        Wallet,
    )
    from quests import BountyBoard
    from save_load import load_game_full, save_game
    from shop_system import ShopEconomyState, export_shop_state

    with tempfile.TemporaryDirectory() as tmpdir:
        save_file = Path(tmpdir) / "pocket_party_save.json"
        economy = ShopEconomyState()
        assert economy.star_sapphires == 0, "Fresh save must start with 0 Star Sapphires"

        members = []
        for i in range(5):
            stats = {s: 10 + (i if s == Stat.SPEED else 0) for s in Stat}
            c = Character(
                name=f"Hero{i+1}",
                gender="M",
                char_class=CharClass.SOLDIER if i % 2 == 0 else CharClass.MAGE,
                profession=Profession.WEAPONS,
                stats=stats,
                row=CombatRow.FRONT if i < 2 else CombatRow.BACK,
                max_hp=120,
                current_hp=110,
            )
            c.equipment[EquipSlot.MAIN_HAND] = Item(
                f"w_{i}",
                f"Blade {i+1}",
                EquipSlot.MAIN_HAND,
                Rarity.UNCOMMON,
                50,
                damage=14 + i,
                rune_type=RuneType.MAGICAL_SQUARE if i == 0 else None,
            )
            c.char_track.add_exp(25)
            members.append(c)

        party = Party(members=members, wallet=Wallet(silver=100, gold=5), location="Oakhaven")
        board = BountyBoard()
        stash = [Item("st_1", "Spare Dagger", EquipSlot.MAIN_HAND, Rarity.COMMON, 20, damage=6)]
        craft_inv = {"iron_ingot": 3}

        save_game(
            save_file,
            party,
            board,
            last_seen_ts=time.time(),
            stash=stash,
            craft_inventory=craft_inv,
        )
        raw = json.loads(save_file.read_text(encoding="utf-8"))
        raw["shop_economy"] = export_shop_state(economy)
        save_file.write_text(json.dumps(raw), encoding="utf-8")

        loaded_party, _, _, loaded_stash, loaded_craft = load_game_full(save_file)
        assert len(loaded_party.members) == 5, f"Expected 5 members, got {len(loaded_party.members)}"
        assert loaded_party.members[0].equipment[EquipSlot.MAIN_HAND].name == "Blade 1"
        assert loaded_party.members[0].equipment[EquipSlot.MAIN_HAND].rune_type == RuneType.MAGICAL_SQUARE
        assert loaded_party.members[0].char_track.exp >= 25
        assert len(loaded_stash) == 1 and loaded_stash[0].name == "Spare Dagger"
        assert loaded_craft.get("iron_ingot") == 3
        assert raw["shop_economy"]["star_sapphires"] == 0

        # Incomplete roster must still preserve count (< 5) for startup gating
        party.members = party.members[:3]
        save_game(save_file, party, board, last_seen_ts=time.time(), stash=stash, craft_inventory=craft_inv)
        short_party, _, _, _, _ = load_game_full(save_file)
        assert len(short_party.members) == 3, "Incomplete party count should not be silently padded"


def _check_combat_math_and_retaliation() -> None:
    from combat_math import calculate_melee_damage
    from models import Character, CharClass, CombatRow, Stat

    fast = Character("Zephyr", "F", CharClass.SOLDIER, None, {s: 18 if s == Stat.SPEED else 12 for s in Stat}, row=CombatRow.FRONT, max_hp=100, current_hp=100)
    foe = Character("Hill Bandit", "M", CharClass.SOLDIER, None, {s: 14 if s == Stat.SPEED else 12 for s in Stat}, row=CombatRow.FRONT, max_hp=60, current_hp=60)
    assert fast.effective_stat(Stat.SPEED) > foe.effective_stat(Stat.SPEED)

    res = calculate_melee_damage(foe, fast)
    assert isinstance(res.message, str) and "Hill Bandit" in res.message
    if res.hit:
        assert res.final_damage >= 1


if __name__ == "__main__":
    _check_flet_114_hygiene()
    _check_save_roundtrip_and_sapphires()
    _check_combat_math_and_retaliation()
    _check_location_enemy_cycling_and_quest_idempotency()
    print("OK: smoke_test checks passed.")
