from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

from rpg_core import ClassName


class MagicBranch(str, Enum):
    ARCANE = "Arcane"
    ELEMENTAL = "Elemental"
    HEALING = "Healing"
    LIGHT = "Light"


class AuraTrack(str, Enum):
    SHADOW = "Shadow"
    NATURE = "Nature"
    WAR = "War"
    ARCANE = "Arcane"
    LIGHT = "Light"
    TACTICAL = "Tactical"


class SpellKind(str, Enum):
    INSTANT_DAMAGE = "instant_damage"
    DOT = "damage_over_time"
    DURATION_BUFF = "duration_buff"
    UTILITY = "utility"
    HEAL = "heal"
    AURA = "aura"


@dataclass(frozen=True)
class SpellSpec:
    spell_id: str
    name: str
    branch: MagicBranch
    level: int  # 0..5
    kind: SpellKind
    base_value: int
    scaling_stat: str  # "intelligence" or "wisdom"
    duration_turns: int = 0
    notes: str = ""


@dataclass(frozen=True)
class AuraSpec:
    aura_id: str
    name: str
    track: AuraTrack
    situation: str
    stat_modifiers: Dict[str, float] = field(default_factory=dict)
    cha_scaling_factor: float = 0.05
    notes: str = ""


@dataclass(frozen=True)
class GreaterSkillNode:
    node_id: str
    name: str
    max_rank: Optional[int]  # None = unbounded (generic stat trees)
    effect_summary: str


@dataclass(frozen=True)
class GreaterClassTree:
    tree_id: str
    name: str
    category: str  # "enhance", "cross_class", "generic_stat"
    source_class: Optional[ClassName]
    is_generic: bool
    nodes: List[GreaterSkillNode]


@dataclass(frozen=True)
class ClassRuleSpec:
    char_class: ClassName
    primary_stat: str
    magic_branches: List[MagicBranch]
    aura_tracks: List[AuraTrack]
    armor_allowed: List[str]
    shields_allowed: List[str]
    weapons_allowed: List[str]
    abilities: Dict[str, str]


# ---------------------------------------------------------------------------
# 1. ALL 7 BASE CLASSES
# ---------------------------------------------------------------------------

CLASS_SPECS: Dict[ClassName, ClassRuleSpec] = {
    ClassName.SOLDIER: ClassRuleSpec(
        char_class=ClassName.SOLDIER,
        primary_stat="strength",
        magic_branches=[],
        aura_tracks=[AuraTrack.TACTICAL],
        armor_allowed=["light", "medium", "heavy", "robes", "clothes"],
        shields_allowed=["buckler", "standard", "tower"],
        weapons_allowed=["any_melee"],
        abilities={
            "tactics": "Defer turn so another party member acts during this turn.",
            "formation": "Gain offense/defense scaling with nearby allies.",
            "defend": "Redirect an opponent attack onto self and absorb damage.",
        },
    ),
    ClassName.NINJA: ClassRuleSpec(
        char_class=ClassName.NINJA,
        primary_stat="dexterity",
        magic_branches=[],
        aura_tracks=[AuraTrack.SHADOW],
        armor_allowed=["light"],
        shields_allowed=[],
        weapons_allowed=["light_melee", "light_ranged"],
        abilities={
            "hidden_attack": "2x damage with light weapon hits against enemies engaging allies.",
            "shadow_walk": "2x movement distance undetected; breaks stealth at end of move.",
            "shadow_magic_aura": "Select a Shadow aura outside battle.",
        },
    ),
    ClassName.ARCHER: ClassRuleSpec(
        char_class=ClassName.ARCHER,
        primary_stat="dexterity",
        magic_branches=[],
        aura_tracks=[AuraTrack.NATURE],
        armor_allowed=["light"],
        shields_allowed=[],
        weapons_allowed=["ranged"],
        abilities={
            "sight": "2x vision range compared to other classes.",
            "targeted_shot": "Extra ranged attacks per turn equal to attack_bonus // 5.",
            "nature_magic_aura": "Select a Nature aura outside battle.",
        },
    ),
    ClassName.BERSERKER: ClassRuleSpec(
        char_class=ClassName.BERSERKER,
        primary_stat="strength",
        magic_branches=[],
        aura_tracks=[AuraTrack.WAR],
        armor_allowed=["light", "medium"],
        shields_allowed=[],
        weapons_allowed=["two_handed_melee", "dual_one_handed_melee"],
        abilities={
            "berserk": "Boost damage and reduce incoming damage for N turns; -5% accuracy, then exhausted.",
            "chosen": "Kills extend Berserk duration at the cost of -5% accuracy.",
            "war_magic_aura": "Select a War aura outside battle.",
        },
    ),
    ClassName.CUTPURSE: ClassRuleSpec(
        char_class=ClassName.CUTPURSE,
        primary_stat="dexterity",
        magic_branches=[],
        aura_tracks=[],
        armor_allowed=["light"],
        shields_allowed=["buckler"],
        weapons_allowed=["one_handed_melee", "one_handed_ranged"],
        abilities={
            "steal": "50/50 attempt to steal an unheld object from an enemy.",
            "lock_pick": "Open locks using lockpicks.",
            "connection": "Access thieves-only safe houses and black-market merchants.",
        },
    ),
    ClassName.HOLY_ORDER: ClassRuleSpec(
        char_class=ClassName.HOLY_ORDER,
        primary_stat="wisdom",
        magic_branches=[MagicBranch.HEALING, MagicBranch.LIGHT],
        aura_tracks=[AuraTrack.LIGHT],
        armor_allowed=[],
        shields_allowed=["buckler", "standard", "tower"],
        weapons_allowed=["order_accepted"],
        abilities={
            "healing_magic": "Cast Healing spells (levels 0-5).",
            "light_magic": "Cast Light spells (levels 0-5).",
            "fiery_wrath": "Add fire damage to successful weapon hits for a fixed duration.",
        },
    ),
    ClassName.MAGE: ClassRuleSpec(
        char_class=ClassName.MAGE,
        primary_stat="intelligence",
        magic_branches=[MagicBranch.ARCANE, MagicBranch.ELEMENTAL],
        aura_tracks=[AuraTrack.ARCANE],
        armor_allowed=[],
        shields_allowed=[],
        weapons_allowed=["staff", "wand"],
        abilities={
            "arcane_magic": "Cast Arcane spells (levels 0-5).",
            "elemental_magic": "Cast Elemental spells (levels 0-5).",
            "craft_artifacts": "Channel magic into weapons, armor, shields, foci, books, rings, amulets, headwear.",
        },
    ),
}


# ---------------------------------------------------------------------------
# 2. SPELLS (LEVEL 0 TO 5) PER MAGIC BRANCH
# ---------------------------------------------------------------------------

SPELL_CATALOG: Dict[MagicBranch, List[SpellSpec]] = {
    MagicBranch.ARCANE: [
        SpellSpec("arc_0", "Arcane Spark", MagicBranch.ARCANE, 0, SpellKind.INSTANT_DAMAGE, 4, "intelligence", notes="Cantrip; always castable."),
        SpellSpec("arc_1", "Force Bolt", MagicBranch.ARCANE, 1, SpellKind.INSTANT_DAMAGE, 10, "intelligence"),
        SpellSpec("arc_2", "Mind Siphon", MagicBranch.ARCANE, 2, SpellKind.DOT, 7, "intelligence", duration_turns=3, notes="Triggers at start of enemy turn."),
        SpellSpec("arc_3", "Aegis Ward", MagicBranch.ARCANE, 3, SpellKind.DURATION_BUFF, 4, "intelligence", duration_turns=4, notes="One duration spell per caster."),
        SpellSpec("arc_4", "Phase Lance", MagicBranch.ARCANE, 4, SpellKind.INSTANT_DAMAGE, 24, "intelligence"),
        SpellSpec("arc_5", "Singularity Rift", MagicBranch.ARCANE, 5, SpellKind.DOT, 18, "intelligence", duration_turns=4),
    ],
    MagicBranch.ELEMENTAL: [
        SpellSpec("elm_0", "Ember Flick", MagicBranch.ELEMENTAL, 0, SpellKind.INSTANT_DAMAGE, 4, "intelligence", notes="Cantrip; always castable."),
        SpellSpec("elm_1", "Frost Shard", MagicBranch.ELEMENTAL, 1, SpellKind.INSTANT_DAMAGE, 11, "intelligence"),
        SpellSpec("elm_2", "Tar Burn", MagicBranch.ELEMENTAL, 2, SpellKind.DOT, 8, "intelligence", duration_turns=3),
        SpellSpec("elm_3", "Tempest Shell", MagicBranch.ELEMENTAL, 3, SpellKind.DURATION_BUFF, 3, "intelligence", duration_turns=4),
        SpellSpec("elm_4", "Chain Lightning", MagicBranch.ELEMENTAL, 4, SpellKind.INSTANT_DAMAGE, 26, "intelligence"),
        SpellSpec("elm_5", "Cataclysm Maelstrom", MagicBranch.ELEMENTAL, 5, SpellKind.DOT, 20, "intelligence", duration_turns=3),
    ],
    MagicBranch.HEALING: [
        SpellSpec("hel_0", "Mending Touch", MagicBranch.HEALING, 0, SpellKind.HEAL, 4, "wisdom", notes="Cantrip; always castable."),
        SpellSpec("hel_1", "Vitality Pulse", MagicBranch.HEALING, 1, SpellKind.HEAL, 12, "wisdom"),
        SpellSpec("hel_2", "Soothing Poultice", MagicBranch.HEALING, 2, SpellKind.DURATION_BUFF, 6, "wisdom", duration_turns=3),
        SpellSpec("hel_3", "Purge Venom", MagicBranch.HEALING, 3, SpellKind.UTILITY, 0, "wisdom", notes="Clears poison/DoT effects."),
        SpellSpec("hel_4", "Greater Renewal", MagicBranch.HEALING, 4, SpellKind.HEAL, 28, "wisdom"),
        SpellSpec("hel_5", "Sanctuary Hymn", MagicBranch.HEALING, 5, SpellKind.HEAL, 42, "wisdom"),
    ],
    MagicBranch.LIGHT: [
        SpellSpec("lgt_0", "Guiding Ray", MagicBranch.LIGHT, 0, SpellKind.INSTANT_DAMAGE, 4, "wisdom", notes="Cantrip; always castable."),
        SpellSpec("lgt_1", "Sunflare", MagicBranch.LIGHT, 1, SpellKind.INSTANT_DAMAGE, 10, "wisdom"),
        SpellSpec("lgt_2", "Brand of Dawn", MagicBranch.LIGHT, 2, SpellKind.DOT, 7, "wisdom", duration_turns=3),
        SpellSpec("lgt_3", "Halo of Truth", MagicBranch.LIGHT, 3, SpellKind.DURATION_BUFF, 4, "wisdom", duration_turns=4),
        SpellSpec("lgt_4", "Radiant Spear", MagicBranch.LIGHT, 4, SpellKind.INSTANT_DAMAGE, 25, "wisdom"),
        SpellSpec("lgt_5", "Judgment Pillar", MagicBranch.LIGHT, 5, SpellKind.DOT, 19, "wisdom", duration_turns=3),
    ],
}


# ---------------------------------------------------------------------------
# 3. MAGICAL AURAS (5 OPTIONS EACH)
# ---------------------------------------------------------------------------

AURA_CATALOG: Dict[AuraTrack, List[AuraSpec]] = {
    AuraTrack.SHADOW: [
        AuraSpec("shd_1", "Umbral Veil", AuraTrack.SHADOW, "Stealth scouting", {"stealth_bonus": 0.15}),
        AuraSpec("shd_2", "Nightblade Edge", AuraTrack.SHADOW, "Crit fishing", {"crit_range_shift": 1.0}),
        AuraSpec("shd_3", "Dusk Step", AuraTrack.SHADOW, "Long-range traversal", {"move_mult": 1.25}),
        AuraSpec("shd_4", "Hexed Mirror", AuraTrack.SHADOW, "Duelist defense", {"miss_chance": 0.08}),
        AuraSpec("shd_5", "Eclipse Silence", AuraTrack.SHADOW, "Ambush openers", {"ambush_dmg": 0.20}),
    ],
    AuraTrack.NATURE: [
        AuraSpec("nat_1", "Eagle's Horizon", AuraTrack.NATURE, "Recon & tracking", {"sight_mult": 1.5}),
        AuraSpec("nat_2", "Hawkeye Volley", AuraTrack.NATURE, "Armored targets", {"ranged_acc": 0.10}),
        AuraSpec("nat_3", "Briar Root", AuraTrack.NATURE, "Area denial", {"snare_chance": 0.15}),
        AuraSpec("nat_4", "Verdant Sap", AuraTrack.NATURE, "Sustained marches", {"regen_per_tick": 0.05}),
        AuraSpec("nat_5", "Stormfletch", AuraTrack.NATURE, "Boss DPS windows", {"ranged_dmg": 0.18}),
    ],
    AuraTrack.WAR: [
        AuraSpec("war_1", "Bloodlust Cadence", AuraTrack.WAR, "Mob clearing", {"cleave_dmg": 0.15}),
        AuraSpec("war_2", "Ironjaw Stance", AuraTrack.WAR, "Heavy hitters", {"dmg_reduction": 0.12}),
        AuraSpec("war_3", "Steady Grip", AuraTrack.WAR, "Offsetting Berserk penalty", {"accuracy_bonus": 0.08}),
        AuraSpec("war_4", "Reaper's Tempo", AuraTrack.WAR, "Chain kills", {"kill_haste": 0.10}),
        AuraSpec("war_5", "Warlord's Roar", AuraTrack.WAR, "Party morale", {"party_atk_bonus": 0.06}),
    ],
    AuraTrack.ARCANE: [
        AuraSpec("arc_a1", "Leyline Focus", AuraTrack.ARCANE, "Burst spellcasting", {"spell_dmg": 0.12}),
        AuraSpec("arc_a2", "Mana Conduit", AuraTrack.ARCANE, "Long dungeons", {"mana_cost_mult": 0.85}),
        AuraSpec("arc_a3", "Chrono Buffer", AuraTrack.ARCANE, "DoT extension", {"dot_bonus": 0.15}),
        AuraSpec("arc_a4", "Counterspell Field", AuraTrack.ARCANE, "Caster enemies", {"spell_resist": 0.15}),
        AuraSpec("arc_a5", "Artificer's Spark", AuraTrack.ARCANE, "Crafting & infusing", {"craft_success": 0.08}),
    ],
    AuraTrack.LIGHT: [
        AuraSpec("lgt_a1", "Dawn's Mercy", AuraTrack.LIGHT, "Heavy healing", {"heal_power": 0.15}),
        AuraSpec("lgt_a2", "Aegis Radiance", AuraTrack.LIGHT, "Party AC", {"party_ac": 2.0}),
        AuraSpec("lgt_a3", "Cleansing Halo", AuraTrack.LIGHT, "Curses & DoTs", {"cleanse_chance": 0.20}),
        AuraSpec("lgt_a4", "Solar Rebuke", AuraTrack.LIGHT, "Undead/Fiend hunts", {"vs_undead_fiend": 0.20}),
        AuraSpec("lgt_a5", "Pilgrim's Grace", AuraTrack.LIGHT, "Offline endurance", {"fatigue_reduction": 0.25}),
    ],
    AuraTrack.TACTICAL: [
        AuraSpec("tac_1", "Phalanx Wall", AuraTrack.TACTICAL, "Tight corridors", {"formation_ac": 3.0}),
        AuraSpec("tac_2", "Vanguard Wedge", AuraTrack.TACTICAL, "Breaching lines", {"formation_atk": 2.0}),
        AuraSpec("tac_3", "Intercept Drill", AuraTrack.TACTICAL, "Protecting squishies", {"defend_DR": 0.15}),
        AuraSpec("tac_4", "Rallying Signal", AuraTrack.TACTICAL, "Turn-deferral combos", {"defer_bonus": 0.10}),
        AuraSpec("tac_5", "Rearguard Watch", AuraTrack.TACTICAL, "Ambush prevention", {"surprise_resist": 0.20}),
    ],
}


# ---------------------------------------------------------------------------
# 4. GREATER CLASS SKILL TREES (UNLOCKED AT LVL 20, EVERY 20 LEVELS)
# ---------------------------------------------------------------------------

def _five_rank_nodes(prefix: str, label: str) -> List[GreaterSkillNode]:
    return [
        GreaterSkillNode(f"{prefix}_n{i}", f"{label} Tier {i}", max_rank=5, effect_summary=f"+{i*4}% potency at rank {i}")
        for i in range(1, 4)
    ]


GREATER_CLASS_TREES: List[GreaterClassTree] = [
    # Enhancement trees (1 per base class; nodes max at 5)
    GreaterClassTree("gc_enh_soldier", "Paragon Vanguard", "enhance", ClassName.SOLDIER, False, _five_rank_nodes("sol", "Formation & Defend")),
    GreaterClassTree("gc_enh_ninja", "Phantom Sovereign", "enhance", ClassName.NINJA, False, _five_rank_nodes("nin", "Stealth & Crit")),
    GreaterClassTree("gc_enh_archer", "Deadeye Ascendant", "enhance", ClassName.ARCHER, False, _five_rank_nodes("arc", "Volley & Sight")),
    GreaterClassTree("gc_enh_berserker", "Juggernaut Unbound", "enhance", ClassName.BERSERKER, False, _five_rank_nodes("ber", "Berserk Mastery")),
    GreaterClassTree("gc_enh_cutpurse", "Guildmaster Shadow", "enhance", ClassName.CUTPURSE, False, _five_rank_nodes("cut", "Larceny & Contraband")),
    GreaterClassTree("gc_enh_holy", "Seraphic Prelate", "enhance", ClassName.HOLY_ORDER, False, _five_rank_nodes("hol", "Radiant Wrath")),
    GreaterClassTree("gc_enh_mage", "Arch-Artificer", "enhance", ClassName.MAGE, False, _five_rank_nodes("mag", "Spellweave & Crafting")),

    # Cross-class trees (grant basic abilities of a base class to other classes; nodes max at 5)
    GreaterClassTree("gc_x_soldier", "Drill Sergeant's Oath", "cross_class", ClassName.SOLDIER, False, [GreaterSkillNode("x_sol_defend", "Grant Defend Stance", 5, "Allows cross-class interception.")]),
    GreaterClassTree("gc_x_ninja", "Initiate of Whispers", "cross_class", ClassName.NINJA, False, [GreaterSkillNode("x_nin_hidden", "Grant Hidden Attack", 5, "Bonus damage on flanked targets.")]),
    GreaterClassTree("gc_x_archer", "Ranger's Eye", "cross_class", ClassName.ARCHER, False, [GreaterSkillNode("x_arc_sight", "Grant Sight Bonus", 5, "Extended perception range.")]),
    GreaterClassTree("gc_x_berserker", "Spark of Fury", "cross_class", ClassName.BERSERKER, False, [GreaterSkillNode("x_ber_fury", "Grant Minor Berserk", 5, "Short rage burst with accuracy trade-off.")]),
    GreaterClassTree("gc_x_cutpurse", "Nimble Fingers", "cross_class", ClassName.CUTPURSE, False, [GreaterSkillNode("x_cut_pick", "Grant Lock Pick", 5, "Unlock chests/doors without Cutpurse.")]),
    GreaterClassTree("gc_x_holy", "Acolyte's Vow", "cross_class", ClassName.HOLY_ORDER, False, [GreaterSkillNode("x_hol_heal", "Grant Basic Healing", 5, "Access to low-tier healing magic.")]),
    GreaterClassTree("gc_x_mage", "Apprentice's Sigil", "cross_class", ClassName.MAGE, False, [GreaterSkillNode("x_mag_spark", "Grant Arcane Cantrip", 5, "Access to level 0-1 arcane utility.")]),

    # Generic stat trees (at least 2; no rank cap)
    GreaterClassTree(
        "gc_gen_might",
        "Titan's Conditioning",
        "generic_stat",
        None,
        True,
        [
            GreaterSkillNode("gen_str", "Enduring Strength", None, "+1 STR per rank (uncapped)"),
            GreaterSkillNode("gen_dex", "Fluid Reflexes", None, "+1 DEX per rank (uncapped)"),
        ],
    ),
    GreaterClassTree(
        "gc_gen_mind",
        "Transcendent Mind",
        "generic_stat",
        None,
        True,
        [
            GreaterSkillNode("gen_int", "Expanded Intellect", None, "+1 INT per rank (uncapped)"),
            GreaterSkillNode("gen_wis", "Deepened Wisdom", None, "+1 WIS per rank (uncapped)"),
            GreaterSkillNode("gen_cha", "Sovereign Presence", None, "+1 CHA per rank (uncapped)"),
        ],
    ),
]

