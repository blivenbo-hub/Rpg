from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from rpg_core import (
    Character,
    ClassName,
    CraftProfession,
    EquipSlot,
    Item,
    Rarity,
    craft_item_outcome,
)


@dataclass(frozen=True)
class MaterialSpec:
    material_id: str
    name: str
    profession: CraftProfession
    tier: int  # 1 = Basic, 2 = Advanced, 3 = Expert (legendary drops)
    from_enemy_drop: bool = False


@dataclass(frozen=True)
class CraftingRecipe:
    recipe_id: str
    name: str
    profession: CraftProfession
    result_slot: EquipSlot
    result_rarity: Rarity
    materials: Dict[str, int]
    base_xp: int = 120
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
    consumable_kind: Optional[str] = None  # "healing_potion" or "poison"


MATERIALS: Dict[str, MaterialSpec] = {
    # Herbalist (potions & poisons)
    "herbs_flowers": MaterialSpec("herbs_flowers", "Herbs & Flowers", CraftProfession.HERBALIST, 1),
    "roots_bark": MaterialSpec("roots_bark", "Roots & Bark", CraftProfession.HERBALIST, 2),
    "enemy_organs": MaterialSpec("enemy_organs", "Enemy Organs", CraftProfession.HERBALIST, 3, from_enemy_drop=True),
    # Blacksmith (metal weapons & armor)
    "iron_steel": MaterialSpec("iron_steel", "Iron & Steel", CraftProfession.BLACKSMITH, 1),
    "gold_ingot": MaterialSpec("gold_ingot", "Gold", CraftProfession.BLACKSMITH, 2),
    "magical_metal": MaterialSpec("magical_metal", "Magical Metal", CraftProfession.BLACKSMITH, 3, from_enemy_drop=True),
    # Bowyer (bows & arrows)
    "wood_feathers": MaterialSpec("wood_feathers", "Wood & Feathers", CraftProfession.BOWYER, 1),
    "horn_sinew": MaterialSpec("horn_sinew", "Horn & Sinew", CraftProfession.BOWYER, 2),
    "enemy_bones": MaterialSpec("enemy_bones", "Enemy Bones", CraftProfession.BOWYER, 3, from_enemy_drop=True),
    # Jeweler (rings & amulets)
    "silver_gold_mix": MaterialSpec("silver_gold_mix", "Silver & Gold", CraftProfession.JEWELER, 1),
    "plat_gems": MaterialSpec("plat_gems", "Platinum & Gems", CraftProfession.JEWELER, 2),
    "enemy_eyes": MaterialSpec("enemy_eyes", "Enemy Eyes", CraftProfession.JEWELER, 3, from_enemy_drop=True),
    # Tailor (cloaks, clothes, robes)
    "cotton_linen": MaterialSpec("cotton_linen", "Cotton & Linen", CraftProfession.TAILOR, 1),
    "spider_silk": MaterialSpec("spider_silk", "Spider-Silk", CraftProfession.TAILOR, 2),
    "enemy_wings": MaterialSpec("enemy_wings", "Enemy Wings", CraftProfession.TAILOR, 3, from_enemy_drop=True),
    # Tanner (bracers, boots, leather armor up to heavy)
    "leather_hide": MaterialSpec("leather_hide", "Leather & Hide", CraftProfession.TANNER, 1),
    "wood_ash_tannins": MaterialSpec("wood_ash_tannins", "Wood Ash & Tannins", CraftProfession.TANNER, 2),
    "enemy_hide": MaterialSpec("enemy_hide", "Enemy Hide", CraftProfession.TANNER, 3, from_enemy_drop=True),
}


STARTER_ITEMS: Dict[str, Item] = {
    # Weapons
    "iron_sword": Item("Iron Sword", EquipSlot.WEAPON, Rarity.COMMON, attack_bonus=1, damage_bonus=1, is_light=True, order_accepted=True),
    "war_mace": Item("War Mace", EquipSlot.WEAPON, Rarity.COMMON, attack_bonus=1, damage_bonus=2, order_accepted=True),
    "greataxe": Item("Greataxe", EquipSlot.WEAPON, Rarity.UNCOMMON, attack_bonus=2, damage_bonus=4, two_handed=True),
    "spear": Item("Spear", EquipSlot.WEAPON, Rarity.COMMON, attack_bonus=1, damage_bonus=2, is_light=True),
    "shortbow": Item("Shortbow", EquipSlot.WEAPON, Rarity.COMMON, attack_bonus=1, damage_bonus=1, is_light=True, is_ranged=True),
    "recurve_bow": Item("Recurve Bow", EquipSlot.WEAPON, Rarity.UNCOMMON, attack_bonus=2, damage_bonus=2, is_ranged=True),
    "longbow": Item("Longbow", EquipSlot.WEAPON, Rarity.RARE, attack_bonus=3, damage_bonus=3, two_handed=True, is_ranged=True),
    "light_crossbow": Item("Light Crossbow", EquipSlot.WEAPON, Rarity.COMMON, attack_bonus=1, damage_bonus=2, is_ranged=True),
    "hand_crossbow": Item("Hand Crossbow", EquipSlot.WEAPON, Rarity.UNCOMMON, attack_bonus=2, damage_bonus=2, is_light=True, is_ranged=True),
    "repeating_crossbow": Item("Repeating Crossbow", EquipSlot.WEAPON, Rarity.RARE, attack_bonus=3, damage_bonus=3, is_ranged=True),
    "apprentice_staff": Item("Apprentice Staff", EquipSlot.WEAPON, Rarity.COMMON, attack_bonus=1, damage_bonus=1, two_handed=True, is_staff_or_wand=True),
    "wand_of_sparks": Item("Wand of Sparks", EquipSlot.WEAPON, Rarity.UNCOMMON, attack_bonus=2, damage_bonus=2, is_light=True, is_staff_or_wand=True),
    # Shields & Armor
    "buckler": Item("Buckler", EquipSlot.SHIELD, Rarity.COMMON, ac_bonus=1, is_buckler=True),
    "heater_shield": Item("Heater Shield", EquipSlot.SHIELD, Rarity.UNCOMMON, ac_bonus=2),
    "tower_shield": Item("Tower Shield", EquipSlot.SHIELD, Rarity.RARE, ac_bonus=4, two_handed=True),
    "padded_armor": Item("Padded Armor", EquipSlot.ARMOR, Rarity.COMMON, ac_bonus=1, is_light=True),
    "brigandine": Item("Brigandine", EquipSlot.ARMOR, Rarity.UNCOMMON, ac_bonus=3),
    "plate_armor": Item("Plate Armor", EquipSlot.ARMOR, Rarity.RARE, ac_bonus=5),
    "silk_robes": Item("Silk Robes", EquipSlot.ARMOR, Rarity.COMMON, ac_bonus=1, is_light=True),
    # Accessories
    "travel_boots": Item("Travel Boots", EquipSlot.BOOTS, Rarity.COMMON, stat_bonuses={"dexterity": 1}),
    "scholar_hood": Item("Scholar Hood", EquipSlot.HEADWEAR, Rarity.COMMON, stat_bonuses={"intelligence": 1}),
    "signet_ring": Item("Signet Ring", EquipSlot.RING_1, Rarity.UNCOMMON, stat_bonuses={"charisma": 1}),
    "ward_amulet": Item("Ward Amulet", EquipSlot.AMULET, Rarity.UNCOMMON, stat_bonuses={"wisdom": 1}),
    "leather_bracers": Item("Leather Bracers", EquipSlot.BRACERS, Rarity.COMMON, ac_bonus=1),
    "wayfarer_cloak": Item("Wayfarer Cloak", EquipSlot.CLOAK, Rarity.COMMON, stat_bonuses={"dexterity": 1}),
}


RECIPES: Dict[str, CraftingRecipe] = {
    "healing_draught": CraftingRecipe(
        "healing_draught", "Healing Draught", CraftProfession.HERBALIST, EquipSlot.AMULET,
        Rarity.COMMON, {"herbs_flowers": 2}, base_xp=80, consumable_kind="healing_potion",
    ),
    "viper_coating": CraftingRecipe(
        "viper_coating", "Viper Coating", CraftProfession.HERBALIST, EquipSlot.WEAPON,
        Rarity.UNCOMMON, {"roots_bark": 2}, base_xp=110, consumable_kind="poison",
    ),
    "steel_longsword": CraftingRecipe(
        "steel_longsword", "Steel Longsword", CraftProfession.BLACKSMITH, EquipSlot.WEAPON,
        Rarity.UNCOMMON, {"iron_steel": 3}, base_xp=130, attack_bonus=2, damage_bonus=2, order_accepted=True,
    ),
    "sinew_longbow": CraftingRecipe(
        "sinew_longbow", "Sinew Longbow", CraftProfession.BOWYER, EquipSlot.WEAPON,
        Rarity.RARE, {"wood_feathers": 2, "horn_sinew": 2}, base_xp=150, attack_bonus=3, damage_bonus=3, two_handed=True, is_ranged=True,
    ),
    "astral_ring": CraftingRecipe(
        "astral_ring", "Astral Ring", CraftProfession.JEWELER, EquipSlot.RING_1,
        Rarity.RARE, {"silver_gold_mix": 2, "plat_gems": 1}, base_xp=160, stat_bonuses={"intelligence": 2},
    ),
    "silk_mantle": CraftingRecipe(
        "silk_mantle", "Spider-Silk Mantle", CraftProfession.TAILOR, EquipSlot.CLOAK,
        Rarity.EPIC, {"cotton_linen": 2, "spider_silk": 2}, base_xp=180, stat_bonuses={"charisma": 2, "dexterity": 1},
    ),
    "cured_cuirass": CraftingRecipe(
        "cured_cuirass", "Tanned Cuirass", CraftProfession.TANNER, EquipSlot.ARMOR,
        Rarity.UNCOMMON, {"leather_hide": 3, "wood_ash_tannins": 1}, base_xp=135, ac_bonus=3, is_light=True,
    ),
}


def compute_consumable_potency(crafter: Character, creator_level_at_birth: int, is_poison: bool) -> int:
    """Healing = herbalist level + creator level at creation; poison = half that."""
    herbalist_lvl = crafter.crafting_levels.get(CraftProfession.HERBALIST.value, 1)
    total = herbalist_lvl + creator_level_at_birth
    return max(1, total // 2 if is_poison else total)


def execute_crafting(
    crafter: Character,
    recipe: CraftingRecipe,
    materials_stock: Dict[str, int],
    known_recipes: List[str],
    rng=None,
) -> tuple[bool, Optional[Item], int, str]:
    import random
    rng = rng or random.Random()

    for mat_id, qty in recipe.materials.items():
        if materials_stock.get(mat_id, 0) < qty:
            return False, None, 0, f"Missing material: {mat_id}"

    # Materials are consumed on both success and failure (per spec)
    for mat_id, qty in recipe.materials.items():
        materials_stock[mat_id] -= qty

    has_recipe = recipe.recipe_id in known_recipes
    success, xp_gain = craft_item_outcome(crafter, recipe.profession, has_recipe, recipe.base_xp, rng)
    if not success:
        return False, None, xp_gain, f"Crafting {recipe.name} failed (+{xp_gain} XP)."

    crafted = Item(
        name=recipe.name,
        slot=recipe.result_slot,
        rarity=recipe.result_rarity,
        attack_bonus=recipe.attack_bonus,
        damage_bonus=recipe.damage_bonus,
        ac_bonus=recipe.ac_bonus,
        stat_bonuses=dict(recipe.stat_bonuses),
        two_handed=recipe.two_handed,
        is_light=recipe.is_light,
        is_ranged=recipe.is_ranged,
        is_buckler=recipe.is_buckler,
        is_staff_or_wand=recipe.is_staff_or_wand,
        order_accepted=recipe.order_accepted,
    )
    return True, crafted, xp_gain, f"Crafted {recipe.name} (+{xp_gain} XP)."


def craft_mage_artifact(
    mage: Character,
    base_item: Item,
    infusion_power: int = 2,
) -> tuple[bool, Optional[Item], str]:
    if mage.char_class != ClassName.MAGE:
        return False, None, "Only a Mage can channel magic into artifacts."
    allowed_slots = {
        EquipSlot.WEAPON, EquipSlot.ARMOR, EquipSlot.SHIELD,
        EquipSlot.HEADWEAR, EquipSlot.RING_1, EquipSlot.RING_2, EquipSlot.AMULET,
    }
    if base_item.slot not in allowed_slots:
        return False, None, "Item slot cannot be infused as an artifact."

    boost = max(1, min(5, infusion_power))
    artifact = Item(
        name=f"Artifact {base_item.name}",
        slot=base_item.slot,
        rarity=Rarity.LEGENDARY if boost >= 4 else Rarity.EPIC,
        attack_bonus=base_item.attack_bonus + (boost if base_item.slot == EquipSlot.WEAPON else 0),
        damage_bonus=base_item.damage_bonus + (boost if base_item.slot == EquipSlot.WEAPON else 0),
        ac_bonus=base_item.ac_bonus + (boost if base_item.slot in (EquipSlot.ARMOR, EquipSlot.SHIELD) else 0),
        stat_bonuses={k: v + 1 for k, v in base_item.stat_bonuses.items()} or {"intelligence": boost},
        two_handed=base_item.two_handed,
        is_light=base_item.is_light,
        is_ranged=base_item.is_ranged,
        is_buckler=base_item.is_buckler,
        is_staff_or_wand=base_item.is_staff_or_wand,
        order_accepted=base_item.order_accepted,
        rarity_cap_shift=0.02,
    )
    return True, artifact, f"Channeled artifact: {artifact.name}."

