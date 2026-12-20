from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from rpg_config import OFFLINE_MAX_SECONDS, OFFLINE_SECONDS_PER_TICK
from rpg_core import Character, CraftProfession, Item, PartySave
from rpg_equipment import CraftingRecipe, execute_crafting, craft_mage_artifact
from rpg_party_factory import MemberCreationSpec, build_party, list_saved_parties_safe, save_party_with_roster_policy
from rpg_progression import advance_crafting_progression, apply_character_xp
from rpg_quests_offline import OfflineAdventureEngine, OfflineReport, QuestBoardGenerator
from rpg_save_bridge import MigratingSaveManager
from rpg_telemetry_local import LocalTelemetry
from rpg_validators import validate_party

@dataclass
class GameEngine:
    save_path: str = "parties.dat"
    telemetry: LocalTelemetry = field(default_factory=LocalTelemetry)
    saves: MigratingSaveManager = field(init=False)
    quests: QuestBoardGenerator = field(init=False)
    offline: OfflineAdventureEngine = field(init=False)

    def __post_init__(self) -> None:
        self.saves = MigratingSaveManager(self.save_path)
        self.quests = QuestBoardGenerator()
        self.offline = OfflineAdventureEngine(OFFLINE_SECONDS_PER_TICK, OFFLINE_MAX_SECONDS)

    def list_parties(self):
        return list_saved_parties_safe(self.saves)

    def create_and_save_party(self, specs: List[MemberCreationSpec]) -> Tuple[PartySave, str]:
        party = build_party(specs)
        errs = validate_party(party)
        if errs:
            raise ValueError("; ".join(errs))
        key, action = save_party_with_roster_policy(self.saves, party)
        self.telemetry.log("save", f"{action} party {key}")
        return party, action

    def load_and_catch_up(self, roster_key: str, now_utc: Optional[float] = None) -> Tuple[PartySave, OfflineReport]:
        party = self.saves.load_party(roster_key)
        report = self.offline.simulate_offline(party, now_utc=now_utc)
        self.saves.save_party(party)
        self.telemetry.log("offline", f"ticks={report.ticks_simulated} xp={report.xp_gained}")
        return party, report

    def craft_and_progress(
        self, party: PartySave, crafter: Character, recipe: CraftingRecipe, stock: Dict[str, int]
    ) -> Tuple[bool, Optional[Item], str]:
        ok, item, xp, msg = execute_crafting(crafter, recipe, stock, party.recipes)
        events = advance_crafting_progression(crafter)
        if item is not None:
            party.inventory.append(item)
        extra = " | " + "; ".join(e.detail for e in events) if events else ""
        self.telemetry.log("craft", msg + extra)
        return ok, item, msg + extra

    def grant_xp_and_save(self, party: PartySave, xp_each: int) -> None:
        for m in party.members:
            apply_character_xp(m, xp_each)
        self.saves.save_party(party)
