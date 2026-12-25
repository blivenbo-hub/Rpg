import json
import os
import random
import time
from pathlib import Path

import flet as ft

from combat_math import (
    calculate_melee_damage,
    calculate_ranged_damage,
    calculate_spell_damage,
)
from crafting import Recipe, attempt_craft
from dialogue import DialogueSession, generate_npc_dialogue
from economy import (
    exchange_currency,
    get_bank_interest_rate,
    process_loot_with_loans,
    take_bank_loan,
)
from models import (
    CLASS_SPECS,
    Character,
    CharClass,
    CombatRow,
    CurrencyType,
    EquipSlot,
    FactionStanding,
    Item,
    Party,
    Profession,
    Rarity,
    RuneType,
    Spell,
    Stat,
    Wallet,
)
from offline_adventure import run_offline_catchup
from quests import (
    BountyBoard,
    QuestType,
    generate_bounty_quest,
    generate_main_quest_tree,
)
from save_load import load_game_full, save_game
from shop_system import (
    EquipmentShopManager,
    ShopEconomyState,
    export_shop_state,
    import_shop_state,
)
from shop_tab_gates_patch import build_shop_tab_with_gates

# ---------------------------------------------------------------------------
# Safe Cross-Platform Save Path (Android APK + Linux/Windows/Termux)
# ---------------------------------------------------------------------------

def get_save_path() -> Path:
    base_dir = os.environ.get("FLET_APP_STORAGE_DATA")
    if base_dir:
        return Path(base_dir) / "pocket_party_save.json"
    return Path.home() / ".pocket_party_rpg" / "pocket_party_save.json"


SAVE_PATH = get_save_path()
SHOP_SAVE_PATH = SAVE_PATH.with_name("pocket_party_shop.json")


# ---------------------------------------------------------------------------
# Default Starter State (used on first launch or legacy v1 saves)
# ---------------------------------------------------------------------------

def _make_stats(base: int = 12) -> dict[Stat, int]:
    return {stat: base for stat in Stat}


def create_default_state() -> tuple[Party, BountyBoard, float]:
    soldier = Character(
        name="Alden",
        gender="M",
        char_class=CharClass.SOLDIER,
        profession=Profession.WEAPONS,
        stats=_make_stats(13),
        row=CombatRow.FRONT,
    )
    mage = Character(
        name="Lyra",
        gender="F",
        char_class=CharClass.MAGE,
        profession=Profession.POTIONS_POISONS,
        stats=_make_stats(14),
        row=CombatRow.BACK,
        magic_specialty="Arcane",
    )
    factions = {
        "the_crown": FactionStanding("the_crown", "The Crown", location=None),
        "bank": FactionStanding("bank", "Iron Bank", location="Oakhaven", level=1),
        "guard": FactionStanding("guard", "City Guard", location="Oakhaven", opposed_faction_id="thieves"),
        "thieves": FactionStanding("thieves", "Thieves' Guild", location="Oakhaven", opposed_faction_id="guard"),
    }
    party = Party(
        members=[soldier, mage],
        wallet=Wallet(silver=250, gold=10),
        location="Oakhaven",
        factions=factions,
        quest_points=10,
    )
    board = BountyBoard()
    board.available_quests.extend(generate_main_quest_tree(party, depth=2))
    board.available_quests.append(generate_bounty_quest(party, Rarity.COMMON, faction_id="guard"))
    return party, board, time.time()


def create_starter_stash() -> list[Item]:
    return [
        Item("st_sword", "Iron Short Sword", EquipSlot.MAIN_HAND, Rarity.COMMON, 40, damage=12),
        Item("st_greatsword", "Iron Greatsword", EquipSlot.MAIN_HAND, Rarity.UNCOMMON, 75, damage=22, two_handed=True),
        Item("st_shield", "Oak Kite Shield", EquipSlot.OFF_HAND, Rarity.COMMON, 35, is_shield=True, defense=10),
        Item("st_robe", "Apprentice Robe", EquipSlot.ARMOR_OR_ROBE, Rarity.COMMON, 45, armor_tier="Robe", magic_bonus=6),
        Item("st_leather", "Leather Jerkin", EquipSlot.ARMOR_OR_ROBE, Rarity.COMMON, 45, armor_tier="Light", defense=9),
        Item("st_gloves", "Ranger Gloves", EquipSlot.GLOVES, Rarity.COMMON, 30, accuracy_bonus=5),
        Item("st_boots", "Swift Boots", EquipSlot.BOOTS_OR_SHOES, Rarity.UNCOMMON, 50, speed_bonus=3),
        Item("st_rune_sq", "Magical Square Rune", EquipSlot.RUNE_1, Rarity.RARE, 120, rune_type=RuneType.MAGICAL_SQUARE),
    ]


def create_starter_materials() -> dict[str, int]:
    return {
        "iron_ingot": 6,
        "wood_grip": 5,
        "mana_dust": 3,
        "cured_hide": 4,
    }


def _load_shop_economy(raw_payload: dict | None) -> ShopEconomyState:
    if raw_payload and isinstance(raw_payload.get("shop_economy"), dict):
        return import_shop_state(raw_payload["shop_economy"])
    if SHOP_SAVE_PATH.exists():
        try:
            data = json.loads(SHOP_SAVE_PATH.read_text(encoding="utf-8"))
            return import_shop_state(data)
        except Exception:
            pass
    return ShopEconomyState()


def _save_shop_economy(economy: ShopEconomyState) -> None:
    SHOP_SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = SHOP_SAVE_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(export_shop_state(economy), indent=2), encoding="utf-8")
    os.replace(tmp_path, SHOP_SAVE_PATH)


# ---------------------------------------------------------------------------
# Equip Validation & Formatting Helpers
# ---------------------------------------------------------------------------

def _is_rune_slot(slot: EquipSlot) -> bool:
    return slot in (
        EquipSlot.RUNE_1, EquipSlot.RUNE_2, EquipSlot.RUNE_3,
        EquipSlot.RUNE_4, EquipSlot.RUNE_5,
    )


def can_equip_item(char: Character, item: Item, target_slot: EquipSlot) -> tuple[bool, str]:
    spec = CLASS_SPECS[char.char_class]

    if _is_rune_slot(item.slot):
        if not _is_rune_slot(target_slot):
            return False, f"{item.name} must go in a Rune slot."
    elif item.slot == EquipSlot.MAIN_HAND and target_slot == EquipSlot.OFF_HAND and not item.two_handed:
        pass
    elif item.slot != target_slot:
        return False, f"{item.name} belongs in {item.slot.value}, not {target_slot.value}."

    if item.is_shield and not spec.allows_shield:
        return False, f"{char.char_class.value} cannot equip shields."

    if item.armor_tier and item.armor_tier not in spec.allowed_armor:
        return False, f"{char.char_class.value} cannot wear {item.armor_tier} armor."

    if item.two_handed and target_slot == EquipSlot.OFF_HAND:
        return False, "Two-handed weapons must be equipped in Main Hand."

    return True, "OK"


def _format_item_stats(item: Item) -> str:
    parts: list[str] = []
    if item.damage:
        parts.append(f"+{item.damage} DMG")
    if item.defense:
        parts.append(f"+{item.defense} DEF")
    if item.magic_bonus:
        parts.append(f"+{item.magic_bonus} MAG")
    if item.accuracy_bonus:
        parts.append(f"+{item.accuracy_bonus} ACC")
    if item.stealth_bonus:
        parts.append(f"+{item.stealth_bonus} STL")
    if item.speed_bonus:
        parts.append(f"+{item.speed_bonus} SPD")
    if item.two_handed:
        parts.append("2H")
    if item.is_shield:
        parts.append("Shield")
    if item.armor_tier:
        parts.append(item.armor_tier)
    if item.rune_type:
        parts.append(f"Rune:{item.rune_type.value}")
    if item.prefix:
        parts.append(f"[{item.prefix.name}]")
    if item.suffix:
        parts.append(f"[{item.suffix.name}]")
    return " | ".join(parts) if parts else f"Value: {item.value_silver}S"


def _is_ranged_weapon(item: Item | None) -> bool:
    if item is None:
        return False
    name_l = item.name.lower()
    return any(k in name_l for k in ("bow", "crossbow", "sling", "dart", "javelin", "throw"))


def _can_use_ranged(char: Character) -> bool:
    if _is_ranged_weapon(char.equipment.get(EquipSlot.MAIN_HAND)):
        return True
    if _is_ranged_weapon(char.equipment.get(EquipSlot.OFF_HAND)):
        return True
    return char.char_class.name in ("RANGER", "ARCHER", "HUNTER", "ROGUE")


def _can_cast_spells(char: Character) -> bool:
    return char.char_class.name in (
        "MAGE", "WIZARD", "CLERIC", "PRIEST", "SHAMAN", "DRUID", "WARLOCK", "PALADIN",
    )


# ---------------------------------------------------------------------------
# Static Game Data: Recipes, Spells, Skill Trees, World Locations
# ---------------------------------------------------------------------------

STARTER_RECIPES: list[Recipe] = [
    Recipe(
        recipe_id="rec_iron_blade",
        output_name="Iron Longsword",
        slot=EquipSlot.MAIN_HAND,
        profession=Profession.WEAPONS,
        rarity=Rarity.COMMON,
        materials={"iron_ingot": 2, "wood_grip": 1},
        base_value_silver=45,
        base_damage=12,
    ),
    Recipe(
        recipe_id="rec_oak_staff",
        output_name="Arcane Oak Staff",
        slot=EquipSlot.MAIN_HAND,
        profession=Profession.WEAPONS,
        rarity=Rarity.UNCOMMON,
        materials={"wood_grip": 2, "mana_dust": 1},
        base_value_silver=75,
        base_damage=8,
        two_handed=True,
    ),
    Recipe(
        recipe_id="rec_leather_vest",
        output_name="Stitched Leather Vest",
        slot=EquipSlot.ARMOR_OR_ROBE,
        profession=Profession.LEATHER,
        rarity=Rarity.COMMON,
        materials={"cured_hide": 2},
        base_value_silver=50,
        base_defense=10,
        armor_tier="Light",
    ),
]

SPELL_CATALOG: list[Spell] = [
    Spell(
        spell_id="arc_bolt",
        name="Arcane Bolt",
        magic_type="Arcane",
        level=1,
        description="Fires a concentrated bolt of arcane force.",
        tactical_example="Reliable ranged pressure from the Back Row.",
    ),
    Spell(
        spell_id="fire_spark",
        name="Ember Lash",
        magic_type="Fire",
        level=1,
        description="Sears a single target with a whip of flame.",
        tactical_example="High burst damage against beasts and unarmored foes.",
    ),
    Spell(
        spell_id="mend_light",
        name="Mending Light",
        magic_type="Light",
        level=1,
        description="Channels warm light to restore HP to the most injured ally.",
        tactical_example="Keeps Front Row tanks standing in long fights.",
    ),
    Spell(
        spell_id="spirit_hex",
        name="Spirit Hex",
        magic_type="Spirit",
        level=1,
        description="Strikes the target's spirit with ancestral energy.",
        tactical_example="Great for Shamans disrupting heavy armor enemies.",
    ),
    Spell(
        spell_id="void_lance",
        name="Shadow Lance",
        magic_type="Dark",
        level=3,
        description="Pierces the target with a shard of condensed shadow.",
        tactical_example="Strong mid-level nuke for Mages and Warlocks.",
    ),
]

SKILL_TREES: dict[str, list[dict[str, str]]] = {
    "SOLDIER": [
        {"id": "sk_iron_skin", "name": "Iron Guard", "desc": "+2 Defense & +10 Max HP per rank."},
        {"id": "sk_heavy_blow", "name": "Heavy Cleave", "desc": "+2 Strength for melee attacks."},
    ],
    "MAGE": [
        {"id": "sk_arcane_focus", "name": "Arcane Focus", "desc": "+2 Intelligence for spell scaling."},
        {"id": "sk_mana_flow", "name": "Mana Flow", "desc": "+2 Speed when casting from the Back Row."},
    ],
    "ALCHEMIST": [
        {"id": "sk_volatile_mix", "name": "Volatile Mix", "desc": "+4 damage to Alchemical Flask."},
        {"id": "sk_field_tonic", "name": "Field Tonic", "desc": "Alchemical Flask also heals the Alchemist slightly."},
    ],
    "SHAMAN": [
        {"id": "sk_spirit_bond", "name": "Spirit Bond", "desc": "+6 healing on Spirit Mend totem."},
        {"id": "sk_ancestral_fury", "name": "Ancestral Fury", "desc": "+3 spirit damage on Spirit Totem blast."},
    ],
}

DEFAULT_SKILLS: list[dict[str, str]] = [
    {"id": "sk_keen_eye", "name": "Keen Eye", "desc": "+2 Accuracy & +1 Speed."},
    {"id": "sk_second_wind", "name": "Second Wind", "desc": "+10 Max HP on unlock."},
]


def _skills_for_class(char: Character) -> list[dict[str, str]]:
    return SKILL_TREES.get(char.char_class.name, DEFAULT_SKILLS)


WORLD_LOCATIONS: dict[str, dict] = {
    "Oakhaven": {
        "kind": "Town",
        "desc": "Bustling market hub with the Iron Bank, Guard barracks, and forge.",
        "enemies": [("Training Dummy", 120, 10)],
        "materials": {"iron_ingot": 1, "wood_grip": 1},
    },
    "Whispering Woods": {
        "kind": "Forest",
        "desc": "Dense canopy rich in timber and medicinal herbs.",
        "enemies": [("Forest Goblin", 65, 11), ("Briar Wolf", 80, 12)],
        "materials": {"wood_grip": 2, "cured_hide": 1},
    },
    "Ironpeak Hills": {
        "kind": "Hills",
        "desc": "Windy rocky slopes prized by weaponsmiths and miners.",
        "enemies": [("Hill Bandit", 95, 13), ("Stone Beetle", 110, 12)],
        "materials": {"iron_ingot": 2, "mana_dust": 1},
    },
    "Ashfang Camp": {
        "kind": "Monster Encampment",
        "desc": "Fortified raider camp holding rare arcane dust and heavy loot.",
        "enemies": [("Orc Marauder", 130, 14), ("Ashfang Shaman", 115, 15)],
        "materials": {"mana_dust": 2, "iron_ingot": 1, "cured_hide": 1},
    },
}


# ---------------------------------------------------------------------------
# Flet 1.x App Shell
# ---------------------------------------------------------------------------


FULL_PARTY_SIZE = 5


def _has_full_party(party: Party) -> bool:
    return len(getattr(party, "members", [])) >= FULL_PARTY_SIZE

def main(page: ft.Page) -> None:
    page.title = "Pocket Party RPG"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 12
    page.scroll = ft.ScrollMode.AUTO

    raw_payload: dict | None = None
    if SAVE_PATH.exists():
        party, board, last_seen_ts, stash, craft_inventory = load_game_full(SAVE_PATH)
        with SAVE_PATH.open("r", encoding="utf-8") as fh:
            raw_payload = json.load(fh)
        if "stash" not in raw_payload:
            stash = create_starter_stash()
        if "craft_inventory" not in raw_payload:
            craft_inventory = create_starter_materials()
    else:
        party, board, last_seen_ts = create_default_state()
        stash = create_starter_stash()
        craft_inventory = create_starter_materials()
        save_game(
            SAVE_PATH,
            party,
            board,
            last_seen_ts=last_seen_ts,
            stash=stash,
            craft_inventory=craft_inventory,
        )

    loc_info = WORLD_LOCATIONS.get(party.location, WORLD_LOCATIONS["Oakhaven"])
    init_e_name, init_e_hp, init_e_stat = loc_info["enemies"][0]
    dummy_enemy = Character(
        name=init_e_name,
        gender="N/A",
        char_class=CharClass.SOLDIER,
        profession=Profession.ARMOR,
        stats=_make_stats(init_e_stat),
        row=CombatRow.FRONT,
        max_hp=init_e_hp,
        current_hp=init_e_hp,
    )
    active_combat_quest_id: str | None = None
    selected_spells: dict[str, str] = {}
    unlocked_skills: dict[str, set[str]] = {}

    shop_mgr = EquipmentShopManager()
    shop_economy = _load_shop_economy(raw_payload)
    shop_container = ft.Container(expand=True, padding=8)
    status_banner = ft.Text(f"Loaded from {SAVE_PATH.name}", size=12, color=ft.Colors.GREY_400)

    def _sync_stash_to_shop_economy() -> None:
        # Keep shop_system's string stash mirror in sync with Item stash when buying
        existing_len = len(shop_economy.__dict__.get("_mirror_len", [])) if False else 0
        _ = existing_len

    def persist(msg: str | None = None) -> None:
        nonlocal last_seen_ts
        last_seen_ts = time.time()
        save_game(
            SAVE_PATH,
            party,
            board,
            last_seen_ts=last_seen_ts,
            stash=stash,
            craft_inventory=craft_inventory,
        )
        _save_shop_economy(shop_economy)
        if msg:
            status_banner.value = msg
            page.update()

    # View containers
    party_col = ft.Column(spacing=8)
    create_col = ft.Column(spacing=8)
    gear_col = ft.Column(spacing=8)
    combat_col = ft.Column(spacing=8)
    crafting_col = ft.Column(spacing=8)
    bounty_col = ft.Column(spacing=8)
    bank_col = ft.Column(spacing=8)
    map_col = ft.Column(spacing=8)
    spell_col = ft.Column(spacing=8)
    skill_col = ft.Column(spacing=8)
    offline_col = ft.Column(spacing=8)
    offline_log = ft.Column(spacing=4)

    def refresh_shop_tab() -> None:
        shop_string_stash: list[str] = []

        class _ShopStateAdapter:
            def __init__(self, wallet: Wallet, mirror: list[str]) -> None:
                self._wallet = wallet
                self.stash = mirror

            @property
            def gold(self) -> int:
                return self._wallet.gold

            @gold.setter
            def gold(self, value: int) -> None:
                self._wallet.gold = max(0, int(value))

        adapter = _ShopStateAdapter(party.wallet, shop_string_stash)

        def _on_shop_mutated() -> None:
            for entry in shop_string_stash:
                rarity_tag = Rarity.COMMON
                name = entry
                if entry.startswith("[") and "]" in entry:
                    tag_str, rest = entry[1:].split("]", 1)
                    name = rest.strip()
                    for r in Rarity:
                        if r.label.lower() == tag_str.strip().lower():
                            rarity_tag = r
                            break
                stash.append(
                    Item(
                        f"shop_{int(time.time() * 1000)}_{len(stash)}",
                        name,
                        EquipSlot.MAIN_HAND,
                        rarity_tag,
                        50,
                        damage=10,
                    )
                )
            shop_string_stash.clear()
            persist(shop_economy.last_message or "Shop updated.")
            refresh_party_tab()
            refresh_gear_tab()

        shop_container.content = build_shop_tab_with_gates(
            page=page,
            state=adapter,
            economy=shop_economy,
            shop_mgr=shop_mgr,
            current_city=party.location,
            on_mutated=_on_shop_mutated,
        )

    active_view = ft.Container(
        padding=ft.Padding.only(left=10, right=10, top=10, bottom=28),
        content=party_col,
    )

    party_unlocked = _has_full_party(party)
    current_tab = "party" if party_unlocked else "create"
    nav_buttons: dict[str, ft.Button] = {}

    def _sync_party_gate_ui() -> None:
        nonlocal party_unlocked
        party_unlocked = _has_full_party(party)
        for key, btn in nav_buttons.items():
            btn.disabled = (not party_unlocked) and key != "create"
        if not party_unlocked:
            status_banner.value = (
                f"Party incomplete ({len(party.members)}/{FULL_PARTY_SIZE}). "
                f"Create {FULL_PARTY_SIZE} members to enter the campaign."
            )

    def _update_nav_highlight() -> None:
        for key, btn in nav_buttons.items():
            btn.style = ft.ButtonStyle(
                bgcolor=ft.Colors.BLUE_700 if key == current_tab else None,
                color=ft.Colors.WHITE if key == current_tab else None,
            )

    def switch_tab(name: str) -> None:
        nonlocal current_tab
        if not _has_full_party(party) and name != "create":
            current_tab = "create"
            _sync_party_gate_ui()
            _update_nav_highlight()
            refresh_create_tab()
            active_view.content = create_col
            page.update()
            return
        current_tab = name
        _update_nav_highlight()
        if name == "party":
            refresh_party_tab()
            active_view.content = party_col
        elif name == "create":
            refresh_create_tab()
            active_view.content = create_col
        elif name == "gear":
            refresh_gear_tab()
            active_view.content = gear_col
        elif name == "combat":
            refresh_combat_tab()
            active_view.content = combat_col
        elif name == "crafting":
            refresh_crafting_tab()
            active_view.content = crafting_col
        elif name == "bounty":
            refresh_bounty_tab()
            active_view.content = bounty_col
        elif name == "bank":
            refresh_bank_tab()
            active_view.content = bank_col
        elif name == "map":
            refresh_map_tab()
            active_view.content = map_col
        elif name == "shop":
            refresh_shop_tab()
            active_view.content = shop_container
        elif name == "spells":
            refresh_spell_tab()
            active_view.content = spell_col
        elif name == "skills":
            refresh_skill_tab()
            active_view.content = skill_col
        elif name == "offline":
            active_view.content = offline_col
        page.update()

    # -----------------------------------------------------------------------
    # View 1: Party
    # -----------------------------------------------------------------------
    def _open_dialog(dlg: ft.AlertDialog) -> None:
        if hasattr(page, "show_dialog"):
            page.show_dialog(dlg)
            return
        if dlg not in page.overlay:
            page.overlay.append(dlg)
        dlg.open = True
        page.update()

    def _close_dialog(dlg: ft.AlertDialog) -> None:
        dlg.open = False
        if hasattr(page, "close"):
            page.close(dlg)
            return
        page.update()

    def _open_replace_member_dialog(index: int) -> None:
        if not (0 <= index < len(party.members)):
            return
        target = party.members[index]

        r_name = ft.TextField(label="Name", value=target.name, width=220)
        r_gender = ft.TextField(label="Gender", value=target.gender, width=100)
        r_class = ft.Dropdown(
            label="Class",
            width=180,
            value=target.char_class.name,
            options=[ft.dropdown.Option(c.name, c.value) for c in CharClass],
        )
        r_prof = ft.Dropdown(
            label="Crafting Profession",
            width=200,
            value=target.profession.name,
            options=[ft.dropdown.Option(pr.name, pr.value) for pr in Profession],
        )
        r_row = ft.Dropdown(
            label="Starting Row",
            width=150,
            value=target.row.name,
            options=[ft.dropdown.Option(rw.name, rw.value) for rw in CombatRow],
        )
        r_stats: dict[Stat, ft.TextField] = {
            s: ft.TextField(
                label=s.value,
                value=str(target.stats.get(s, 10)),
                width=74,
                keyboard_type=ft.KeyboardType.NUMBER,
            )
            for s in Stat
        }
        r_error = ft.Text("", size=12, color=ft.Colors.RED_300)

        def _close() -> None:
            _close_dialog(dlg)

        def _confirm(_: ft.ControlEvent) -> None:
            new_name = (r_name.value or "").strip()
            if not new_name:
                r_error.value = "Enter a character name."
                page.update()
                return

            parsed: dict[Stat, int] = {}
            total = 0
            for st, tf in r_stats.items():
                try:
                    val = int((tf.value or "").strip())
                except ValueError:
                    r_error.value = f"Invalid number for {st.value}."
                    page.update()
                    return
                if val < 1:
                    r_error.value = f"{st.value} must be at least 1."
                    page.update()
                    return
                parsed[st] = val
                total += val

            if total > STAT_POOL_CAP:
                r_error.value = f"Total stats ({total}) exceed the {STAT_POOL_CAP}-point cap."
                page.update()
                return

            # Return outgoing member's equipped items to stash before swapping
            for slot, equipped in list(target.equipment.items()):
                if equipped is not None:
                    stash.append(equipped)
                    target.equipment[slot] = None

            chosen_class = CharClass[r_class.value or CharClass.SOLDIER.name]
            chosen_prof = Profession[r_prof.value or Profession.WEAPONS.name]
            chosen_row = CombatRow[r_row.value or CombatRow.FRONT.name]
            max_hp = 60 + parsed[Stat.HEART] * 4

            old_name = target.name
            selected_spells.pop(old_name, None)
            unlocked_skills.pop(old_name, None)

            party.members[index] = Character(
                name=new_name,
                gender=(r_gender.value or "Unspecified").strip(),
                char_class=chosen_class,
                profession=chosen_prof,
                stats=parsed,
                backstory=target.backstory,
                description=target.description,
                row=chosen_row,
                max_hp=max_hp,
                current_hp=max_hp,
            )

            _close()
            _sync_party_gate_ui()
            persist(f"Replaced {old_name} with {new_name} ({chosen_class.value}).")
            refresh_party_tab()
            refresh_gear_tab()

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Replace {target.name}"),
            content=ft.Container(
                width=520,
                content=ft.Column(
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                    spacing=8,
                    controls=[
                        ft.Row(wrap=True, controls=[r_name, r_gender]),
                        ft.Row(wrap=True, controls=[r_class, r_prof, r_row]),
                        ft.Text(f"Stats (max {STAT_POOL_CAP} total):", size=12, weight=ft.FontWeight.BOLD),
                        ft.Row(wrap=True, controls=list(r_stats.values())),
                        r_error,
                    ],
                ),
            ),
            actions=[
                ft.TextButton("Cancel", on_click=lambda _: _close()),
                ft.Button("Confirm Replace", on_click=_confirm),
            ],
        )
        _open_dialog(dlg)

    def _remove_member(index: int) -> None:
        if len(party.members) <= FULL_PARTY_SIZE:
            persist(f"Party must keep at least {FULL_PARTY_SIZE} members.")
            refresh_party_tab()
            return
        if 0 <= index < len(party.members):
            removed = party.members.pop(index)
            persist(f"Removed {removed.name} from the party.")
            _sync_party_gate_ui()
            if not _has_full_party(party):
                switch_tab("create")
                return
            refresh_party_tab()

    def refresh_party_tab() -> None:
        party_col.controls.clear()
        party_col.controls.append(
            ft.Text(
                f"Location: {party.location}  |  Members: {len(party.members)}/5  |  "
                f"QP: {party.quest_points}  |  Silver eq: {party.wallet.total_in_silver()}",
                weight=ft.FontWeight.BOLD,
            )
        )
        party_col.controls.append(
            ft.Text(
                f"Wallet: {party.wallet.silver}S / {party.wallet.gold}G / "
                f"{party.wallet.platinum}P / {party.wallet.gem} Gem  |  "
                f"Sapphires: {shop_economy.star_sapphires}",
                size=12,
                color=ft.Colors.AMBER_300,
            )
        )
        party_col.controls.append(ft.Divider())

        if not party.members:
            party_col.controls.append(
                ft.Text("No party members yet. Open 'Create Party' to add one!", italic=True)
            )

        for idx, m in enumerate(party.members):
            stats_line = "  ".join(f"{s.value}:{m.effective_stat(s)}" for s in Stat)
            wpn = m.equipment.get(EquipSlot.MAIN_HAND)
            wpn_label = wpn.name if wpn else "Unarmed"
            party_col.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=10,
                        content=ft.Column(
                            spacing=4,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Text(
                                            f"{m.name} ({m.gender}) — {m.char_class.value} ({m.row.value} Row)",
                                            weight=ft.FontWeight.BOLD,
                                            expand=True,
                                        ),
                                        ft.Row(
                                            spacing=6,
                                            controls=[
                                                ft.OutlinedButton(
                                                    "Replace",
                                                    on_click=lambda _, i=idx: _open_replace_member_dialog(i),
                                                ),
                                                ft.OutlinedButton(
                                                    "Remove",
                                                    disabled=len(party.members) <= FULL_PARTY_SIZE,
                                                    on_click=lambda _, i=idx: _remove_member(i),
                                                ),
                                            ],
                                        ),
                                    ],
                                ),
                                ft.Text(
                                    f"HP: {m.current_hp}/{m.max_hp}  |  "
                                    f"Char Lvl {m.char_track.level}  |  "
                                    f"Class Lvl {m.class_track.level}  |  "
                                    f"{m.profession.value} Lvl {m.profession_track.level}",
                                    size=12,
                                ),
                                ft.Text(f"Main Hand: {wpn_label}", size=11, color=ft.Colors.CYAN_200),
                                ft.Text(stats_line, size=11, color=ft.Colors.GREY_300),
                            ],
                        ),
                    )
                )
            )

        party_col.controls.append(
            ft.Button("Save Game Now", on_click=lambda _: persist("Game saved."))
        )
        page.update()

    # -----------------------------------------------------------------------
    # View 2: Create Party (Up to 5 Custom Members, 70-Point Cap)
    # -----------------------------------------------------------------------
    STAT_POOL_CAP = 70
    name_input = ft.TextField(label="Name", width=220)
    gender_input = ft.TextField(label="Gender", value="M", width=100)
    class_dd = ft.Dropdown(
        label="Class",
        width=180,
        value=CharClass.SOLDIER.name,
        options=[ft.dropdown.Option(c.name, c.value) for c in CharClass],
    )
    prof_dd = ft.Dropdown(
        label="Crafting Profession",
        width=200,
        value=Profession.WEAPONS.name,
        options=[ft.dropdown.Option(p.name, p.value) for p in Profession],
    )
    row_dd = ft.Dropdown(
        label="Starting Row",
        width=150,
        value=CombatRow.FRONT.name,
        options=[ft.dropdown.Option(r.name, r.value) for r in CombatRow],
    )

    points_counter = ft.Text(
        f"Points Remaining: 0 / {STAT_POOL_CAP}",
        size=13,
        weight=ft.FontWeight.BOLD,
        color=ft.Colors.GREEN_300,
    )

    stat_inputs: dict[Stat, ft.TextField] = {
        s: ft.TextField(
            label=s.value,
            value="10",
            width=80,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        for s in Stat
    }

    def _sum_stat_inputs() -> tuple[dict[Stat, int], int]:
        parsed: dict[Stat, int] = {}
        total = 0
        for stat, tf in stat_inputs.items():
            raw = (tf.value or "").strip()
            try:
                val = max(1, int(raw)) if raw else 0
            except ValueError:
                val = 0
            parsed[stat] = val
            total += val
        return parsed, total

    def _update_points_counter(_: ft.ControlEvent | None = None) -> None:
        _, total = _sum_stat_inputs()
        remaining = STAT_POOL_CAP - total
        if remaining > 0:
            points_counter.value = f"Points Remaining: {remaining} / {STAT_POOL_CAP} ({total} used)"
            points_counter.color = ft.Colors.AMBER_300
        elif remaining == 0:
            points_counter.value = f"Points Remaining: 0 / {STAT_POOL_CAP} (All allocated!)"
            points_counter.color = ft.Colors.GREEN_300
        else:
            points_counter.value = (
                f"Over budget by {abs(remaining)}! ({total} / {STAT_POOL_CAP} used)"
            )
            points_counter.color = ft.Colors.RED_300
        add_member_btn.disabled = (remaining < 0 or len(party.members) >= 5)
        page.update()

    for tf in stat_inputs.values():
        tf.on_change = _update_points_counter

    def _reset_stats_to_ten(_: ft.ControlEvent) -> None:
        for tf in stat_inputs.values():
            tf.value = "10"
        create_feedback.value = "Reset all starting statistics to 10 (70/70 used)."
        _update_points_counter()

    def _randomize_stats(_: ft.ControlEvent) -> None:
        stats_list = list(stat_inputs.keys())
        alloc = {s: 6 for s in stats_list}
        remaining = STAT_POOL_CAP - sum(alloc.values())
        for _ in range(remaining):
            pick = random.choice([s for s in stats_list if alloc[s] < 18])
            alloc[pick] += 1
        for s, val in alloc.items():
            stat_inputs[s].value = str(val)
        create_feedback.value = f"Randomized stats across {STAT_POOL_CAP} points (min 6, max 18)."
        _update_points_counter()

    backstory_input = ft.TextField(label="Backstory (optional)", multiline=True, min_lines=2)
    desc_input = ft.TextField(label="Physical Description (optional)", multiline=True, min_lines=2)
    create_feedback = ft.Text("", size=12, color=ft.Colors.AMBER_300)

    def _add_member(_: ft.ControlEvent) -> None:
        if len(party.members) >= 5:
            create_feedback.value = "Party is full (max 5 members). Remove one on the Party tab first."
            page.update()
            return

        name = (name_input.value or "").strip()
        if not name:
            create_feedback.value = "Please enter a character name."
            page.update()
            return

        parsed_stats, total = _sum_stat_inputs()
        if any(v < 1 for v in parsed_stats.values()):
            create_feedback.value = "Every starting statistic must be at least 1."
            page.update()
            return
        if total > STAT_POOL_CAP:
            create_feedback.value = (
                f"Total stats ({total}) exceed the {STAT_POOL_CAP}-point cap. "
                f"Reduce by {total - STAT_POOL_CAP} point(s)."
            )
            page.update()
            return

        gender = (gender_input.value or "Unspecified").strip()
        chosen_class = CharClass[class_dd.value or CharClass.SOLDIER.name]
        chosen_prof = Profession[prof_dd.value or Profession.WEAPONS.name]
        chosen_row = CombatRow[row_dd.value or CombatRow.FRONT.name]

        max_hp = 60 + parsed_stats[Stat.HEART] * 4
        new_char = Character(
            name=name,
            gender=gender,
            char_class=chosen_class,
            profession=chosen_prof,
            stats=parsed_stats,
            backstory=(backstory_input.value or "").strip(),
            description=(desc_input.value or "").strip(),
            row=chosen_row,
            max_hp=max_hp,
            current_hp=max_hp,
        )
        party.members.append(new_char)

        name_input.value = ""
        backstory_input.value = ""
        desc_input.value = ""
        for tf in stat_inputs.values():
            tf.value = "10"

        create_feedback.value = (
            f"Added {new_char.name} ({new_char.char_class.value})! "
            f"Party: {len(party.members)}/5."
        )
        persist(create_feedback.value)
        _sync_party_gate_ui()
        refresh_party_tab()
        refresh_create_tab()
        if _has_full_party(party):
            switch_tab("party")

    add_member_btn = ft.Button("Add Member to Party", on_click=_add_member)

    def refresh_create_tab() -> None:
        _update_points_counter()
        create_col.controls.clear()
        create_col.controls.extend([
            ft.Text(
                f"Create Party Member ({len(party.members)}/5)",
                size=16,
                weight=ft.FontWeight.BOLD,
            ),
            ft.Row(wrap=True, controls=[name_input, gender_input]),
            ft.Row(wrap=True, controls=[class_dd, prof_dd, row_dd]),
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text("Starting Statistics:", weight=ft.FontWeight.BOLD),
                    points_counter,
                ],
            ),
            ft.Row(wrap=True, controls=list(stat_inputs.values())),
            ft.Row(
                wrap=True,
                controls=[
                    ft.OutlinedButton("Reset Stats to 10", on_click=_reset_stats_to_ten),
                    ft.OutlinedButton("Randomize (70 pts)", on_click=_randomize_stats),
                ],
            ),
            backstory_input,
            desc_input,
            add_member_btn,
            create_feedback,
        ])

    # -----------------------------------------------------------------------
    # View 3: Gear / 15-Slot Equipment Manager (with Item Stat Breakdowns)
    # -----------------------------------------------------------------------
    gear_char_dd = ft.Dropdown(label="Character", width=220)
    gear_slot_dd = ft.Dropdown(
        label="Target Slot",
        width=180,
        value=EquipSlot.MAIN_HAND.name,
        options=[ft.dropdown.Option(s.name, s.value) for s in EquipSlot],
    )
    gear_item_dd = ft.Dropdown(label="Item in Stash", width=360)
    gear_feedback = ft.Text("", size=12, color=ft.Colors.AMBER_300)

    def _on_gear_char_change(_: ft.ControlEvent) -> None:
        refresh_gear_tab()

    gear_char_dd.on_change = _on_gear_char_change

    def _equip_selected(_: ft.ControlEvent) -> None:
        if not party.members or not stash or gear_item_dd.value is None:
            gear_feedback.value = "Select a party member and an item in stash."
            page.update()
            return

        c_idx = max(0, min(int(gear_char_dd.value or "0"), len(party.members) - 1))
        char = party.members[c_idx]
        target_slot = EquipSlot[gear_slot_dd.value or EquipSlot.MAIN_HAND.name]

        s_idx = int(gear_item_dd.value)
        if not (0 <= s_idx < len(stash)):
            return
        item = stash[s_idx]

        ok, reason = can_equip_item(char, item, target_slot)
        if not ok:
            gear_feedback.value = reason
            page.update()
            return

        stash.pop(s_idx)

        prev = char.equipment.get(target_slot)
        if prev is not None:
            stash.append(prev)

        if item.two_handed and target_slot == EquipSlot.MAIN_HAND:
            off_prev = char.equipment.get(EquipSlot.OFF_HAND)
            if off_prev is not None:
                stash.append(off_prev)
            char.equipment[EquipSlot.OFF_HAND] = None

        char.equipment[target_slot] = item
        gear_feedback.value = f"Equipped {item.name} in {char.name}'s {target_slot.value}."
        persist(gear_feedback.value)
        refresh_gear_tab()

    def _unequip_slot(slot: EquipSlot) -> None:
        if not party.members:
            return
        c_idx = max(0, min(int(gear_char_dd.value or "0"), len(party.members) - 1))
        char = party.members[c_idx]
        item = char.equipment.get(slot)
        if item is None:
            return
        char.equipment[slot] = None
        stash.append(item)
        gear_feedback.value = f"Unequipped {item.name} from {char.name}'s {slot.value}."
        persist(gear_feedback.value)
        refresh_gear_tab()

    def refresh_gear_tab() -> None:
        gear_char_dd.options = [
            ft.dropdown.Option(str(i), f"{m.name} ({m.char_class.value})")
            for i, m in enumerate(party.members)
        ]
        if party.members and (gear_char_dd.value is None or int(gear_char_dd.value) >= len(party.members)):
            gear_char_dd.value = "0"

        gear_item_dd.options = [
            ft.dropdown.Option(
                str(i),
                f"{it.name} [{it.rarity.label}] — {_format_item_stats(it)}",
            )
            for i, it in enumerate(stash)
        ]
        if stash:
            if gear_item_dd.value is None or int(gear_item_dd.value) >= len(stash):
                gear_item_dd.value = "0"
        else:
            gear_item_dd.value = None

        gear_col.controls.clear()
        gear_col.controls.extend([
            ft.Text("Equipment & 15-Slot Manager", size=16, weight=ft.FontWeight.BOLD),
            ft.Row(wrap=True, controls=[gear_char_dd, gear_slot_dd, gear_item_dd]),
            ft.Button("Equip Selected Item", on_click=_equip_selected),
            gear_feedback,
            ft.Divider(),
        ])

        if party.members:
            c_idx = max(0, min(int(gear_char_dd.value or "0"), len(party.members) - 1))
            char = party.members[c_idx]
            gear_col.controls.append(
                ft.Text(f"{char.name}'s Equipped Slots:", weight=ft.FontWeight.BOLD)
            )
            for slot in EquipSlot:
                equipped = char.equipment.get(slot)
                if equipped:
                    label = f"{equipped.name} [{equipped.rarity.label}] — {_format_item_stats(equipped)}"
                else:
                    label = "(empty)"
                row_controls: list[ft.Control] = [
                    ft.Text(f"{slot.value}: {label}", expand=True, size=12),
                ]
                if equipped is not None:
                    row_controls.append(
                        ft.OutlinedButton(
                            "Unequip",
                            on_click=lambda _, s=slot: _unequip_slot(s),
                        )
                    )
                gear_col.controls.append(
                    ft.Container(
                        padding=ft.Padding.symmetric(vertical=2, horizontal=6),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=row_controls,
                        ),
                    )
                )

        page.update()

    # -----------------------------------------------------------------------
    # View 4: Combat (Class-Gated Actions + Speed Order + Loot Drops)
    # -----------------------------------------------------------------------
    combat_attacker_dd = ft.Dropdown(label="Attacker", width=280)
    combat_attacker_dd.on_change = lambda _: refresh_combat_tab()

    enemy_hp_bar = ft.ProgressBar(
        value=1.0,
        color=ft.Colors.RED_400,
        bgcolor=ft.Colors.GREY_800,
        bar_height=12,
    )
    combat_log = ft.Column(spacing=4)

    location_enemy_cursor: dict[str, int] = {}

    def _spawn_location_enemy(loc_name: str, *, cycle: bool = False) -> None:
        info = WORLD_LOCATIONS.get(loc_name, WORLD_LOCATIONS["Oakhaven"])
        enemies = info["enemies"]
        cur_idx = location_enemy_cursor.get(loc_name, 0)
        if cycle and len(enemies) > 1:
            cur_idx = (cur_idx + 1) % len(enemies)
        elif cur_idx >= len(enemies):
            cur_idx = 0
        location_enemy_cursor[loc_name] = cur_idx
        e_name, e_hp, e_stat = enemies[cur_idx]
        dummy_enemy.name = e_name
        dummy_enemy.max_hp = e_hp
        dummy_enemy.current_hp = e_hp
        dummy_enemy.stats = _make_stats(e_stat)
        dummy_enemy.row = CombatRow.FRONT

    class QuestTurnController:
        def __init__(self) -> None:
            self.order: list[tuple[str, int]] = []  # ("party", idx) or ("enemy", 0)
            self.cursor: int = 0
            self.round_num: int = 1
            self.active_actor_key: tuple[str, int] | None = None

        def rebuild(self, members: list[Character], enemy: Character, preserve_actor: bool = True) -> None:
            prev_key = self.active_actor_key if preserve_actor else None
            entries: list[tuple[int, int, str, int]] = []
            for i, m in enumerate(members):
                if m.current_hp > 0:
                    entries.append((m.effective_stat(Stat.SPEED), 1, "party", i))
            if enemy.current_hp > 0:
                entries.append((enemy.effective_stat(Stat.SPEED), 0, "enemy", 0))
            entries.sort(key=lambda item: (item[0], item[1]), reverse=True)
            self.order = [(kind, idx) for _, _, kind, idx in entries]
            if not self.order:
                self.cursor = 0
                self.active_actor_key = None
                return
            if prev_key in self.order:
                self.cursor = self.order.index(prev_key)
            else:
                self.cursor %= len(self.order)
            self.active_actor_key = self.order[self.cursor]

        def current(self, members: list[Character], enemy: Character) -> tuple[str, int] | None:
            if not self.order:
                self.rebuild(members, enemy, preserve_actor=False)
            if not self.order:
                return None
            self.cursor %= len(self.order)
            self.active_actor_key = self.order[self.cursor]
            return self.active_actor_key

        def advance(self, members: list[Character], enemy: Character) -> tuple[str, int] | None:
            prev_order = list(self.order)
            prev_cursor = self.cursor
            self.rebuild(members, enemy, preserve_actor=False)
            if not self.order:
                self.active_actor_key = None
                return None
            if prev_order:
                prev_key = prev_order[prev_cursor % len(prev_order)]
                if prev_key in self.order:
                    next_idx = (self.order.index(prev_key) + 1) % len(self.order)
                    if next_idx == 0:
                        self.round_num += 1
                    self.cursor = next_idx
                else:
                    self.cursor %= len(self.order)
            else:
                self.cursor = 0
            self.active_actor_key = self.order[self.cursor]
            return self.active_actor_key

        def reset(self, members: list[Character], enemy: Character) -> None:
            self.round_num = 1
            self.cursor = 0
            self.active_actor_key = None
            self.rebuild(members, enemy, preserve_actor=False)

    turn_controller = QuestTurnController()
    turn_controller.reset(party.members, dummy_enemy)

    def _resolve_enemy_retaliation() -> None:
        nonlocal active_combat_quest_id
        if dummy_enemy.name == "Training Dummy" or dummy_enemy.current_hp <= 0:
            return
        living = [m for m in party.members if m.current_hp > 0]
        if not living:
            return

        front_row = [m for m in living if m.row == CombatRow.FRONT]
        pool = front_row if front_row else living
        target = random.choice(pool)
        e_res = calculate_melee_damage(dummy_enemy, target)
        if e_res.hit:
            target.current_hp = max(0, target.current_hp - e_res.final_damage)

        combat_log.controls.insert(
            0,
            ft.Text(f"[Enemy] {e_res.message}", size=12, color=ft.Colors.RED_200),
        )
        if target.current_hp == 0:
            combat_log.controls.insert(
                0,
                ft.Text(f"{target.name} was knocked out!", size=12, color=ft.Colors.RED_400),
            )
        if all(m.current_hp == 0 for m in party.members):
            active_combat_quest_id = None
            combat_log.controls.insert(
                0,
                ft.Text(
                    "Party defeated! Click Rest / Heal Party to recover.",
                    color=ft.Colors.RED_400,
                ),
            )

    def _advance_enemy_turns_until_party() -> None:
        safety = 0
        while safety < 12 and dummy_enemy.current_hp > 0 and any(m.current_hp > 0 for m in party.members):
            actor = turn_controller.current(party.members, dummy_enemy)
            if actor is None or actor[0] != "enemy":
                break
            if dummy_enemy.name == "Training Dummy":
                turn_controller.advance(party.members, dummy_enemy)
                break
            _resolve_enemy_retaliation()
            if dummy_enemy.current_hp <= 0 or all(m.current_hp == 0 for m in party.members):
                break
            turn_controller.advance(party.members, dummy_enemy)
            safety += 1

    def _handle_enemy_defeated() -> None:
        nonlocal active_combat_quest_id
        if active_combat_quest_id:
            q_id = active_combat_quest_id
            active_combat_quest_id = None
            ok, q_msg = board.complete_quest(party, q_id)
            persist(q_msg if ok else f"{dummy_enemy.name} defeated!")
            combat_log.controls.insert(
                0,
                ft.Text(f"Victory! {q_msg}", color=ft.Colors.GREEN_300),
            )
            turn_controller.reset(party.members, dummy_enemy)
            refresh_party_tab()
            refresh_bounty_tab()
        elif dummy_enemy.name != "Training Dummy":
            xp_reward = max(15, dummy_enemy.max_hp // 3)
            gross_silver = max(10, dummy_enemy.max_hp // 4 + random.randint(0, 12))

            living = [m for m in party.members if m.current_hp > 0]
            for m in living:
                m.char_track.add_exp(xp_reward)
                m.class_track.add_exp(xp_reward)

            loan_res = process_loot_with_loans(
                party,
                loot_silver=gross_silver,
                bank_faction_id="bank",
            )

            drop_msg = ""
            zone_info = WORLD_LOCATIONS.get(party.location, WORLD_LOCATIONS["Oakhaven"])
            if zone_info["materials"] and random.random() < 0.60:
                mat_key = random.choice(list(zone_info["materials"].keys()))
                craft_inventory[mat_key] = craft_inventory.get(mat_key, 0) + 1
                drop_msg = f"  |  Looted 1x {mat_key}!"

            garnish_msg = (
                f" (-{loan_res.deducted_for_loans}S loan)"
                if loan_res.deducted_for_loans > 0
                else ""
            )
            summary = (
                f"Defeated {dummy_enemy.name}! +{xp_reward} XP  |  "
                f"+{loan_res.net_loot_silver}S{garnish_msg}{drop_msg}"
            )
            combat_log.controls.insert(
                0,
                ft.Text(summary, color=ft.Colors.GREEN_300),
            )
            turn_controller.reset(party.members, dummy_enemy)
            persist(summary)
            refresh_party_tab()
            refresh_crafting_tab()
            refresh_bank_tab()

            _spawn_location_enemy(party.location, cycle=True)
            turn_controller.reset(party.members, dummy_enemy)
            combat_log.controls.insert(
                0,
                ft.Text(
                    f"Next encounter: {dummy_enemy.name} (HP {dummy_enemy.current_hp}/{dummy_enemy.max_hp}).",
                    color=ft.Colors.AMBER_300,
                ),
            )
        else:
            combat_log.controls.insert(
                0,
                ft.Text(
                    f"{dummy_enemy.name} defeated! Click Reset Target to continue.",
                    color=ft.Colors.GREEN_300,
                ),
            )

    def _run_combat_action(action: str) -> None:
        if not party.members:
            combat_log.controls.insert(0, ft.Text("No party members available."))
            page.update()
            return

        _advance_enemy_turns_until_party()
        if dummy_enemy.current_hp <= 0 or all(m.current_hp == 0 for m in party.members):
            del combat_log.controls[18:]
            refresh_combat_tab()
            return

        actor = turn_controller.current(party.members, dummy_enemy)
        if actor and actor[0] == "party":
            idx = actor[1]
            combat_attacker_dd.value = str(idx)
        else:
            idx = max(0, min(int(combat_attacker_dd.value or "0"), len(party.members) - 1))

        attacker = party.members[idx]
        if attacker.current_hp <= 0:
            turn_controller.advance(party.members, dummy_enemy)
            _advance_enemy_turns_until_party()
            refresh_combat_tab()
            return

        acted = False
        if action == "melee":
            res = calculate_melee_damage(attacker, dummy_enemy)
            if res.hit:
                dummy_enemy.current_hp = max(0, dummy_enemy.current_hp - res.final_damage)
            combat_log.controls.insert(0, ft.Text(res.message, size=12))
            acted = True

        elif action == "ranged":
            if not _can_use_ranged(attacker):
                combat_log.controls.insert(
                    0,
                    ft.Text(f"{attacker.name} has no ranged weapon or class skill!", color=ft.Colors.AMBER_300),
                )
                page.update()
                return
            res = calculate_ranged_damage(attacker, dummy_enemy)
            if res.hit:
                dummy_enemy.current_hp = max(0, dummy_enemy.current_hp - res.final_damage)
            combat_log.controls.insert(0, ft.Text(res.message, size=12))
            acted = True

        elif action == "spell":
            sp_id = selected_spells.get(attacker.name)
            sp = next((s for s in SPELL_CATALOG if s.spell_id == sp_id), None)
            if not sp:
                combat_log.controls.insert(
                    0,
                    ft.Text(f"{attacker.name} has no spell selected! Pick one in Spell Book.", color=ft.Colors.AMBER_300),
                )
                page.update()
                return
            if sp.spell_id == "mend_light":
                living = [m for m in party.members if m.current_hp > 0]
                target = min(living, key=lambda m: m.current_hp / max(1, m.max_hp))
                heal = 18 + attacker.effective_stat(Stat.INTELLIGENCE) * 2
                target.current_hp = min(target.max_hp, target.current_hp + heal)
                combat_log.controls.insert(
                    0,
                    ft.Text(f"{attacker.name} cast {sp.name} on {target.name} for +{heal} HP!", color=ft.Colors.GREEN_300),
                )
            else:
                res = calculate_spell_damage(attacker, dummy_enemy, sp)
                if res.hit:
                    dummy_enemy.current_hp = max(0, dummy_enemy.current_hp - res.final_damage)
                combat_log.controls.insert(0, ft.Text(res.message, size=12))
            acted = True

        elif action == "ability":
            c_skills = unlocked_skills.get(attacker.name, set())
            if attacker.char_class.name == "ALCHEMIST":
                dmg = 12 + attacker.effective_stat(Stat.INTELLIGENCE) * 2
                if "sk_volatile_mix" in c_skills:
                    dmg += 4
                dummy_enemy.current_hp = max(0, dummy_enemy.current_hp - dmg)
                msg = f"{attacker.name} hurled an Alchemical Flask for {dmg} damage!"
                if "sk_field_tonic" in c_skills:
                    attacker.current_hp = min(attacker.max_hp, attacker.current_hp + 6)
                    msg += " (+6 self-heal)"
                combat_log.controls.insert(0, ft.Text(msg, color=ft.Colors.CYAN_200))
                acted = True
            elif attacker.char_class.name == "SHAMAN":
                living = [m for m in party.members if m.current_hp > 0]
                hurt = min(living, key=lambda m: m.current_hp / max(1, m.max_hp))
                if hurt.current_hp < hurt.max_hp:
                    heal = 14 + attacker.effective_stat(Stat.INTELLIGENCE)
                    if "sk_spirit_bond" in c_skills:
                        heal += 6
                    hurt.current_hp = min(hurt.max_hp, hurt.current_hp + heal)
                    combat_log.controls.insert(
                        0,
                        ft.Text(
                            f"{attacker.name} summoned a Spirit Mend Totem on {hurt.name} (+{heal} HP)!",
                            color=ft.Colors.GREEN_300,
                        ),
                    )
                else:
                    dmg = 10 + attacker.effective_stat(Stat.INTELLIGENCE) * 2
                    if "sk_ancestral_fury" in c_skills:
                        dmg += 3
                    dummy_enemy.current_hp = max(0, dummy_enemy.current_hp - dmg)
                    combat_log.controls.insert(
                        0,
                        ft.Text(
                            f"{attacker.name} unleashed a Spirit Totem blast for {dmg} damage!",
                            color=ft.Colors.CYAN_200,
                        ),
                    )
                acted = True

        if acted:
            if dummy_enemy.current_hp <= 0:
                _handle_enemy_defeated()
            else:
                turn_controller.advance(party.members, dummy_enemy)
                _advance_enemy_turns_until_party()
                persist()
                refresh_party_tab()

        del combat_log.controls[18:]
        refresh_combat_tab()

    def _reset_dummy(_: ft.ControlEvent) -> None:
        nonlocal active_combat_quest_id
        active_combat_quest_id = None
        _spawn_location_enemy(party.location, cycle=True)
        turn_controller.reset(party.members, dummy_enemy)
        combat_log.controls.insert(
            0,
            ft.Text(f"Next target: {dummy_enemy.name} (full HP).", color=ft.Colors.GREY_400),
        )
        refresh_combat_tab()

    def _rest_party(_: ft.ControlEvent) -> None:
        for m in party.members:
            m.current_hp = m.max_hp
        turn_controller.reset(party.members, dummy_enemy)
        combat_log.controls.insert(
            0,
            ft.Text("Party rested and restored to full HP.", color=ft.Colors.GREEN_200),
        )
        persist("Party healed to full HP.")
        refresh_party_tab()
        refresh_combat_tab()

    def _swap_attacker_row(_: ft.ControlEvent) -> None:
        if not party.members:
            return
        idx = max(0, min(int(combat_attacker_dd.value or "0"), len(party.members) - 1))
        m = party.members[idx]
        order = [CombatRow.FRONT, CombatRow.MIDDLE, CombatRow.BACK]
        m.row = order[(order.index(m.row) + 1) % len(order)]
        turn_controller.rebuild(party.members, dummy_enemy, preserve_actor=True)
        persist(f"{m.name} moved to {m.row.value} Row.")
        refresh_combat_tab()

    def refresh_combat_tab() -> None:
        turn_controller.rebuild(party.members, dummy_enemy, preserve_actor=True)
        actor = turn_controller.current(party.members, dummy_enemy)
        if actor and actor[0] == "party":
            combat_attacker_dd.value = str(actor[1])

        combat_attacker_dd.options = [
            ft.dropdown.Option(
                str(i),
                f"{m.name} ({m.char_class.value}, {m.row.value}, SPD {m.effective_stat(Stat.SPEED)}, HP {m.current_hp}/{m.max_hp})",
            )
            for i, m in enumerate(party.members)
        ]
        if party.members and (combat_attacker_dd.value is None or int(combat_attacker_dd.value) >= len(party.members)):
            combat_attacker_dd.value = "0"

        enemy_hp_bar.value = max(0.0, min(1.0, dummy_enemy.current_hp / max(1, dummy_enemy.max_hp)))

        attacker = (
            party.members[max(0, min(int(combat_attacker_dd.value or "0"), len(party.members) - 1))]
            if party.members
            else None
        )
        can_ranged = _can_use_ranged(attacker) if attacker else False
        sp_id = selected_spells.get(attacker.name) if attacker else None
        active_sp = next((s for s in SPELL_CATALOG if s.spell_id == sp_id), None)
        can_spell = bool(attacker and _can_cast_spells(attacker) and active_sp)
        spell_label = f"Cast {active_sp.name}" if active_sp else "Cast Spell (None Selected)"
        is_special = bool(attacker and attacker.char_class.name in ("ALCHEMIST", "SHAMAN"))
        ability_label = (
            "Alchemical Flask"
            if (attacker and attacker.char_class.name == "ALCHEMIST")
            else "Spirit Totem"
        )

        queue_labels: list[str] = []
        for pos, (kind, idx) in enumerate(turn_controller.order):
            prefix = "▶ " if pos == turn_controller.cursor else ""
            if kind == "enemy":
                queue_labels.append(f"{prefix}{dummy_enemy.name} (SPD {dummy_enemy.effective_stat(Stat.SPEED)})")
            elif 0 <= idx < len(party.members):
                m = party.members[idx]
                queue_labels.append(f"{prefix}{m.name} (SPD {m.effective_stat(Stat.SPEED)})")

        action_buttons: list[ft.Control] = [
            ft.Button("Melee Attack", on_click=lambda _: _run_combat_action("melee")),
            ft.Button("Ranged Attack", disabled=not can_ranged, on_click=lambda _: _run_combat_action("ranged")),
            ft.Button(spell_label, disabled=not can_spell, on_click=lambda _: _run_combat_action("spell")),
        ]
        if is_special:
            action_buttons.append(
                ft.Button(ability_label, on_click=lambda _: _run_combat_action("ability"))
            )
        action_buttons.extend([
            ft.OutlinedButton("Cycle Row", on_click=_swap_attacker_row),
            ft.OutlinedButton("Rest / Heal Party", on_click=_rest_party),
            ft.OutlinedButton("Reset Target", on_click=_reset_dummy),
        ])

        combat_col.controls.clear()
        combat_col.controls.extend([
            ft.Text(f"Combat Arena — {party.location} (Round {turn_controller.round_num})", size=16, weight=ft.FontWeight.BOLD),
            ft.Text(
                f"Target: {dummy_enemy.name} — HP {dummy_enemy.current_hp}/{dummy_enemy.max_hp} "
                f"({dummy_enemy.row.value} Row, SPD {dummy_enemy.effective_stat(Stat.SPEED)})",
                color=ft.Colors.RED_300,
            ),
            ft.Text(
                "Turn Queue: " + (" → ".join(queue_labels) if queue_labels else "None"),
                size=11,
                color=ft.Colors.CYAN_200,
            ),
            enemy_hp_bar,
            combat_attacker_dd,
            ft.Row(wrap=True, controls=action_buttons),
            ft.Divider(),
            ft.Text("Combat Log:", weight=ft.FontWeight.BOLD),
            combat_log,
        ])
        page.update()

    # -----------------------------------------------------------------------
    # View 5: Crafting (Wired to crafting.py -> sends crafted items to Stash)
    # -----------------------------------------------------------------------
    crafter_dd = ft.Dropdown(label="Crafter", width=200)
    recipe_dd = ft.Dropdown(
        label="Recipe",
        width=260,
        value=STARTER_RECIPES[0].recipe_id,
        options=[
            ft.dropdown.Option(r.recipe_id, f"{r.output_name} [{r.rarity.label}]")
            for r in STARTER_RECIPES
        ],
    )
    craft_feedback = ft.Text("", size=12, color=ft.Colors.AMBER_300)

    def _run_craft(use_recipe: bool) -> None:
        if not party.members:
            craft_feedback.value = "No party members available to craft."
            page.update()
            return

        idx = max(0, min(int(crafter_dd.value or "0"), len(party.members) - 1))
        crafter = party.members[idx]
        rec = next((r for r in STARTER_RECIPES if r.recipe_id == recipe_dd.value), STARTER_RECIPES[0])

        res = attempt_craft(
            crafter=crafter,
            submitted_materials=dict(rec.materials),
            inventory=craft_inventory,
            known_recipes=STARTER_RECIPES,
            selected_recipe=rec if use_recipe else None,
        )
        craft_feedback.value = res.message
        if res.success and res.item:
            stash.append(res.item)
            craft_feedback.value += " Added to Stash (equip in Gear tab)."
        persist(craft_feedback.value)
        refresh_crafting_tab()

    def _restock_mats(_: ft.ControlEvent) -> None:
        for k in ("iron_ingot", "wood_grip", "mana_dust", "cured_hide"):
            craft_inventory[k] = craft_inventory.get(k, 0) + 2
        craft_feedback.value = "Restocked +2 of each starter material."
        persist(craft_feedback.value)
        refresh_crafting_tab()

    def refresh_crafting_tab() -> None:
        crafter_dd.options = [
            ft.dropdown.Option(str(i), f"{m.name} ({m.profession.value} Lvl {m.profession_track.level})")
            for i, m in enumerate(party.members)
        ]
        if party.members and (crafter_dd.value is None or int(crafter_dd.value) >= len(party.members)):
            crafter_dd.value = "0"

        mat_summary = ", ".join(f"{k}: {v}" for k, v in sorted(craft_inventory.items())) or "Empty"
        rec = next((r for r in STARTER_RECIPES if r.recipe_id == recipe_dd.value), STARTER_RECIPES[0])
        req_summary = ", ".join(f"{k} x{v}" for k, v in rec.materials.items())

        crafting_col.controls.clear()
        crafting_col.controls.extend([
            ft.Text("Crafting Forge", size=16, weight=ft.FontWeight.BOLD),
            ft.Text(f"Materials: {mat_summary}", size=12, color=ft.Colors.CYAN_200),
            ft.Row(wrap=True, controls=[crafter_dd, recipe_dd]),
            ft.Text(f"Recipe Cost: {req_summary}", size=12, color=ft.Colors.GREY_300),
            ft.Row(
                wrap=True,
                controls=[
                    ft.Button("Craft w/ Recipe", on_click=lambda _: _run_craft(True)),
                    ft.OutlinedButton("Blind Craft (1.5x XP)", on_click=lambda _: _run_craft(False)),
                                    ],
            ),
            craft_feedback,
        ])
        page.update()

    # -----------------------------------------------------------------------
    # View 6: Bounty Board (Dialogue Briefing + Encounter/Check Resolution)
    # -----------------------------------------------------------------------
    active_dialogue: DialogueSession | None = None
    dialogue_quest_id: str | None = None
    dialogue_speaker_dd = ft.Dropdown(label="Speaking Party Member", width=220)
    dialogue_panel = ft.Column(spacing=6)

    def _start_quest_dialogue(quest_id: str) -> None:
        nonlocal active_dialogue, dialogue_quest_id
        quest = next((q for q in board.active_quests if q.quest_id == quest_id), None)
        if not quest:
            return
        fid = quest.faction_id or "guard"
        role = "guard" if fid == "guard" else "merchant"
        npc_name = "Quartermaster" if fid == "guard" else "Guild Contact"
        active_dialogue = generate_npc_dialogue(party, npc_name, role, fid)
        dialogue_quest_id = quest_id
        refresh_bounty_tab()

    def _choose_dialogue_option(option_id: str) -> None:
        nonlocal active_dialogue, dialogue_quest_id
        if not active_dialogue or not party.members:
            return
        s_idx = max(0, min(int(dialogue_speaker_dd.value or "0"), len(party.members) - 1))
        speaker = party.members[s_idx]

        _, msg, next_node = active_dialogue.choose_option(party, speaker, option_id)
        persist(msg)

        if next_node is None:
            active_dialogue = None
            dialogue_quest_id = None
        refresh_bounty_tab()

    def _accept_quest(qid: str) -> None:
        ok, msg = board.accept_quest(party, qid)
        persist(msg)
        if ok:
            _start_quest_dialogue(qid)
        else:
            refresh_bounty_tab()

    def _best_party_stat(stat: Stat, include_beauty_rune: bool = False) -> tuple[Character, int]:
        best_char = party.members[0]
        best_val = -1
        for m in party.members:
            val = m.effective_stat(stat)
            if include_beauty_rune and any(
                it is not None and it.rune_type == RuneType.BEAUTY
                for it in m.equipment.values()
            ):
                val += 2
            if val > best_val:
                best_val = val
                best_char = m
        return best_char, best_val

    def _complete_quest(qid: str) -> None:
        nonlocal active_combat_quest_id
        quest = next((q for q in board.active_quests if q.quest_id == qid), None)
        if not quest:
            return

        if quest.quest_type == QuestType.KILL_CLEAR:
            scaled_hp = max(40, 25 + quest.difficulty_rating * 12)
            enemy_label = getattr(quest, "enemy_name", None) or getattr(quest, "target_name", None) or quest.title
            dummy_enemy.name = str(enemy_label)
            dummy_enemy.max_hp = scaled_hp
            dummy_enemy.current_hp = scaled_hp
            dummy_enemy.row = CombatRow.FRONT
            active_combat_quest_id = quest.quest_id
            combat_log.controls.insert(
                0,
                ft.Text(
                    f"Quest Encounter started: {quest.title} (HP {scaled_hp})",
                    color=ft.Colors.AMBER_300,
                ),
            )
            switch_tab("combat")
            persist(f"Engaged {dummy_enemy.name} for '{quest.title}'.")
            return

        if quest.quest_type in (QuestType.PUZZLE, QuestType.DIALOGUE):
            if not party.members:
                persist("No party members available for the skill check.")
                return
            is_dialogue = quest.quest_type == QuestType.DIALOGUE
            stat = Stat.CHARISMA if is_dialogue else Stat.INTELLIGENCE
            champion, effective = _best_party_stat(stat, include_beauty_rune=is_dialogue)
            threshold = max(8, 6 + quest.difficulty_rating)

            if effective < threshold:
                persist(
                    f"{champion.name} failed the {stat.value} check "
                    f"({effective}/{threshold}). Train, gear up, or swap runes and retry."
                )
                refresh_bounty_tab()
                return

        _, msg = board.complete_quest(party, qid)
        persist(msg)
        refresh_party_tab()
        refresh_bounty_tab()

    def _roll_new_bounty(_: ft.ControlEvent) -> None:
        board.available_quests.append(generate_bounty_quest(party, Rarity.COMMON, faction_id="guard"))
        persist("New bounty posted.")
        refresh_bounty_tab()

    def _unlock_uncommon(_: ft.ControlEvent) -> None:
        _, msg = board.unlock_rarity(party, Rarity.UNCOMMON)
        persist(msg)
        refresh_party_tab()
        refresh_bounty_tab()

    def refresh_bounty_tab() -> None:
        dialogue_speaker_dd.options = [
            ft.dropdown.Option(str(i), f"{m.name} (CHA {m.effective_stat(Stat.CHARISMA)})")
            for i, m in enumerate(party.members)
        ]
        if party.members and (
            dialogue_speaker_dd.value is None
            or int(dialogue_speaker_dd.value) >= len(party.members)
        ):
            dialogue_speaker_dd.value = "0"

        bounty_col.controls.clear()
        bounty_col.controls.append(
            ft.Row(
                wrap=True,
                controls=[
                    ft.Button("Roll Common Bounty", on_click=_roll_new_bounty),
                    ft.OutlinedButton("Unlock Uncommon (10 QP)", on_click=_unlock_uncommon),
                ],
            )
        )

        dialogue_panel.controls.clear()
        if active_dialogue:
            node = active_dialogue.current_node
            opt_buttons = [
                ft.OutlinedButton(
                    opt.label,
                    on_click=lambda _, oid=opt.option_id: _choose_dialogue_option(oid),
                )
                for opt in active_dialogue.available_options(party)
            ]
            dialogue_panel.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=12,
                        content=ft.Column(
                            spacing=6,
                            controls=[
                                ft.Text(
                                    f"Quest Briefing — {active_dialogue.npc_name} ({active_dialogue.npc_role.title()})",
                                    weight=ft.FontWeight.BOLD,
                                    color=ft.Colors.AMBER_300,
                                ),
                                ft.Text(node.speaker_text, size=13),
                                dialogue_speaker_dd,
                                ft.Column(spacing=4, controls=opt_buttons),
                            ],
                        ),
                    )
                )
            )
            bounty_col.controls.append(dialogue_panel)

        bounty_col.controls.append(
            ft.Text(f"Active Quests ({len(board.active_quests)}/5):", weight=ft.FontWeight.BOLD)
        )
        for q in board.active_quests:
            is_in_briefing = (dialogue_quest_id == q.quest_id and active_dialogue is not None)
            if is_in_briefing:
                action_btn = ft.OutlinedButton("Talking...", disabled=True)
            elif q.quest_type == QuestType.KILL_CLEAR:
                action_btn = ft.Button("Fight", on_click=lambda _, id=q.quest_id: _complete_quest(id))
            elif q.quest_type in (QuestType.PUZZLE, QuestType.DIALOGUE):
                label = "CHA Check" if q.quest_type == QuestType.DIALOGUE else "INT Check"
                action_btn = ft.Button(label, on_click=lambda _, id=q.quest_id: _complete_quest(id))
            else:
                action_btn = ft.Button("Complete Quest", on_click=lambda _, id=q.quest_id: _complete_quest(id))

            bounty_col.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=8,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(f"{q.title} [{q.rarity.label}]", expand=True),
                                ft.OutlinedButton("Talk", on_click=lambda _, id=q.quest_id: _start_quest_dialogue(id)),
                                action_btn,
                            ],
                        ),
                    )
                )
            )

        bounty_col.controls.append(ft.Divider())
        bounty_col.controls.append(ft.Text("Available Quests:", weight=ft.FontWeight.BOLD))
        for q in board.visible_quests(party):
            bounty_col.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=8,
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(f"{q.title} (Diff {q.difficulty_rating})", expand=True),
                                ft.OutlinedButton("Accept", on_click=lambda _, id=q.quest_id: _accept_quest(id)),
                            ],
                        ),
                    )
                )
            )
        page.update()

    # -----------------------------------------------------------------------
    # View 7: Bank, Factions & Town NPC Dialogue (economy.py + dialogue.py)
    # -----------------------------------------------------------------------
    ex_from_dd = ft.Dropdown(
        label="From",
        width=130,
        value=CurrencyType.GOLD.name,
        options=[ft.dropdown.Option(c.name, c.value) for c in CurrencyType],
    )
    ex_to_dd = ft.Dropdown(
        label="To",
        width=130,
        value=CurrencyType.PLATINUM.name,
        options=[ft.dropdown.Option(c.name, c.value) for c in CurrencyType],
    )
    ex_qty_tf = ft.TextField(label="Qty", value="11", width=90, keyboard_type=ft.KeyboardType.NUMBER)
    loan_amt_tf = ft.TextField(label="Loan (Silver)", value="200", width=130, keyboard_type=ft.KeyboardType.NUMBER)
    bank_feedback = ft.Text("", size=12, color=ft.Colors.AMBER_300)

    town_npc_dd = ft.Dropdown(
        label="Talk To",
        width=180,
        value="banker",
        options=[
            ft.dropdown.Option("banker", "Banker (Iron Bank)"),
            ft.dropdown.Option("merchant", "Merchant (Oakhaven)"),
            ft.dropdown.Option("guard", "Guard (City Guard)"),
            ft.dropdown.Option("thief", "Thief (Thieves' Guild)"),
        ],
    )
    town_dialogue: DialogueSession | None = None
    town_dialogue_box = ft.Column(spacing=6)

    def _do_exchange(_: ft.ControlEvent) -> None:
        try:
            qty = int((ex_qty_tf.value or "0").strip())
        except ValueError:
            bank_feedback.value = "Enter a valid whole number quantity."
            page.update()
            return
        res = exchange_currency(
            party.wallet,
            CurrencyType[ex_from_dd.value or CurrencyType.GOLD.name],
            CurrencyType[ex_to_dd.value or CurrencyType.PLATINUM.name],
            qty,
        )
        bank_feedback.value = res.message
        if res.success:
            persist(res.message)
        refresh_bank_tab()

    def _do_take_loan(_: ft.ControlEvent) -> None:
        try:
            amt = max(10, int((loan_amt_tf.value or "200").strip()))
        except ValueError:
            bank_feedback.value = "Enter a valid Silver loan amount."
            page.update()
            return
        ln = take_bank_loan(party, "bank", principal_silver=amt)
        msg = f"Borrowed {amt}S at {ln.interest_rate:.1%} interest (total owed: {ln.remaining_silver}S)."
        bank_feedback.value = msg
        persist(msg)
        refresh_bank_tab()

    def _pay_loan_from_wallet(_: ft.ControlEvent) -> None:
        if not party.active_loans:
            bank_feedback.value = "No active loans."
            page.update()
            return
        if party.wallet.silver <= 0:
            bank_feedback.value = "Need loose Silver in wallet to make a manual payment."
            page.update()
            return
        amt = min(party.wallet.silver, party.active_loans[0].remaining_silver)
        party.wallet.silver -= amt
        res = process_loot_with_loans(party, loot_silver=amt, bank_faction_id="bank")
        bank_feedback.value = f"Paid {res.deducted_for_loans}S toward loans." + (
            f" {' '.join(res.messages)}" if res.messages else ""
        )
        persist(bank_feedback.value)
        refresh_bank_tab()

    def _start_town_chat(_: ft.ControlEvent) -> None:
        nonlocal town_dialogue
        role = town_npc_dd.value or "banker"
        fid_map = {
            "banker": "bank",
            "merchant": "guard",
            "guard": "guard",
            "thief": "thieves",
        }
        name_map = {
            "banker": "Master Teller",
            "merchant": "Marcus",
            "guard": "Sergeant Cole",
            "thief": "Whisper",
        }
        town_dialogue = generate_npc_dialogue(party, name_map[role], role, fid_map[role])
        refresh_bank_tab()

    def _choose_town_option(oid: str) -> None:
        nonlocal town_dialogue
        if not town_dialogue or not party.members:
            return
        speaker, _ = _best_party_stat(Stat.CHARISMA, include_beauty_rune=True)
        _, msg, next_node = town_dialogue.choose_option(party, speaker, oid)
        bank_feedback.value = f"{speaker.name}: {msg}"
        persist(bank_feedback.value)
        if next_node is None:
            town_dialogue = None
        refresh_bank_tab()

    def refresh_bank_tab() -> None:
        rate = get_bank_interest_rate(party.factions.get("bank"))
        bank_col.controls.clear()
        bank_col.controls.extend([
            ft.Text("Iron Bank & Town Square", size=16, weight=ft.FontWeight.BOLD),
            ft.Text(
                f"Wallet: {party.wallet.silver}S / {party.wallet.gold}G / "
                f"{party.wallet.platinum}P / {party.wallet.gem} Gem  "
                f"(Total eq: {party.wallet.total_in_silver()}S)",
                size=12,
                color=ft.Colors.AMBER_300,
            ),
            ft.Text("Currency Exchange (5% checkout fee):", weight=ft.FontWeight.BOLD),
            ft.Row(wrap=True, controls=[ex_from_dd, ex_to_dd, ex_qty_tf, ft.Button("Exchange", on_click=_do_exchange)]),
            ft.Divider(),
            ft.Text(f"Loans (Current Bank Rate: {rate:.1%}):", weight=ft.FontWeight.BOLD),
            ft.Row(
                wrap=True,
                controls=[
                    loan_amt_tf,
                    ft.Button("Take Loan", on_click=_do_take_loan),
                    ft.OutlinedButton("Pay w/ Silver", on_click=_pay_loan_from_wallet),
                ],
            ),
        ])

        for i, ln in enumerate(party.active_loans):
            bank_col.controls.append(
                ft.Text(
                    f"Loan #{i + 1}: {ln.remaining_silver}S remaining ({ln.interest_rate:.1%} rate)",
                    size=12,
                    color=ft.Colors.RED_200,
                )
            )

        bank_col.controls.append(ft.Divider())
        bank_col.controls.append(ft.Text("Faction Standings:", weight=ft.FontWeight.BOLD))
        for fs in party.factions.values():
            opp = f" (vs {fs.opposed_faction_id})" if fs.opposed_faction_id else ""
            bank_col.controls.append(
                ft.Text(f"{fs.name}: Lvl {fs.level}/5 — {fs.exp} EXP{opp}", size=12)
            )

        bank_col.controls.append(ft.Divider())
        bank_col.controls.append(ft.Text("Town NPCs:", weight=ft.FontWeight.BOLD))
        bank_col.controls.append(
            ft.Row(wrap=True, controls=[town_npc_dd, ft.Button("Speak", on_click=_start_town_chat)])
        )

        town_dialogue_box.controls.clear()
        if town_dialogue:
            node = town_dialogue.current_node
            town_dialogue_box.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=10,
                        content=ft.Column(
                            spacing=4,
                            controls=[
                                ft.Text(f"{town_dialogue.npc_name}:", weight=ft.FontWeight.BOLD, color=ft.Colors.CYAN_200),
                                ft.Text(node.speaker_text, size=13),
                                *[
                                    ft.OutlinedButton(
                                        opt.label,
                                        on_click=lambda _, oid=opt.option_id: _choose_town_option(oid),
                                    )
                                    for opt in town_dialogue.available_options(party)
                                ],
                            ],
                        ),
                    )
                )
            )
        bank_col.controls.append(town_dialogue_box)
        bank_col.controls.append(bank_feedback)
        page.update()

    # -----------------------------------------------------------------------
    # View 8: World Map & Travel
    # -----------------------------------------------------------------------
    map_feedback = ft.Text("", size=12, color=ft.Colors.AMBER_300)

    def _travel_to(loc_name: str) -> None:
        nonlocal active_combat_quest_id
        if party.location == loc_name:
            map_feedback.value = f"Already in {loc_name}."
            page.update()
            return
        party.location = loc_name
        active_combat_quest_id = None
        _spawn_location_enemy(loc_name)
        msg = f"Traveled to {loc_name} ({WORLD_LOCATIONS[loc_name]['kind']}). Combat target updated to {dummy_enemy.name}."
        map_feedback.value = msg
        persist(msg)
        refresh_party_tab()
        refresh_combat_tab()
        refresh_map_tab()

    def _gather_here(_: ft.ControlEvent) -> None:
        info = WORLD_LOCATIONS.get(party.location, WORLD_LOCATIONS["Oakhaven"])
        gained = []
        for mat, qty in info["materials"].items():
            craft_inventory[mat] = craft_inventory.get(mat, 0) + qty
            gained.append(f"+{qty} {mat}")
        msg = f"Gathered in {party.location}: {', '.join(gained)}."
        map_feedback.value = msg
        persist(msg)
        refresh_crafting_tab()
        refresh_map_tab()

    def _hunt_here(_: ft.ControlEvent) -> None:
        info = WORLD_LOCATIONS.get(party.location, WORLD_LOCATIONS["Oakhaven"])
        names = [e[0] for e in info["enemies"]]
        cur_idx = names.index(dummy_enemy.name) if dummy_enemy.name in names else -1
        e_name, e_hp, e_stat = info["enemies"][(cur_idx + 1) % len(info["enemies"])]
        dummy_enemy.name = e_name
        dummy_enemy.max_hp = e_hp
        dummy_enemy.current_hp = e_hp
        dummy_enemy.stats = _make_stats(e_stat)
        dummy_enemy.row = CombatRow.FRONT
        combat_log.controls.insert(
            0,
            ft.Text(f"Encountered {e_name} in {party.location} (HP {e_hp})!", color=ft.Colors.AMBER_300),
        )
        switch_tab("combat")

    def refresh_map_tab() -> None:
        cur = WORLD_LOCATIONS.get(party.location, WORLD_LOCATIONS["Oakhaven"])
        map_col.controls.clear()
        map_col.controls.extend([
            ft.Text(f"World Map — Current: {party.location} ({cur['kind']})", size=16, weight=ft.FontWeight.BOLD),
            ft.Text(cur["desc"], size=12, color=ft.Colors.GREY_300),
            ft.Row(
                wrap=True,
                controls=[
                    ft.Button("Gather Local Materials", on_click=_gather_here),
                    ft.OutlinedButton("Hunt Local Enemy", on_click=_hunt_here),
                ],
            ),
            map_feedback,
            ft.Divider(),
            ft.Text("Destinations:", weight=ft.FontWeight.BOLD),
        ])

        for loc_name, info in WORLD_LOCATIONS.items():
            is_here = (loc_name == party.location)
            enemies_str = ", ".join(e[0] for e in info["enemies"])
            mats_str = ", ".join(f"{k} x{v}" for k, v in info["materials"].items())
            map_col.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=10,
                        content=ft.Column(
                            spacing=4,
                            controls=[
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    controls=[
                                        ft.Text(
                                            f"{loc_name} [{info['kind']}]" + ("  • HERE" if is_here else ""),
                                            weight=ft.FontWeight.BOLD,
                                            expand=True,
                                        ),
                                        ft.Button(
                                            "Here" if is_here else "Travel",
                                            disabled=is_here,
                                            on_click=lambda _, name=loc_name: _travel_to(name),
                                        ),
                                    ],
                                ),
                                ft.Text(f"Enemies: {enemies_str}", size=11, color=ft.Colors.RED_200),
                                ft.Text(f"Materials: {mats_str}", size=11, color=ft.Colors.CYAN_200),
                            ],
                        ),
                    )
                )
            )
        page.update()

    # -----------------------------------------------------------------------
    # View 9: Spell Book
    # -----------------------------------------------------------------------
    spell_char_dd = ft.Dropdown(label="Character", width=220)
    spell_feedback = ft.Text("", size=12, color=ft.Colors.AMBER_300)

    def _on_spell_char_change(_: ft.ControlEvent) -> None:
        refresh_spell_tab()

    spell_char_dd.on_change = _on_spell_char_change

    def _select_spell(char: Character, sp: Spell) -> None:
        selected_spells[char.name] = sp.spell_id
        spell_feedback.value = f"{char.name} prepared {sp.name} for Combat."
        persist(spell_feedback.value)
        refresh_spell_tab()
        refresh_combat_tab()

    def refresh_spell_tab() -> None:
        spell_char_dd.options = [
            ft.dropdown.Option(str(i), f"{m.name} ({m.char_class.value})")
            for i, m in enumerate(party.members)
        ]
        if party.members and (spell_char_dd.value is None or int(spell_char_dd.value) >= len(party.members)):
            spell_char_dd.value = "0"

        spell_col.controls.clear()
        spell_col.controls.append(ft.Text("Spell Book", size=16, weight=ft.FontWeight.BOLD))
        spell_col.controls.append(spell_char_dd)
        spell_col.controls.append(spell_feedback)
        spell_col.controls.append(ft.Divider())

        if party.members:
            c_idx = max(0, min(int(spell_char_dd.value or "0"), len(party.members) - 1))
            char = party.members[c_idx]
            cur_sp_id = selected_spells.get(char.name)
            can_cast = _can_cast_spells(char)
            if not can_cast:
                spell_col.controls.append(
                    ft.Text(f"{char.char_class.value} cannot cast spells.", italic=True, color=ft.Colors.GREY_400)
                )
            for sp in SPELL_CATALOG:
                is_selected = (cur_sp_id == sp.spell_id)
                spell_col.controls.append(
                    ft.Card(
                        content=ft.Container(
                            padding=10,
                            content=ft.Column(
                                spacing=4,
                                controls=[
                                    ft.Row(
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        controls=[
                                            ft.Text(
                                                f"{sp.name} [{sp.magic_type} · Lvl {sp.level}]",
                                                weight=ft.FontWeight.BOLD,
                                                expand=True,
                                            ),
                                            ft.Button(
                                                "Equipped" if is_selected else "Prepare",
                                                disabled=(not can_cast or is_selected),
                                                on_click=lambda _, c=char, s=sp: _select_spell(c, s),
                                            ),
                                        ],
                                    ),
                                    ft.Text(sp.description, size=12),
                                    ft.Text(f"Tip: {sp.tactical_example}", size=11, color=ft.Colors.CYAN_200),
                                ],
                            ),
                        )
                    )
                )
        page.update()

    # -----------------------------------------------------------------------
    # View 10: Skill Tree
    # -----------------------------------------------------------------------
    skill_char_dd = ft.Dropdown(label="Character", width=220)
    skill_feedback = ft.Text("", size=12, color=ft.Colors.AMBER_300)

    def _on_skill_char_change(_: ft.ControlEvent) -> None:
        refresh_skill_tab()

    skill_char_dd.on_change = _on_skill_char_change

    def _unlock_skill(char: Character, sk: dict[str, str]) -> None:
        c_set = unlocked_skills.setdefault(char.name, set())
        if sk["id"] in c_set:
            return
        if char.skill_points_pool <= 0:
            skill_feedback.value = f"{char.name} needs at least 1 skill point."
            page.update()
            return
        char.skill_points_pool -= 1
        c_set.add(sk["id"])
        if sk["id"] in ("sk_iron_skin", "sk_second_wind"):
            char.max_hp += 10
            char.current_hp += 10
        skill_feedback.value = f"{char.name} unlocked {sk['name']}!"
        persist(skill_feedback.value)
        refresh_skill_tab()
        refresh_party_tab()

    def refresh_skill_tab() -> None:
        skill_char_dd.options = [
            ft.dropdown.Option(str(i), f"{m.name} ({m.char_class.value} · SP {m.skill_points_pool})")
            for i, m in enumerate(party.members)
        ]
        if party.members and (skill_char_dd.value is None or int(skill_char_dd.value) >= len(party.members)):
            skill_char_dd.value = "0"

        skill_col.controls.clear()
        skill_col.controls.append(ft.Text("Skill Tree", size=16, weight=ft.FontWeight.BOLD))
        skill_col.controls.append(skill_char_dd)
        skill_col.controls.append(skill_feedback)
        skill_col.controls.append(ft.Divider())

        if party.members:
            c_idx = max(0, min(int(skill_char_dd.value or "0"), len(party.members) - 1))
            char = party.members[c_idx]
            c_set = unlocked_skills.get(char.name, set())
            skill_col.controls.append(
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text(f"Available Skill Points: {char.skill_points_pool}", weight=ft.FontWeight.BOLD),

                    ],
                )
            )
            for sk in _skills_for_class(char):
                owned = sk["id"] in c_set
                skill_col.controls.append(
                    ft.Card(
                        content=ft.Container(
                            padding=10,
                            content=ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Column(
                                        spacing=2,
                                        expand=True,
                                        controls=[
                                            ft.Text(sk["name"], weight=ft.FontWeight.BOLD),
                                            ft.Text(sk["desc"], size=12, color=ft.Colors.GREY_300),
                                        ],
                                    ),
                                    ft.Button(
                                        "Unlocked" if owned else "Unlock (1 SP)",
                                        disabled=(owned or char.skill_points_pool <= 0),
                                        on_click=lambda _, c=char, s=sk: _unlock_skill(c, s),
                                    ),
                                ],
                            ),
                        )
                    )
                )
        page.update()

    # -----------------------------------------------------------------------
    # View 11: Offline Catch-Up
    # -----------------------------------------------------------------------
    def _run_catchup(hours_override: float | None = None) -> None:
        nonlocal last_seen_ts
        start_ts = (time.time() - hours_override * 3600) if hours_override else last_seen_ts
        report = run_offline_catchup(party, last_seen_ts=start_ts, bank_faction_id="bank")
        last_seen_ts = report.new_last_seen_ts
        save_game(
            SAVE_PATH,
            party,
            board,
            last_seen_ts=last_seen_ts,
            stash=stash,
            craft_inventory=craft_inventory,
        )
        _save_shop_economy(shop_economy)

        offline_log.controls.clear()
        offline_log.controls.append(
            ft.Text(
                f"Processed {report.ticks_processed} ticks "
                f"({'capped' if report.was_capped else 'uncapped'}).",
                weight=ft.FontWeight.BOLD,
            )
        )
        offline_log.controls.append(
            ft.Text(f"XP gained: {report.total_xp_gained}  |  Gross Silver: {report.total_silver_gross}")
        )
        if report.loan_summary and report.loan_summary.deducted_for_loans > 0:
            offline_log.controls.append(
                ft.Text(
                    f"Loan Garnished: {report.loan_summary.deducted_for_loans}S  |  "
                    f"Net Silver: {report.loan_summary.net_loot_silver}",
                    color=ft.Colors.RED_200,
                )
            )
        offline_log.controls.append(ft.Text(f"Materials found: {len(report.materials_found)}"))
        offline_log.controls.append(ft.Text(f"Recipes found: {len(report.recipes_found)}"))
        offline_log.controls.append(ft.Text(f"Encounters: {len(report.encounters)}"))

        refresh_party_tab()
        status_banner.value = f"Catch-up complete ({report.ticks_processed} ticks)."
        page.update()

    offline_col.controls.extend([
        ft.Text("Idle / Offline Catch-Up Adventure", weight=ft.FontWeight.BOLD),
        ft.Row(
            wrap=True,
            controls=[
                ft.Button("Claim Offline Rewards", on_click=lambda _: _run_catchup(None)),
                ft.OutlinedButton("Simulate 2h Away", on_click=lambda _: _run_catchup(2.0)),
            ],
        ),
        ft.Divider(),
        offline_log,
    ])

    # -----------------------------------------------------------------------
    # Row-Based Navigation Bar with Active Highlight
    # -----------------------------------------------------------------------
    tab_defs = [
        ("party", "Party"),
        ("create", "Create Party"),
        ("gear", "Gear"),
        ("combat", "Combat"),
        ("crafting", "Crafting"),
        ("bounty", "Bounty Board"),
        ("bank", "Bank / Town"),
        ("map", "World Map"),
        ("shop", "Shop"),
        ("spells", "Spell Book"),
        ("skills", "Skill Tree"),
        ("offline", "Offline"),
    ]
    for key, label in tab_defs:
        nav_buttons[key] = ft.Button(
            label,
            on_click=lambda _, k=key: switch_tab(k),
        )
    _update_nav_highlight()

    nav_bar = ft.Row(
        wrap=True,
        spacing=6,
        run_spacing=6,
        controls=list(nav_buttons.values()),
    )

    _sync_party_gate_ui()
    _update_nav_highlight()
    if not party_unlocked:
        active_view.content = create_col
    page.add(status_banner, nav_bar, ft.Divider(), active_view)
    refresh_create_tab()
    if party_unlocked:
        refresh_party_tab()
    refresh_gear_tab()
    refresh_combat_tab()
    refresh_crafting_tab()
    refresh_bounty_tab()
    refresh_bank_tab()
    refresh_map_tab()
    refresh_spell_tab()
    refresh_skill_tab()


if __name__ == "__main__":
    ft.run(main)
