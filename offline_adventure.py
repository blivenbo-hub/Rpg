from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

from economy import LootRepaymentResult, process_loot_with_loans
from models import Party, Profession, Rarity

# ---------------------------------------------------------------------------
# Configuration Defaults
# ---------------------------------------------------------------------------

DEFAULT_TICK_SECONDS = 600        # 10 minutes of offline time = 1 adventure tick
DEFAULT_MAX_TICKS = 48            # Cap at 48 ticks (8 hours of catch-up)


# ---------------------------------------------------------------------------
# Result Containers
# ---------------------------------------------------------------------------

@dataclass
class OfflineEncounter:
    description: str
    rarity: Rarity
    xp_gained: int
    silver_loot: int
    quest_item: str | None = None


@dataclass
class OfflineCatchupReport:
    elapsed_seconds: float
    ticks_processed: int
    was_capped: bool
    materials_found: dict[str, int] = field(default_factory=dict)
    recipes_found: list[str] = field(default_factory=list)
    encounters: list[OfflineEncounter] = field(default_factory=list)
    total_xp_gained: int = 0
    total_silver_gross: int = 0
    loan_summary: LootRepaymentResult | None = None
    new_last_seen_ts: float = 0.0


# ---------------------------------------------------------------------------
# Rarity Rolling Helper
# ---------------------------------------------------------------------------

def roll_rarity(rng: random.Random | None = None) -> Rarity:
    """
    Roll a Rarity using the drop weights defined in models.Rarity
    (Common 50%, Uncommon 25%, Rare 14%, Epic 7%, Legendary 3%, Mythic 1%).
    """
    r = rng or random
    rarities = list(Rarity)
    weights = [rar.drop_weight for rar in rarities]
    return r.choices(rarities, weights=weights, k=1)[0]


# ---------------------------------------------------------------------------
# Offline Catch-Up Engine
# ---------------------------------------------------------------------------

def run_offline_catchup(
    party: Party,
    last_seen_ts: float,
    now_ts: float | None = None,
    tick_seconds: int = DEFAULT_TICK_SECONDS,
    max_ticks: int = DEFAULT_MAX_TICKS,
    bank_faction_id: str = "bank",
    rng: random.Random | None = None,
) -> OfflineCatchupReport:
    """
    Simulate idle away-from-game adventuring between `last_seen_ts` and `now_ts`.
    Distributes XP to party members, garnishes silver loot for active Bank loans,
    and returns a structured report for the UI popup.
    """
    r = rng or random
    now = now_ts if now_ts is not None else time.time()
    elapsed = max(0.0, now - last_seen_ts)

    raw_ticks = int(elapsed // tick_seconds)
    ticks = min(raw_ticks, max_ticks)
    was_capped = raw_ticks > max_ticks

    report = OfflineCatchupReport(
        elapsed_seconds=elapsed,
        ticks_processed=ticks,
        was_capped=was_capped,
        new_last_seen_ts=now,
    )

    if ticks <= 0:
        return report

    party_power = max(
        2,
        sum(m.char_track.level + m.class_track.level for m in party.members),
    )

    for _ in range(ticks):
        event_roll = r.random()
        rarity = roll_rarity(rng=r)

        if event_roll < 0.45:
            # 1. Crafting Material discovery (45%)
            prof = r.choice(list(Profession))
            mat_key = f"{rarity.label} {prof.value} Material ({party.location})"
            qty = r.randint(1, 3) if rarity in (Rarity.COMMON, Rarity.UNCOMMON) else 1
            report.materials_found[mat_key] = report.materials_found.get(mat_key, 0) + qty

        elif event_roll < 0.65:
            # 2. Crafting Recipe discovery (20%)
            prof = r.choice(list(Profession))
            recipe_name = f"Recipe: {rarity.label} {prof.value} Schematic"
            if recipe_name not in report.recipes_found:
                report.recipes_found.append(recipe_name)

        else:
            # 3. Random Encounter (35%): XP, Silver loot, occasional Quest Item
            mult = rarity.power_mult
            xp = round(party_power * 18 * mult)
            silver = round(party_power * 10 * mult)
            quest_item = (
                f"{rarity.label} Relic Shard ({party.location})"
                if r.random() < 0.25
                else None
            )

            enc = OfflineEncounter(
                description=f"Fought a {rarity.label.lower()} threat near {party.location}.",
                rarity=rarity,
                xp_gained=xp,
                silver_loot=silver,
                quest_item=quest_item,
            )
            report.encounters.append(enc)
            report.total_xp_gained += xp
            report.total_silver_gross += silver

    # Apply XP evenly to all party members
    if party.members and report.total_xp_gained > 0:
        per_member = max(1, report.total_xp_gained // len(party.members))
        for member in party.members:
            member.char_track.gain_exp(per_member)
            member.class_track.gain_exp(per_member // 2)

    # Apply silver loot through active Bank loans (auto-deduction + default check)
    if report.total_silver_gross > 0:
        report.loan_summary = process_loot_with_loans(
            party=party,
            loot_silver=report.total_silver_gross,
            bank_faction_id=bank_faction_id,
            now_ts=now,
        )

    return report
