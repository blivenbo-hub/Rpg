from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from rpg_core import PartySave
from rpg_quests_offline import ExtendedQuest, party_stat_sum


@dataclass
class PuzzleSession:
    quest_id: str
    variant: str  # "maze", "logic", "sequence", "trivia"
    prompt: str
    expected_sequence: List[str]
    attempts_remaining: int
    solved: bool = False
    progress: List[str] = field(default_factory=list)

    def submit_step(self, action: str) -> Tuple[bool, str]:
        if self.solved:
            return True, "Puzzle already solved."
        if self.attempts_remaining <= 0:
            return False, "No puzzle attempts remaining."

        self.progress.append(action.strip().lower())
        expected = [x.strip().lower() for x in self.expected_sequence]
        idx = len(self.progress) - 1

        if idx >= len(expected) or self.progress[idx] != expected[idx]:
            self.attempts_remaining -= 1
            self.progress.clear()
            return False, f"Incorrect step. Attempts left: {self.attempts_remaining}."

        if len(self.progress) == len(expected):
            self.solved = True
            return True, "Puzzle solved! Ward unlocked."
        return True, f"Step {len(self.progress)}/{len(expected)} accepted."


@dataclass
class SearchSession:
    quest_id: str
    clues_required: int
    clues_found: int = 0
    chest_opened: bool = False
    found_item_label: Optional[str] = None

    def investigate_clue(self, rng: Optional[random.Random] = None) -> Tuple[bool, str]:
        rng = rng or random.Random()
        if self.chest_opened:
            return True, "Quest item already recovered."
        if self.clues_found >= self.clues_required:
            return True, "All clues gathered; open the cache."

        # Wisdom lowers search friction via higher discovery odds
        if rng.random() < 0.85:
            self.clues_found += 1
            return True, f"Found clue {self.clues_found}/{self.clues_required}."
        return False, "Tracks went cold; re-check the terrain."

    def claim_quest_item(self, label: str = "Sealed Relic") -> Tuple[bool, str]:
        if self.clues_found < self.clues_required:
            return False, f"Need {self.clues_required - self.clues_found} more clue(s) first."
        self.chest_opened = True
        self.found_item_label = label
        return True, f"Recovered {label}."


@dataclass
class DialogueOption:
    option_id: str
    label: str
    reveals_flag: Optional[str] = None
    trust_delta: int = 0
    ends_conversation: bool = False


@dataclass
class InterpersonalSession:
    quest_id: str
    npc_name: str
    rounds_remaining: int
    target_flag: str
    available_flags: List[str] = field(default_factory=list)
    trust: int = 0
    discovered_flag: Optional[str] = None

    def speak(self, option: DialogueOption) -> Tuple[bool, str]:
        if self.discovered_flag is not None:
            return True, f"Already obtained flag {self.discovered_flag}."
        if self.rounds_remaining <= 0:
            return False, f"{self.npc_name} ended the conversation."

        self.rounds_remaining -= 1
        self.trust += option.trust_delta

        if option.reveals_flag:
            self.discovered_flag = option.reveals_flag
            if option.reveals_flag not in self.available_flags:
                self.available_flags.append(option.reveals_flag)
            return True, f"{self.npc_name} revealed {option.reveals_flag}."

        if option.ends_conversation:
            self.rounds_remaining = 0
            return False, f"{self.npc_name} closed the discussion."
        return True, f"Round spent ({self.rounds_remaining} left, trust {self.trust})."


def start_puzzle_session(party: PartySave, quest: ExtendedQuest) -> PuzzleSession:
    int_sum = party_stat_sum(party, "intelligence")
    base_attempts = 3 + (int_sum // 18)
    variant = "sequence"
    expected = ["north", "east", "south"]
    if quest.puzzle_prompt:
        lower = quest.puzzle_prompt.lower()
        if "[maze]" in lower:
            variant = "maze"
            expected = ["left", "left", "right"]
        elif "[logic]" in lower:
            variant = "logic"
            expected = ["balance", "invert"]
        elif "[lore]" in lower:
            variant = "trivia"
            expected = ["true"]
    return PuzzleSession(
        quest_id=quest.quest_id,
        variant=variant,
        prompt=quest.puzzle_prompt or "Complete the ward.",
        expected_sequence=expected,
        attempts_remaining=max(2, base_attempts),
    )


def start_search_session(party: PartySave, quest: ExtendedQuest) -> SearchSession:
    wis_sum = party_stat_sum(party, "wisdom")
    clues = max(2, quest.search_clues_needed - (wis_sum // 35))
    return SearchSession(quest_id=quest.quest_id, clues_required=clues)


def start_interpersonal_session(party: PartySave, quest: ExtendedQuest) -> InterpersonalSession:
    cha_sum = party_stat_sum(party, "charisma")
    bonus_rounds = cha_sum // 14
    rounds = max(3, (quest.interpersonal_rounds_left or 3) + bonus_rounds)
    flag = quest.flag_key or f"FLAG_{quest.quest_id}"
    return InterpersonalSession(
        quest_id=quest.quest_id,
        npc_name=quest.interpersonal_npc or "Town Contact",
        rounds_remaining=rounds,
        target_flag=flag,
    )


def bind_session_to_quest(
    quest: ExtendedQuest,
    discovered_flag: Optional[str] = None,
    completed_objective: bool = False,
) -> Dict[str, Optional[str]]:
    """Syncs flow state back to ExtendedQuest so board turn-in stays dropdown-driven."""
    if discovered_flag and discovered_flag == quest.flag_key:
        quest.flag_found = True
    elif completed_objective:
        quest.flag_found = True
    return {"flag_key": quest.flag_key, "flag_found": "true" if quest.flag_found else "false"}

