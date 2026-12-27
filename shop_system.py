from __future__ import annotations

import datetime
import hashlib
import random
from dataclasses import dataclass, field
from typing import Any

RARITY_ORDER = ["Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic"]

SHOP_RARITY_GATES: dict[str, int] = {
    "Common": 0,
    "Uncommon": 1,
    "Rare": 2,
    "Epic": 3,
    "Legendary": 5,
    "Mythic": 7,
}

FACTION_RIVALRIES: dict[str, list[str]] = {
    "Merchants": ["Syndicate", "Wardens"],
    "Wardens": ["Syndicate", "Merchants"],
    "Syndicate": ["Merchants", "Wardens"],
    "Arcanum": ["Ironclads"],
    "Ironclads": ["Arcanum"],
}

EQUIPMENT_TEMPLATES: list[tuple[str, str, str, int]] = [
    ("Iron Shortsword", "weapon", "Common", 45),
    ("Frost-Etched Spear", "weapon", "Uncommon", 110),
    ("Runed Buckler", "shield", "Uncommon", 125),
    ("Wardens Plate", "armor", "Rare", 260),
    ("Aetherial Bow", "weapon", "Epic", 540),
    ("Sovereign Signet", "trinket", "Legendary", 1100),
    ("Crown of Astral Law", "helm", "Mythic", 2400),
]

MATERIAL_TEMPLATES: list[tuple[str, str, int]] = [
    ("Astral Ore", "Common", 20),
    ("Runic Resin", "Uncommon", 55),
    ("Cinder Core", "Rare", 140),
    ("Starlight Thread", "Epic", 320),
]


def sapphire_levelup_cost(target_level: int) -> int:
    """1 for lvl 1, 3 for lvl 2, 5 for lvl 3, +2 per subsequent level."""
    if target_level <= 1:
        return 1
    return 2 * target_level - 1


def current_midnight_key(now: datetime.datetime | None = None) -> str:
    dt = now or datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d")


def next_midnight_iso(now: datetime.datetime | None = None) -> str:
    dt = now or datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    utc_dt = dt.astimezone(datetime.timezone.utc)
    tomorrow = (utc_dt + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return tomorrow.isoformat()


@dataclass
class ShopListing:
    item_id: str
    name: str
    category: str
    slot_or_tag: str
    rarity: str
    price_gold: int
    stock: int
    faction_exp_value: int


@dataclass
class CityShopState:
    city_id: str
    refresh_key: str
    next_refresh_iso: str
    listings: list[ShopListing] = field(default_factory=list)


@dataclass
class FactionStanding:
    faction_id: str
    level: int = 0
    exp: int = 0
    max_level: int = 10
    locked_at_max: bool = False


@dataclass
class ShopEconomyState:
    platinum: int = 0
    star_sapphires: int = 0
    city_shops: dict[str, CityShopState] = field(default_factory=dict)
    factions: dict[str, FactionStanding] = field(default_factory=dict)
    last_message: str = ""

    def get_faction(self, faction_id: str) -> FactionStanding:
        if faction_id not in self.factions:
            self.factions[faction_id] = FactionStanding(faction_id=faction_id)
        return self.factions[faction_id]


def roll_sapphire_drop(source_rarity: str, rng: random.Random | None = None) -> int:
    """Legendary and Mythic quests/encounters drop 1-5 Star Sapphires."""
    rng = rng or random.Random()
    tier = source_rarity.strip().lower()
    if tier == "mythic":
        return rng.choices([2, 3, 4, 5], weights=[15, 35, 30, 20], k=1)[0]
    if tier == "legendary":
        return rng.choices([1, 2, 3, 4, 5], weights=[25, 35, 22, 12, 6], k=1)[0]
    return 0


class EquipmentShopManager:
    def __init__(self, gold_per_platinum: int = 100, exp_per_gold: float = 0.25) -> None:
        self.gold_per_platinum = gold_per_platinum
        self.exp_per_gold = exp_per_gold

    def _city_rng(self, city_id: str, refresh_key: str) -> random.Random:
        digest = hashlib.sha256(f"{city_id}:{refresh_key}".encode()).hexdigest()
        return random.Random(int(digest[:16], 16))

    def ensure_city_shop(
        self,
        economy: ShopEconomyState,
        city_id: str,
        now: datetime.datetime | None = None,
    ) -> CityShopState:
        day_key = current_midnight_key(now)
        existing = economy.city_shops.get(city_id)
        if existing is not None and existing.refresh_key == day_key:
            return existing

        merchant_faction = self._merchant_faction_for_city(city_id)
        faction_lvl = economy.get_faction(merchant_faction).level
        rng = self._city_rng(city_id, day_key)

        allowed_rarities = [
            r for r in RARITY_ORDER if faction_lvl >= SHOP_RARITY_GATES.get(r, 99)
        ] or ["Common"]

        listings: list[ShopListing] = []
        equip_pool = [t for t in EQUIPMENT_TEMPLATES if t[2] in allowed_rarities] or [EQUIPMENT_TEMPLATES[0]]

        for i in range(5):
            name, slot, rarity, base_price = rng.choice(equip_pool)
            price = max(10, round(base_price * rng.uniform(0.85, 1.25)))
            listings.append(
                ShopListing(
                    item_id=f"{city_id}_EQ_{day_key}_{i}",
                    name=name,
                    category="equipment",
                    slot_or_tag=slot,
                    rarity=rarity,
                    price_gold=price,
                    stock=rng.randint(1, 2),
                    faction_exp_value=max(5, round(price * self.exp_per_gold)),
                )
            )

        for i in range(3):
            name, rarity, base_price = rng.choice(MATERIAL_TEMPLATES)
            if rarity not in allowed_rarities:
                name, rarity, base_price = MATERIAL_TEMPLATES[0]
            qty = rng.randint(2, 6)
            unit_price = max(5, round(base_price * rng.uniform(0.9, 1.15)))
            listings.append(
                ShopListing(
                    item_id=f"{city_id}_MAT_{day_key}_{i}",
                    name=name,
                    category="material",
                    slot_or_tag="crafting_mat",
                    rarity=rarity,
                    price_gold=unit_price,
                    stock=qty,
                    faction_exp_value=max(2, round(unit_price * self.exp_per_gold)),
                )
            )

        shop = CityShopState(
            city_id=city_id,
            refresh_key=day_key,
            next_refresh_iso=next_midnight_iso(now),
            listings=listings,
        )
        economy.city_shops[city_id] = shop
        return shop

    @staticmethod
    def _merchant_faction_for_city(city_id: str) -> str:
        return f"Merchants:{city_id}"

    def _add_faction_exp(self, economy: ShopEconomyState, faction_id: str, exp_gain: int) -> None:
        fac = economy.get_faction(faction_id)
        if exp_gain <= 0:
            return
        fac.exp += exp_gain
        while fac.level < fac.max_level and fac.exp >= (fac.level + 1) * 100:
            fac.exp -= (fac.level + 1) * 100
            fac.level += 1

    def purchase_item(
        self,
        economy: ShopEconomyState,
        city_id: str,
        item_id: str,
        gold_balance: int,
        stash: list[str],
        qty: int = 1,
    ) -> tuple[bool, int, str]:
        shop = self.ensure_city_shop(economy, city_id)
        listing = next((x for x in shop.listings if x.item_id == item_id), None)
        if listing is None or listing.stock < qty:
            return False, gold_balance, "Item unavailable or out of stock."

        total_cost = listing.price_gold * qty
        if gold_balance < total_cost:
            return False, gold_balance, f"Not enough gold ({total_cost}g required)."

        gold_balance -= total_cost
        listing.stock -= qty
        for _ in range(qty):
            stash.append(f"[{listing.rarity}] {listing.name}")

        exp_gain = listing.faction_exp_value * qty
        city_merchant = self._merchant_faction_for_city(city_id)
        self._add_faction_exp(economy, city_merchant, exp_gain)
        self._add_faction_exp(economy, "Merchants", exp_gain)

        msg = f"Bought {qty}x {listing.name} (-{total_cost}g, +{exp_gain} {city_merchant} EXP)."
        economy.last_message = msg
        return True, gold_balance, msg

    def spend_sapphires_for_faction_exp(
        self,
        economy: ShopEconomyState,
        city_id: str,
        sapphires_to_convert: int,
    ) -> tuple[bool, str]:
        if sapphires_to_convert <= 0:
            return False, "Enter a positive Star Sapphire amount."
        if economy.star_sapphires < sapphires_to_convert:
            return False, "Not enough Star Sapphires."

        economy.star_sapphires -= sapphires_to_convert
        economy.platinum += sapphires_to_convert
        exp_gain = sapphires_to_convert * 100
        city_merchant = self._merchant_faction_for_city(city_id)
        self._add_faction_exp(economy, city_merchant, exp_gain)
        self._add_faction_exp(economy, "Merchants", exp_gain)

        msg = f"Converted {sapphires_to_convert} Star Sapphire(s) -> {sapphires_to_convert} Platinum (+{exp_gain} merchant EXP)."
        economy.last_message = msg
        return True, msg

    def upgrade_faction_with_sapphires(
        self,
        economy: ShopEconomyState,
        target_faction_id: str,
    ) -> tuple[bool, str]:
        fac = economy.get_faction(target_faction_id)
        if fac.level >= fac.max_level:
            return False, f"{target_faction_id} is already at max level."

        next_lvl = fac.level + 1
        cost = sapphire_levelup_cost(next_lvl)
        if economy.star_sapphires < cost:
            return False, f"Need {cost} Star Sapphires for {target_faction_id} Lv.{next_lvl}."

        economy.star_sapphires -= cost
        fac.level = next_lvl

        penalties: list[str] = []
        base_faction = target_faction_id.split(":", 1)[0]
        for rival in FACTION_RIVALRIES.get(base_faction, []):
            rival_state = economy.get_faction(rival)
            if rival_state.locked_at_max and rival_state.level >= rival_state.max_level:
                continue
            if rival_state.level > 0:
                rival_state.level -= 1
                penalties.append(f"{rival} -1")

        note = f" (Rivals: {', '.join(penalties)})" if penalties else ""
        msg = f"{target_faction_id} upgraded to Lv.{fac.level} (-{cost} Star Sapphires){note}."
        economy.last_message = msg
        return True, msg

    def lock_faction_at_max_with_sapphires(
        self,
        economy: ShopEconomyState,
        target_faction_id: str,
    ) -> tuple[bool, str]:
        lock_cost = 10
        fac = economy.get_faction(target_faction_id)
        if fac.level < fac.max_level:
            return False, f"Reach Lv.{fac.max_level} before locking {target_faction_id}."
        if fac.locked_at_max:
            return False, f"{target_faction_id} is already locked at max."
        if economy.star_sapphires < lock_cost:
            return False, f"Need {lock_cost} Star Sapphires to lock {target_faction_id}."

        economy.star_sapphires -= lock_cost
        fac.locked_at_max = True
        msg = f"{target_faction_id} locked at MAX Lv.{fac.max_level} (-10 Star Sapphires)."
        economy.last_message = msg
        return True, msg


def export_shop_state(economy: ShopEconomyState) -> dict[str, Any]:
    return {
        "platinum": economy.platinum,
        "star_sapphires": economy.star_sapphires,
        "last_message": economy.last_message,
        "factions": {
            k: {
                "faction_id": v.faction_id,
                "level": v.level,
                "exp": v.exp,
                "max_level": v.max_level,
                "locked_at_max": v.locked_at_max,
            }
            for k, v in economy.factions.items()
        },
        "city_shops": {
            cid: {
                "city_id": s.city_id,
                "refresh_key": s.refresh_key,
                "next_refresh_iso": s.next_refresh_iso,
                "listings": [vars(item) for item in s.listings],
            }
            for cid, s in economy.city_shops.items()
        },
    }


def import_shop_state(raw: dict[str, Any] | None) -> ShopEconomyState:
    if not raw:
        return ShopEconomyState()
    eco = ShopEconomyState(
        platinum=int(raw.get("platinum", 0)),
        star_sapphires=int(raw.get("star_sapphires", 0)),
        last_message=str(raw.get("last_message", "")),
    )
    for k, v in raw.get("factions", {}).items():
        eco.factions[k] = FactionStanding(
            faction_id=str(v.get("faction_id", k)),
            level=int(v.get("level", 0)),
            exp=int(v.get("exp", 0)),
            max_level=int(v.get("max_level", 10)),
            locked_at_max=bool(v.get("locked_at_max", False)),
        )
    for cid, s in raw.get("city_shops", {}).items():
        listings = [
            ShopListing(
                item_id=str(x["item_id"]),
                name=str(x["name"]),
                category=str(x.get("category", "equipment")),
                slot_or_tag=str(x.get("slot_or_tag", "misc")),
                rarity=str(x.get("rarity", "Common")),
                price_gold=int(x.get("price_gold", 25)),
                stock=int(x.get("stock", 0)),
                faction_exp_value=int(x.get("faction_exp_value", 5)),
            )
            for x in s.get("listings", [])
        ]
        eco.city_shops[cid] = CityShopState(
            city_id=cid,
            refresh_key=str(s.get("refresh_key", current_midnight_key())),
            next_refresh_iso=str(s.get("next_refresh_iso", next_midnight_iso())),
            listings=listings,
        )
    return eco


def preview_gates(
    max_level: int = 10,
    lock_cost: int = 10,
) -> list[dict[str, Any]]:
    """Return unlockable stock, rarity gates, and Sapphire costs for levels 0..max_level."""
    schedule: list[dict[str, Any]] = []
    for lvl in range(max_level + 1):
        unlocked_rarities = [
            rarity for rarity in RARITY_ORDER if lvl >= SHOP_RARITY_GATES.get(rarity, 99)
        ]
        equipment = [
            {"name": name, "slot": slot, "rarity": rarity, "base_gold": price}
            for name, slot, rarity, price in EQUIPMENT_TEMPLATES
            if rarity in unlocked_rarities
        ]
        materials = [
            {"name": name, "rarity": rarity, "base_gold": price}
            for name, rarity, price in MATERIAL_TEMPLATES
            if rarity in unlocked_rarities
        ]
        schedule.append(
            {
                "faction_level": lvl,
                "sapphires_to_reach": None if lvl == 0 else sapphire_levelup_cost(lvl),
                "can_lock_at_max": lvl == max_level,
                "lock_cost_sapphires": lock_cost if lvl == max_level else None,
                "unlocked_rarities": unlocked_rarities,
                "equipment": equipment,
                "materials": materials,
            }
        )
    return schedule


def format_gate_preview(max_level: int = 10) -> str:
    """Human-readable summary for Flet dialogs and tooltips."""
    lines: list[str] = []
    for row in preview_gates(max_level=max_level):
        lvl = row["faction_level"]
        cost = "base" if row["sapphires_to_reach"] is None else f"{row['sapphires_to_reach']} sapphires"
        lock_tag = f" | LOCK: {row['lock_cost_sapphires']} sapphires" if row["can_lock_at_max"] else ""
        eq_names = ", ".join(x["name"] for x in row["equipment"]) or "none"
        mat_names = ", ".join(x["name"] for x in row["materials"]) or "none"
        lines.append(
            f"Lv.{lvl:02d} ({cost}{lock_tag}) -> "
            f"Rarities: {', '.join(row['unlocked_rarities'])} | "
            f"Gear: {eq_names} | Mats: {mat_names}"
        )
    return "\n".join(lines)


