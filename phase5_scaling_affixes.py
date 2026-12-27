"""Phase 5 scaling metrics, cross-tab affixes/items, presets, and UI reset strip helpers."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from architecture_bridge import can_claim_daily_lock, utc_day_state
from farm import sell_fish_for_rpg_currency
from modules.game import reward_tier_for_kills

RARITY_MULTIPLIERS: dict[str, tuple[float, float]] = {
    "COMMON": (1.0, 1.0),
    "UNCOMMON": (1.25, 1.35),
    "RARE": (1.6, 1.85),
    "EPIC": (2.1, 2.6),
    "LEGENDARY": (2.8, 3.8),
    "MYTHIC": (3.8, 5.5),
}


@dataclass(frozen=True)
class BridgeItemSpec:
    item_id: str
    name: str
    tab: str
    slot_or_kind: str
    prefix: str
    suffix: str
    effect_summary: str


CROSS_TAB_PREFIXES: dict[str, tuple[str, ...]] = {
    "fishing_farm": ("Tidebound", "Brine-Forged", "Sun-Sown"),
    "casino_cauldron": ("Loaded", "Gilded", "House-Favored"),
    "maze": ("Labyrinthine", "Dead-End"),
    "gauntlet": ("Streak-Tempered", "Arena-Scarred"),
    "training": ("Drill-Honed", "Scholar's"),
}

CROSS_TAB_SUFFIXES: dict[str, tuple[str, ...]] = {
    "fishing_farm": ("of the Angler", "of Rich Soil"),
    "casino_cauldron": ("of High Stakes", "of the Pit"),
    "maze": ("of Wayfinding", "of Echoes"),
    "gauntlet": ("of the Gauntlet", "of Last Breath"),
    "training": ("of the Garrison", "of the Crown"),
}

BRIDGE_ITEMS: tuple[BridgeItemSpec, ...] = (
    BridgeItemSpec(
        item_id="smoked_rare_roe",
        name="Smoked Rare Roe",
        tab="fishing_farm",
        slot_or_kind="consumable",
        prefix="Tidebound",
        suffix="of the Angler",
        effect_summary="Previewable Silver/Gold fish sale boost + stamina flavor.",
    ),
    BridgeItemSpec(
        item_id="bait_laced_whetstone",
        name="Bait-Laced Whetstone",
        tab="fishing_farm",
        slot_or_kind="consumable",
        prefix="Brine-Forged",
        suffix="of Rich Soil",
        effect_summary="Bridges angling catches into frontline weapon edge.",
    ),
    BridgeItemSpec(
        item_id="brass_lucky_token",
        name="Brass Lucky Token",
        tab="casino_cauldron",
        slot_or_kind="charm",
        prefix="Loaded",
        suffix="of High Stakes",
        effect_summary="Casino/Cauldron parity charm using Silver/Gold/Platinum/Gem.",
    ),
    BridgeItemSpec(
        item_id="cauldron_flux_vial",
        name="Cauldron Flux Vial",
        tab="casino_cauldron",
        slot_or_kind="reagent",
        prefix="Gilded",
        suffix="of the Pit",
        effect_summary="Stabilizes Dragon Cauldron deposits across save reloads.",
    ),
    BridgeItemSpec(
        item_id="lantern_oil_flask",
        name="Lantern Oil Flask",
        tab="maze",
        slot_or_kind="tool",
        prefix="Labyrinthine",
        suffix="of Wayfinding",
        effect_summary="Highlights dead-end chest branches in endless maze runs.",
    ),
    BridgeItemSpec(
        item_id="challengers_seal",
        name="Challenger's Seal",
        tab="gauntlet",
        slot_or_kind="relic",
        prefix="Streak-Tempered",
        suffix="of the Gauntlet",
        effect_summary="Tracks Gauntlet kill milestones up to Mythic.",
    ),
    BridgeItemSpec(
        item_id="recovery_tonic",
        name="Recovery Tonic",
        tab="training",
        slot_or_kind="consumable",
        prefix="Scholar's",
        suffix="of the Crown",
        effect_summary="Flavor tonic only; training lock still resets at UTC midnight.",
    ),
)


def compute_enemy_power(
    base_power: float,
    level: int,
    rarity: str = "COMMON",
    mitigation_ratio: float = 0.0,
) -> int:
    """Uncapped enemy scaling with a soft post-25 tail and optional mitigation check."""
    lvl = max(1, int(level))
    rarity_key = (rarity or "COMMON").upper()
    diff_mult, _ = RARITY_MULTIPLIERS.get(rarity_key, (1.0, 1.0))
    linear = 1.0 + 0.14 * (lvl - 1)
    tail = math.pow(1.14, max(0, lvl - 25))
    clamped_mitigation = max(0.0, min(0.85, float(mitigation_ratio)))
    raw = float(base_power) * linear * tail * diff_mult * (1.0 - clamped_mitigation)
    return max(1, round(raw))


def preview_fish_sale(rarity: str, quantity: int, base_silver: int = 10) -> dict[str, int]:
    """Return a non-mutating payout preview before confirming a fish/bait sale."""
    return sell_fish_for_rpg_currency(rarity, quantity, base_silver=base_silver)


def preview_gauntlet_cashout(kills: int) -> dict[str, object]:
    """Return a non-mutating reward-tier preview for a Gauntlet kill streak."""
    tier, silver, gold = reward_tier_for_kills(kills)
    return {"kills": max(0, int(kills)), "tier": tier, "silver": silver, "gold": gold}


@dataclass
class LoadoutPreset:
    name: str
    target_mode: str = "single"
    aura: str | None = None
    active_spells: list[str] = field(default_factory=list)
    equipment_slots: dict[str, str] = field(default_factory=dict)


class LoadoutPresetBank:
    """Stores named per-character presets for quick Flet combat/spell switching."""

    def __init__(self, max_presets: int = 3) -> None:
        self.max_presets = max(1, int(max_presets))
        self.presets: dict[str, LoadoutPreset] = {}

    def save_preset(self, preset: LoadoutPreset) -> dict[str, LoadoutPreset]:
        if preset.name not in self.presets and len(self.presets) >= self.max_presets:
            oldest_key = next(iter(self.presets))
            del self.presets[oldest_key]
        self.presets[preset.name] = preset
        return dict(self.presets)

    def get_preset(self, name: str) -> LoadoutPreset | None:
        return self.presets.get(name)


def build_reset_strip_items(
    daily_locks: dict[str, str] | None,
    module_exp_ledger: dict[str, int] | None,
    now=None,
) -> list[dict[str, object]]:
    """Build Flet header chips showing UTC-midnight locks and isolated module EXP."""
    locks = daily_locks if isinstance(daily_locks, dict) else {}
    ledger = module_exp_ledger if isinstance(module_exp_ledger, dict) else {}
    day_state = utc_day_state(now)
    items: list[dict[str, object]] = []
    for mod_name in ("maze", "gauntlet", "train"):
        available = can_claim_daily_lock(locks.get(mod_name), now=now) if mod_name != "maze" else True
        items.append(
            {
                "module": mod_name,
                "available": available,
                "status_label": "Ready" if available else "Locked (UTC Midnight)",
                "next_reset_iso": day_state["next_reset_iso"],
                "isolated_exp": int(ledger.get(mod_name, 0) or 0),
                "exp_badge": "Module EXP (isolated)",
            }
        )
    return items


def format_frontline_kill_pill(
    defeated_count: int,
    silver_gained: int,
    next_enemy_name: str | None = None,
) -> str:
    """Format a compact one-line toast/chip for frontline kills and auto-promotion."""
    next_part = f"Next: {next_enemy_name}" if next_enemy_name else "Encounter Cleared"
    return f"+{max(0, int(defeated_count))} KO | +{max(0, int(silver_gained))} Silver | {next_part}"
