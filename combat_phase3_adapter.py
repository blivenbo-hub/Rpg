"""Phase 3 combat kits, targeting, summon caps, and offline catch-up helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from architecture_bridge import should_run_offline_catchup


@dataclass
class SummonState:
    active_golem: str | None = None
    spirit_guardians: list[str] = field(default_factory=list)
    max_guardians: int = 3

    def set_golem(self, golem_name: str) -> str:
        """Alchemist may only have one active Golem at a time."""
        self.active_golem = golem_name
        return self.active_golem

    def add_spirit_guardian(self, guardian_name: str) -> list[str]:
        """Shaman may have up to 3 active Spirit Guardians at a time."""
        if guardian_name not in self.spirit_guardians:
            if len(self.spirit_guardians) >= self.max_guardians:
                self.spirit_guardians.pop(0)
            self.spirit_guardians.append(guardian_name)
        return list(self.spirit_guardians)


@dataclass
class CombatLoadout:
    selected_spells: list[str] = field(default_factory=list)
    aura: str | None = None
    basic_attack: str = "Strike"
    ultimate_ability: str | None = None


STARTING_CLASS_KITS: dict[str, CombatLoadout] = {
    "ALCHEMIST": CombatLoadout(
        selected_spells=["Golem Slam", "Caustic Vial"],
        aura="Golem Aura",
        basic_attack="Golem Attack",
        ultimate_ability="Colossus Synthesis",
    ),
    "SHAMAN": CombatLoadout(
        selected_spells=["Spirit Guide Bolt", "Ancestral Mend"],
        aura="Spirit Guide Aura",
        basic_attack="Spirit Guide Attack",
        ultimate_ability="Triad of the Ancients",
    ),
    "PRIEST": CombatLoadout(
        selected_spells=["Sanctuary Pulse", "Smite"],
        aura="Dawn Ward",
        basic_attack="Consecrated Strike",
        ultimate_ability="Hymn of Dawn",
    ),
    "SOLDIER": CombatLoadout(
        selected_spells=["Cleaving Arc"],
        aura="Vanguard Stance",
        basic_attack="Weapon Strike",
        ultimate_ability="Earthshaker Vanguard",
    ),
}

BRANCH_ULTIMATES: dict[tuple[str, str], str] = {
    ("ALCHEMIST", "CONSTRUCT"): "Colossus Synthesis",
    ("ALCHEMIST", "VENOM"): "Apothecary Cataclysm",
    ("SHAMAN", "SPIRITS"): "Triad of the Ancients",
    ("SHAMAN", "TOTEMS"): "Stormcaller Totem",
    ("PRIEST", "MEND"): "Hymn of Dawn",
    ("PRIEST", "WRATH"): "Judgment Pillar",
    ("SOLDIER", "IRON"): "Earthshaker Vanguard",
    ("SOLDIER", "BLADE"): "Tempest Execution",
}


def build_starting_loadout(char_class: str | None) -> CombatLoadout:
    key = (char_class or "").upper()
    base = STARTING_CLASS_KITS.get(key)
    if base is None:
        return CombatLoadout(selected_spells=["Arcane Bolt"], aura="Focus", basic_attack="Strike")
    return CombatLoadout(
        selected_spells=list(base.selected_spells),
        aura=base.aura,
        basic_attack=base.basic_attack,
        ultimate_ability=base.ultimate_ability,
    )


def resolve_targets(enemies: list[Any], target_mode: str, target_index: int = 0) -> list[Any]:
    """Support single-enemy targeting or 'all' AoE targeting across alive enemies."""
    alive = [e for e in enemies if getattr(e, "hp", getattr(e, "current_hp", 1)) > 0]
    if not alive:
        return []
    if target_mode.lower() in ("all", "aoe"):
        return alive
    idx = max(0, min(len(alive) - 1, int(target_index)))
    return [alive[idx]]


def promote_frontline_on_kill(enemies: list[Any], loot_callback: Any = None) -> list[Any]:
    """Drop loot on defeated frontline foes and promote the next alive enemy to index 0."""
    remaining: list[Any] = []
    defeated_count = 0
    for enemy in enemies:
        hp = getattr(enemy, "hp", getattr(enemy, "current_hp", 0))
        if hp <= 0:
            defeated_count += 1
        else:
            remaining.append(enemy)
    if defeated_count and callable(loot_callback):
        loot_callback(defeated_count)
    return remaining


def can_use_in_combat_action(action_name: str) -> bool:
    """Disallow Rest/Heal camp buttons during active combat."""
    return action_name.strip().lower() not in {"rest", "camp_heal", "rest/heal"}


def apply_party_heal(party_members: list[Any], amount: int, targets: str = "all") -> int:
    """Priest/Shaman in-combat heal for some or all party members."""
    heal_amt = max(0, int(amount))
    if not party_members or heal_amt == 0:
        return 0
    recipients = party_members if targets == "all" else party_members[:2]
    healed_total = 0
    for member in recipients:
        max_hp = int(getattr(member, "max_hp", 100))
        if hasattr(member, "current_hp"):
            cur = int(getattr(member, "current_hp", max_hp))
            new_hp = min(max_hp, cur + heal_amt)
            healed_total += max(0, new_hp - cur)
            member.current_hp = new_hp
        elif hasattr(member, "hp"):
            cur = int(getattr(member, "hp", max_hp))
            new_hp = min(max_hp, cur + heal_amt)
            healed_total += max(0, new_hp - cur)
            member.hp = new_hp
    return healed_total


def trigger_offline_catchup_on_load(
    has_saved_party: bool,
    elapsed_seconds: float,
    runner: Any,
    min_seconds: float = 60.0,
) -> Any:
    """Run offline catch-up unconditionally when a saved party exists, ignoring UI toggles."""
    if not should_run_offline_catchup(has_saved_party, elapsed_seconds, min_seconds=min_seconds):
        return None
    return runner(elapsed_seconds) if callable(runner) else None
