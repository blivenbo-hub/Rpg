from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from rpg_core import Character, ClassName, Currency, PartySave, SaveManager
from rpg_equipment import STARTER_ITEMS
from rpg_persistence_migrations import migrate_save_container
from rpg_quests_offline import QuestBoardGenerator


@dataclass
class MemberCreationSpec:
    name: str
    race: str
    gender: str
    char_class: ClassName
    allocations: Dict[str, int]  # 20-point buy pool, max +8 so stat <= 18


def build_party(specs: List[MemberCreationSpec], auto_equip_starters: bool = True) -> PartySave:
    if len(specs) != 4:
        raise ValueError("A party must have exactly 4 members.")

    members: List[Character] = []
    for spec in specs:
        char = Character.create_with_point_buy(
            name=spec.name.strip(),
            race=spec.race.strip(),
            gender=spec.gender.strip(),
            char_class=spec.char_class,
            allocations=spec.allocations,
        )
        members.append(char)

    starter_inv = list(STARTER_ITEMS.values())
    if auto_equip_starters:
        for char in members:
            char.auto_equip(starter_inv)

    party = PartySave(
        party_id=PartySave.roster_key(members),
        members=members,
        wallet=Currency(silver=50),
        inventory=starter_inv,
        recipes=["healing_draught", "steel_longsword"],
    )
    QuestBoardGenerator().refresh_board(party)
    return party


def save_party_with_roster_policy(save_manager: SaveManager, party: PartySave) -> Tuple[str, str]:
    """Overwrites if the 4-member roster names match; otherwise appends as a new party."""
    existing_data = migrate_save_container(save_manager._load_all())
    key = PartySave.roster_key(party.members)
    action = "overwritten" if key in existing_data else "appended"
    save_manager.save_party(party)
    return key, action


def list_saved_parties_safe(save_manager: SaveManager) -> List[Tuple[str, List[str], int]]:
    data = migrate_save_container(save_manager._load_all())
    summaries: List[Tuple[str, List[str], int]] = []
    for key, blob in data.items():
        members = blob.get("members", [])
        names = [m["name"] for m in members]
        avg_lvl = round(sum(m.get("level", 0) for m in members) / max(1, len(members)))
        summaries.append((key, names, avg_lvl))
    return summaries

