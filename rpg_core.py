from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import time
import zlib
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ClassName(str, Enum):
    SOLDIER = "Soldier"
    NINJA = "Ninja"
    ARCHER = "Archer"
    BERSERKER = "Berserker"
    CUTPURSE = "Cutpurse"
    HOLY_ORDER = "Holy Order Member"
    MAGE = "Mage"


class Rarity(str, Enum):
    COMMON = "Common"
    UNCOMMON = "Uncommon"
    RARE = "Rare"
    EPIC = "Epic"
    LEGENDARY = "Legendary"


class EquipSlot(str, Enum):
    ARMOR = "armor"
    SHIELD = "shield"
    WEAPON = "weapon"
    OFFHAND_WEAPON = "offhand_weapon"
    BOOTS = "boots"
    HEADWEAR = "headwear"
    RING_1 = "ring_1"
    RING_2 = "ring_2"
    AMULET = "amulet"
    BRACERS = "bracers"
    CLOAK = "cloak"


class CraftProfession(str, Enum):
    HERBALIST = "Herbalist"
    BLACKSMITH = "Blacksmith"
    BOWYER = "Bowyer"
    JEWELER = "Jeweler"
    TAILOR = "Tailor"
    TANNER = "Tanner"


class QuestType(str, Enum):
    PUZZLE = "Puzzle"
    SEARCH = "Searching/Survival"
    INTERPERSONAL = "Interpersonal"
    COMBAT = "Combat/Hunt"


@dataclass
class Currency:
    silver: int = 0
    gold: int = 0
    platinum: int = 0
    gems: int = 0

    def to_silver(self) -> int:
        platinum_in_gold = self.platinum * 10 + self.gems * 200 * 10
        gold_total = self.gold + platinum_in_gold
        return self.silver + gold_total * 10

    @classmethod
    def from_silver(cls, total_silver: int) -> "Currency":
        gems, rem = divmod(total_silver, 200 * 10 * 10)
        platinum, rem = divmod(rem, 10 * 10)
        gold, silver = divmod(rem, 10)
        return cls(silver=silver, gold=gold, platinum=platinum, gems=gems)


def exchange_currency(wallet: Currency, fee_rate: float = 0.05) -> Currency:
    """Converts entire wallet to canonical denominations with a 5% exchange fee."""
    total = wallet.to_silver()
    after_fee = int(total * (1.0 - fee_rate))
    return Currency.from_silver(after_fee)


@dataclass
class Item:
    name: str
    slot: EquipSlot
    rarity: Rarity = Rarity.COMMON
    attack_bonus: int = 0
    damage_bonus: int = 0
    ac_bonus: int = 0
    stat_bonuses: Dict[str, int] = field(default_factory=dict)
    two_handed: bool = False
    is_light: bool = False
    is_ranged: bool = False
    is_buckler: bool = False
    is_staff_or_wand: bool = False
    order_accepted: bool = False
    rarity_cap_shift: float = 0.0  # Clamped to [-0.02, 0.02] in rules


@dataclass
class GreaterClassProgress:
    name: str
    category: str  # "enhance", "cross_class", "generic_stat"
    ranks: Dict[str, int] = field(default_factory=dict)
    is_generic: bool = False

    def add_point(self, node: str) -> bool:
        current = self.ranks.get(node, 0)
        if not self.is_generic and current >= 5:
            return False
        self.ranks[node] = current + 1
        return True


@dataclass
class Character:
    name: str
    race: str
    gender: str
    char_class: ClassName
    level: int = 0
    xp: int = 0
    strength: int = 10
    dexterity: int = 10
    charisma: int = 10
    intelligence: int = 10
    wisdom: int = 10
    hp: int = 30
    max_hp: int = 30
    auto_play_rule: str = "balanced"
    active_auras: Dict[str, str] = field(default_factory=dict)
    active_duration_spell: Optional[str] = None
    equipment: Dict[str, Optional[Item]] = field(default_factory=dict)
    crafting_levels: Dict[str, int] = field(default_factory=lambda: {p.value: 1 for p in CraftProfession})
    crafting_xp: Dict[str, int] = field(default_factory=lambda: {p.value: 0 for p in CraftProfession})
    greater_classes: List[GreaterClassProgress] = field(default_factory=list)

    @staticmethod
    def create_with_point_buy(
        name: str,
        race: str,
        gender: str,
        char_class: ClassName,
        allocations: Dict[str, int],
    ) -> "Character":
        stats = {"strength": 10, "dexterity": 10, "charisma": 10, "intelligence": 10, "wisdom": 10}
        spent = 0
        for k, pts in allocations.items():
            if k not in stats or pts < 0:
                raise ValueError(f"Invalid stat allocation: {k}={pts}")
            if stats[k] + pts > 18:
                raise ValueError(f"Creation cap is 18 for {k}")
            stats[k] += pts
            spent += pts
        if spent > 20:
            raise ValueError(f"Exceeded 20 creation points (spent {spent})")
        return Character(name=name, race=race, gender=gender, char_class=char_class, **stats)

    def effective_stat(self, stat_name: str) -> int:
        base = getattr(self, stat_name)
        bonus = sum(
            item.stat_bonuses.get(stat_name, 0)
            for item in self.equipment.values()
            if item is not None
        )
        return min(20, base + bonus)  # Items can override above 20 in full combat/item layer

    def armor_class(self) -> int:
        dex = self.effective_stat("dexterity")
        equip_ac = sum(
            item.ac_bonus
            for item in self.equipment.values()
            if item is not None
        )
        return 10 + dex + equip_ac

    def can_equip(self, item: Item) -> Tuple[bool, str]:
        c = self.char_class
        if item.slot == EquipSlot.ARMOR:
            if c in (ClassName.HOLY_ORDER, ClassName.MAGE):
                return False, f"{c.value} cannot wear armor."
            if c == ClassName.NINJA and not item.is_light:
                return False, "Ninja can only wear light armor."
            if c == ClassName.ARCHER and not item.is_light:
                return False, "Archer can only wear light armor."
            if c == ClassName.CUTPURSE and not item.is_light:
                return False, "Cutpurse can only wear light armor."
            if c == ClassName.BERSERKER and item.ac_bonus >= 6:
                return False, "Berserker can only wear light or medium armor."
        if item.slot == EquipSlot.SHIELD:
            if c in (ClassName.NINJA, ClassName.ARCHER, ClassName.BERSERKER, ClassName.MAGE):
                return False, f"{c.value} cannot use shields."
            if c == ClassName.CUTPURSE and not item.is_buckler:
                return False, "Cutpurse can only use a buckler."
            weapon = self.equipment.get(EquipSlot.WEAPON.value)
            if weapon and weapon.two_handed:
                return False, "Cannot equip a shield with a two-handed weapon."
        if item.slot == EquipSlot.WEAPON:
            if c == ClassName.MAGE and not item.is_staff_or_wand:
                return False, "Mage can only use a staff or wand."
            if c == ClassName.HOLY_ORDER and not item.order_accepted:
                return False, "Weapon not accepted by Holy Order."
            if c == ClassName.ARCHER and not item.is_ranged:
                return False, "Archer can only use ranged weapons."
            if c == ClassName.NINJA and not item.is_light:
                return False, "Ninja can only use light weapons."
        return True, "OK"

    def auto_equip(self, inventory: List[Item]) -> None:
        for slot in (EquipSlot.ARMOR, EquipSlot.SHIELD, EquipSlot.WEAPON):
            candidates = [i for i in inventory if i.slot == slot and self.can_equip(i)[0]]
            if candidates:
                best = max(candidates, key=lambda x: x.attack_bonus + x.damage_bonus + x.ac_bonus)
                self.equipment[slot.value] = best

    def greater_class_points_available(self) -> int:
        return 0 if self.level < 20 else (self.level // 20)

    def assign_greater_class_point(self, gc_name: str, node: str, category: str, is_generic: bool = False) -> bool:
        if self.greater_class_points_available() <= 0:
            return False
        target = next((g for g in self.greater_classes if g.name == gc_name), None)
        if target is None:
            active_count = len(self.greater_classes)
            if active_count >= 3:
                return False
            target = GreaterClassProgress(name=gc_name, category=category, is_generic=is_generic)
            self.greater_classes.append(target)
        return target.add_point(node)


@dataclass
class Quest:
    quest_id: str
    title: str
    quest_type: QuestType
    rarity: Rarity
    required_level: int
    flag_found: bool = False
    completed: bool = False


@dataclass
class PartySave:
    party_id: str
    members: List[Character]
    wallet: Currency = field(default_factory=Currency)
    active_quests: List[Quest] = field(default_factory=list)
    quest_board: List[Quest] = field(default_factory=list)
    inventory: List[Item] = field(default_factory=list)
    recipes: List[str] = field(default_factory=list)
    explored_nodes: List[str] = field(default_factory=lambda: ["Starting Town"])
    tutorial_completed: bool = False
    last_saved_utc: float = field(default_factory=time.time)

    @staticmethod
    def roster_key(members: List[Character]) -> str:
        names = sorted(m.name.strip().lower() for m in members)
        return "|".join(names)


class SaveManager:
    """Offline non-human-readable multi-party save container."""

    def __init__(self, path: str = "parties.dat", secret_key: bytes = b"change-me-in-build"):
        self.path = path
        self.secret_key = secret_key

    def _load_all(self) -> Dict[str, dict]:
        if not os.path.exists(self.path):
            return {}
        raw = open(self.path, "rb").read()
        if len(raw) < 32:
            raise ValueError("Corrupted save file.")
        digest, payload = raw[:32], raw[32:]
        expected = hmac.new(self.secret_key, payload, hashlib.sha256).digest()
        if not hmac.compare_digest(digest, expected):
            raise ValueError("Save integrity check failed.")
        decompressed = zlib.decompress(payload)
        return json.loads(decompressed.decode("utf-8"))

    def _write_all(self, data: Dict[str, dict]) -> None:
        encoded = json.dumps(data, separators=(",", ":")).encode("utf-8")
        payload = zlib.compress(encoded, level=9)
        digest = hmac.new(self.secret_key, payload, hashlib.sha256).digest()
        with open(self.path, "wb") as f:
            f.write(digest + payload)

    def list_parties(self) -> List[Tuple[str, List[str], int]]:
        data = self._load_all()
        summaries = []
        for key, blob in data.items():
            members = blob.get("members", [])
            names = [m["name"] for m in members]
            avg_lvl = round(sum(m.get("level", 0) for m in members) / max(1, len(members)))
            summaries.append((key, names, avg_lvl))
        return summaries

    def save_party(self, party: PartySave) -> str:
        if len(party.members) != 4:
            raise ValueError("A party must contain exactly 4 members.")
        data = self._load_all()
        key = PartySave.roster_key(party.members)
        party.party_id = key
        party.last_saved_utc = time.time()
        data[key] = asdict(party)
        self._write_all(data)
        return key

    def load_party(self, key: str) -> PartySave:
        data = self._load_all()
        if key not in data:
            raise KeyError(f"Party not found: {key}")
        raw = data[key]
        members = []
        for m in raw["members"]:
            eq = {
                k: (Item(**v) if v is not None else None)
                for k, v in m.get("equipment", {}).items()
            }
            gcs = [GreaterClassProgress(**g) for g in m.get("greater_classes", [])]
            m_copy = {**m, "char_class": ClassName(m["char_class"]), "equipment": eq, "greater_classes": gcs}
            members.append(Character(**m_copy))
        quests = [
            Quest(**{**q, "quest_type": QuestType(q["quest_type"]), "rarity": Rarity(q["rarity"])})
            for q in raw.get("active_quests", [])
        ]
        board = [
            Quest(**{**q, "quest_type": QuestType(q["quest_type"]), "rarity": Rarity(q["rarity"])})
            for q in raw.get("quest_board", [])
        ]
        inv = [Item(**{**i, "slot": EquipSlot(i["slot"]), "rarity": Rarity(i["rarity"])}) for i in raw.get("inventory", [])]
        return PartySave(
            party_id=raw["party_id"],
            members=members,
            wallet=Currency(**raw.get("wallet", {})),
            active_quests=quests,
            quest_board=board,
            inventory=inv,
            recipes=raw.get("recipes", []),
            explored_nodes=raw.get("explored_nodes", ["Starting Town"]),
            tutorial_completed=raw.get("tutorial_completed", False),
            last_saved_utc=raw.get("last_saved_utc", time.time()),
        )


def resolve_weapon_attack(
    attacker: Character,
    target_ac: int,
    target_dex: int,
    weapon_bonus_dmg: int = 0,
    weapon_atk_mod: int = 0,
    rng: random.Random = random.Random(),
) -> Tuple[bool, int, bool]:
    roll = rng.randint(0, 19)
    if roll == 0:
        return False, 0, False

    crit_threshold = 19
    if attacker.char_class == ClassName.NINJA:
        eq_rarities = [i.rarity for i in attacker.equipment.values() if i is not None]
        if Rarity.LEGENDARY in eq_rarities:
            crit_threshold = 17
        elif Rarity.EPIC in eq_rarities:
            crit_threshold = 17
        elif Rarity.RARE in eq_rarities:
            crit_threshold = 18

    is_crit = roll >= crit_threshold
    atk_total = attacker.strength + attacker.dexterity + roll + weapon_atk_mod
    hit = is_crit or (atk_total >= target_ac + target_dex)
    if not hit:
        return False, 0, False

    base_stat = attacker.dexterity if attacker.char_class in (ClassName.NINJA, ClassName.ARCHER) else attacker.strength
    dmg = weapon_bonus_dmg + base_stat + rng.randint(1, 6)
    if is_crit:
        dmg *= 2
    return True, dmg, is_crit


def craft_item_outcome(
    crafter: Character,
    profession: CraftProfession,
    has_recipe: bool,
    base_xp: int = 100,
    rng: random.Random = random.Random(),
) -> Tuple[bool, int]:
    lvl = crafter.crafting_levels.get(profession.value, 1)
    fail_chance = 0.05 if has_recipe else 0.50
    fail_chance = max(0.01, fail_chance - (lvl - 1) * 0.005)
    success = rng.random() >= fail_chance
    if not success:
        xp_gain = int(base_xp * 0.5)
    else:
        xp_gain = int(base_xp * (1.5 if not has_recipe else 1.0))
    crafter.crafting_xp[profession.value] = crafter.crafting_xp.get(profession.value, 0) + xp_gain
    return success, xp_gain


def roll_reward_rarity(
    party_level: int,
    item_shift: float = 0.0,
    rng: random.Random = random.Random(),
) -> Rarity:
    shift = max(-0.02, min(0.02, item_shift))
    lvl_bonus = min(0.25, party_level * 0.01)

    weights = {
        Rarity.COMMON: max(0.30, 0.60 - lvl_bonus),
        Rarity.UNCOMMON: max(0.25, 0.25 - lvl_bonus * 0.2),
        Rarity.RARE: min(0.20, 0.10 + lvl_bonus * 0.5),
        Rarity.EPIC: min(0.15, 0.04 + lvl_bonus * 0.4),
        Rarity.LEGENDARY: min(0.10, 0.01 + lvl_bonus * 0.3),
    }
    weights[Rarity.LEGENDARY] = max(0.0, min(0.12, weights[Rarity.LEGENDARY] + shift))
    total = sum(weights.values())
    pick = rng.random() * total
    acc = 0.0
    for rarity, w in weights.items():
        acc += w
        if pick <= acc:
            return rarity
    return Rarity.COMMON

