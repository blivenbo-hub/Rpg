from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from rpg_combat import CombatEngine, CombatantState, EnemyCombatant
from rpg_core import PartySave


@dataclass
class TutorialState:
    step_index: int = 0
    can_skip: bool = False
    completed: bool = False
    log: List[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.log is None:
            self.log = []


TUTORIAL_STEPS = [
    "Verify 4 party members and 20-point stat buy.",
    "Equip starter gear with Archetype Auto-Equip.",
    "Win the training skirmish against a Straw Construct.",
    "Claim Level 1 and unlock the Quest Board.",
]


def init_tutorial(party: PartySave, skip_if_unlocked: bool = False) -> Tuple[TutorialState, str]:
    can_skip = bool(party.tutorial_completed)
    if skip_if_unlocked and can_skip:
        for member in party.members:
            if member.level < 1:
                member.level = 1
                member.max_hp = max(member.max_hp, 36)
                member.hp = member.max_hp
        return TutorialState(step_index=len(TUTORIAL_STEPS), can_skip=True, completed=True), (
            "Skipped tutorial; party starts at Level 1."
        )
    return TutorialState(step_index=0, can_skip=can_skip, completed=False), TUTORIAL_STEPS[0]


def advance_tutorial_encounter(party: PartySave, state: TutorialState) -> Tuple[bool, str]:
    if state.completed:
        return True, "Tutorial already completed."

    combat = CombatEngine()
    states = [CombatantState(character=m) for m in party.members]
    dummy = EnemyCombatant(name="Straw Construct", archetype="Defender", hp=24, ac=9, dex=1, damage_bonus=1)

    rounds = 0
    while dummy.hp > 0 and rounds < 5:
        rounds += 1
        for s in states:
            if dummy.hp <= 0:
                break
            _, _, msg = combat.resolve_party_weapon_attack(s, dummy)
            state.log.append(msg)
        if dummy.hp > 0:
            state.log.extend(combat.resolve_enemy_turn(dummy, states))

    for member in party.members:
        member.level = max(1, member.level + 1)
        member.max_hp += 6
        member.hp = member.max_hp

    party.tutorial_completed = True
    state.completed = True
    state.can_skip = True
    state.step_index = len(TUTORIAL_STEPS)
    return True, "Tutorial complete! Party is now Level 1; skip option is now unlocked."

