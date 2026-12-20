from __future__ import annotations
from typing import List
from rpg_config import MAX_ACTIVE_QUESTS, PARTY_SIZE
from rpg_core import PartySave

def validate_party(party: PartySave) -> List[str]:
    errors: List[str] = []
    if len(party.members) != PARTY_SIZE:
        errors.append(f"Expected {PARTY_SIZE} members, got {len(party.members)}.")
    if len(party.active_quests) > MAX_ACTIVE_QUESTS:
        errors.append(f"Exceeded {MAX_ACTIVE_QUESTS} active quests.")
    for w in (party.wallet.silver, party.wallet.gold, party.wallet.platinum, party.wallet.gems):
        if w < 0:
            errors.append("Wallet contains negative currency.")
            break
    return errors
