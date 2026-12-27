from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from boss_encounters import ActiveBossEncounter
from game_engine import GameState, PartyMember, QuestState
from shop_system import ShopEconomyState, export_shop_state, import_shop_state

if TYPE_CHECKING:
    from game_engine import RPGGameEngine

_SAVE_READ_ERRORS = (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError)

CAULDRON_CURRENCIES = ("silver", "gold", "platinum", "gem")



MODULE_NAMES = ("maze", "gauntlet", "train")


def _normalize_module_ledger(raw: object) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {name: 0 for name in MODULE_NAMES}
    out: dict[str, int] = {}
    for name in MODULE_NAMES:
        val = raw.get(name, 0)
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            val = 0
        out[name] = val
    for k, v in raw.items():
        if k not in out and isinstance(k, str) and not isinstance(v, bool) and isinstance(v, int) and v >= 0:
            out[k] = v
    return out


def _normalize_daily_locks(raw: object) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v) for k, v in raw.items() if isinstance(k, str) and v is not None}


def load_module_exp_ledger(path: str | Path) -> dict[str, int]:
    target = Path(path)
    if not target.exists():
        return {name: 0 for name in MODULE_NAMES}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except _SAVE_READ_ERRORS:
        return {name: 0 for name in MODULE_NAMES}
    return _normalize_module_ledger(raw.get("module_exp_ledger") if isinstance(raw, dict) else None)


def load_daily_locks(path: str | Path) -> dict[str, str]:
    target = Path(path)
    if not target.exists():
        return {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except _SAVE_READ_ERRORS:
        return {}
    return _normalize_daily_locks(raw.get("daily_locks") if isinstance(raw, dict) else None)

def _normalize_cauldron(raw: Any) -> dict[str, int]:
    if not isinstance(raw, dict):
        return {c: 0 for c in CAULDRON_CURRENCIES}
    normalized: dict[str, int] = {}
    for curr in CAULDRON_CURRENCIES:
        val = raw.get(curr, 0)
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            val = 0
        normalized[curr] = val
    return normalized


def load_dragon_cauldron(path: str | Path) -> dict[str, int]:
    """Load Dragon Cauldron balances from the main save JSON, defaulting to zeros."""
    target = Path(path)
    if not target.exists():
        return {c: 0 for c in CAULDRON_CURRENCIES}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except _SAVE_READ_ERRORS:
        return {c: 0 for c in CAULDRON_CURRENCIES}
    if not isinstance(raw, dict):
        return {c: 0 for c in CAULDRON_CURRENCIES}
    return _normalize_cauldron(raw.get("dragon_cauldron"))


def resolve_save_path(
    filename: str = "rpg_save.json",
    project_root: str | Path | None = None,
) -> Path:
    """Resolve the writable save file location for Flet / Termux / desktop."""
    env_override = os.environ.get("RPG_SAVE_PATH")
    if env_override:
        return Path(env_override).expanduser()

    flet_storage = os.environ.get("FLET_APP_STORAGE_DATA")
    if flet_storage:
        return Path(flet_storage).expanduser() / filename

    prefix = os.environ.get("PREFIX", "")
    if "com.termux" in prefix or Path("/data/data/com.termux/files").exists():
        base = Path(os.environ.get("HOME", "~")).expanduser() / ".local" / "share" / "rpg"
        return base / filename

    root = Path(project_root) if project_root else Path(__file__).resolve().parent
    return root / "saves" / filename


def serialize_boss(boss: ActiveBossEncounter | None) -> dict[str, Any] | None:
    if boss is None:
        return None
    return asdict(boss)


def deserialize_boss(raw: dict[str, Any] | None) -> ActiveBossEncounter | None:
    if not raw:
        return None
    return ActiveBossEncounter(
        boss_id=str(raw["boss_id"]),
        name=str(raw["name"]),
        tier=str(raw.get("tier", "Boss")),
        source_cr=str(raw.get("source_cr", "1")),
        level=int(raw.get("level", 1)),
        phase=int(raw.get("phase", 1)),
        hp=int(raw.get("hp", 1)),
        max_hp=int(raw.get("max_hp", 1)),
        defense=int(raw.get("defense", 10)),
        speed=int(raw.get("speed", 30)),
        traits=list(raw.get("traits", [])),
        actions=list(raw.get("actions", [])),
        loot_table=list(raw.get("loot_table", [])),
        reward_multiplier=float(raw.get("reward_multiplier", 1.0)),
    )


def state_to_dict(state: GameState, roller_recent_ids: list[str] | None = None) -> dict[str, Any]:
    qs = state.quest_state
    recent_ids = list(roller_recent_ids if roller_recent_ids is not None else state.recent_boss_ids)
    return {
        "schema_version": 2,
        "gold": int(state.gold),
        "loan_balance": int(state.loan_balance),
        "stash": list(state.stash),
        "recent_boss_ids": recent_ids[-12:],
        "combat_log": list(state.combat_log[-100:]),
        "dragon_cauldron": _normalize_cauldron(getattr(state, "dragon_cauldron", None)),
        "party": [
            {
                "name": m.name,
                "char_class": m.char_class,
                "level": m.level,
                "hp": m.hp,
                "max_hp": m.max_hp,
                "speed": m.speed,
                "attack": m.attack,
                "defense": m.defense,
                "xp": m.xp,
                "stats": dict(m.stats),
            }
            for m in state.party
        ],
        "quest_state": {
            "active_line_id": qs.active_line_id,
            "locked_line_id": qs.locked_line_id,
            "line_completed": bool(qs.line_completed),
            "act_index": int(qs.act_index),
            "quest_index": int(qs.quest_index),
            "completed_ids": list(qs.completed_ids),
            "last_puzzle": qs.last_puzzle,
            "last_rarity_roll": qs.last_rarity_roll,
        },
        "active_boss": serialize_boss(state.active_boss),
    }


def dict_to_state(payload: dict[str, Any]) -> GameState:
    party = [
        PartyMember(
            name=str(m["name"]),
            char_class=str(m["char_class"]),
            level=int(m.get("level", 1)),
            hp=int(m.get("hp", 40)),
            max_hp=int(m.get("max_hp", 40)),
            speed=int(m.get("speed", 30)),
            attack=int(m.get("attack", 10)),
            defense=int(m.get("defense", 10)),
            xp=int(m.get("xp", 0)),
            stats=dict(m.get("stats", {"STR": 12, "DEX": 12, "CON": 12, "INT": 12, "WIS": 12, "CHA": 12})),
        )
        for m in payload.get("party", [])
    ]

    qs_raw = payload.get("quest_state", {})
    quest_state = QuestState(
        active_line_id=str(qs_raw.get("active_line_id", "MQ_FROST_HARLEQUIN")),
        locked_line_id=qs_raw.get("locked_line_id"),
        line_completed=bool(qs_raw.get("line_completed", False)),
        act_index=int(qs_raw.get("act_index", 0)),
        quest_index=int(qs_raw.get("quest_index", 0)),
        completed_ids=list(qs_raw.get("completed_ids", [])),
        last_puzzle=qs_raw.get("last_puzzle"),
        last_rarity_roll=qs_raw.get("last_rarity_roll"),
    )

    recent_boss_ids = list(payload.get("recent_boss_ids", []))
    active_boss = deserialize_boss(payload.get("active_boss"))

    return GameState(
        party=party,
        gold=int(payload.get("gold", 100)),
        loan_balance=int(payload.get("loan_balance", 0)),
        stash=list(payload.get("stash", [])),
        quest_state=quest_state,
        active_boss=active_boss,
        recent_boss_ids=recent_boss_ids,
        combat_log=list(payload.get("combat_log", [])),
        dragon_cauldron=_normalize_cauldron(payload.get("dragon_cauldron")),
    )


def sync_roller_cooldowns(engine: RPGGameEngine, state: GameState) -> None:
    merged = list(dict.fromkeys([*state.recent_boss_ids, *engine.boss_roller.recent_ids]))[-12:]
    engine.boss_roller.recent_ids = list(merged)
    state.recent_boss_ids = list(merged)


def _atomic_write_json(target: Path, payload: dict[str, Any]) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".save_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target


def save_game_atomic(
    state: GameState,
    path: str | Path | None = None,
    engine: RPGGameEngine | None = None,
    shop_economy: ShopEconomyState | None = None,
) -> Path:
    if engine is not None:
        sync_roller_cooldowns(engine, state)
        roller_ids = list(engine.boss_roller.recent_ids)
    else:
        roller_ids = list(state.recent_boss_ids)

    target = resolve_save_path() if path is None else Path(path)
    payload = state_to_dict(state, roller_recent_ids=roller_ids)
    if shop_economy is not None:
        payload["shop_economy"] = export_shop_state(shop_economy)
    return _atomic_write_json(target, payload)


def save_game_payload(
    path: str | Path,
    payload: dict[str, Any],
    shop_economy: ShopEconomyState | None = None,
) -> Path:
    target = Path(path)
    data = dict(payload)
    if shop_economy is not None:
        data["shop_economy"] = export_shop_state(shop_economy)
    return _atomic_write_json(target, data)


def extract_shop_economy(path: str | Path) -> ShopEconomyState:
    target = Path(path)
    if not target.exists():
        return ShopEconomyState()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("shop_economy"), dict):
            return import_shop_state(raw["shop_economy"])
    except _SAVE_READ_ERRORS:
        return ShopEconomyState()
    return ShopEconomyState()


def load_game(
    path: str | Path | None = None,
    engine: RPGGameEngine | None = None,
) -> GameState | None:
    target = resolve_save_path() if path is None else Path(path)
    if not target.exists():
        return None
    payload = json.loads(target.read_text(encoding="utf-8"))
    state = dict_to_state(payload)
    if engine is not None:
        sync_roller_cooldowns(engine, state)
    return state


def _enum_name(val: Any) -> str | None:
    if val is None:
        return None
    return getattr(val, "name", str(val))


def _enum_from_key(enum_cls: Any, key: Any, default: Any) -> Any:
    if key is None:
        return default
    if isinstance(key, enum_cls):
        return key
    s = str(key)
    if s in enum_cls.__members__:
        return enum_cls[s]
    for member in enum_cls:
        if member.value == s or member.name == s:
            return member
    return default


def _affix_name(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, str):
        return val
    return getattr(val, "name", str(val))


def _serialize_item(item: Any) -> dict[str, Any]:
    return {
        "item_id": getattr(item, "item_id", ""),
        "name": getattr(item, "name", "Item"),
        "slot": _enum_name(getattr(item, "slot", None)),
        "rarity": _enum_name(getattr(item, "rarity", None)),
        "value_silver": int(getattr(item, "value_silver", 0)),
        "damage": int(getattr(item, "damage", 0)),
        "defense": int(getattr(item, "defense", 0)),
        "magic_bonus": int(getattr(item, "magic_bonus", 0)),
        "accuracy_bonus": int(getattr(item, "accuracy_bonus", 0)),
        "stealth_bonus": int(getattr(item, "stealth_bonus", 0)),
        "speed_bonus": int(getattr(item, "speed_bonus", 0)),
        "two_handed": bool(getattr(item, "two_handed", False)),
        "is_shield": bool(getattr(item, "is_shield", False)),
        "armor_tier": getattr(item, "armor_tier", None),
        "rune_type": _enum_name(getattr(item, "rune_type", None)),
        "prefix": _affix_name(getattr(item, "prefix", None)),
        "suffix": _affix_name(getattr(item, "suffix", None)),
    }


def _deserialize_item(raw: dict[str, Any] | None) -> Any | None:
    if not isinstance(raw, dict):
        return None
    from models import EquipSlot, Item, Rarity, RuneType

    rune_raw = raw.get("rune_type")
    rune_val = _enum_from_key(RuneType, rune_raw, None) if rune_raw else None
    item = Item(
        str(raw.get("item_id", "")),
        str(raw.get("name", "Item")),
        _enum_from_key(EquipSlot, raw.get("slot"), EquipSlot.MAIN_HAND),
        _enum_from_key(Rarity, raw.get("rarity"), Rarity.COMMON),
        int(raw.get("value_silver", 0)),
        damage=int(raw.get("damage", 0)),
        defense=int(raw.get("defense", 0)),
        magic_bonus=int(raw.get("magic_bonus", 0)),
        accuracy_bonus=int(raw.get("accuracy_bonus", 0)),
        stealth_bonus=int(raw.get("stealth_bonus", 0)),
        speed_bonus=int(raw.get("speed_bonus", 0)),
        two_handed=bool(raw.get("two_handed", False)),
        is_shield=bool(raw.get("is_shield", False)),
        armor_tier=raw.get("armor_tier"),
        rune_type=rune_val,
    )
    prefix_val = raw.get("prefix")
    if prefix_val is not None:
        item.prefix = prefix_val or None
    suffix_val = raw.get("suffix")
    if suffix_val is not None:
        item.suffix = suffix_val or None
    return item
def _serialize_track(track: Any) -> dict[str, Any]:
    if track is None:
        return {"level": 1, "exp": 0}
    return {
        "level": int(getattr(track, "level", 1)),
        "exp": int(getattr(track, "exp", 0)),
    }


def _restore_track(track: Any, raw: dict[str, Any] | None) -> None:
    if track is None or not isinstance(raw, dict):
        return
    track.level = int(raw.get("level", getattr(track, "level", 1)))
    track.exp = int(raw.get("exp", getattr(track, "exp", 0)))


def _serialize_character(char: Any) -> dict[str, Any]:
    stats_raw = getattr(char, "stats", {}) or {}
    stats_out = {(_enum_name(k) or str(k)): int(v) for k, v in stats_raw.items()}
    eq_raw = getattr(char, "equipment", {}) or {}
    eq_out = {
        (_enum_name(slot) or str(slot)): _serialize_item(item)
        for slot, item in eq_raw.items()
        if item is not None
    }
    return {
        "name": getattr(char, "name", "Adventurer"),
        "gender": getattr(char, "gender", "Unspecified"),
        "char_class": _enum_name(getattr(char, "char_class", None)),
        "profession": _enum_name(getattr(char, "profession", None)),
        "row": _enum_name(getattr(char, "row", None)),
        "magic_specialty": getattr(char, "magic_specialty", None),
        "backstory": getattr(char, "backstory", ""),
        "description": getattr(char, "description", ""),
        "max_hp": int(getattr(char, "max_hp", 100)),
        "current_hp": int(getattr(char, "current_hp", 100)),
        "skill_points_pool": int(getattr(char, "skill_points_pool", 0)),
        "stats": stats_out,
        "equipment": eq_out,
        "char_track": _serialize_track(getattr(char, "char_track", None)),
        "class_track": _serialize_track(getattr(char, "class_track", None)),
        "profession_track": _serialize_track(getattr(char, "profession_track", None)),
    }


def _deserialize_character(raw: dict[str, Any]) -> Any:
    from models import Character, CharClass, CombatRow, EquipSlot, Profession, Stat

    stats_map = {
        _enum_from_key(Stat, k, Stat.STRENGTH): int(v)
        for k, v in (raw.get("stats") or {}).items()
    }
    for s in Stat:
        stats_map.setdefault(s, 10)

    max_hp = int(raw.get("max_hp", 60 + stats_map[Stat.HEART] * 4))
    char = Character(
        name=str(raw.get("name", "Adventurer")),
        gender=str(raw.get("gender", "Unspecified")),
        char_class=_enum_from_key(CharClass, raw.get("char_class"), CharClass.SOLDIER),
        profession=_enum_from_key(Profession, raw.get("profession"), Profession.WEAPONS),
        stats=stats_map,
        backstory=str(raw.get("backstory", "")),
        description=str(raw.get("description", "")),
        row=_enum_from_key(CombatRow, raw.get("row"), CombatRow.FRONT),
        max_hp=max_hp,
        current_hp=int(raw.get("current_hp", max_hp)),
        magic_specialty=raw.get("magic_specialty"),
    )
    char.skill_points_pool = int(raw.get("skill_points_pool", 0))
    _restore_track(getattr(char, "char_track", None), raw.get("char_track"))
    _restore_track(getattr(char, "class_track", None), raw.get("class_track"))
    _restore_track(getattr(char, "profession_track", None), raw.get("profession_track"))

    eq_dict = getattr(char, "equipment", None)
    if isinstance(eq_dict, dict):
        for slot_key, item_raw in (raw.get("equipment") or {}).items():
            slot_enum = _enum_from_key(EquipSlot, slot_key, None)
            item_obj = _deserialize_item(item_raw)
            if slot_enum is not None and item_obj is not None:
                eq_dict[slot_enum] = item_obj
    return char


def save_game(
    path: str | Path,
    party: Any,
    board: Any,
    last_seen_ts: float = 0.0,
    stash: list[Any] | None = None,
    craft_inventory: dict[str, int] | None = None,
    shop_economy: ShopEconomyState | None = None,
    dragon_cauldron: dict[str, int] | None = None,
    module_exp_ledger: dict[str, int] | None = None,
    daily_locks: dict[str, str] | None = None,
) -> Path:
    """Compatibility wrapper for main.py's legacy save_game() call signature."""
    target = Path(path)
    existing: dict[str, Any] = {}
    if target.exists():
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except _SAVE_READ_ERRORS:
            existing = {}

    existing["schema_version"] = 2
    existing["last_seen_ts"] = float(last_seen_ts)
    if stash is not None:
        existing["stash_count"] = len(stash)
        existing["stash_names"] = [getattr(it, "name", str(it)) for it in stash]
        existing["stash_items"] = [_serialize_item(it) for it in stash]
    if party is not None:
        wallet = getattr(party, "wallet", None)
        if wallet is not None:
            existing["wallet_snapshot"] = {
                "silver": int(getattr(wallet, "silver", 0)),
                "gold": int(getattr(wallet, "gold", 0)),
                "platinum": int(getattr(wallet, "platinum", 0)),
                "gem": int(getattr(wallet, "gem", 0)),
            }
        loans = getattr(party, "active_loans", None)
        if loans is not None:
            existing["active_loans_snapshot"] = [
                {
                    "remaining_silver": int(getattr(ln, "remaining_silver", 0)),
                    "interest_rate": float(getattr(ln, "interest_rate", 0.0)),
                }
                for ln in loans
            ]
    if craft_inventory is not None:
        existing["craft_inventory"] = dict(craft_inventory)
    if shop_economy is not None:
        existing["shop_economy"] = export_shop_state(shop_economy)
    if dragon_cauldron is not None:
        existing["dragon_cauldron"] = _normalize_cauldron(dragon_cauldron)
    if module_exp_ledger is not None:
        existing["module_exp_ledger"] = _normalize_module_ledger(module_exp_ledger)
    if daily_locks is not None:
        existing["daily_locks"] = _normalize_daily_locks(daily_locks)
    members = getattr(party, "members", []) or []
    existing["party_summary"] = {
        "location": getattr(party, "location", "Oakhaven"),
        "member_count": len(members),
    }
    existing["party_roster"] = [_serialize_character(m) for m in members]
    completed_set = {str(q_id) for q_id in getattr(board, "completed_quest_ids", set()) or set()}
    completed_ids = sorted(completed_set)
    board_active_ids = [
        str(getattr(q, "quest_id", q))
        for q in (getattr(board, "active_quests", []) or [])
    ]
    party_active_ids = [str(q_id) for q_id in (getattr(party, "active_quest_ids", []) or [])]
    active_ids = [
        qid for qid in dict.fromkeys(board_active_ids + party_active_ids) if qid not in completed_set
    ]
    existing["completed_quest_ids"] = completed_ids
    existing["active_quest_ids"] = active_ids
    existing["board_summary"] = {
        "active_count": len(active_ids),
        "available_count": len(getattr(board, "available_quests", [])),
        "active_quest_ids": active_ids,
        "completed_quest_ids": completed_ids,
    }
    return _atomic_write_json(target, existing)


def _hydrate_completed_quests(target_board: Any, save_file: Path) -> None:
    if target_board is None or not hasattr(target_board, "completed_quest_ids"):
        return
    try:
        payload = json.loads(Path(save_file).read_text(encoding="utf-8"))
    except _SAVE_READ_ERRORS:
        return
    ids = payload.get("completed_quest_ids")
    if not isinstance(ids, list):
        summary = payload.get("board_summary") or {}
        ids = summary.get("completed_quest_ids") if isinstance(summary, dict) else []
    if isinstance(ids, list):
        target_board.completed_quest_ids.update(str(x) for x in ids)


def _sync_quest_state_after_load(party: Any, board: Any, save_file: Path) -> None:
    if board is None:
        return
    _hydrate_completed_quests(board, save_file)

    completed_ids = {str(q_id) for q_id in getattr(board, "completed_quest_ids", set()) or set()}
    board_active = list(getattr(board, "active_quests", []) or [])
    board_active_ids = [
        str(getattr(q, "quest_id", q))
        for q in board_active
        if str(getattr(q, "quest_id", q)) not in completed_ids
    ]

    party_active_raw = list(getattr(party, "active_quest_ids", []) or []) if party is not None else []
    party_active_ids: list[str] = []
    for q_id in party_active_raw:
        qid = str(q_id)
        if qid not in completed_ids and qid not in party_active_ids:
            party_active_ids.append(qid)

    if board_active_ids:
        merged_ids = list(dict.fromkeys(board_active_ids + [q for q in party_active_ids if q not in board_active_ids]))
    else:
        merged_ids = party_active_ids

    if hasattr(board, "active_quests"):
        board.active_quests = [
            q for q in board_active if str(getattr(q, "quest_id", q)) in set(merged_ids)
        ]
    if party is not None and hasattr(party, "active_quest_ids"):
        party.active_quest_ids = merged_ids


def load_game_full(path: str | Path) -> tuple[Any, Any, float, list[Any], dict[str, int]]:
    """Compatibility wrapper for main.py's legacy load_game_full() call signature."""
    from main import (
        create_default_state,
        create_starter_materials,
        create_starter_stash,
    )

    party, board, default_ts = create_default_state()
    stash = create_starter_stash()
    craft_inventory = create_starter_materials()
    target = Path(path)
    if not target.exists():
        _sync_quest_state_after_load(party, board, target)
        return party, board, default_ts, stash, craft_inventory
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        ts = float(raw.get("last_seen_ts", default_ts))
        mats = raw.get("craft_inventory")
        if isinstance(mats, dict):
            craft_inventory = {str(k): int(v) for k, v in mats.items()}
        summary = raw.get("party_summary", {})
        loc = summary.get("location")
        if isinstance(loc, str) and loc:
            party.location = loc
        wallet_snap = raw.get("wallet_snapshot")
        if isinstance(wallet_snap, dict) and getattr(party, "wallet", None) is not None:
            party.wallet.silver = int(wallet_snap.get("silver", party.wallet.silver))
            party.wallet.gold = int(wallet_snap.get("gold", party.wallet.gold))
            party.wallet.platinum = int(wallet_snap.get("platinum", party.wallet.platinum))
            party.wallet.gem = int(wallet_snap.get("gem", party.wallet.gem))
        roster_raw = raw.get("party_roster")
        if isinstance(roster_raw, list):
            party.members = [_deserialize_character(m) for m in roster_raw if isinstance(m, dict)]
        stash_raw = raw.get("stash_items")
        if isinstance(stash_raw, list):
            restored = [_deserialize_item(it) for it in stash_raw if isinstance(it, dict)]
            stash = [it for it in restored if it is not None]
        _hydrate_completed_quests(board, Path(path))
        _sync_quest_state_after_load(party, board, target)
        return party, board, ts, stash, craft_inventory
    except _SAVE_READ_ERRORS:
        _hydrate_completed_quests(board, Path(path))
        _sync_quest_state_after_load(party, board, target)
        return party, board, default_ts, stash, craft_inventory
