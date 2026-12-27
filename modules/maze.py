"""Endless local maze exploration module with fixed chest nodes and danger-scaled encounters."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from modules import ModuleSessionResult, record_module_exp_isolated

DIRECTIONS: tuple[str, ...] = ("left", "right", "straight")
CHEST_TIERS: tuple[str, ...] = ("COMMON", "UNCOMMON", "RARE", "EPIC")


@dataclass
class MazeStepOutcome:
    direction: str
    steps_taken: int
    steps_since_encounter: int
    encounter_threshold: int
    encounter_triggered: bool = False
    chest_found: dict[str, object] | None = None
    module_exp_gained: int = 0
    dead_end_hint: bool = False


@dataclass
class MazeExplorationSession:
    """Headless maze loop for Flet RPG integration (no step-exit cap)."""

    area_name: str = "Local Wilds"
    danger_level: int = 1
    seed: int | None = None
    steps_taken: int = 0
    steps_since_encounter: int = 0
    chest_nodes: dict[int, str] = field(default_factory=dict)
    claimed_chests: set[int] = field(default_factory=set)
    module_exp_earned: int = 0
    encounters_spawned: int = 0
    _rng: random.Random = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        if not self.chest_nodes:
            self.spawn_loot_nodes()

    def encounter_threshold(self) -> int:
        """Higher-danger areas trigger random encounters in fewer steps."""
        danger = max(1, int(self.danger_level))
        return max(2, 10 - min(7, danger - 1))

    def spawn_loot_nodes(self, count: int = 3) -> dict[int, str]:
        """Spawn fixed chest locations (including dead-end branches) on maze generation."""
        base = max(3, int(count))
        nodes: dict[int, str] = {}
        for idx in range(base):
            step_pos = (idx + 1) * 4 + self._rng.randint(0, 2)
            tier_idx = min(len(CHEST_TIERS) - 1, (self.danger_level - 1) // 3 + (idx // 2))
            nodes[step_pos] = CHEST_TIERS[tier_idx]
        self.chest_nodes = nodes
        self.claimed_chests.clear()
        return dict(self.chest_nodes)

    def step(self, direction: str, module_ledger: dict[str, int] | None = None) -> MazeStepOutcome:
        """Advance one step in an endless local maze; never terminates on step count."""
        choice = direction.lower().strip()
        if choice not in DIRECTIONS:
            choice = "straight"

        self.steps_taken += 1
        self.steps_since_encounter += 1

        # Dead-end branches occur periodically and always reward a chest if uncollected.
        is_dead_end = (self.steps_taken % 5 == 0) and (choice != "straight")
        chest_found: dict[str, object] | None = None
        if self.steps_taken in self.chest_nodes and self.steps_taken not in self.claimed_chests:
            tier = self.chest_nodes[self.steps_taken]
            self.claimed_chests.add(self.steps_taken)
            chest_found = {"node": self.steps_taken, "tier": tier, "dead_end": is_dead_end}
        elif is_dead_end:
            node_key = -self.steps_taken
            if node_key not in self.claimed_chests:
                self.claimed_chests.add(node_key)
                chest_found = {"node": self.steps_taken, "tier": "UNCOMMON", "dead_end": True}

        threshold = self.encounter_threshold()
        encounter_triggered = False
        if self.steps_since_encounter >= threshold:
            encounter_triggered = True
            self.steps_since_encounter = 0
            self.encounters_spawned += 1

        exp_gain = 5 + max(0, self.danger_level - 1) * 2 + (15 if chest_found else 0)
        self.module_exp_earned += exp_gain
        if isinstance(module_ledger, dict):
            record_module_exp_isolated(module_ledger, "maze", exp_gain)

        return MazeStepOutcome(
            direction=choice,
            steps_taken=self.steps_taken,
            steps_since_encounter=self.steps_since_encounter,
            encounter_threshold=threshold,
            encounter_triggered=encounter_triggered,
            chest_found=chest_found,
            module_exp_gained=exp_gain,
            dead_end_hint=is_dead_end,
        )

    def to_session_result(self, silver_reward: int = 0) -> ModuleSessionResult:
        return ModuleSessionResult(
            module_name="maze",
            module_exp=self.module_exp_earned,
            rpg_silver=max(0, int(silver_reward)),
            rpg_gold=0,
            reward_tier="RARE" if len(self.claimed_chests) >= 2 else "COMMON",
            completed=True,
        )


left = 0
right = 0
straight = 0
path: list[str] = []
moves = 0


def gen() -> None:
    global left, right, straight, path, moves
    left = random.randint(7, 20)
    right = random.randint(7, 20)
    straight = random.randint(7, 20)
    total = left + right + straight
    path = [random.choice(list(DIRECTIONS)) for _ in range(total)]
    moves = total + 10


def play_maze() -> None:
    global left, right, straight, moves
    gen()
    while moves > 0:
        go = input(
            "Which way do you want to go?\n"
            "  1. Left\n"
            "  2. Right\n"
            "  3. Straight\n"
            "Please input the number of your choice: "
        ).strip()

        if go == "1":
            choice = "left"
        elif go == "2":
            choice = "right"
        elif go == "3":
            choice = "straight"
        else:
            print("Please input the number of your selection: either 1, 2, or 3.\n")
            continue

        if not path:
            break

        if path[0] == choice:
            path.pop(0)
            if choice == "left":
                left -= 1
            elif choice == "right":
                right -= 1
            else:
                straight -= 1
            moves -= 1
            print(f"Good choice! {len(path)} steps remaining, {moves} moves left.\n")
        else:
            moves -= 1
            print(f"Dead end! {moves} moves left.\n")

        if not path:
            print(f"Congratulations! You got out of the maze with {moves} moves left.")
            replay = input("Play again? (y/n): ").lower().strip()
            if replay in ("y", "yes"):
                gen()
            else:
                return

    if path:
        print("You are lost in the maze and have failed.")


if __name__ == "__main__":
    play_maze()
