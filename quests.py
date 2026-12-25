from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum

from economy import apply_faction_shift
from models import (
    CharClass,
    Party,
    Rarity,
    RuneType,
)

# ---------------------------------------------------------------------------
# Enumerations & Constants
# ---------------------------------------------------------------------------

class QuestType(Enum):
    FETCH = "Fetch"
    KILL_CLEAR = "Kill or Clear"
    PROTECTION = "Protection"
    DELIVERY = "Delivery"
    COLLECTION = "Collection and Gathering"
    INVESTIGATION = "Investigation and Mystery"
    EXPLORATION = "Exploration and Scouting"
    DIALOGUE = "Dialogue and Persuasion"
    PUZZLE = "Puzzle and Environmental"


# Quest Points required to permanently unlock each rarity on the Bounty Board
RARITY_UNLOCK_COST: dict[Rarity, int] = {
    Rarity.COMMON: 0,
    Rarity.UNCOMMON: 10,
    Rarity.RARE: 25,
    Rarity.EPIC: 50,
    Rarity.LEGENDARY: 100,
    Rarity.MYTHIC: 200,
}

# Reward/difficulty scaling multiplier per rarity
RARITY_QUEST_SCALE: dict[Rarity, float] = {
    Rarity.COMMON: 1.0,
    Rarity.UNCOMMON: 1.35,
    Rarity.RARE: 1.8,
    Rarity.EPIC: 2.4,
    Rarity.LEGENDARY: 3.2,
    Rarity.MYTHIC: 4.5,
}

MAX_ACTIVE_QUESTS = 5


# ---------------------------------------------------------------------------
# Quest Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class Quest:
    quest_id: str
    title: str
    quest_type: QuestType
    rarity: Rarity
    description: str
    difficulty_rating: int
    reward_silver: int
    reward_exp: int
    reward_quest_points: int
    unique_reward_item_name: str | None = None
    location: str = "Starter Village"

    # Faction hooks (/+ positive, /- negative)
    faction_id: str | None = None
    required_faction_level: int = 1
    faction_exp_delta: int = 0          # Positive = /+, Negative = /-

    # Main Quest Tree links
    is_main_quest: bool = False
    parent_quest_id: str | None = None
    next_quest_ids: list[str] = field(default_factory=list)
    class_focus: CharClass | None = None

    # State flags
    active: bool = False
    completed: bool = False
    puzzle_discount_applied: bool = False


@dataclass
class BountyBoard:
    available_quests: list[Quest] = field(default_factory=list)
    unlocked_rarities: set[Rarity] = field(default_factory=lambda: {Rarity.COMMON})
    active_quests: list[Quest] = field(default_factory=list)
    completed_quest_ids: set[str] = field(default_factory=set)

    def unlock_rarity(self, party: Party, target_rarity: Rarity) -> tuple[bool, str]:
        """Spend Quest Points to unlock a higher rarity tier on the Bounty Board."""
        if target_rarity in self.unlocked_rarities:
            return False, f"{target_rarity.label} quests are already unlocked."

        cost = RARITY_UNLOCK_COST[target_rarity]
        if party.quest_points < cost:
            return False, f"Need {cost} Quest Points (have {party.quest_points})."

        party.quest_points -= cost
        self.unlocked_rarities.add(target_rarity)
        return True, f"Unlocked {target_rarity.label} quests on the Bounty Board!"

    def visible_quests(self, party: Party) -> list[Quest]:
        """
        Return quests matching unlocked rarities, current location,
        and sufficient party faction level.
        """
        visible: list[Quest] = []
        for q in self.available_quests:
            if q.active or q.completed:
                continue
            if q.rarity not in self.unlocked_rarities:
                continue
            if q.location != party.location and not q.is_main_quest:
                continue
            if q.faction_id:
                standing = party.factions.get(q.faction_id)
                if not standing or standing.level < q.required_faction_level:
                    continue
            visible.append(q)
        return visible

    def accept_quest(self, party: Party, quest_id: str) -> tuple[bool, str]:
        """
        Accept a quest if under the max 5 active quest limit.
        If it is a Puzzle quest, checks if any party member currently has a
        Rare+ `Magical Square` rune equipped to lower its difficulty.
        """
        if len(self.active_quests) >= MAX_ACTIVE_QUESTS:
            return False, f"Bounty limit reached ({MAX_ACTIVE_QUESTS} active quests max)."

        quest = next((q for q in self.visible_quests(party) if q.quest_id == quest_id), None)
        if not quest:
            return False, "Quest is not available."

        if quest.quest_type == QuestType.PUZZLE and _party_has_magical_square(party):
            quest.difficulty_rating = max(1, round(quest.difficulty_rating * 0.75))
            quest.puzzle_discount_applied = True

        quest.active = True
        self.active_quests.append(quest)
        party.active_quest_ids.append(quest.quest_id)

        note = " (Magical Square rune reduced difficulty!)" if quest.puzzle_discount_applied else ""
        return True, f"Accepted: {quest.title}{note}"

    def complete_quest(self, party: Party, quest_id: str) -> tuple[bool, str]:
        """
        Complete an active quest, granting Quest Points, Silver, EXP,
        and applying /+ or /- faction shifts.
        Main quests exclusively affect The Crown faction.
        """
        quest = next((q for q in self.active_quests if q.quest_id == quest_id), None)
        if not quest:
            return False, "Quest is not currently active."

        quest.active = False
        quest.completed = True
        self.active_quests.remove(quest)
        self.completed_quest_ids.add(quest.quest_id)
        if quest.quest_id in party.active_quest_ids:
            party.active_quest_ids.remove(quest.quest_id)

        # Grant Quest Points & Currency
        party.quest_points += quest.reward_quest_points
        party.wallet.silver += quest.reward_silver

        # Split EXP evenly across party members
        if party.members:
            per_member_exp = max(1, quest.reward_exp // len(party.members))
            for member in party.members:
                member.char_track.gain_exp(per_member_exp)
                member.class_track.gain_exp(per_member_exp // 2)

        # Apply faction shifts
        if quest.is_main_quest:
            apply_faction_shift(party.factions, "the_crown", quest.faction_exp_delta or 50)
        elif quest.faction_id and quest.faction_exp_delta != 0:
            apply_faction_shift(party.factions, quest.faction_id, quest.faction_exp_delta)

        return (
            True,
            f"Completed '{quest.title}'! "
            f"+{quest.reward_quest_points} QP, +{quest.reward_silver} Silver, +{quest.reward_exp} XP.",
        )


# ---------------------------------------------------------------------------
# Helpers: Party Scaling & Rune Check
# ---------------------------------------------------------------------------

def party_total_power_level(party: Party) -> int:
    """Combined Character Level + Class Level across all party members."""
    if not party.members:
        return 2
    return sum(m.char_track.level + m.class_track.level for m in party.members)


def _party_has_magical_square(party: Party) -> bool:
    """Check if any member has a Rare+ Magical Square rune equipped."""
    rare_or_higher = {Rarity.RARE, Rarity.EPIC, Rarity.LEGENDARY, Rarity.MYTHIC}
    for member in party.members:
        for item in member.equipment.values():
            if item and item.rune_type == RuneType.MAGICAL_SQUARE and item.rarity in rare_or_higher:
                return True
    return False


# ---------------------------------------------------------------------------
# Random Quest Generator (Bounty Board)
# ---------------------------------------------------------------------------

def generate_bounty_quest(
    party: Party,
    rarity: Rarity,
    faction_id: str | None = None,
    required_faction_level: int = 1,
    faction_exp_delta: int = 20,
    rng: random.Random | None = None,
) -> Quest:
    """Generate a single random bounty quest scaled to party level & rarity."""
    r = rng or random
    qtype = r.choice(list(QuestType))
    power = party_total_power_level(party)
    scale = RARITY_QUEST_SCALE[rarity]

    difficulty = max(1, round(power * 0.5 * scale))
    reward_silver = round(power * 15 * scale)
    reward_exp = round(power * 40 * scale)
    reward_qp = max(2, round(5 * scale))

    quest_id = f"bounty_{qtype.name.lower()}_{r.randint(1000, 9999)}"
    title = f"{rarity.label} {qtype.value}: {party.location}"
    unique_item = f"{rarity.label} Bounty Relic ({qtype.name.title()})"

    return Quest(
        quest_id=quest_id,
        title=title,
        quest_type=qtype,
        rarity=rarity,
        description=f"Complete a {qtype.value.lower()} contract in {party.location}.",
        difficulty_rating=difficulty,
        reward_silver=reward_silver,
        reward_exp=reward_exp,
        reward_quest_points=reward_qp,
        unique_reward_item_name=unique_item,
        location=party.location,
        faction_id=faction_id,
        required_faction_level=required_faction_level,
        faction_exp_delta=faction_exp_delta,
    )


# ---------------------------------------------------------------------------
# Branching Main Quest Tree Generator (Class-Reactive, Crown-Linked)
# ---------------------------------------------------------------------------

CLASS_ARC_THEMES: dict[CharClass, tuple[str, QuestType]] = {
    CharClass.SOLDIER: ("Iron Vanguard Decree", QuestType.KILL_CLEAR),
    CharClass.ARCHER: ("Watchtower Horizon", QuestType.EXPLORATION),
    CharClass.BERSERKER: ("Shattered Warband", QuestType.KILL_CLEAR),
    CharClass.PRIEST: ("Sanctum of the Dying Flame", QuestType.PROTECTION),
    CharClass.MAGE: ("Fractured Leyline Cipher", QuestType.PUZZLE),
    CharClass.ASSASSIN: ("Whisper in the Court", QuestType.INVESTIGATION),
    CharClass.THIEF: ("The Vault of Stolen Seals", QuestType.FETCH),
    CharClass.SHAMAN: ("Echoes of the Elder Spirits", QuestType.COLLECTION),
    CharClass.ALCHEMIST: ("Elixir of the Fallen Crown", QuestType.DELIVERY),
}


def generate_main_quest_tree(
    party: Party,
    depth: int = 3,
    rng: random.Random | None = None,
) -> list[Quest]:
    """
    Generate a linked, branching Main Quest Tree reacting to the classes
    in the party. Each node links forward via `next_quest_ids` and back via
    `parent_quest_id`, and exclusively shifts The Crown faction.
    """
    r = rng or random
    party_classes = list({m.char_class for m in party.members}) or [CharClass.SOLDIER]
    power = party_total_power_level(party)
    tree: list[Quest] = []

    # Root quest
    root_class = r.choice(party_classes)
    root_title, root_type = CLASS_ARC_THEMES[root_class]
    root = Quest(
        quest_id="main_0_root",
        title=f"Crown Mandate: {root_title}",
        quest_type=root_type,
        rarity=Rarity.UNCOMMON,
        description=f"The Crown summons your party for a mission suited to a {root_class.value}.",
        difficulty_rating=max(2, round(power * 0.6)),
        reward_silver=round(power * 25),
        reward_exp=round(power * 60),
        reward_quest_points=10,
        unique_reward_item_name=f"Seal of the {root_class.value}",
        location=party.location,
        faction_id="the_crown",
        faction_exp_delta=40,
        is_main_quest=True,
        class_focus=root_class,
    )
    tree.append(root)

    current_layer = [root]
    rarities_by_depth = [Rarity.UNCOMMON, Rarity.RARE, Rarity.EPIC, Rarity.LEGENDARY, Rarity.MYTHIC]

    for step in range(1, depth):
        next_layer: list[Quest] = []
        tier_rarity = rarities_by_depth[min(step, len(rarities_by_depth) - 1)]
        scale = RARITY_QUEST_SCALE[tier_rarity]

        for parent in current_layer:
            # Branch into up to 2 class-reactive follow-ups per parent
            branch_classes = r.sample(party_classes, k=min(2, len(party_classes)))
            for idx, b_class in enumerate(branch_classes):
                theme_title, theme_type = CLASS_ARC_THEMES[b_class]
                qid = f"main_{step}_{parent.quest_id.split('_')[-1]}_{idx}"
                node = Quest(
                    quest_id=qid,
                    title=f"Chapter {step + 1}: {theme_title}",
                    quest_type=theme_type,
                    rarity=tier_rarity,
                    description=f"Continues from '{parent.title}' — tailored for a {b_class.value}.",
                    difficulty_rating=max(3, round(power * 0.7 * scale)),
                    reward_silver=round(power * 30 * scale),
                    reward_exp=round(power * 75 * scale),
                    reward_quest_points=round(12 * scale),
                    unique_reward_item_name=f"Crown Relic of {b_class.value}",
                    location=party.location,
                    faction_id="the_crown",
                    faction_exp_delta=50 * (step + 1),
                    is_main_quest=True,
                    parent_quest_id=parent.quest_id,
                    class_focus=b_class,
                )
                parent.next_quest_ids.append(node.quest_id)
                next_layer.append(node)
                tree.append(node)

        current_layer = next_layer

    return tree
