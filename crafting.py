from __future__ import annotations

import random
from dataclasses import dataclass

from models import (
    Affix,
    Character,
    EquipSlot,
    Item,
    Profession,
    Rarity,
    RuneType,
    Stat,
)

# ---------------------------------------------------------------------------
# Data Structures for Materials & Recipes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CraftingMaterial:
    material_id: str
    name: str
    profession: Profession
    rarity: Rarity


@dataclass(frozen=True)
class Recipe:
    recipe_id: str
    output_name: str
    slot: EquipSlot
    profession: Profession
    rarity: Rarity
    materials: dict[str, int]           # {material_id: quantity}
    base_value_silver: int
    base_defense: int = 0
    base_damage: int = 0
    two_handed: bool = False
    is_shield: bool = False
    armor_tier: str | None = None
    rune_type: RuneType | None = None


@dataclass
class CraftResult:
    success: bool
    item: Item | None
    xp_gained: int
    levels_gained: int
    used_recipe: bool
    success_chance: float
    message: str


# ---------------------------------------------------------------------------
# Prefix & Suffix Pools (Keyed + Rarity-Scaled)
# ---------------------------------------------------------------------------

PREFIX_POOL: dict[str, tuple[str, dict[Stat, int], str | None]] = {
    "arcane":    ("Arcane",    {Stat.INTELLIGENCE: 1}, "magic_power"),
    "wise":      ("Wise",      {Stat.WISDOM: 1},       "mana_efficiency"),
    "charming":  ("Charming",  {Stat.CHARISMA: 1},     "persuasion_bonus"),
    "mighty":    ("Mighty",    {Stat.STRENGTH: 1},     "melee_power"),
    "agile":     ("Agile",     {Stat.DEXTERITY: 1},    "ranged_accuracy"),
    "stalwart":  ("Stalwart",  {Stat.HEART: 1},        "hp_boost"),
    "swift":     ("Swift",     {Stat.SPEED: 1},        "initiative_boost"),
    "shadowed":  ("Shadowed",  {Stat.DEXTERITY: 1},    "stealth_boost"),
    "blessed":   ("Blessed",   {Stat.WISDOM: 1},       "healing_power"),
}

SUFFIX_POOL: dict[str, tuple[str, dict[Stat, int], str | None]] = {
    "of_flame":    ("of Flame",    {Stat.STRENGTH: 1},     "fire_damage"),
    "of_frost":    ("of Frost",    {Stat.INTELLIGENCE: 1}, "frost_slow"),
    "of_leech":    ("of Leech",    {Stat.HEART: 1},        "life_on_hit"),
    "of_precision":("of Precision",{Stat.DEXTERITY: 1},    "crit_chance"),
    "of_command":  ("of Command",  {Stat.CHARISMA: 1},     "aura_range"),
    "of_hastening":("of Hastening",{Stat.SPEED: 1},        "turn_priority"),
    "of_wards":    ("of Wards",    {Stat.WISDOM: 1},       "magic_defense"),
    "of_ruin":     ("of Ruin",     {Stat.STRENGTH: 1},     "armor_shred"),
}


def _scale_affix(key: str, name: str, base_stats: dict[Stat, int], tag: str | None, rarity: Rarity) -> Affix:
    """Scale affix stat bonuses by the item's rarity multiplier."""
    mult = rarity.power_mult
    scaled_stats = {stat: max(1, round(val * mult)) for stat, val in base_stats.items()}
    return Affix(key=key, name=name, stat_bonuses=scaled_stats, ability_tag=tag)


def roll_prefix_and_suffix(rarity: Rarity, rng: random.Random | None = None) -> tuple[Affix, Affix]:
    """Generate one random Prefix and one random Suffix scaled by rarity."""
    r = rng or random
    p_key = r.choice(list(PREFIX_POOL.keys()))
    s_key = r.choice(list(SUFFIX_POOL.keys()))

    p_name, p_stats, p_tag = PREFIX_POOL[p_key]
    s_name, s_stats, s_tag = SUFFIX_POOL[s_key]

    return (
        _scale_affix(p_key, p_name, p_stats, p_tag, rarity),
        _scale_affix(s_key, s_name, s_stats, s_tag, rarity),
    )


def generate_item(recipe: Recipe, rng: random.Random | None = None) -> Item:
    """Build a rarity-scaled Item with randomized Prefix and Suffix."""
    prefix, suffix = roll_prefix_and_suffix(recipe.rarity, rng=rng)
    mult = recipe.rarity.power_mult

    item_id = f"{recipe.recipe_id}_{random.randint(1000, 9999)}"
    display_name = f"{prefix.name} {recipe.output_name} {suffix.name}"

    return Item(
        item_id=item_id,
        name=display_name,
        slot=recipe.slot,
        rarity=recipe.rarity,
        value_silver=round(recipe.base_value_silver * mult),
        two_handed=recipe.two_handed,
        is_shield=recipe.is_shield,
        armor_tier=recipe.armor_tier,
        defense=round(recipe.base_defense * mult),
        damage=round(recipe.base_damage * mult),
        rune_type=recipe.rune_type,
        prefix=prefix,
        suffix=suffix,
    )


# ---------------------------------------------------------------------------
# Crafting Success Chance & XP Engine
# ---------------------------------------------------------------------------

RARITY_DIFFICULTY: dict[Rarity, float] = {
    Rarity.COMMON: 0.00,
    Rarity.UNCOMMON: 0.10,
    Rarity.RARE: 0.22,
    Rarity.EPIC: 0.35,
    Rarity.LEGENDARY: 0.50,
    Rarity.MYTHIC: 0.65,
}

RARITY_BASE_XP: dict[Rarity, int] = {
    Rarity.COMMON: 25,
    Rarity.UNCOMMON: 50,
    Rarity.RARE: 100,
    Rarity.EPIC: 200,
    Rarity.LEGENDARY: 400,
    Rarity.MYTHIC: 800,
}


def compute_craft_success_chance(
    crafter: Character,
    rarity: Rarity,
    has_recipe: bool,
) -> float:
    """
    Calculate crafting success probability (clamped between 0.05 and 0.98).
    - With recipe: high base chance (0.85)
    - Without recipe: lower base chance (0.45), higher risk
    - Scaled by crafter's Profession Level and effective INT
    """
    base = 0.85 if has_recipe else 0.45
    prof_bonus = crafter.profession_track.level * 0.03
    int_bonus = max(0, crafter.effective_stat(Stat.INTELLIGENCE) - 10) * 0.015
    penalty = RARITY_DIFFICULTY[rarity]

    chance = base + prof_bonus + int_bonus - penalty
    return max(0.05, min(0.98, round(chance, 2)))


def attempt_craft(
    crafter: Character,
    submitted_materials: dict[str, int],
    inventory: dict[str, int],
    known_recipes: list[Recipe],
    selected_recipe: Recipe | None = None,
    rng: random.Random | None = None,
) -> CraftResult:
    """
    Attempt to craft an item either with a selected Recipe or blindly.
    Deducts submitted materials from inventory regardless of success.
    Awards Profession XP only on success (blind crafting grants 1.5x XP).
    """
    r = rng or random

    # 1. Verify player owns the submitted materials
    for mat_id, qty in submitted_materials.items():
        if inventory.get(mat_id, 0) < qty:
            return CraftResult(
                success=False, item=None, xp_gained=0, levels_gained=0,
                used_recipe=selected_recipe is not None, success_chance=0.0,
                message=f"Insufficient material: {mat_id} (need {qty}).",
            )

    # 2. Match recipe (selected or blind match)
    has_recipe = selected_recipe is not None
    matched_recipe: Recipe | None = None

    if has_recipe:
        if submitted_materials != selected_recipe.materials:
            return CraftResult(
                success=False, item=None, xp_gained=0, levels_gained=0,
                used_recipe=True, success_chance=0.0,
                message="Submitted materials do not match the selected recipe.",
            )
        matched_recipe = selected_recipe
    else:
        for rec in known_recipes:
            if rec.materials == submitted_materials:
                matched_recipe = rec
                break

    # 3. Deduct materials from inventory
    for mat_id, qty in submitted_materials.items():
        inventory[mat_id] -= qty
        if inventory[mat_id] <= 0:
            del inventory[mat_id]

    # 4. Blind combination with no attached item always fails
    if matched_recipe is None:
        return CraftResult(
            success=False, item=None, xp_gained=0, levels_gained=0,
            used_recipe=False, success_chance=0.0,
            message="The materials fizzled into scrap — no item matches this combination.",
        )

    # 5. Roll crafting success
    chance = compute_craft_success_chance(crafter, matched_recipe.rarity, has_recipe)
    if r.random() > chance:
        return CraftResult(
            success=False, item=None, xp_gained=0, levels_gained=0,
            used_recipe=has_recipe, success_chance=chance,
            message=f"Crafting failed ({int(chance * 100)}% chance). Materials lost.",
        )

    # 6. Success: generate item & award Profession XP
    crafted_item = generate_item(matched_recipe, rng=r)
    base_xp = RARITY_BASE_XP[matched_recipe.rarity]
    xp_gained = base_xp if has_recipe else round(base_xp * 1.5)

    levels_gained = 0
    if crafter.profession == matched_recipe.profession:
        levels_gained = crafter.profession_track.gain_exp(xp_gained)

    return CraftResult(
        success=True,
        item=crafted_item,
        xp_gained=xp_gained,
        levels_gained=levels_gained,
        used_recipe=has_recipe,
        success_chance=chance,
        message=(
            f"Crafted {crafted_item.rarity.label} {crafted_item.name}! "
            f"(+{xp_gained} {matched_recipe.profession.value} XP)"
        ),
    )
