from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from compendium_loader import MonsterCompendium, RPGMonster

BOSS_TIERS = {"Boss", "Mythic Boss"}


@dataclass
class ActiveBossEncounter:
    boss_id: str
    name: str
    tier: str
    source_cr: str
    level: int
    phase: int
    hp: int
    max_hp: int
    defense: int
    speed: int
    traits: list[str]
    actions: list[dict[str, Any]]
    loot_table: list[str]
    reward_multiplier: float

    @classmethod
    def from_monster(cls, monster: RPGMonster, phase: int = 1) -> ActiveBossEncounter:
        is_mythic = monster.tier == "Mythic Boss"
        hp = monster.max_hp if phase == 1 else int(round(monster.max_hp * 0.85))
        return cls(
            boss_id=monster.id,
            name=monster.name,
            tier=monster.tier,
            source_cr=monster.source_cr,
            level=monster.spawn_level_min,
            phase=phase,
            hp=hp,
            max_hp=hp,
            defense=monster.defense,
            speed=monster.speed,
            traits=list(monster.traits),
            actions=[
                {
                    "name": a.name,
                    "type": a.action_type,
                    "damage": a.damage,
                    "damage_type": a.damage_type,
                    "effect": a.effect,
                }
                for a in monster.actions
            ],
            loot_table=list(monster.loot_table),
            reward_multiplier=2.5 if is_mythic else 1.8,
        )

    def to_save_dict(self) -> dict[str, Any]:
        return {
            "boss_id": self.boss_id,
            "phase": self.phase,
            "hp": self.hp,
            "max_hp": self.max_hp,
        }


class BossEncounterRoller:
    def __init__(
        self,
        compendium: MonsterCompendium,
        recent_ids: list[str] | None = None,
        cooldown_window: int = 4,
    ) -> None:
        self.compendium = compendium
        self.recent_ids: list[str] = list(recent_ids or [])
        self.cooldown_window = cooldown_window

    def roll_boss(
        self,
        party_level: int,
        rng: random.Random | None = None,
        include_mythic: bool = True,
        level_tolerance: int = 1,
    ) -> ActiveBossEncounter | None:
        rng = rng or random.Random()
        tiers = set(BOSS_TIERS) if include_mythic else {"Boss"}

        candidates = [
            m
            for m in self.compendium.entries
            if m.tier in tiers
            and (m.spawn_level_min - level_tolerance) <= party_level <= (m.spawn_level_max + level_tolerance)
        ]
        if not candidates:
            # Fallback to nearest boss by level so random spawns never return None
            bosses = [m for m in self.compendium.entries if m.tier in tiers]
            if not bosses:
                return None
            candidates = [min(bosses, key=lambda m: abs(m.spawn_level_min - party_level))]

        blocked = set(self.recent_ids[-self.cooldown_window :])
        weighted: list[tuple[RPGMonster, float]] = []
        for m in candidates:
            weight = 0.2 if m.id in blocked else 1.0
            if m.tier == "Mythic Boss":
                weight *= 0.65
            weighted.append((m, weight))

        monsters, weights = zip(*weighted)
        chosen = rng.choices(monsters, weights=weights, k=1)[0]

        self.recent_ids.append(chosen.id)
        self.recent_ids = self.recent_ids[-12:]
        return ActiveBossEncounter.from_monster(chosen, phase=1)
