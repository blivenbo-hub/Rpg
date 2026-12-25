from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from boss_encounters import ActiveBossEncounter
from compendium_loader import MonsterCompendium


@dataclass
class BossTurnResult:
    boss_name: str
    action_name: str
    action_type: str
    damage: int
    damage_type: str
    effect: str | None
    target_indices: list[int]
    phase_changed: bool = False
    phase_message: str | None = None
    defeated: bool = False
    loot_drops: list[str] = field(default_factory=list)
    gold_reward: int = 0
    xp_reward: int = 0


def select_boss_action(
    encounter: ActiveBossEncounter,
    party_size: int,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Pick a boss action, preferring AoE when multiple party members are up."""
    rng = rng or random.Random()
    if not encounter.actions:
        return {
            "name": "Boss Slam",
            "type": "melee",
            "damage": max(1, encounter.level * 2),
            "damage_type": "Physical",
            "effect": None,
        }

    weights: list[float] = []
    for idx, act in enumerate(encounter.actions):
        act_type = act.get("type", "melee")
        w = 1.0 if idx == 0 else 0.85
        if act_type == "aoe":
            w *= 1.45 if party_size >= 3 else 0.45
        if encounter.phase == 2 and act_type in {"aoe", "ranged"}:
            w *= 1.25
        weights.append(w)

    return rng.choices(encounter.actions, weights=weights, k=1)[0]


def resolve_boss_turn(
    encounter: ActiveBossEncounter,
    compendium: MonsterCompendium,
    alive_party_indices: list[int],
    rng: random.Random | None = None,
) -> BossTurnResult:
    """Execute one boss turn against the current party."""
    rng = rng or random.Random()
    action = select_boss_action(encounter, len(alive_party_indices), rng=rng)
    act_type = action.get("type", "melee")
    base_dmg = int(action.get("damage", 1))
    phase_scale = 1.15 if encounter.phase == 2 else 1.0
    dmg = max(1, int(round(base_dmg * phase_scale)))

    if not alive_party_indices:
        targets: list[int] = []
    elif act_type == "aoe":
        targets = list(alive_party_indices)
    else:
        targets = [rng.choice(alive_party_indices)]

    # Keep a reference hook if traits/loot need re-inspection on phase 2
    _ = compendium.by_id.get(encounter.boss_id)

    return BossTurnResult(
        boss_name=encounter.name,
        action_name=action.get("name", "Attack"),
        action_type=act_type,
        damage=dmg,
        damage_type=action.get("damage_type", "Physical"),
        effect=action.get("effect"),
        target_indices=targets,
    )


def apply_damage_to_boss(
    encounter: ActiveBossEncounter,
    compendium: MonsterCompendium,
    damage: int,
    rng: random.Random | None = None,
) -> BossTurnResult:
    """Apply party damage, trigger Mythic Phase 2 once, and roll loot on defeat."""
    rng = rng or random.Random()
    encounter.hp = max(0, encounter.hp - max(0, damage))

    if encounter.hp > 0:
        return BossTurnResult(
            boss_name=encounter.name,
            action_name="",
            action_type="none",
            damage=0,
            damage_type="None",
            effect=None,
            target_indices=[],
        )

    monster = compendium.by_id.get(encounter.boss_id)
    if encounter.tier == "Mythic Boss" and encounter.phase == 1 and monster is not None:
        phase2 = ActiveBossEncounter.from_monster(monster, phase=2)
        encounter.phase = 2
        encounter.max_hp = phase2.max_hp
        encounter.hp = phase2.hp
        encounter.defense = max(1, encounter.defense - 1)
        encounter.speed = int(round(encounter.speed * 1.15))
        encounter.actions = phase2.actions
        encounter.reward_multiplier = round(encounter.reward_multiplier * 1.25, 2)
        return BossTurnResult(
            boss_name=encounter.name,
            action_name="",
            action_type="phase_shift",
            damage=0,
            damage_type="None",
            effect=None,
            target_indices=[],
            phase_changed=True,
            phase_message=f"{encounter.name} enters MYTHIC PHASE II ({encounter.hp} HP)!",
        )

    drops = roll_boss_loot(encounter, rng=rng)
    gold = int(round((25 + encounter.level * 18) * encounter.reward_multiplier))
    xp = int(round((40 + encounter.level * 25) * encounter.reward_multiplier))
    return BossTurnResult(
        boss_name=encounter.name,
        action_name="",
        action_type="defeat",
        damage=0,
        damage_type="None",
        effect=None,
        target_indices=[],
        defeated=True,
        loot_drops=drops,
        gold_reward=gold,
        xp_reward=xp,
    )


def roll_boss_loot(
    encounter: ActiveBossEncounter,
    rng: random.Random | None = None,
) -> list[str]:
    """Roll named compendium loot plus a fallback relic/material tag."""
    rng = rng or random.Random()
    drops: list[str] = []
    for item_name in encounter.loot_table:
        chance = 0.85 if encounter.tier == "Mythic Boss" else 0.60
        if rng.random() <= chance:
            drops.append(item_name)

    if not drops:
        tier_prefix = "Mythic" if encounter.tier == "Mythic Boss" else "Boss"
        drops.append(f"{tier_prefix} Trophy ({encounter.source_cr} CR)")
    return drops
