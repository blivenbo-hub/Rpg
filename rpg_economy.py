from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from rpg_core import Currency, Item, PartySave, Rarity, exchange_currency


SHOP_ALLOWED_RARITIES = {Rarity.COMMON, Rarity.UNCOMMON, Rarity.RARE}

RARITY_BASE_SILVER = {
    Rarity.COMMON: 25,
    Rarity.UNCOMMON: 80,
    Rarity.RARE: 260,
    Rarity.EPIC: 900,
    Rarity.LEGENDARY: 3000,
}


@dataclass(frozen=True)
class ShopListing:
    item: Item
    price_silver: int
    requires_gems: int = 0
    thieves_guild_only: bool = False


def item_silver_price(item: Item, level_mult: float = 1.0) -> int:
    base = RARITY_BASE_SILVER[item.rarity]
    stat_weight = item.attack_bonus + item.damage_bonus + item.ac_bonus + sum(item.stat_bonuses.values())
    return max(1, int((base + stat_weight * 12) * level_mult))


def can_buy_listing(party: PartySave, listing: ShopListing, has_cutpurse_connection: bool) -> Tuple[bool, str]:
    if listing.item.rarity not in SHOP_ALLOWED_RARITIES:
        return False, f"{listing.item.rarity.value} items cannot be bought in standard shops; craft or find them."
    if listing.thieves_guild_only and not has_cutpurse_connection:
        return False, "Requires a Cutpurse with Connection to access thieves-only merchants."
    if party.wallet.gems < listing.requires_gems:
        return False, f"Requires {listing.requires_gems} gem(s)."
    if party.wallet.to_silver() < listing.price_silver:
        return False, "Insufficient currency."
    return True, "OK"


def buy_item(party: PartySave, listing: ShopListing, has_cutpurse_connection: bool) -> Tuple[bool, str]:
    ok, reason = can_buy_listing(party, listing, has_cutpurse_connection)
    if not ok:
        return False, reason

    remaining_silver = party.wallet.to_silver() - listing.price_silver
    party.wallet = Currency.from_silver(remaining_silver)
    party.wallet.gems -= listing.requires_gems
    party.inventory.append(listing.item)
    return True, f"Purchased {listing.item.name}."


def sell_item(party: PartySave, item_index: int, sell_ratio: float = 0.5) -> Tuple[bool, str]:
    if item_index < 0 or item_index >= len(party.inventory):
        return False, "Invalid inventory item."
    item = party.inventory.pop(item_index)
    payout = max(1, int(item_silver_price(item) * sell_ratio))
    party.wallet = Currency.from_silver(party.wallet.to_silver() + payout)
    return True, f"Sold {item.name} for {payout} silver."


def convert_party_currency(party: PartySave, fee_rate: float = 0.05) -> Tuple[Currency, Currency]:
    """Converts wallet with a 5% exchange fee; returns (old_wallet, new_wallet)."""
    before = Currency(
        silver=party.wallet.silver,
        gold=party.wallet.gold,
        platinum=party.wallet.platinum,
        gems=party.wallet.gems,
    )
    after = exchange_currency(before, fee_rate=fee_rate)
    # Preserve gems since gems are special crafting/infusion currency
    after.gems = before.gems
    party.wallet = after
    return before, after


def build_shop_catalog(items: List[Item], party_level: int) -> List[ShopListing]:
    mult = 1.0 + max(0, party_level) * 0.1
    listings: List[ShopListing] = []
    for item in items:
        if item.rarity not in SHOP_ALLOWED_RARITIES:
            continue
        gem_cost = 1 if (item.is_staff_or_wand and item.rarity == Rarity.RARE) else 0
        listings.append(ShopListing(item=item, price_silver=item_silver_price(item, mult), requires_gems=gem_cost))
    return listings


def materials_summary(stock: Dict[str, int]) -> List[Tuple[str, int]]:
    return sorted((k, v) for k, v in stock.items() if v > 0)

