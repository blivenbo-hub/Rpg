from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class MonsterAction:
    name: str
    action_type: str  # "melee", "ranged", "aoe"
    damage: int
    damage_type: str
    effect: str | None = None


@dataclass
class RPGMonster:
    id: str
    name: str
    tier: str
    source_cr: str
    spawn_level_min: int
    spawn_level_max: int
    creature_type: str
    size: str
    defense: int
    max_hp: int
    hp: int
    speed: int
    immunities: list[str] = field(default_factory=list)
    resistances: list[str] = field(default_factory=list)
    vulnerabilities: list[str] = field(default_factory=list)
    traits: list[str] = field(default_factory=list)
    actions: list[MonsterAction] = field(default_factory=list)
    reactions: list[str] = field(default_factory=list)
    loot_table: list[str] = field(default_factory=list)

    @property
    def primary_action(self) -> MonsterAction:
        if self.actions:
            return self.actions[0]
        return MonsterAction(name="Strike", action_type="melee", damage=1, damage_type="Physical")


class MonsterCompendium:
    def __init__(self, entries: list[RPGMonster]) -> None:
        self.entries = entries
        self.by_id = {m.id: m for m in entries}

    @classmethod
    def from_json(cls, path: str | Path = "rpg_app_monsters.json") -> MonsterCompendium:
        payload: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
        monsters: list[RPGMonster] = []
        for raw in payload.get("monsters", []):
            hp = int(raw["app_hp"])
            actions = [
                MonsterAction(
                    name=a["name"],
                    action_type=a.get("type", "melee"),
                    damage=int(a.get("app_scaled_dmg", 1)),
                    damage_type=a.get("damage_type", "Physical"),
                    effect=a.get("effect"),
                )
                for a in raw.get("actions", [])
            ]
            monsters.append(
                RPGMonster(
                    id=raw["id"],
                    name=raw["name"],
                    tier=raw.get("tier", "Standard"),
                    source_cr=str(raw.get("source_cr", "1")),
                    spawn_level_min=int(raw.get("spawn_level_min", 1)),
                    spawn_level_max=int(raw.get("spawn_level_max", 30)),
                    creature_type=raw.get("creature_type", "Humanoid"),
                    size=raw.get("size", "Medium"),
                    defense=int(raw.get("defense", 10)),
                    max_hp=hp,
                    hp=hp,
                    speed=int(raw.get("speed", 30)),
                    immunities=list(raw.get("immunities", [])),
                    resistances=list(raw.get("resistances", [])),
                    vulnerabilities=list(raw.get("vulnerabilities", [])),
                    traits=list(raw.get("traits", [])),
                    actions=actions,
                    reactions=list(raw.get("reactions", [])),
                    loot_table=list(raw.get("loot_table", [])),
                )
            )
        return cls(monsters)

    def spawn_pool(self, party_level: int, tiers: set[str] | None = None) -> list[RPGMonster]:
        pool = [
            m for m in self.entries
            if m.spawn_level_min <= party_level <= m.spawn_level_max
        ]
        if tiers:
            pool = [m for m in pool if m.tier in tiers]
        return pool
