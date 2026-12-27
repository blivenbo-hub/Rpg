"""Phase 3 world map mutation, non-main questline locks, and uncapped scaling."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

RARITY_TABLE: tuple[tuple[str, float, float], ...] = (
    ("COMMON", 1.0, 1.0),
    ("UNCOMMON", 1.25, 1.35),
    ("RARE", 1.6, 1.85),
    ("EPIC", 2.1, 2.6),
    ("LEGENDARY", 2.8, 3.8),
    ("MYTHIC", 3.8, 5.5),
)

STATIC_CITIES: tuple[str, ...] = (
    "Oakhaven",
    "Ironhold",
    "Sunspire",
    "Mistford",
)

STATIC_GEOGRAPHY: tuple[str, ...] = (
    "Whispering Forest",
    "Cinder Peaks",
    "Silver Stream",
    "Shattered Coast",
    "Ashen Plains",
)


@dataclass
class MutableLocation:
    location_id: str
    name: str
    geography: str
    kind: str  # "lair" | "encampment" | "wilderness_node"
    danger_level: int
    quest_id: str | None = None
    active: bool = True


@dataclass
class QuestLineTracker:
    active_main_quest_ids: list[str] = field(default_factory=list)
    active_side_line_id: str | None = None
    completed_side_line_ids: set[str] = field(default_factory=set)
    completed_quest_ids: set[str] = field(default_factory=set)

    def start_side_questline(self, line_id: str) -> tuple[bool, str]:
        """Allow only one active non-main questline until completed; main/bounties stay open."""
        if line_id in self.completed_side_line_ids:
            return False, f"Questline '{line_id}' is already completed."
        if self.active_side_line_id and self.active_side_line_id != line_id:
            return (
                False,
                f"Finish non-main questline '{self.active_side_line_id}' before starting '{line_id}'.",
            )
        self.active_side_line_id = line_id
        return True, f"Started non-main questline '{line_id}'."

    def complete_side_questline(self, line_id: str) -> bool:
        if self.active_side_line_id != line_id:
            return False
        self.completed_side_line_ids.add(line_id)
        self.active_side_line_id = None
        return True

    def can_accept_bounty(self) -> bool:
        """Random non-questline bounties remain available even during an active side questline."""
        return True


def roll_quest_rarity(rng: random.Random | None = None, party_level: int = 1) -> tuple[str, float, float]:
    """Roll a quest rarity with higher levels shifting weights upward (never capped)."""
    r = rng or random.Random()
    lvl_bonus = max(0, int(party_level) - 1)
    weights = [
        max(5.0, 45.0 - lvl_bonus * 1.2),
        28.0 + min(15.0, lvl_bonus * 0.6),
        15.0 + min(20.0, lvl_bonus * 0.8),
        7.0 + min(18.0, lvl_bonus * 0.7),
        3.5 + min(12.0, lvl_bonus * 0.5),
        1.5 + min(10.0, lvl_bonus * 0.4),
    ]
    tier, diff_mult, reward_mult = r.choices(RARITY_TABLE, weights=weights, k=1)[0]
    return tier, diff_mult, reward_mult


def uncapped_enemy_power(base_power: float, level: int, rarity_mult: float = 1.0) -> int:
    """Uncapped scaling curve: linear early, gentle exponential tail at high levels."""
    lvl = max(1, int(level))
    linear = 1.0 + 0.14 * (lvl - 1)
    tail = math.pow(1.14, max(0, lvl - 25))
    return max(1, round(float(base_power) * linear * tail * float(rarity_mult)))


def uncapped_xp_to_next_level(level: int) -> int:
    """Monotonically growing XP requirement with no level ceiling."""
    lvl = max(1, int(level))
    return round(100 * (lvl**1.35))


class MutableWorldMap:
    """Static cities/geography paired with infinitely recyclable lairs and encampments."""

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)
        self.cities = list(STATIC_CITIES)
        self.geography = list(STATIC_GEOGRAPHY)
        self.nodes: dict[str, MutableLocation] = {}
        self._counter = 0

    def spawn_mutable_location(
        self,
        party_level: int,
        kind: str = "lair",
        quest_id: str | None = None,
    ) -> MutableLocation:
        self._counter += 1
        geo = self._rng.choice(self.geography)
        prefix = self._rng.choice(["Sunken", "Ironclad", "Veiled", "Howling", "Ember", "Cursed"])
        suffix = {"lair": "Lair", "encampment": "Encampment"}.get(kind, "Outpost")
        loc_id = f"mut_{self._counter}"
        danger = max(1, int(party_level) + self._rng.randint(-1, 3))
        loc = MutableLocation(
            location_id=loc_id,
            name=f"{prefix} {suffix}",
            geography=geo,
            kind=kind,
            danger_level=danger,
            quest_id=quest_id,
            active=True,
        )
        self.nodes[loc_id] = loc
        return loc

    def retire_finished_quest_locations(self, active_quest_ids: set[str]) -> int:
        """Remove mutable locations whose linked quest is no longer active."""
        to_remove = [
            loc_id
            for loc_id, loc in self.nodes.items()
            if loc.quest_id is not None and loc.quest_id not in active_quest_ids
        ]
        for loc_id in to_remove:
            del self.nodes[loc_id]
        return len(to_remove)
