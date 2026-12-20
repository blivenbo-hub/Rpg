from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from rpg_core import (
    Character,
    ClassName,
    Currency,
    EquipSlot,
    Item,
    PartySave,
    Quest,
    QuestType,
    Rarity,
    resolve_weapon_attack,
    roll_reward_rarity,
)


ENEMY_ROSTER: Dict[str, List[str]] = {
    "Undead": ["Zombie", "Skeleton", "Lich", "Vampire"],
    "Humanoid": ["Human", "Elf", "Dwarf", "Gnoll"],
    "Monster": ["Wyvern", "Basilisk", "Manticore"],
    "Horror": ["Gibbering Maw", "Void Stalker", "Nightmare Shade"],
    "Lycanthrope": ["Werewolf", "Wereboar", "Wererat"],
    "Goblin": ["Goblin Cutthroat", "Goblin Shaman", "Goblin Brute"],
    "Orc": ["Orc Raider", "Orc Ironclad", "Orc Warchief"],
    "Demon": ["Impling", "Hellfiend", "Pit Bruiser"],
    "Devil": ["Bone Devil", "Chain Devil", "Contract Arbiter"],
    "Angel": ["Vigil Warden", "Solar Sentinel", "Seraphic Judge"],
    "Elemental": ["Cinder Elemental", "Gale Elemental", "Stone Elemental"],
}

ENEMY_ARCHETYPES = ["Striker", "Defender", "Magic User", "Ranged Weapons User"]

MAP_NODES = [
    "Starting Town",
    "Whispering Woods",
    "Sunken Causeway",
    "Cinder Crags",
    "Ashen Reliquary",
    "Obsidian Spire",
]


@dataclass
class ExtendedQuest(Quest):
    reward_silver: int = 20
    reward_xp: int = 100
    target_enemy: Optional[str] = None
    target_archetype: Optional[str] = None
    puzzle_prompt: Optional[str] = None
    search_clues_needed: int = 3
    search_clues_found: int = 0
    interpersonal_npc: Optional[str] = None
    interpersonal_rounds_left: int = 0
    flag_key: Optional[str] = None


@dataclass
class OfflineReport:
    elapsed_seconds: float
    ticks_simulated: int
    encounters_fought: int
    victories: int
    xp_gained: int
    silver_gained: int
    new_locations: List[str]
    loot_dropped: List[Item]
    legendary_quests_found: List[ExtendedQuest]
    notes: List[str] = field(default_factory=list)


def xp_for_next_level(level: int) -> int:
    """Escalating XP curve starting from level 0 -> 1 tutorial/first step."""
    if level <= 0:
        return 100
    return int(250 * (level ** 1.35))


def party_average_level(party: PartySave) -> int:
    if not party.members:
        return 0
    return round(sum(m.level for m in party.members) / len(party.members))


def party_stat_sum(party: PartySave, stat: str) -> int:
    return sum(m.effective_stat(stat) for m in party.members)


class QuestBoardGenerator:
    """Generates 3 quests per board refresh with rarity-based level scaling."""

    RARITY_LEVEL_OFFSET = {
        Rarity.COMMON: 0,
        Rarity.UNCOMMON: 0,
        Rarity.RARE: 1,
        Rarity.LEGENDARY: 2,
    }

    RARITY_WEIGHTS = {
        Rarity.COMMON: 0.45,
        Rarity.UNCOMMON: 0.30,
        Rarity.RARE: 0.18,
        Rarity.LEGENDARY: 0.07,
    }

    def __init__(self, rng: Optional[random.Random] = None):
        self.rng = rng or random.Random()

    def _roll_board_rarity(self, allow_legendary: bool = True) -> Rarity:
        pool = [
            (r, w)
            for r, w in self.RARITY_WEIGHTS.items()
            if allow_legendary or r != Rarity.LEGENDARY
        ]
        total = sum(w for _, w in pool)
        pick = self.rng.random() * total
        acc = 0.0
        for rarity, weight in pool:
            acc += weight
            if pick <= acc:
                return rarity
        return Rarity.COMMON

    def build_quest(
        self,
        party: PartySave,
        rarity: Optional[Rarity] = None,
        qtype: Optional[QuestType] = None,
    ) -> ExtendedQuest:
        base_lvl = party_average_level(party)
        r = rarity or self._roll_board_rarity(allow_legendary=True)
        req_lvl = max(1, base_lvl + self.RARITY_LEVEL_OFFSET[r])
        qt = qtype or self.rng.choice(list(QuestType))

        mult = {
            Rarity.COMMON: 1.0,
            Rarity.UNCOMMON: 1.5,
            Rarity.RARE: 2.5,
            Rarity.LEGENDARY: 4.5,
        }[r]

        qid = f"Q-{self.rng.randint(10000, 99999)}"
        reward_silver = int(30 * req_lvl * mult)
        reward_xp = int(150 * req_lvl * mult)

        if qt == QuestType.PUZZLE:
            int_sum = party_stat_sum(party, "intelligence")
            variant = self.rng.choice(["maze", "logic", "sequence", "lore"])
            difficulty = max(1, int(req_lvl * 2 * mult) - (int_sum // 12))
            prompt = f"[{variant.upper()}] Difficulty {difficulty}: Solve the ancient ward."
            return ExtendedQuest(
                quest_id=qid,
                title=f"{r.value} Ward: {variant.title()}",
                quest_type=qt,
                rarity=r,
                required_level=req_lvl,
                reward_silver=reward_silver,
                reward_xp=reward_xp,
                puzzle_prompt=prompt,
            )

        if qt == QuestType.SEARCH:
            wis_sum = party_stat_sum(party, "wisdom")
            clues = max(2, 4 - (wis_sum // 25))
            return ExtendedQuest(
                quest_id=qid,
                title=f"{r.value} Scavenger Hunt",
                quest_type=qt,
                rarity=r,
                required_level=req_lvl,
                reward_silver=reward_silver,
                reward_xp=reward_xp,
                search_clues_needed=clues,
            )

        if qt == QuestType.INTERPERSONAL:
            cha_sum = party_stat_sum(party, "charisma")
            rounds = max(3, 3 + (cha_sum // 12))
            npc = self.rng.choice(["Archivist Vael", "Harbor Broker", "Magistrate Orin", "Shrine Keeper"])
            return ExtendedQuest(
                quest_id=qid,
                title=f"{r.value} Inquiry: {npc}",
                quest_type=qt,
                rarity=r,
                required_level=req_lvl,
                reward_silver=reward_silver,
                reward_xp=reward_xp,
                interpersonal_npc=npc,
                interpersonal_rounds_left=rounds,
                flag_key=f"FLAG_{qid}",
            )

        family = self.rng.choice(list(ENEMY_ROSTER.keys()))
        enemy = self.rng.choice(ENEMY_ROSTER[family])
        archetype = self.rng.choice(ENEMY_ARCHETYPES)
        return ExtendedQuest(
            quest_id=qid,
            title=f"Hunt {enemy} ({family})",
            quest_type=qt,
            rarity=r,
            required_level=req_lvl,
            reward_silver=reward_silver,
            reward_xp=reward_xp,
            target_enemy=enemy,
            target_archetype=archetype,
        )

    def refresh_board(self, party: PartySave) -> List[ExtendedQuest]:
        board = [self.build_quest(party) for _ in range(3)]
        party.quest_board = board  # type: ignore[assignment]
        return board

    def accept_quest(self, party: PartySave, quest_id: str) -> Tuple[bool, str]:
        if len(party.active_quests) >= 2:
            return False, "Party already has 2 active quests. Abandon one first."
        match = next((q for q in party.quest_board if q.quest_id == quest_id), None)
        if not match:
            return False, "Quest not found on current board."
        party.active_quests.append(match)
        # Board resets after a quest is selected
        self.refresh_board(party)
        return True, f"Accepted '{match.title}' and reset quest board."

    def abandon_quest(self, party: PartySave, quest_id: str) -> bool:
        before = len(party.active_quests)
        party.active_quests = [q for q in party.active_quests if q.quest_id != quest_id]
        return len(party.active_quests) < before

    def turn_in_quest(self, party: PartySave, quest_id: str) -> Tuple[bool, str]:
        quest = next((q for q in party.active_quests if q.quest_id == quest_id), None)  # type: ignore[assignment]
        if not quest or not quest.flag_found:
            return False, "Quest objective/flag not completed yet."
        quest.completed = True
        party.active_quests = [q for q in party.active_quests if q.quest_id != quest_id]
        silver_gain = getattr(quest, "reward_silver", 25)
        xp_gain = getattr(quest, "reward_xp", 100)
        party.wallet.silver += silver_gain
        for m in party.members:
            m.xp += xp_gain // max(1, len(party.members))
        return True, f"Turned in '{quest.title}': +{silver_gain} silver, split {xp_gain} XP."


class OfflineAdventureEngine:
    """Simulates adventuring ticks while offline using auto-play rules."""

    def __init__(
        self,
        seconds_per_tick: int = 300,
        max_offline_seconds: int = 86400,
        rng: Optional[random.Random] = None,
    ):
        self.seconds_per_tick = seconds_per_tick
        self.max_offline_seconds = max_offline_seconds
        self.rng = rng or random.Random()

    def _roll_loot_item(self, party_lvl: int, item_shift: float) -> Item:
        rarity = roll_reward_rarity(party_lvl, item_shift=item_shift, rng=self.rng)
        tier_bonus = {
            Rarity.COMMON: 1,
            Rarity.UNCOMMON: 2,
            Rarity.RARE: 3,
            Rarity.EPIC: 4,
            Rarity.LEGENDARY: 5,
        }[rarity]
        slot = self.rng.choice([
            EquipSlot.WEAPON,
            EquipSlot.ARMOR,
            EquipSlot.SHIELD,
            EquipSlot.BOOTS,
            EquipSlot.RING_1,
            EquipSlot.AMULET,
        ])
        return Item(
            name=f"{rarity.value} {slot.value.replace('_', ' ').title()}",
            slot=slot,
            rarity=rarity,
            attack_bonus=tier_bonus if slot == EquipSlot.WEAPON else 0,
            damage_bonus=tier_bonus if slot == EquipSlot.WEAPON else 0,
            ac_bonus=tier_bonus if slot in (EquipSlot.ARMOR, EquipSlot.SHIELD) else 0,
            rarity_cap_shift=0.02 if rarity == Rarity.LEGENDARY else 0.0,
        )

    def _party_rarity_shift(self, party: PartySave) -> float:
        shifts = []
        for m in party.members:
            for item in m.equipment.values():
                if item and item.rarity == Rarity.LEGENDARY:
                    shifts.append(item.rarity_cap_shift)
        return max(-0.02, min(0.02, sum(shifts)))

    def simulate_offline(self, party: PartySave, now_utc: Optional[float] = None) -> OfflineReport:
        now = now_utc if now_utc is not None else time.time()
        raw_elapsed = max(0.0, now - party.last_saved_utc)
        elapsed = min(raw_elapsed, float(self.max_offline_seconds))
        ticks = int(elapsed // self.seconds_per_tick)

        report = OfflineReport(
            elapsed_seconds=elapsed,
            ticks_simulated=ticks,
            encounters_fought=0,
            victories=0,
            xp_gained=0,
            silver_gained=0,
            new_locations=[],
            loot_dropped=[],
            legendary_quests_found=[],
        )
        if ticks == 0 or not party.members:
            party.last_saved_utc = now
            return report

        quest_gen = QuestBoardGenerator(self.rng)
        rarity_shift = self._party_rarity_shift(party)
        party_lvl = party_average_level(party)

        for _ in range(ticks):
            # 1. Map exploration
            unexplored = [n for n in MAP_NODES if n not in party.explored_nodes]
            if unexplored and self.rng.random() < 0.18:
                node = self.rng.choice(unexplored)
                party.explored_nodes.append(node)
                report.new_locations.append(node)

            # 2. Random encounter using auto-play rules
            family = self.rng.choice(list(ENEMY_ROSTER.keys()))
            enemy_hp = max(25, 30 + party_lvl * 12)
            enemy_ac = 10 + party_lvl
            enemy_dex = max(1, party_lvl // 2)
            report.encounters_fought += 1

            dmg_mult = 1.0
            for member in party.members:
                rule = member.auto_play_rule
                if rule == "aggressive":
                    dmg_mult = 1.2
                elif rule == "defensive":
                    dmg_mult = 0.85
                elif rule == "support" and member.hp < member.max_hp * 0.6:
                    member.hp = min(member.max_hp, member.hp + max(5, member.max_hp // 4))

                hit, dmg, _ = resolve_weapon_attack(
                    member,
                    target_ac=enemy_ac,
                    target_dex=enemy_dex,
                    weapon_bonus_dmg=int(party_lvl * 0.5),
                    rng=self.rng,
                )
                if hit:
                    enemy_hp -= int(dmg * dmg_mult)

            if enemy_hp <= 0:
                report.victories += 1
                xp_tick = 20 + party_lvl * 8
                silver_tick = 5 + party_lvl * 3
                report.xp_gained += xp_tick
                report.silver_gained += silver_tick
                party.wallet.silver += silver_tick

                for m in party.members:
                    m.xp += xp_tick // max(1, len(party.members))
                    while m.xp >= xp_for_next_level(m.level):
                        m.xp -= xp_for_next_level(m.level)
                        m.level += 1
                        m.max_hp += 6
                        m.hp = m.max_hp

                if self.rng.random() < 0.25:
                    item = self._roll_loot_item(party_lvl, rarity_shift)
                    party.inventory.append(item)
                    report.loot_dropped.append(item)

                # Legendary quests are discovered while adventuring
                if self.rng.random() < 0.03:
                    lq = quest_gen.build_quest(party, rarity=Rarity.LEGENDARY)
                    party.quest_board.append(lq)  # type: ignore[arg-type]
                    report.legendary_quests_found.append(lq)
            else:
                # Minor retreat damage so parties don't wipe silently in the background
                for m in party.members:
                    m.hp = max(1, m.hp - max(1, 2 + party_lvl))

        party.last_saved_utc = now
        return report

