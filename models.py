from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

# ---------------------------------------------------------------------------
# Core Enumerations
# ---------------------------------------------------------------------------

class Rarity(Enum):
    COMMON = ("Common", 1.0, 0.50)
    UNCOMMON = ("Uncommon", 1.25, 0.25)
    RARE = ("Rare", 1.6, 0.14)
    EPIC = ("Epic", 2.1, 0.07)
    LEGENDARY = ("Legendary", 2.8, 0.03)
    MYTHIC = ("Mythic", 3.8, 0.01)

    def __init__(self, label: str, power_mult: float, drop_weight: float):
        self.label = label
        self.power_mult = power_mult
        self.drop_weight = drop_weight


class Stat(Enum):
    INTELLIGENCE = "INT"
    WISDOM = "WIS"
    CHARISMA = "CHA"
    STRENGTH = "STR"
    DEXTERITY = "DEX"
    HEART = "HRT"
    SPEED = "SPD"


class CharClass(Enum):
    SOLDIER = "Soldier"
    ARCHER = "Archer"
    BERSERKER = "Berserker"
    PRIEST = "Priest"
    MAGE = "Mage"
    ASSASSIN = "Assassin"
    THIEF = "Thief"
    SHAMAN = "Shaman"
    ALCHEMIST = "Alchemist"


class Profession(Enum):
    ARMOR = "Armor"
    WEAPONS = "Weapons"
    POTIONS_POISONS = "Potions/Poisons"
    JEWELRY = "Jewelry"
    LEATHER = "Leather Equipment"
    CLOTH = "Cloth Equipment"


class CombatRow(Enum):
    FRONT = "Front"
    MIDDLE = "Middle"
    BACK = "Back"


class EquipSlot(Enum):
    MAIN_HAND = "Main Hand"
    OFF_HAND = "Off Hand"
    ARMOR_OR_ROBE = "Armor/Robe"
    AMULET = "Amulet"
    CLOAK_OR_NECKLACE = "Cloak/Necklace"
    GLOVES = "Gloves"
    RING = "Ring"
    BOOTS_OR_SHOES = "Boots/Shoes"
    HELM_OR_HAT = "Helm/Hat"
    BRACELET = "Bracelet"
    RUNE_1 = "Rune 1"
    RUNE_2 = "Rune 2"
    RUNE_3 = "Rune 3"
    RUNE_4 = "Rune 4"
    RUNE_5 = "Rune 5"


class RuneType(Enum):
    DEATH = "Death"                # On-kill effects
    LIFE = "Life"                  # On-heal effects
    BEAUTY = "Beauty"              # Charisma interaction effects
    STRENGTH = "Strength"          # Melee attack buff
    ARROW = "Arrow"                # Ranged attack buff
    EYE = "Eye"                    # Magic attack buff
    BOOK = "Book"                  # INT buff
    FIST = "Fist"                  # STR buff
    FOOT = "Foot"                  # DEX buff
    HEART = "Heart"                # HRT buff
    TREE = "Tree"                  # WIS buff
    MAGICAL_SQUARE = "Magical Square"  # Rare+: lowers Puzzle Quest difficulty
    HOLY_SYMBOL = "Holy Symbol"    # Healing magic buff
    SHADOW_HAND = "Shadow Hand"    # Shadow magic buff
    PHOENIX = "Phoenix"            # Spirit Guardian buff
    GOLEM = "Golem"                # Random Golem buff


class CurrencyType(Enum):
    SILVER = "Silver"
    GOLD = "Gold"          # 1 Gold = 10 Silver
    PLATINUM = "Platinum"  # 1 Platinum = 11 Gold
    GEM = "Gem"            # 1 Gem = 50 Platinum


# Base conversion rates expressed in Silver
SILVER_VALUE: dict[CurrencyType, int] = {
    CurrencyType.SILVER: 1,
    CurrencyType.GOLD: 10,
    CurrencyType.PLATINUM: 110,      # 11 * 10
    CurrencyType.GEM: 5500,          # 50 * 110
}


# ---------------------------------------------------------------------------
# Class Rules & Capabilities
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClassSpec:
    char_class: CharClass
    allowed_armor: tuple[str, ...]
    allows_shield: bool
    uses_pet_instead_of_weapon: bool = False
    requires_magic_specialty: bool = False
    has_aura_slot: bool = False
    skill_branches: tuple[str, str, str] = ("Branch 1", "Branch 2", "Branch 3")


CLASS_SPECS: dict[CharClass, ClassSpec] = {
    CharClass.SOLDIER: ClassSpec(CharClass.SOLDIER, ("Light", "Medium", "Heavy"), True),
    CharClass.ARCHER: ClassSpec(CharClass.ARCHER, ("Light",), False),
    CharClass.BERSERKER: ClassSpec(CharClass.BERSERKER, ("Light", "Medium"), False),
    CharClass.PRIEST: ClassSpec(CharClass.PRIEST, ("Medium",), False, has_aura_slot=True),
    CharClass.MAGE: ClassSpec(CharClass.MAGE, ("Robe",), False, requires_magic_specialty=True),
    CharClass.ASSASSIN: ClassSpec(CharClass.ASSASSIN, ("Light",), False),
    CharClass.THIEF: ClassSpec(CharClass.THIEF, ("Light",), True),  # Light Shield only
    CharClass.SHAMAN: ClassSpec(CharClass.SHAMAN, ("Light",), False, uses_pet_instead_of_weapon=True, has_aura_slot=True),
    CharClass.ALCHEMIST: ClassSpec(CharClass.ALCHEMIST, ("None",), False, uses_pet_instead_of_weapon=True, has_aura_slot=True),
}


# ---------------------------------------------------------------------------
# Currency, Bank & Factions
# ---------------------------------------------------------------------------

@dataclass
class Wallet:
    silver: int = 0
    gold: int = 0
    platinum: int = 0
    gem: int = 0

    def total_in_silver(self) -> int:
        return (
            self.silver
            + self.gold * SILVER_VALUE[CurrencyType.GOLD]
            + self.platinum * SILVER_VALUE[CurrencyType.PLATINUM]
            + self.gem * SILVER_VALUE[CurrencyType.GEM]
        )

    def get(self, ctype: CurrencyType) -> int:
        return getattr(self, ctype.name.lower())

    def add(self, ctype: CurrencyType, amount: int) -> None:
        key = ctype.name.lower()
        setattr(self, key, max(0, getattr(self, key) + amount))

    def exchange_fee_silver(self, from_type: CurrencyType, to_type: CurrencyType, qty_from: int) -> int:
        """5% fee on the higher-value denomination, applied to checkout total."""
        base_value = qty_from * SILVER_VALUE[from_type]
        return max(1, round(base_value * 0.05)) if base_value > 0 else 0


@dataclass
class BankLoan:
    principal_silver: int
    interest_rate: float          # 0.10 (max Bank rep) to 0.33 (low Bank rep)
    remaining_silver: int
    due_timestamp: float
    active: bool = True


@dataclass
class FactionStanding:
    faction_id: str
    name: str
    location: str | None = None   # None = game-wide (e.g., "The Crown")
    exp: int = 0
    level: int = 1                   # Max 5
    opposed_faction_id: str | None = None

    def adjust_exp(self, delta: int) -> None:
        self.exp = max(0, self.exp + delta)
        # Example threshold: 100 * level per tier up to level 5
        while self.level < 5 and self.exp >= self.level * 100:
            self.exp -= self.level * 100
            self.level += 1


# ---------------------------------------------------------------------------
# Items, Prefixes, Suffixes & Equipment
# ---------------------------------------------------------------------------

@dataclass
class Affix:
    key: str
    name: str
    stat_bonuses: dict[Stat, int] = field(default_factory=dict)
    ability_tag: str | None = None


@dataclass
class Item:
    item_id: str
    name: str
    slot: EquipSlot
    rarity: Rarity
    value_silver: int
    two_handed: bool = False
    is_shield: bool = False
    armor_tier: str | None = None      # "Light", "Medium", "Heavy", "Robe"
    defense: int = 0
    damage: int = 0
    accuracy_bonus: int = 0
    stealth_bonus: int = 0
    speed_bonus: int = 0
    magic_bonus: int = 0
    rune_type: RuneType | None = None
    prefix: Affix | None = None
    suffix: Affix | None = None


# ---------------------------------------------------------------------------
# Progression, Spells & Character
# ---------------------------------------------------------------------------

@dataclass
class LevelTrack:
    level: int = 1
    exp: int = 0

    def exp_to_next(self) -> int:
        return int(100 * (1.35 ** (self.level - 1)))

    def gain_exp(self, amount: int) -> int:
        levels_gained = 0
        self.exp += amount
        while self.exp >= self.exp_to_next():
            self.exp -= self.exp_to_next()
            self.level += 1
            levels_gained += 1
        return levels_gained


@dataclass
class SkillNode:
    node_id: str
    name: str
    branch: str
    points: int = 0
    max_points: int = 5
    min_class_level: int = 1
    required_stats: dict[Stat, int] = field(default_factory=dict)
    prereq_node_ids: list[str] = field(default_factory=list)
    unlocks_ultimate: bool = False


@dataclass
class Spell:
    spell_id: str
    name: str
    magic_type: str
    level: int                       # 0 = cantrip (no count cost), 1-10 = consumes 1 count
    description: str
    tactical_example: str
    is_ultimate: bool = False
    prereq_spell_ids: list[str] = field(default_factory=list)
    required_stat: tuple[Stat, int] | None = None
    required_skill_points: int = 0


@dataclass
class Character:
    name: str
    gender: str
    char_class: CharClass
    profession: Profession
    stats: dict[Stat, int]
    backstory: str = ""
    description: str = ""
    row: CombatRow = CombatRow.FRONT
    tactic: str = "Balanced"

    # Triple independent XP tracks
    char_track: LevelTrack = field(default_factory=LevelTrack)
    class_track: LevelTrack = field(default_factory=LevelTrack)
    profession_track: LevelTrack = field(default_factory=LevelTrack)

    # Combat state
    max_hp: int = 100
    current_hp: int = 100
    spells_cast_this_encounter: int = 0
    ultimate_cast_this_encounter: bool = False

    # Build & progression
    skill_points_pool: int = 0
    respec_count: int = 0
    magic_specialty: str | None = None
    active_aura: str | None = None
    pet_name: str | None = None         # Spirit Guide (Shaman) or Golem (Alchemist)
    pet_material: str | None = None     # Golem base material

    # 15-slot equipment dictionary
    equipment: dict[EquipSlot, Item | None] = field(
        default_factory=lambda: {slot: None for slot in EquipSlot}
    )

    @property
    def max_spell_count(self) -> int:
        return self.class_track.level

    def effective_stat(self, stat: Stat) -> int:
        total = self.stats.get(stat, 0)
        for item in self.equipment.values():
            if not item:
                continue
            for affix in (item.prefix, item.suffix):
                if affix and stat in affix.stat_bonuses:
                    total += affix.stat_bonuses[stat]
        return total

    def respec_cost_silver(self) -> int:
        return 100 * (2 ** self.respec_count)

    def can_cast_spell(self, spell: Spell) -> bool:
        if spell.is_ultimate:
            return not self.ultimate_cast_this_encounter
        if spell.level == 0:
            return True
        return self.spells_cast_this_encounter < self.max_spell_count


@dataclass
class Party:
    members: list[Character] = field(default_factory=list)   # Max 5
    wallet: Wallet = field(default_factory=Wallet)
    location: str = "Starter Village"
    factions: dict[str, FactionStanding] = field(default_factory=dict)
    active_loans: list[BankLoan] = field(default_factory=list)
    quest_points: int = 0
    active_quest_ids: list[str] = field(default_factory=list)  # Max 5
