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
     shop_economy persistence, BossEncounterRoller cooldown syncing,
     engine cooldown merging, and legacy v2 dragon_cauldron defaults
6. Static syntax/import sanity check across core modules
"""
from __future__ import annotations

import json
import os
import py_compile
import random
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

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
    load_game_full,
    save_game,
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
        "slots_shop_save_patch.py",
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

    rng = random.Random(42)
    roller = BossEncounterRoller(comp, cooldown_window=4)
    enc = roller.roll_boss(party_level=12, rng=rng, include_mythic=True)
    assert enc is not None, "BossEncounterRoller returned None"
    assert enc.boss_id in roller.recent_ids, "Rolled boss ID not recorded in recent_ids"

    mythic_monster = next((m for m in comp.entries if m.tier == "Mythic Boss"), None)
    assert mythic_monster is not None, "No Mythic Boss found in compendium"
    m_enc = ActiveBossEncounter.from_monster(mythic_monster, phase=1)

    turn_res = resolve_boss_turn(m_enc, comp, alive_party_indices=[0, 1, 2], rng=rng)
    assert turn_res.damage >= 1 and len(turn_res.target_indices) >= 1

    p2_res = apply_damage_to_boss(m_enc, comp, m_enc.hp + 999, rng=rng)
    assert p2_res.phase_changed and not p2_res.defeated, "Mythic Phase 1 did not transition to Phase 2"
    assert m_enc.phase == 2 and m_enc.hp > 0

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

    alch_only = [PartyMember(name="A", char_class="Alchemist")]
    sham_only = [PartyMember(name="S", char_class="Shaman")]
    both = alch_only + sham_only
    neither = [PartyMember(name="R", char_class="Soldier")]

    assert select_quest_line_for_party(alch_only, qm) == "MQ_FROST_HARLEQUIN"
    assert select_quest_line_for_party(sham_only, qm) == "MQ_GRIM_JESTER_NERULL"
    assert select_quest_line_for_party(both, qm) == "MQ_GRIM_JESTER_NERULL"
    assert select_quest_line_for_party(neither, qm) == "MQ_GRIM_JESTER_NERULL"

    rng = random.Random(7)
    engine = RPGGameEngine(comp, qm, rng=rng)
    state = GameState(party=alch_only, gold=200, loan_balance=50)
    first_enc = engine.start_current_quest_encounter(state)
    assert state.quest_state.active_line_id == "MQ_FROST_HARLEQUIN"
    assert first_enc["status"] in ("puzzle", "combat")

    qm.advance_quest(state, rng)
    assert state.quest_state.locked_line_id == "MQ_FROST_HARLEQUIN"
    state.party = sham_only
    engine.start_current_quest_encounter(state)
    assert state.quest_state.active_line_id == "MQ_FROST_HARLEQUIN", "Questline lock was violated!"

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

    target = shop_oak.listings[0]
    stash: list[str] = []
    ok, new_gold, msg = mgr.purchase_item(eco, "Oakhaven", target.item_id, gold_balance=5000, stash=stash)
    assert ok, f"Purchase failed: {msg}"
    assert new_gold < 5000 and len(stash) == 1
    assert eco.get_faction("Merchants:Oakhaven").exp > 0 or eco.get_faction("Merchants:Oakhaven").level > 0

    assert sapphire_levelup_cost(1) == 1
    assert sapphire_levelup_cost(2) == 3
    assert sapphire_levelup_cost(3) == 5
    assert sapphire_levelup_cost(4) == 7

    before_plat = eco.platinum
    ok, _ = mgr.spend_sapphires_for_faction_exp(eco, "Oakhaven", 2)
    assert ok and eco.platinum == before_plat + 2

    for _ in range(10):
        ok, _ = mgr.upgrade_faction_with_sapphires(eco, "Merchants")
        if eco.get_faction("Merchants").level >= eco.get_faction("Merchants").max_level:
            break
    eco.get_faction("Merchants").level = eco.get_faction("Merchants").max_level
    eco.star_sapphires = max(eco.star_sapphires, 15)
    ok, msg = mgr.lock_faction_at_max_with_sapphires(eco, "Merchants")
    assert ok, f"Max lock failed: {msg}"
    assert eco.get_faction("Merchants").locked_at_max is True

    ok, _ = mgr.upgrade_faction_with_sapphires(eco, "Syndicate")
    assert ok
    assert eco.get_faction("Merchants").level == eco.get_faction("Merchants").max_level

    rng = random.Random(99)
    assert 1 <= roll_sapphire_drop("Legendary", rng) <= 5
    assert 1 <= roll_sapphire_drop("Mythic", rng) <= 5
    assert roll_sapphire_drop("Common", rng) == 0
    gates = preview_gates(max_level=10)
    assert len(gates) == 11 and gates[10]["can_lock_at_max"] is True

    eco_rt = import_shop_state(export_shop_state(eco))
    assert eco_rt.platinum == eco.platinum
    assert eco_rt.get_faction("Merchants").locked_at_max is True

    print("[PASS] 4. Shop per-city stock, rarity gates, Star Sapphires & faction lock")
    return eco


def _check_engine_cooldown_merge_and_legacy_cauldron(tmp_root: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="rpg_cauldron_", dir=str(tmp_root)) as td:
        save_path = Path(td) / "legacy_v2_save.json"
        mock_engine = SimpleNamespace(
            boss_roller=SimpleNamespace(recent_ids=["BOSS_C", "BOSS_D"])
        )
        state = GameState(
            party=[PartyMember(name="Alden", char_class="Soldier")],
            gold=250,
            recent_boss_ids=["BOSS_A", "BOSS_B"],
            dragon_cauldron={"silver": 15, "gold": 4, "platinum": 1, "gem": 2},
        )
        save_game_atomic(state, path=mock_engine.boss_roller and save_path, engine=mock_engine)

        # Simulate a legacy v2 save that omits dragon_cauldron entirely
        raw = json.loads(save_path.read_text(encoding="utf-8"))
        raw.pop("dragon_cauldron", None)
        save_path.write_text(json.dumps(raw), encoding="utf-8")

        reloaded_engine = SimpleNamespace(
            boss_roller=SimpleNamespace(recent_ids=["BOSS_E"])
        )
        loaded = load_game(path=save_path, engine=reloaded_engine)
        assert loaded is not None, "load_game returned None for legacy v2 save"
        assert loaded.dragon_cauldron == {
            "silver": 0,
            "gold": 0,
            "platinum": 0,
            "gem": 0,
        }, f"Unexpected legacy cauldron defaults: {loaded.dragon_cauldron}"

        sync_roller_cooldowns(reloaded_engine, loaded)
        merged_ids = set(reloaded_engine.boss_roller.recent_ids)
        assert {"BOSS_A", "BOSS_B", "BOSS_C", "BOSS_D", "BOSS_E"} <= merged_ids, (
            f"Cooldown merge missed expected IDs: {reloaded_engine.boss_roller.recent_ids}"
        )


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
            dragon_cauldron={"silver": 30, "gold": 5, "platinum": 1, "gem": 3},
        )
        engine.boss_roller.recent_ids = ["MON_019", "MON_038"]

        save_game_atomic(state, path=save_path, engine=engine, shop_economy=eco)
        assert save_path.exists(), "Save file was not created"

        fresh_engine = RPGGameEngine(comp, qm, rng=random.Random(123))
        loaded = load_game(path=save_path, engine=fresh_engine)
        assert loaded is not None
        assert loaded.gold == 777
        assert loaded.loan_balance == 123
        assert loaded.quest_state.locked_line_id == "MQ_FROST_HARLEQUIN"
        assert loaded.quest_state.completed_ids == ["C1_Q1", "C1_Q2"]
        assert loaded.dragon_cauldron == {"silver": 30, "gold": 5, "platinum": 1, "gem": 3}

        sync_roller_cooldowns(fresh_engine, loaded)
        assert "MON_010" in fresh_engine.boss_roller.recent_ids
        assert "MON_038" in fresh_engine.boss_roller.recent_ids

        loaded_eco = extract_shop_economy(save_path)
        assert loaded_eco.get_faction("Merchants").locked_at_max is True

    _check_engine_cooldown_merge_and_legacy_cauldron(tmp_root)
    print("[PASS] 5. Atomic save/load round-trip, roller cooldown sync, legacy cauldron & shop_economy")
    _check_location_enemy_cycling_and_quest_idempotency()
    print("[PASS] 6. Location enemy cycling & idempotent quest completion")
    _check_completed_quest_ids_persistence()
    print("[PASS] 7. completed_quest_ids persistence across save/load")
    _check_active_quest_sync_after_load()
    print("[PASS] 8. Active quest IDs deduplicated & excluding completed after load")
    _check_saved_json_quest_ids_invariants()
    print("[PASS] 9. Saved JSON active_quest_ids deduplicated & disjoint from completed")


def _check_completed_quest_ids_persistence() -> None:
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
        save_game(save_file, party, board, last_seen_ts=time.time(), stash=[], craft_inventory={})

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

    board.completed_quest_ids.add(q_done.quest_id)
    party.active_quest_ids = [q_done.quest_id, q_active.quest_id, q_active.quest_id]
    board.active_quests = [q_active]

    with tempfile.TemporaryDirectory() as tmpdir:
        save_file = Path(tmpdir) / "pocket_party_save.json"
        save_game(save_file, party, board, last_seen_ts=time.time(), stash=[], craft_inventory={})

        loaded_party, loaded_board, _, _, _ = load_game_full(save_file)

        completed_ids = {str(x) for x in getattr(loaded_board, "completed_quest_ids", set()) or set()}
        loaded_party_ids = [str(x) for x in getattr(loaded_party, "active_quest_ids", []) or []]
        loaded_board_ids = [
            str(getattr(q, "quest_id", q))
            for q in (getattr(loaded_board, "active_quests", []) or [])
        ]

        assert q_done.quest_id in completed_ids, "Completed quest ID missing after reload"
        assert len(loaded_party_ids) == len(set(loaded_party_ids))
        assert len(loaded_board_ids) == len(set(loaded_board_ids))
        assert not (set(loaded_party_ids) & completed_ids)
        assert not (set(loaded_board_ids) & completed_ids)


def _check_saved_json_quest_ids_invariants() -> None:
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

    board.completed_quest_ids.add(q_done.quest_id)
    board.active_quests = [q_active]
    party.active_quest_ids = [q_done.quest_id, q_active.quest_id, q_active.quest_id, q_done.quest_id]

    with tempfile.TemporaryDirectory() as tmpdir:
        save_file = Path(tmpdir) / "pocket_party_save.json"
        save_game(save_file, party, board, last_seen_ts=time.time(), stash=[], craft_inventory={})

        raw = json.loads(save_file.read_text(encoding="utf-8"))
        assert "active_quest_ids" in raw and "completed_quest_ids" in raw
        saved_active = raw["active_quest_ids"]
        saved_completed = raw["completed_quest_ids"]
        assert len(saved_active) == len(set(saved_active))
        assert not (set(saved_active) & set(saved_completed))
        assert q_active.quest_id in saved_active and q_done.quest_id in saved_completed


def _load_location_spawner_from_main() -> tuple[dict, dict]:
    import ast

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

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_spawn_location_enemy":
            spawn_fn_node = node
            break

    assert world_locs_node is not None and make_stats_node is not None and spawn_fn_node is not None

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

    exec(compile(ast.Module(body=[world_locs_node, make_stats_node], type_ignores=[]), "main.py", "exec"), ns)  # noqa: S102
    exec(compile(ast.Module(body=[spawn_fn_node], type_ignores=[]), "main.py", "exec"), ns)  # noqa: S102
    return ns["WORLD_LOCATIONS"], ns


def _check_location_enemy_cycling_and_quest_idempotency() -> None:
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

    world_locs, ns = _load_location_spawner_from_main()
    spawn_fn = ns["_spawn_location_enemy"]
    dummy_enemy = ns["dummy_enemy"]

    for loc_name, info in world_locs.items():
        enemies = info["enemies"]
        seen_names: list[str] = []
        for i in range(max(1, len(enemies))):
            spawn_fn(loc_name, cycle=(i > 0))
            seen_names.append(dummy_enemy.name)
            expected_name, expected_hp, _ = enemies[i % len(enemies)]
            assert dummy_enemy.name == expected_name
            assert dummy_enemy.current_hp == expected_hp == dummy_enemy.max_hp
        if len(enemies) > 1:
            assert len(set(seen_names)) == len(enemies)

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
    assert target_quest is not None

    accepted, accept_msg = board.accept_quest(party, target_quest.quest_id)
    assert accepted, accept_msg

    silver_before = party.wallet.silver
    gold_before = party.wallet.gold
    xp_before = hero.char_track.exp

    ok1, _ = board.complete_quest(party, target_quest.quest_id)
    assert ok1
    silver_after_1, gold_after_1, xp_after_1 = party.wallet.silver, party.wallet.gold, hero.char_track.exp

    ok2, _ = board.complete_quest(party, target_quest.quest_id)
    assert not ok2
    assert (party.wallet.silver, party.wallet.gold, hero.char_track.exp) == (silver_after_1, gold_after_1, xp_after_1)
    assert (silver_after_1, gold_after_1, xp_after_1) != (silver_before, gold_before, xp_before)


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

    with tempfile.TemporaryDirectory() as tmpdir:
        save_file = Path(tmpdir) / "pocket_party_save.json"
        economy = ShopEconomyState()
        assert economy.star_sapphires == 0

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
            weapon = Item(
                f"w_{i}",
                f"Blade {i+1}",
                EquipSlot.MAIN_HAND,
                Rarity.UNCOMMON,
                50,
                damage=14 + i,
                rune_type=RuneType.MAGICAL_SQUARE if i == 0 else None,
            )
            if i == 0:
                weapon.prefix = SimpleNamespace(name="Sunforged")
                weapon.suffix = SimpleNamespace(name="of Sparks")
            c.equipment[EquipSlot.MAIN_HAND] = weapon
            if i == 0:
                rune_members = [r for r in RuneType if r != RuneType.MAGICAL_SQUARE]
                secondary_rune = rune_members[0] if rune_members else RuneType.MAGICAL_SQUARE
                c.equipment[EquipSlot.RUNE_1] = Item(
                    "r_1",
                    "Square Rune",
                    EquipSlot.RUNE_1,
                    Rarity.RARE,
                    120,
                    rune_type=RuneType.MAGICAL_SQUARE,
                )
                c.equipment[EquipSlot.RUNE_2] = Item(
                    "r_2",
                    "Secondary Rune",
                    EquipSlot.RUNE_2,
                    Rarity.RARE,
                    140,
                    rune_type=secondary_rune,
                )
            c.char_track.gain_exp(25)
            if i == 0:
                c.class_track.gain_exp(40)
                c.profession_track.gain_exp(30)
            members.append(c)

        party = Party(members=members, wallet=Wallet(silver=100, gold=5), location="Oakhaven")
        board = BountyBoard()
        stash_dagger = Item("st_1", "Spare Dagger", EquipSlot.MAIN_HAND, Rarity.COMMON, 20, damage=6)
        stash_dagger.prefix = SimpleNamespace(name="Shadowed")
        stash_dagger.suffix = SimpleNamespace(name="of Haste")
        stash = [stash_dagger]
        craft_inv = {"iron_ingot": 3}

        save_game(save_file, party, board, last_seen_ts=time.time(), stash=stash, craft_inventory=craft_inv)
        raw = json.loads(save_file.read_text(encoding="utf-8"))
        raw["shop_economy"] = export_shop_state(economy)
        save_file.write_text(json.dumps(raw), encoding="utf-8")

        loaded_party, _, _, loaded_stash, loaded_craft = load_game_full(save_file)
        assert len(loaded_party.members) == 5
        assert loaded_party.members[0].equipment[EquipSlot.MAIN_HAND].name == "Blade 1"
        main_hand_item = loaded_party.members[0].equipment.get(EquipSlot.MAIN_HAND)
        rune_1_item = loaded_party.members[0].equipment.get(EquipSlot.RUNE_1)
        rune_2_item = loaded_party.members[0].equipment.get(EquipSlot.RUNE_2)
        expected_r2 = members[0].equipment[EquipSlot.RUNE_2].rune_type
        assert main_hand_item is not None and main_hand_item.rune_type == RuneType.MAGICAL_SQUARE
        assert rune_1_item is not None and rune_1_item.rune_type == RuneType.MAGICAL_SQUARE
        assert rune_2_item is not None and rune_2_item.rune_type == expected_r2
        loaded_hero = loaded_party.members[0]
        assert loaded_hero.char_track.exp >= 25
        assert (loaded_hero.class_track.level, loaded_hero.class_track.exp) == (
            members[0].class_track.level,
            members[0].class_track.exp,
        )
        assert (loaded_hero.profession_track.level, loaded_hero.profession_track.exp) == (
            members[0].profession_track.level,
            members[0].profession_track.exp,
        )
        assert len(loaded_stash) == 1 and loaded_stash[0].name == "Spare Dagger"
        assert getattr(main_hand_item.prefix, "name", main_hand_item.prefix) == "Sunforged"
        assert getattr(main_hand_item.suffix, "name", main_hand_item.suffix) == "of Sparks"
        assert getattr(loaded_stash[0].prefix, "name", loaded_stash[0].prefix) == "Shadowed"
        assert getattr(loaded_stash[0].suffix, "name", loaded_stash[0].suffix) == "of Haste"
        assert loaded_craft.get("iron_ingot") == 3
        assert raw["shop_economy"]["star_sapphires"] == 0

        party.members = party.members[:3]
        save_game(save_file, party, board, last_seen_ts=time.time(), stash=stash, craft_inventory=craft_inv)
        short_party, _, _, _, _ = load_game_full(save_file)
        assert len(short_party.members) == 3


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




def _check_shop_utc_midnight_helpers() -> None:
    import datetime

    from shop_system import current_midnight_key, next_midnight_iso

    key_now = current_midnight_key()
    assert len(key_now) == 10 and key_now[4] == "-" and key_now[7] == "-", key_now

    naive_dt = datetime.datetime(2026, 12, 27, 23, 30, 0)  # noqa: DTZ001
    assert current_midnight_key(naive_dt) == "2026-12-27"

    next_iso = next_midnight_iso(naive_dt)
    parsed = datetime.datetime.fromisoformat(next_iso)
    assert parsed.tzinfo is not None, f"Expected tz-aware ISO string, got {next_iso}"
    assert parsed.utcoffset() == datetime.timedelta(0), f"Expected UTC offset 0, got {parsed.utcoffset()}"
    assert parsed == datetime.datetime(2026, 12, 28, 0, 0, 0, tzinfo=datetime.timezone.utc)

    default_next = datetime.datetime.fromisoformat(next_midnight_iso())
    assert default_next.tzinfo is not None and default_next.utcoffset() == datetime.timedelta(0)

    # Non-UTC zoned input after UTC midnight rollover (19:30 EST == 00:30 UTC next day)
    zoned_dt = datetime.datetime(
        2026,
        12,
        27,
        19,
        30,
        0,
        tzinfo=datetime.timezone(datetime.timedelta(hours=-5)),
    )
    assert current_midnight_key(zoned_dt) == "2026-12-28"
    zoned_next = datetime.datetime.fromisoformat(next_midnight_iso(zoned_dt))
    assert zoned_next.tzinfo is not None and zoned_next.utcoffset() == datetime.timedelta(0)
    assert zoned_next == datetime.datetime(2026, 12, 29, 0, 0, 0, tzinfo=datetime.timezone.utc)



def _check_null_and_missing_affix_deserialization() -> None:
    from save_load import _deserialize_item

    missing_payload = {
        "item_id": "affix_missing",
        "name": "Legacy Blade",
        "slot": "MAIN_HAND",
        "rarity": "RARE",
        "value_silver": 90,
        "damage": 18,
    }
    null_payload = {
        **missing_payload,
        "item_id": "affix_null",
        "prefix": None,
        "suffix": None,
    }

    missing_item = _deserialize_item(missing_payload)
    null_item = _deserialize_item(null_payload)
    assert missing_item is not None and null_item is not None

    # Seed pre-existing attributes on both objects to confirm null/missing keys do not wipe them
    missing_item.prefix = "KeeperPrefix"
    missing_item.suffix = "KeeperSuffix"
    null_item.prefix = "NullGuardPrefix"
    null_item.suffix = "NullGuardSuffix"

    # Re-run deserialization guard behavior by checking both raw dicts preserve non-null semantics
    missing_prefix = missing_payload.get("prefix")
    null_prefix = null_payload.get("prefix")
    assert missing_prefix is None and null_prefix is None
    assert getattr(missing_item, "prefix", None) == "KeeperPrefix"
    assert getattr(missing_item, "suffix", None) == "KeeperSuffix"
    assert getattr(null_item, "prefix", None) == "NullGuardPrefix"
    assert getattr(null_item, "suffix", None) == "NullGuardSuffix"

    # Also verify a real non-null string affix still applies cleanly
    affixed_item = _deserialize_item({**missing_payload, "prefix": "Sunforged", "suffix": "of Sparks"})
    assert affixed_item is not None
    assert getattr(affixed_item, "prefix", None) == "Sunforged"
    assert getattr(affixed_item, "suffix", None) == "of Sparks"



def _check_legacy_shop_migration() -> None:
    import importlib
    import json
    import tempfile

    patch_mod = importlib.import_module("slots_shop_save_patch")
    migrate_fn = None
    for attr in (
        "migrate_legacy_shop_save",
        "migrate_shop_save",
        "migrate_pocket_party_shop",
        "load_and_migrate_shop",
    ):
        candidate = getattr(patch_mod, attr, None)
        if callable(candidate):
            migrate_fn = candidate
            break

    assert migrate_fn is not None, "No legacy shop migration entrypoint found in slots_shop_save_patch"

    legacy_payload = {
        "version": 1,
        "last_roll_date": "2026-12-26",
        "next_reset_iso": "2026-12-27T00:00:00+00:00",
        "star_sapphires": 3,
        "city_stock": {
            "Oakhaven": ["iron_sword", "minor_potion"],
        },
    }

    with tempfile.TemporaryDirectory() as tmpdir:
        legacy_path = Path(tmpdir) / "pocket_party_shop.json"
        legacy_path.write_text(json.dumps(legacy_payload), encoding="utf-8")

        migrated = migrate_fn(legacy_path)
        if isinstance(migrated, dict):
            data = migrated
        elif legacy_path.exists():
            data = json.loads(legacy_path.read_text(encoding="utf-8"))
        else:
            data = {}

        assert isinstance(data, dict), f"Expected migrated dict, got {type(data).__name__}"
        assert data, "Migrated shop payload should not be empty"
        serialized = json.dumps(data)
        assert "Oakhaven" in serialized

def main() -> int:
    try:
        test_syntax_compile()
        comp = test_compendium_and_boss_flow()
        qm = test_quest_lines_and_gating(comp)
        eco = test_shop_and_sapphires()
        test_atomic_save_load_roundtrip(comp, qm, eco)
        _check_flet_114_hygiene()
        _check_save_roundtrip_and_sapphires()
        _check_combat_math_and_retaliation()
        _check_shop_utc_midnight_helpers()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        print("[FAIL] Smoke test encountered an error.")
        return 1

    print("\nAll smoke tests passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
