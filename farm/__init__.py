"""Bridge package connecting Farm Simulator economy & fishing into Pocket Party RPG."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FarmBridgeState:
    silver_earned: int = 0
    gold_earned: int = 0
    fish_sold: int = 0
    last_sync_ts: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)


def sell_fish_for_rpg_currency(
    fish_rarity: str,
    quantity: int,
    base_silver: int = 10,
    gold_threshold_rarities: tuple[str, ...] = ("RARE", "EPIC", "LEGENDARY", "MYTHIC"),
) -> dict[str, int]:
    """Convert fish/bait sales into RPG Silver (and Gold for high-rarity fish)."""
    qty = max(0, int(quantity))
    unit_silver = max(1, int(base_silver))
    rarity_key = (fish_rarity or "COMMON").upper()
    if rarity_key in gold_threshold_rarities:
        gold = max(1, (qty * unit_silver) // 25)
        return {"silver": 0, "gold": gold, "platinum": 0, "gem": 0}
    return {"silver": qty * unit_silver, "gold": 0, "platinum": 0, "gem": 0}


def credit_wallet_from_farm(wallet: Any, payout: dict[str, int]) -> Any:
    """Credit a Pocket Party Wallet object from a farm/casino payout dict."""
    if wallet is None:
        return wallet
    for attr in ("silver", "gold", "platinum", "gem"):
        delta = int(payout.get(attr, 0) or 0)
        if delta and hasattr(wallet, attr):
            setattr(wallet, attr, int(getattr(wallet, attr, 0) or 0) + delta)
    return wallet
