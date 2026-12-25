from __future__ import annotations

from types import SimpleNamespace
import random
from dataclasses import dataclass

from models import (
    Character,
    CharClass,
    CombatRow,
    EquipSlot,
    Spell,
    Stat,
)

# ---------------------------------------------------------------------------
# Row & Tactic Modifiers
# ---------------------------------------------------------------------------

ROW_OUTGOING_MELEE: dict[CombatRow, float] = {
    CombatRow.FRONT: 1.10,
    CombatRow.MIDDLE: 0.90,
    CombatRow.BACK: 0.50,
}

ROW_OUTGOING_RANGED_OR_MAGIC: dict[CombatRow, float] = {
    CombatRow.FRONT: 0.90,
    CombatRow.MIDDLE: 1.00,
    CombatRow.BACK: 1.10,
}

ROW_INCOMING_MULT: dict[CombatRow, float] = {
    CombatRow.FRONT: 1.00,
    CombatRow.MIDDLE: 0.85,
    CombatRow.BACK: 0.70,
}


# ---------------------------------------------------------------------------
# Result Container
# ---------------------------------------------------------------------------

@dataclass
class DamageResult:
    hit: bool
    is_crit: bool
    raw_damage: int
    mitigated_damage: int
    final_damage: int
    mitigation_type: str       # "Defense" or "Berserker DR"
    hit_chance: float
    message: str


# ---------------------------------------------------------------------------
# Stat & Gear Helpers
# ---------------------------------------------------------------------------

def total_weapon_damage(char: Character) -> int:
    """Sum damage from Main Hand and Off Hand slots (ignoring shields)."""
    dmg = 0
    for slot in (EquipSlot.MAIN_HAND, EquipSlot.OFF_HAND):
        item = char.equipment.get(slot)
        if item and not item.is_shield:
            dmg += item.damage
    return dmg


def total_defense(char: Character) -> int:
    """Sum Defense from all equipped armor, cloaks, and shields."""
    return sum(
        item.defense
        for item in char.equipment.values()
        if item is not None
    )


def total_accuracy_bonus(char: Character) -> int:
    """Sum accuracy bonuses from Gloves and other equipped items."""
    return sum(
        item.accuracy_bonus
        for item in char.equipment.values()
        if item is not None
    )


def total_magic_bonus(char: Character) -> int:
    """Sum magic ability buffs from Robes, Wands, Staffs, and runes."""
    return sum(
        item.magic_bonus
        for item in char.equipment.values()
        if item is not None
    )


def berserker_damage_reduction_pct(char: Character) -> float:
    """
    Berserkers rely on flat Damage Reduction instead of Defense.
    Scales with Class Level and Heart, clamped between 0.15 and 0.65.
    """
    base_dr = 0.15
    level_bonus = char.class_track.level * 0.02
    heart_bonus = max(0, char.effective_stat(Stat.HEART) - 10) * 0.01
    return min(0.65, round(base_dr + level_bonus + heart_bonus, 3))


# ---------------------------------------------------------------------------
# Accuracy / Hit Chance
# ---------------------------------------------------------------------------

def compute_hit_chance(
    attacker: Character,
    defender: Character,
    is_spell: bool = False,
) -> float:
    """
    Calculate hit probability (clamped 0.25..0.98).
    - Berserkers trade accuracy (-0.12) for high raw damage.
    - Aggressive tactic reduces accuracy (-0.08).
    """
    base = 0.90 if is_spell else 0.85
    atk_dex = attacker.effective_stat(Stat.DEXTERITY)
    def_spd = defender.effective_stat(Stat.SPEED)
    gear_acc = total_accuracy_bonus(attacker) * 0.01

    chance = base + ((atk_dex - def_spd) * 0.015) + gear_acc

    if attacker.char_class == CharClass.BERSERKER and not is_spell:
        chance -= 0.12
    if attacker.tactic == "Aggressive" and not is_spell:
        chance -= 0.08

    return max(0.25, min(0.98, round(chance, 2)))


# ---------------------------------------------------------------------------
# Core Mitigation: Defense vs. Berserker Damage Reduction
# ---------------------------------------------------------------------------

def apply_mitigation(raw_damage: float, defender: Character) -> tuple[int, int, str]:
    """
    Apply either Berserker percentage Damage Reduction or standard armor Defense.
    Returns (mitigated_amount, final_damage, mitigation_label).
    """
    # Incoming row modifier
    after_row = max(1.0, raw_damage * ROW_INCOMING_MULT[defender.row])

    if defender.char_class == CharClass.BERSERKER:
        dr_pct = berserker_damage_reduction_pct(defender)
        mitigated = round(after_row * dr_pct)
        final = max(1, round(after_row - mitigated))
        return mitigated, final, f"Berserker DR ({int(dr_pct * 100)}%)"

    defense = total_defense(defender)
    # Diminishing-returns armor mitigation: Def / (Def + 50)
    reduction_ratio = defense / (defense + 50.0) if defense > 0 else 0.0
    if defender.tactic == "Vanguard":
        reduction_ratio = min(0.80, reduction_ratio + 0.10)

    mitigated = round(after_row * reduction_ratio)
    final = max(1, round(after_row - mitigated))
    return mitigated, final, f"Defense ({defense})"


# ---------------------------------------------------------------------------
# Public Attack & Spell Damage Calculators
# ---------------------------------------------------------------------------

def calculate_melee_damage(
    attacker: Character,
    defender: Character,
    rng: random.Random | None = None,
) -> DamageResult:
    """Melee weapon attack: scales with STR, weapon damage, and row."""
    r = rng or random
    hit_chance = compute_hit_chance(attacker, defender, is_spell=False)
    if r.random() > hit_chance:
        return DamageResult(False, False, 0, 0, 0, "None", hit_chance, f"{attacker.name} missed!")

    weapon_dmg = max(4, total_weapon_damage(attacker))
    str_bonus = attacker.effective_stat(Stat.STRENGTH) * 0.8
    raw = (weapon_dmg + str_bonus) * ROW_OUTGOING_MELEE[attacker.row]

    if attacker.char_class == CharClass.BERSERKER:
        raw *= 1.35
    if attacker.tactic == "Aggressive":
        raw *= 1.20

    crit_chance = 0.05 + (attacker.effective_stat(Stat.DEXTERITY) * 0.005)
    is_crit = r.random() < crit_chance
    if is_crit:
        raw *= 1.5

    raw_int = max(1, round(raw))
    mitigated, final, mit_label = apply_mitigation(raw, defender)
    return DamageResult(
        True, is_crit, raw_int, mitigated, final, mit_label, hit_chance,
        f"{attacker.name} hits {defender.name} for {final} melee dmg"
        f"{' (CRIT!)' if is_crit else ''} [{mit_label}].",
    )


def calculate_ranged_damage(
    attacker: Character,
    defender: Character,
    rng: random.Random | None = None,
) -> DamageResult:
    """Ranged weapon attack: scales with DEX, weapon damage, and row."""
    r = rng or random
    hit_chance = compute_hit_chance(attacker, defender, is_spell=False)
    if r.random() > hit_chance:
        return DamageResult(False, False, 0, 0, 0, "None", hit_chance, f"{attacker.name} missed!")

    weapon_dmg = max(4, total_weapon_damage(attacker))
    dex_bonus = attacker.effective_stat(Stat.DEXTERITY) * 0.85
    raw = (weapon_dmg + dex_bonus) * ROW_OUTGOING_RANGED_OR_MAGIC[attacker.row]

    crit_chance = 0.08 + (attacker.effective_stat(Stat.DEXTERITY) * 0.006)
    if attacker.tactic == "Sniper":
        crit_chance += 0.15
    is_crit = r.random() < crit_chance
    if is_crit:
        raw *= 1.5

    raw_int = max(1, round(raw))
    mitigated, final, mit_label = apply_mitigation(raw, defender)
    return DamageResult(
        True, is_crit, raw_int, mitigated, final, mit_label, hit_chance,
        f"{attacker.name} shoots {defender.name} for {final} ranged dmg"
        f"{' (CRIT!)' if is_crit else ''} [{mit_label}].",
    )


def calculate_spell_damage(
    attacker: Character,
    defender: Character,
    spell: Spell,
    base_spell_power: int = 12,
    casting_stat: Stat = Stat.INTELLIGENCE,
    rng: random.Random | None = None,
) -> DamageResult:
    """
    Spell damage: scales with spell level, INT/WIS, wand/staff/robe magic bonus,
    Mage specialty (1.25x), and row modifier.
    """
    r = rng or random
    hit_chance = compute_hit_chance(attacker, defender, is_spell=True)
    if r.random() > hit_chance:
        return DamageResult(False, False, 0, 0, 0, "None", hit_chance, f"{attacker.name}'s {spell.name} fizzled!")

    stat_val = attacker.effective_stat(casting_stat)
    level_scale = 1.0 + (spell.level * 0.25)
    gear_magic = total_magic_bonus(attacker)

    raw = (base_spell_power * level_scale + stat_val * 0.9 + gear_magic) * ROW_OUTGOING_RANGED_OR_MAGIC[attacker.row]

    # Mage Specialty bonus
    if attacker.char_class == CharClass.MAGE and attacker.magic_specialty == spell.magic_type:
        raw *= 1.25
    if spell.is_ultimate:
        raw *= 2.0

    crit_chance = 0.05 + (stat_val * 0.004)
    if attacker.tactic == "Sniper":
        crit_chance += 0.10
    is_crit = r.random() < crit_chance
    if is_crit:
        raw *= 1.5

    raw_int = max(1, round(raw))
    mitigated, final, mit_label = apply_mitigation(raw, defender)
    return DamageResult(
        True, is_crit, raw_int, mitigated, final, mit_label, hit_chance,
        f"{attacker.name} casts {spell.name} on {defender.name} for {final} dmg"
        f"{' (CRIT!)' if is_crit else ''} [{mit_label}].",
    )


def make_enemy_combatant(
    name: str,
    *,
    level: int = 1,
    hp: int = 60,
    attack: int = 12,
    defense: int = 10,
    speed: int = 25,
    row: CombatRow = CombatRow.FRONT,
) -> SimpleNamespace:
    stat_map = {
        Stat.STRENGTH: attack,
        Stat.DEXTERITY: max(8, speed // 2),
        Stat.HEART: max(10, hp // 6),
        Stat.SPEED: speed,
        Stat.INTELLIGENCE: 10,
        Stat.WISDOM: 10,
    }
    armor_item = SimpleNamespace(
        damage=0,
        defense=defense,
        accuracy_bonus=0,
        magic_bonus=0,
        is_shield=False,
    )
    return SimpleNamespace(
        name=name,
        char_class=CharClass.SOLDIER,
        row=row,
        tactic="Balanced",
        magic_specialty=None,
        class_track=SimpleNamespace(level=level),
        equipment={EquipSlot.BODY: armor_item},
        current_hp=hp,
        max_hp=hp,
        effective_stat=lambda stat: stat_map.get(stat, 10),
    )
