from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from rpg_core import Character, CraftProfession


@dataclass
class ProgressionEvent:
    character_name: str
    kind: str  # "character_level", "crafting_level", "greater_class_point"
    new_value: int
    detail: str


def xp_required_for_level(level: int) -> int:
    """Escalating XP curve starting at level 0 -> 1."""
    if level <= 0:
        return 100
    return int(250 * (level ** 1.35))


def xp_required_for_craft_level(craft_level: int) -> int:
    """Uncapped escalating crafting XP curve."""
    return int(120 * (max(1, craft_level) ** 1.25))


def greater_class_points_earned(level: int) -> int:
    """1 point at level 20 and every 20 levels after."""
    return 0 if level < 20 else level // 20


def apply_character_xp(character: Character, xp_amount: int) -> List[ProgressionEvent]:
    events: List[ProgressionEvent] = []
    if xp_amount <= 0:
        return events

    prev_gc_points = greater_class_points_earned(character.level)
    character.xp += xp_amount

    while character.xp >= xp_required_for_level(character.level):
        character.xp -= xp_required_for_level(character.level)
        character.level += 1
        hp_gain = 6 + (character.effective_stat("strength") // 6)
        character.max_hp += hp_gain
        character.hp = character.max_hp
        events.append(
            ProgressionEvent(
                character_name=character.name,
                kind="character_level",
                new_value=character.level,
                detail=f"Reached level {character.level} (+{hp_gain} max HP).",
            )
        )

    new_gc_points = greater_class_points_earned(character.level)
    if new_gc_points > prev_gc_points:
        gained = new_gc_points - prev_gc_points
        events.append(
            ProgressionEvent(
                character_name=character.name,
                kind="greater_class_point",
                new_value=new_gc_points,
                detail=f"Earned {gained} Greater Class point(s) (total earned: {new_gc_points}).",
            )
        )

    return events


def advance_crafting_progression(character: Character) -> List[ProgressionEvent]:
    events: List[ProgressionEvent] = []
    for prof in CraftProfession:
        key = prof.value
        lvl = character.crafting_levels.get(key, 1)
        xp = character.crafting_xp.get(key, 0)
        leveled = False
        while xp >= xp_required_for_craft_level(lvl):
            xp -= xp_required_for_craft_level(lvl)
            lvl += 1
            leveled = True
        if leveled:
            character.crafting_levels[key] = lvl
            character.crafting_xp[key] = xp
            events.append(
                ProgressionEvent(
                    character_name=character.name,
                    kind="crafting_level",
                    new_value=lvl,
                    detail=f"{key} reached level {lvl}.",
                )
            )
    return events


def unspent_greater_class_points(character: Character) -> int:
    earned = greater_class_points_earned(character.level)
    spent = sum(sum(tree.ranks.values()) for tree in character.greater_classes)
    return max(0, earned - spent)


def retire_completed_greater_class(character: Character, tree_name: str, required_ranks_per_node: int = 5) -> Tuple[bool, str]:
    """Removes a finished non-generic Greater Class so a new one can be slotted in the 3-slot cap."""
    target = next((g for g in character.greater_classes if g.name == tree_name), None)
    if target is None:
        return False, f"Greater Class '{tree_name}' not found."
    if target.is_generic:
        return False, "Generic stat Greater Classes do not cap out or retire."
    if not target.ranks or any(r < required_ranks_per_node for r in target.ranks.values()):
        return False, "All nodes in this Greater Class must reach max rank first."
    character.greater_classes = [g for g in character.greater_classes if g.name != tree_name]
    return True, f"Retired '{tree_name}' and freed a Greater Class slot."

