import asyncio
import os
import pickle
import random

from casino import CasinoBackend

# ============================================================
# FARM & BAKERY CONSTANTS
# ============================================================

MAX_WHEAT = 50
MAX_FLOUR = 50
MAX_BREAD = 60
MAX_EGG = 30
MAX_CREAM = 40
MAX_SUGAR = 25
MAX_CAKE = 25
MAX_WHIPPED_CREAM = 25
MAX_CORN = 40
MAX_CORN_BREAD = 20
MAX_GEM = 20

WIN_GOLD = 500
SAVE_FILE = os.path.join(
    os.getenv("FLET_APP_STORAGE_DATA") or os.path.expanduser("~"),
    "farm_save.dat",
)

GEM_FIND = [
    "Nothing", "Diamond", "Nothing", "Emerald", "Nothing",
    "Ruby", "Nothing", "Sapphire", "Nothing", "Nothing"
]

# ============================================================
# FISHING CONSTANTS & DATABASES
# ============================================================

FISH = {
    "minnow": {"family": "minnow", "size": "small", "value": 3, "xp": 2, "bait": "small", "strength": 1, "depth": 1},
    "small blue-gill": {"family": "blue-gill", "size": "small", "value": 8, "xp": 5, "bait": "small", "strength": 1, "depth": 2},
    "medium blue-gill": {"family": "blue-gill", "size": "medium", "value": 15, "xp": 8, "bait": "medium", "strength": 2, "depth": 3},
    "large blue-gill": {"family": "blue-gill", "size": "large", "value": 25, "xp": 12, "bait": "large", "strength": 3, "depth": 4},
    "small bass": {"family": "bass", "size": "small", "value": 15, "xp": 8, "bait": "medium", "strength": 2, "depth": 3},
    "medium bass": {"family": "bass", "size": "medium", "value": 30, "xp": 15, "bait": "medium", "strength": 3, "depth": 4},
    "large bass": {"family": "bass", "size": "large", "value": 50, "xp": 25, "bait": "large", "strength": 4, "depth": 5},
    "huge bass": {"family": "bass", "size": "huge", "value": 100, "xp": 40, "bait": "large", "strength": 5, "depth": 7},
    "small cat-fish": {"family": "cat-fish", "size": "small", "value": 20, "xp": 10, "bait": "medium", "strength": 2, "depth": 3},
    "medium cat-fish": {"family": "cat-fish", "size": "medium", "value": 40, "xp": 20, "bait": "large", "strength": 3, "depth": 5},
    "large cat-fish": {"family": "cat-fish", "size": "large", "value": 75, "xp": 30, "bait": "large", "strength": 4, "depth": 6},
    "huge cat-fish": {"family": "cat-fish", "size": "huge", "value": 150, "xp": 50, "bait": "large", "strength": 5, "depth": 8},
    "legendary bass": {"family": "bass", "size": "legendary", "value": 500, "xp": 150, "bait": "large", "strength": 8, "depth": 10},
    "legendary cat-fish": {"family": "cat-fish", "size": "legendary", "value": 750, "xp": 200, "bait": "large", "strength": 9, "depth": 10},
}

LOCATIONS = {
    "small pond": [
        "minnow", "minnow", "minnow",
        "small blue-gill", "small blue-gill",
        "small bass", "small cat-fish",
        None, None
    ],
    "medium pond": [
        "minnow",
        "small blue-gill", "small blue-gill",
        "medium blue-gill",
        "small bass", "small bass",
        "medium bass",
        "small cat-fish", "medium cat-fish",
        None, None
    ],
    "large pond": [
        "minnow",
        "small blue-gill", "medium blue-gill",
        "large blue-gill",
        "small bass", "medium bass",
        "large bass",
        "small cat-fish", "medium cat-fish",
        "large cat-fish",
        None, None
    ],
    "lake": [
        "small blue-gill", "medium blue-gill",
        "large blue-gill",
        "small bass", "medium bass",
        "large bass", "huge bass",
        "small cat-fish", "medium cat-fish",
        "large cat-fish", "huge cat-fish",
        None, None, None
    ],
    "great lake": [
        "small blue-gill", "medium blue-gill",
        "large blue-gill",
        "small bass", "medium bass",
        "large bass", "huge bass",
        "small cat-fish", "medium cat-fish",
        "large cat-fish", "huge cat-fish",
        "legendary bass",
        "legendary cat-fish",
        None, None, None, None
    ],
}

LOCATION_REQUIREMENTS = {
    "small pond": {"price": 0, "level": 1, "boats": None},
    "medium pond": {"price": 150, "level": 2, "boats": None},
    "large pond": {"price": 300, "level": 3, "boats": None},
    "lake": {"price": 500, "level": 4, "boats": ("medium boat", "large boat")},
    "great lake": {"price": 1000, "level": 5, "boats": ("large boat",)},
}

RODS = {
    "basic rod": {"price": 100, "strength": 2, "accuracy": 10, "level": 1},
    "good rod": {"price": 200, "strength": 4, "accuracy": 20, "level": 2},
    "advanced rod": {"price": 400, "strength": 6, "accuracy": 35, "level": 3},
    "great rod": {"price": 700, "strength": 8, "accuracy": 50, "level": 4},
    "awesome rod": {"price": 1200, "strength": 10, "accuracy": 65, "level": 5},
    "legendary rod": {"price": 2000, "strength": 12, "accuracy": 80, "level": 6},
}

LINES = {
    "weak": {"price": 0, "strength": 2, "level": 1},
    "medium": {"price": 150, "strength": 5, "level": 2},
    "strong": {"price": 400, "strength": 10, "level": 3},
}

BOATS = {
    "small boat": {"price": 300, "level": 3},
    "medium boat": {"price": 600, "level": 4},
    "large boat": {"price": 1000, "level": 5},
}

BAIT_BUY_PRICES = {
    "small worm": 3,
    "medium worm": 5,
    "large worm": 8,
    "small insect": 3,
    "medium insect": 5,
    "large insect": 8,
    "cheap lure": 10,
    "modern lure": 25,
    "expert lure": 50,
}

BAIT_SELL_PRICES = {
    "small worm": 2,
    "medium worm": 3,
    "large worm": 5,
    "small insect": 2,
    "medium insect": 3,
    "large insect": 5,
    "cheap lure": 5,
    "modern lure": 12,
    "expert lure": 25,
}

BAIT_TIERS = {
    "small": ["small worm", "small insect"],
    "medium": ["medium worm", "medium insect", "cheap lure", "modern lure"],
    "large": ["large worm", "large insect", "modern lure", "expert lure"],
}


class FarmGame:
    def __init__(self, on_update=None, on_notify=None):
        self.on_update = on_update or (lambda: None)
        self.on_notify = on_notify or (lambda msg, kind="info": None)
        self.active_tasks = 0
        self.reset()
        self.casino = CasinoBackend(
            get_gold=lambda: self.g,
            set_gold=lambda val: setattr(self, "g", val),
            get_farm_level=lambda: self.lvl,
            save_game=self.save_game,
        )
    def reset(self):
        # Farm & Bakery state
        self.w = 0
        self.f = 0
        self.b = 0
        self.g = 50
        self.eg = 0
        self.cre = 0
        self.su = 0
        self.wc = 0
        self.ca = 0
        self.corn = 0
        self.corn_b = 0
        self.coop = 0
        self.barn = 0
        self.xp = 0
        self.lvl = 1
        self.f_upgrade = 0
        self.b_upgrade = 0
        self.gem = 0

        # Fishing state (unlocked at Farm Level 10)
        self.f_lvl = 1
        self.f_xp = 0
        self.cash = 500
        self.depth = 1
        self.accuracy = 10
        self.strength = 1
        self.skill = 0
        self.rod = None
        self.line = "weak"
        self.boat = None
        self.licenses = ["small pond"]
        self.bait = {name: 0 for name in BAIT_BUY_PRICES}
        self.bait_capacity = 20
        self.fish = {name: 0 for name in FISH}
        self.fish_capacity = {
            "minnow": 20,
            "blue-gill": 10,
            "bass": 5,
            "cat-fish": 5,
        }
        self.storage_upgrades = 0
        self.total_caught = 0
        self.total_sold = 0

        self.on_update()

    def _emit(self, msg, kind="info"):
        self.on_notify(msg, kind)
        self.on_update()

    # ============================================================
    # SAVE / LOAD
    # ============================================================

    def has_save(self):
        return os.path.exists(SAVE_FILE)

    def save_game(self):
        game_data = {
            # Casino
            "casino": self.casino.to_dict(),
            # Farm
            "w": self.w, "f": self.f, "b": self.b, "g": self.g,
            "eg": self.eg, "cre": self.cre, "su": self.su, "wc": self.wc, "ca": self.ca,
            "corn": self.corn, "corn_b": self.corn_b,
            "coop": self.coop, "barn": self.barn,
            "xp": self.xp, "lvl": self.lvl,
            "f_upgrade": self.f_upgrade, "b_upgrade": self.b_upgrade,
            "gem": self.gem,
            # Fishing
            "f_lvl": self.f_lvl, "f_xp": self.f_xp, "cash": self.cash,
            "depth": self.depth, "accuracy": self.accuracy,
            "strength": self.strength, "skill": self.skill,
            "rod": self.rod, "line": self.line, "boat": self.boat,
            "licenses": self.licenses,
            "bait": self.bait, "bait_capacity": self.bait_capacity,
            "fish": self.fish, "fish_capacity": self.fish_capacity,
            "storage_upgrades": self.storage_upgrades,
            "total_caught": self.total_caught, "total_sold": self.total_sold,
        }
        try:
            with open(SAVE_FILE, "wb") as save_file:
                pickle.dump(game_data, save_file, protocol=pickle.HIGHEST_PROTOCOL)
            self._emit("Game progress saved!", "positive")
        except (OSError, pickle.PickleError) as err:
            self._emit(f"Could not save game: {err}", "negative")

    def load_game(self):
        try:
            with open(SAVE_FILE, "rb") as save_file:
                data = pickle.load(save_file)
            if not isinstance(data, dict):
                raise ValueError("Invalid save file.")

            # Reset first so older saves missing fishing keys still load cleanly
            self.reset()
            for key, val in data.items():
                if key == "casino" and isinstance(val, dict):
                    for c_key, c_val in val.items():
                        if hasattr(self.casino, c_key):
                            setattr(self.casino, c_key, c_val)
                elif hasattr(self, key):
                    setattr(self, key, val)

            # Ensure all fish and bait keys exist
            for name in FISH:
                self.fish.setdefault(name, 0)
            for name in BAIT_BUY_PRICES:
                self.bait.setdefault(name, 0)

            self._emit("Game progress restored!", "positive")
            return True
        except (OSError, pickle.PickleError, EOFError, KeyError, TypeError, ValueError):
            self._emit("Save file could not be loaded.", "negative")
            return False

    # ============================================================
    # FARM LEVEL PROGRESSION
    # ============================================================

    def check_level_up(self):
        if self.xp >= 500 * self.lvl and self.g >= WIN_GOLD * self.lvl:
            self.lvl += 1
            self.xp = 0
            self.save_game()

            unlocks = {
                2: "NEW UNLOCK: Bakery shop, cake & whipped cream!",
                3: "NEW UNLOCK: Chicken coop!",
                4: "NEW UNLOCK: Farm upgrades!",
                5: "NEW UNLOCK: Cow shed & bakery upgrades!",
                9: "NEW UNLOCK: Corn farming & corn bread!",
                10: "NEW UNLOCK: Gem mining & Fishing Adventure!",
            }
            msg = f"Farm Level {self.lvl} reached! Next gold target: {WIN_GOLD * self.lvl}."
            if self.lvl in unlocks:
                msg += f" {unlocks[self.lvl]}"
            self._emit(msg, "positive")

    # ============================================================
    # FARM & BAKERY ACTIONS
    # ============================================================

    async def wheat(self):
        if self.w >= MAX_WHEAT:
            return self._emit("Your wheat storage is full!", "warning")
        if self.g < 1:
            return self._emit("You need 1 gold!", "warning")

        amount = min(1 + self.f_upgrade, MAX_WHEAT - self.w)
        wait_time = max(0.1, 2 - 0.33 * self.f_upgrade)
        self.g -= 1
        self.active_tasks += 1
        self._emit(f"Planting {amount} wheat ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.w = min(MAX_WHEAT, self.w + amount)
        self.active_tasks -= 1
        self._emit(f"Harvested {amount} wheat!", "positive")

    async def flour(self):
        if self.f >= MAX_FLOUR:
            return self._emit("Your flour storage is full!", "warning")
        if self.w < 1 or self.g < 4:
            return self._emit("You need 1 wheat and 4 gold!", "warning")

        self.w -= 1
        self.g -= 4
        self.active_tasks += 1
        self._emit("Milling 1 flour (5.0s)...")

        await asyncio.sleep(5)
        self.f = min(MAX_FLOUR, self.f + 1)
        self.xp += 2
        self.active_tasks -= 1
        self._emit("Milled 1 flour!", "positive")
        self.check_level_up()

    async def bread(self):
        if self.b >= MAX_BREAD:
            return self._emit("Your bread storage is full!", "warning")
        amount = min(1 + self.b_upgrade, MAX_BREAD - self.b)
        if self.f < amount:
            return self._emit(f"You need {amount} flour!", "warning")
        if self.g < amount * 5:
            return self._emit(f"You need {amount * 5} gold!", "warning")

        wait_time = max(0.1, 5 - self.b_upgrade)
        self.f -= amount
        self.g -= amount * 5
        self.active_tasks += 1
        self._emit(f"Baking {amount} bread ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.b = min(MAX_BREAD, self.b + amount)
        self.xp += amount * 3
        self.active_tasks -= 1
        self._emit(f"Baked {amount} bread!", "positive")
        self.check_level_up()

    async def plant_corn(self):
        if self.lvl < 9:
            return self._emit("Corn unlocks at level 9!", "warning")
        if self.corn >= MAX_CORN:
            return self._emit("Your corn storage is full!", "warning")
        if self.g < 25:
            return self._emit("You need 25 gold!", "warning")

        amount = min(1 + self.f_upgrade, MAX_CORN - self.corn)
        wait_time = max(0.1, 5 - self.f_upgrade)
        self.g -= 25
        self.active_tasks += 1
        self._emit(f"Growing {amount} corn ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.corn = min(MAX_CORN, self.corn + amount)
        self.xp += amount * 5
        self.active_tasks -= 1
        self._emit(f"Grew {amount} corn!", "positive")
        self.check_level_up()

    async def f_egg(self):
        if self.lvl < 3:
            return self._emit("Chicken coop unlocks at level 3!", "warning")

        if self.coop == 0:
            if self.g < 200:
                return self._emit("You need 200 gold to buy a chicken coop!", "warning")
            self.g -= 200
            self.active_tasks += 1
            self._emit("Building chicken coop (10.0s)...")
            await asyncio.sleep(10)
            self.coop += 1
            self.active_tasks -= 1
            return self._emit("Bought a chicken coop! You can now collect eggs for 10 gold.", "positive")

        if self.eg >= MAX_EGG:
            return self._emit("Your egg storage is full!", "warning")
        if self.g < 10:
            return self._emit("You need 10 gold to collect eggs!", "warning")

        amount = min(self.coop * (1 + self.f_upgrade), MAX_EGG - self.eg)
        wait_time = max(0.1, 3 - 0.50 * self.f_upgrade)
        self.g -= 10
        self.active_tasks += 1
        self._emit(f"Collecting {amount} eggs ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.eg = min(MAX_EGG, self.eg + amount)
        self.active_tasks -= 1
        self._emit(f"Collected {amount} eggs!", "positive")

    async def f_cream(self):
        if self.lvl < 5:
            return self._emit("Cow shed unlocks at level 5!", "warning")

        if self.barn == 0:
            if self.g < 250:
                return self._emit("You need 250 gold to buy a cow shed!", "warning")
            self.g -= 250
            self.active_tasks += 1
            self._emit("Building cow shed (12.0s)...")
            await asyncio.sleep(12)
            self.barn += 1
            self.active_tasks -= 1
            return self._emit("Bought a cow shed! You can now collect cream for 15 gold.", "positive")

        if self.cre >= MAX_CREAM:
            return self._emit("Your cream storage is full!", "warning")
        if self.g < 15:
            return self._emit("You need 15 gold to collect cream!", "warning")

        amount = min(self.barn * (1 + self.f_upgrade), MAX_CREAM - self.cre)
        wait_time = max(0.1, 5 - self.f_upgrade)
        self.g -= 15
        self.active_tasks += 1
        self._emit(f"Collecting {amount} cream ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.cre = min(MAX_CREAM, self.cre + amount)
        self.active_tasks -= 1
        self._emit(f"Collected {amount} cream!", "positive")

    async def corn_bread(self):
        if self.lvl < 9:
            return self._emit("Corn bread unlocks at level 9!", "warning")
        if self.corn_b >= MAX_CORN_BREAD:
            return self._emit("Your corn bread storage is full!", "warning")

        amount = min(1 + self.b_upgrade, MAX_CORN_BREAD - self.corn_b)
        if self.corn < amount * 2:
            return self._emit(f"You need {amount * 2} corn!", "warning")
        if self.su < amount * 2:
            return self._emit(f"You need {amount * 2} sugar!", "warning")
        if self.f < amount * 2:
            return self._emit(f"You need {amount * 2} flour!", "warning")
        if self.g < amount * 20:
            return self._emit(f"You need {amount * 20} gold!", "warning")

        wait_time = max(0.1, 8 - self.b_upgrade)
        self.corn -= amount * 2
        self.su -= amount * 2
        self.f -= amount * 2
        self.g -= amount * 20
        self.active_tasks += 1
        self._emit(f"Baking {amount} corn bread ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.corn_b = min(MAX_CORN_BREAD, self.corn_b + amount)
        self.xp += amount * 15
        self.active_tasks -= 1
        self._emit(f"Baked {amount} corn bread!", "positive")
        self.check_level_up()

    async def whipped_cream(self):
        if self.lvl < 2:
            return self._emit("Whipped cream unlocks at level 2!", "warning")
        if self.wc >= MAX_WHIPPED_CREAM:
            return self._emit("Whipped cream storage is full!", "warning")

        amount = min(1 + self.b_upgrade, MAX_WHIPPED_CREAM - self.wc)
        if self.g < 50:
            return self._emit("You need 50 gold!", "warning")
        if self.cre < amount:
            return self._emit(f"You need {amount} cream!", "warning")
        if self.su < amount:
            return self._emit(f"You need {amount} sugar!", "warning")

        wait_time = max(0.1, 7 - self.b_upgrade * 1.5)
        self.g -= 50
        self.cre -= amount
        self.su -= amount
        self.active_tasks += 1
        self._emit(f"Making {amount} whipped cream ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.wc = min(MAX_WHIPPED_CREAM, self.wc + amount)
        self.xp += amount * 15
        self.active_tasks -= 1
        self._emit(f"Made {amount} whipped cream!", "positive")
        self.check_level_up()

    async def cake(self):
        if self.lvl < 2:
            return self._emit("Cake unlocks at level 2!", "warning")
        if self.ca >= MAX_CAKE:
            return self._emit("Cake storage is full!", "warning")

        amount = min(1 + self.b_upgrade, MAX_CAKE - self.ca)
        if self.g < amount * 25:
            return self._emit(f"You need {amount * 25} gold!", "warning")
        if self.b < amount:
            return self._emit(f"You need {amount} bread!", "warning")
        if self.eg < amount:
            return self._emit(f"You need {amount} eggs!", "warning")
        if self.su < amount:
            return self._emit(f"You need {amount} sugar!", "warning")
        if self.wc < amount:
            return self._emit(f"You need {amount} whipped cream!", "warning")

        wait_time = max(0.1, 10 - self.b_upgrade * 2)
        self.g -= amount * 25
        self.b -= amount
        self.eg -= amount
        self.su -= amount
        self.wc -= amount
        self.active_tasks += 1
        self._emit(f"Baking {amount} cake ({wait_time:.1f}s)...")

        await asyncio.sleep(wait_time)
        self.ca = min(MAX_CAKE, self.ca + amount)
        self.xp += amount * 30
        self.active_tasks -= 1
        self._emit(f"Baked {amount} cake!", "positive")
        self.check_level_up()

    async def upgrade_farm(self):
        if self.lvl < 4:
            return self._emit("Farm upgrades unlock at level 4!", "warning")
        cost = 500 + self.f_upgrade * 500
        if self.g < cost:
            return self._emit(f"You need {cost} gold!", "warning")

        self.g -= cost
        self.active_tasks += 1
        self._emit("Upgrading farm (10.0s)...")

        await asyncio.sleep(10)
        self.f_upgrade += 1
        self.active_tasks -= 1
        self._emit(f"Upgraded farm to level {self.f_upgrade}!", "positive")

    async def upgrade_bakery(self):
        if self.lvl < 5:
            return self._emit("Bakery upgrades unlock at level 5!", "warning")
        cost = 500 + self.b_upgrade * 500
        if self.g < cost:
            return self._emit(f"You need {cost} gold!", "warning")

        self.g -= cost
        self.active_tasks += 1
        self._emit("Upgrading bakery (10.0s)...")

        await asyncio.sleep(10)
        self.b_upgrade += 1
        self.active_tasks -= 1
        self._emit(f"Upgraded bakery to level {self.b_upgrade}!", "positive")

    async def mine(self):
        if self.lvl < 10:
            return self._emit("The mine unlocks at level 10!", "warning")
        if self.gem >= MAX_GEM:
            return self._emit("Your gem storage is full!", "warning")
        if self.g < 5:
            return self._emit("You need 5 gold to mine!", "warning")

        self.g -= 5
        self.active_tasks += 1
        self._emit("Mining for gems (5.0s)...")

        await asyncio.sleep(5)
        found = random.choice(GEM_FIND)
        self.active_tasks -= 1
        if found != "Nothing":
            self.gem = min(MAX_GEM, self.gem + 1)
            self._emit(f"You found a {found}!", "positive")
        else:
            self._emit("You found nothing!", "info")

    def sell_bread(self):
        if self.b >= 1:
            self.b -= 1
            self.g += 20
            self.xp += 15
            self._emit("Sold 1 bread for 20 gold!", "positive")
            self.check_level_up()
        else:
            self._emit("You need more bread!", "warning")

    def sell_cake(self):
        if self.ca >= 1:
            self.ca -= 1
            self.g += 150
            self.xp += 25
            self._emit("Sold 1 cake for 150 gold!", "positive")
            self.check_level_up()
        else:
            self._emit("You need more cake!", "warning")

    def sell_corn_b(self):
        if self.lvl < 9:
            return self._emit("Corn bread unlocks at level 9!", "warning")
        if self.corn_b >= 1:
            self.corn_b -= 1
            self.g += 220
            self.xp += 10
            self._emit("Sold 1 corn bread for 220 gold!", "positive")
            self.check_level_up()
        else:
            self._emit("You need more corn bread!", "warning")

    def sell_gem(self):
        if self.lvl < 10:
            return self._emit("Gem selling unlocks at level 10!", "warning")
        if self.gem > 0:
            self.gem -= 1
            self.g += 500
            self._emit("Sold 1 gem for 500 gold!", "positive")
            self.check_level_up()
        else:
            self._emit("You have no gems to sell!", "warning")

    def buy_egg(self):
        if self.eg >= MAX_EGG:
            return self._emit("Egg storage is full!", "warning")
        if self.g < 20:
            return self._emit("You need 20 gold!", "warning")
        self.g -= 20
        self.eg += 1
        self._emit("Purchased 1 egg!", "positive")

    def buy_cream(self):
        if self.cre >= MAX_CREAM:
            return self._emit("Cream storage is full!", "warning")
        if self.g < 30:
            return self._emit("You need 30 gold!", "warning")
        self.g -= 30
        self.cre += 1
        self._emit("Purchased 1 cream!", "positive")

    def buy_sugar(self):
        if self.su >= MAX_SUGAR:
            return self._emit("Sugar storage is full!", "warning")
        if self.g < 10:
            return self._emit("You need 10 gold!", "warning")
        self.g -= 10
        self.su += 1
        self._emit("Purchased 1 sugar!", "positive")

    # ============================================================
    # FISHING HELPERS & PROGRESSION (UNLOCKS AT FARM LEVEL 10)
    # ============================================================

    def bait_used(self):
        return sum(self.bait.values())

    def fish_used(self, family):
        return sum(
            amount for name, amount in self.fish.items()
            if FISH[name]["family"] == family
        )

    def available_locations(self):
        return [
            loc for loc, req in LOCATION_REQUIREMENTS.items()
            if req["level"] <= self.f_lvl and loc in self.licenses
        ]

    def check_fishing_level_up(self):
        leveled = False
        while self.f_xp >= 500 * self.f_lvl and self.cash >= 500 * self.f_lvl:
            required_xp = 500 * self.f_lvl
            self.f_lvl += 1
            self.f_xp -= required_xp
            self.depth += 1
            self.accuracy += 5
            self.strength += 1
            self.skill += 1
            leveled = True

            unlocks = {
                2: "Medium pond, Good rod, Medium line",
                3: "Large pond, Small boat, Advanced rod, Strong line",
                4: "Lake, Medium boat, Great rod",
                5: "Great lake, Large boat, Awesome rod",
                6: "Legendary rod, Legendary fish",
            }
            msg = (
                f"Fishing Level {self.f_lvl}! "
                f"(Depth {self.depth}, Acc {self.accuracy}, Str {self.strength}, Skill {self.skill})"
            )
            if self.f_lvl in unlocks:
                msg += f" — Unlocked: {unlocks[self.f_lvl]}"
            self._emit(msg, "positive")

        if leveled:
            self.save_game()

    # ============================================================
    # FISHING TIMED ACTIONS (ASYNC)
    # ============================================================

    async def gather_bait(self, kind="worms"):
        if self.lvl < 10:
            return self._emit("Fishing unlocks at Farm Level 10!", "warning")
        if self.bait_used() >= self.bait_capacity:
            return self._emit("Your bait storage is full!", "warning")

        possible = (
            ["small worm", "medium worm", "large worm", None, None]
            if kind == "worms"
            else ["small insect", "medium insect", "large insect", None, None]
        )

        self.active_tasks += 1
        self._emit(f"Searching for {kind} (2.0s)...")
        await asyncio.sleep(2)
        self.active_tasks -= 1

        if self.bait_used() >= self.bait_capacity:
            return self._emit("Your bait storage filled up while gathering!", "warning")

        result = random.choice(possible)
        if result is None:
            return self._emit(f"You didn't find any {kind}.", "info")

        self.bait[result] += 1
        self.f_xp += 2
        self._emit(f"Collected a {result}! (+2 Fishing XP)", "positive")
        self.check_fishing_level_up()

    async def fish_at(self, location: str, preferred_bait: str = "auto"):
        if self.lvl < 10:
            return self._emit("Fishing unlocks at Farm Level 10!", "warning")
        if self.rod is None:
            return self._emit("Buy and equip a fishing rod first!", "warning")
        if location not in self.available_locations():
            return self._emit("You do not have access to this location.", "warning")

        req_boats = LOCATION_REQUIREMENTS[location]["boats"]
        if req_boats and self.boat not in req_boats:
            return self._emit(f"You need a {' or '.join(req_boats)} to fish at {location.title()}!", "warning")

        fish_name = random.choice(LOCATIONS[location])
        if fish_name is None:
            self.active_tasks += 1
            self._emit(f"Casting at {location.title()} (3.0s)...")
            await asyncio.sleep(3)
            self.active_tasks -= 1
            return self._emit("Nothing bit your hook.", "info")

        fish_info = FISH[fish_name]

        if self.depth < fish_info["depth"]:
            return self._emit(f"A fish stirred deep below (needs Depth {fish_info['depth']}).", "warning")

        if fish_info["strength"] > LINES[self.line]["strength"]:
            return self._emit("Your fishing line is too weak for the fish here!", "warning")

        if fish_info["strength"] > RODS[self.rod]["strength"]:
            return self._emit("Your rod isn't strong enough for the fish here!", "warning")

        # Match required bait tier
        valid_baits = BAIT_TIERS[fish_info["bait"]]
        chosen_bait = None

        if preferred_bait != "auto":
            if preferred_bait not in valid_baits:
                return self._emit(
                    f"A {fish_info['bait']}-tier bait is needed here (selected {preferred_bait} won't work).",
                    "warning",
                )
            if self.bait.get(preferred_bait, 0) <= 0:
                return self._emit(f"You are out of {preferred_bait}!", "warning")
            chosen_bait = preferred_bait
        else:
            for candidate in valid_baits:
                if self.bait.get(candidate, 0) > 0:
                    chosen_bait = candidate
                    break
            if chosen_bait is None:
                return self._emit(f"You need {fish_info['bait']} bait ({', '.join(valid_baits)})!", "warning")

        family = fish_info["family"]
        if self.fish_used(family) >= self.fish_capacity[family]:
            return self._emit(f"Your {family} storage is full!", "warning")

        # Consume bait upfront and start async cast
        self.bait[chosen_bait] -= 1
        self.active_tasks += 1
        self._emit(f"Casting at {location.title()} using {chosen_bait} (3.0s)...")

        await asyncio.sleep(3)
        self.active_tasks -= 1

        accuracy_bonus = self.accuracy + RODS[self.rod]["accuracy"]
        catch_chance = min(95, 60 + accuracy_bonus // 4)

        if random.randint(1, 100) > catch_chance:
            return self._emit("The fish got away!", "warning")

        if self.fish_used(family) >= self.fish_capacity[family]:
            return self._emit(f"You landed a {fish_name.title()}, but your {family} tank was full!", "warning")

        self.fish[fish_name] += 1
        self.total_caught += 1
        self.f_xp += fish_info["xp"]
        self._emit(
            f"Caught a {fish_name.title()} (${fish_info['value']}, +{fish_info['xp']} Fishing XP)!",
            "positive",
        )
        self.check_fishing_level_up()

    # ============================================================
    # FISHING SHOP, MARKET & CURRENCY EXCHANGE
    # ============================================================

    def buy_rod(self, name: str):
        if name not in RODS:
            return
        info = RODS[name]
        if self.f_lvl < info["level"]:
            return self._emit(f"Requires Fishing Level {info['level']}!", "warning")
        if self.rod == name:
            return self._emit("You already own this rod.", "info")
        if self.cash < info["price"]:
            return self._emit(f"You need ${info['price']} cash!", "warning")
        self.cash -= info["price"]
        self.rod = name
        self._emit(f"Equipped {name.title()}!", "positive")

    def buy_line(self, name: str):
        if name not in LINES:
            return
        info = LINES[name]
        if self.f_lvl < info["level"]:
            return self._emit(f"Requires Fishing Level {info['level']}!", "warning")
        if self.line == name:
            return self._emit("You already use this line.", "info")
        if self.cash < info["price"]:
            return self._emit(f"You need ${info['price']} cash!", "warning")
        self.cash -= info["price"]
        self.line = name
        self._emit(f"Equipped {name.title()} fishing line!", "positive")

    def buy_boat(self, name: str):
        if name not in BOATS:
            return
        info = BOATS[name]
        if self.f_lvl < info["level"]:
            return self._emit(f"Requires Fishing Level {info['level']}!", "warning")
        if self.boat == name:
            return self._emit("You already own this boat.", "info")
        if self.cash < info["price"]:
            return self._emit(f"You need ${info['price']} cash!", "warning")
        self.cash -= info["price"]
        self.boat = name
        self._emit(f"Purchased {name.title()}!", "positive")

    def buy_license(self, location: str):
        if location not in LOCATION_REQUIREMENTS:
            return
        req = LOCATION_REQUIREMENTS[location]
        if location in self.licenses:
            return self._emit("License already owned.", "info")
        if self.f_lvl < req["level"]:
            return self._emit(f"Requires Fishing Level {req['level']}!", "warning")
        if self.cash < req["price"]:
            return self._emit(f"You need ${req['price']} cash!", "warning")
        self.cash -= req["price"]
        self.licenses.append(location)
        self._emit(f"Unlocked {location.title()} license!", "positive")

    def buy_fishing_bait(self, name: str, amount: int = 1):
        if name not in BAIT_BUY_PRICES or amount <= 0:
            return
        if self.bait_used() + amount > self.bait_capacity:
            return self._emit("Not enough bait storage!", "warning")
        total = BAIT_BUY_PRICES[name] * amount
        if self.cash < total:
            return self._emit(f"You need ${total} cash!", "warning")
        self.cash -= total
        self.bait[name] += amount
        self._emit(f"Bought {amount}x {name.title()} for ${total}!", "positive")

    def buy_fishing_storage(self):
        price = 200 + self.storage_upgrades * 200
        if self.cash < price:
            return self._emit(f"You need ${price} cash!", "warning")
        self.cash -= price
        self.storage_upgrades += 1
        for family in self.fish_capacity:
            self.fish_capacity[family] += 5
        self.bait_capacity += 10
        self._emit("Upgraded fish tanks (+5 each) & bait box (+10)!", "positive")

    def sell_individual_fish(self, name: str, amount: int = 1):
        if name not in self.fish or self.fish[name] < amount:
            return self._emit(f"You don't have {amount}x {name.title()}!", "warning")
        earnings = FISH[name]["value"] * amount
        xp_gain = FISH[name]["xp"] // 2 * amount
        self.fish[name] -= amount
        self.cash += earnings
        self.f_xp += xp_gain
        self.total_sold += amount
        self._emit(f"Sold {amount}x {name.title()} for ${earnings}!", "positive")
        self.check_fishing_level_up()

    def sell_all_fish(self):
        total = 0
        sold = 0
        for name, qty in self.fish.items():
            if qty > 0:
                total += FISH[name]["value"] * qty
                sold += qty
                self.fish[name] = 0

        if sold == 0:
            return self._emit("You don't have any fish to sell!", "warning")

        self.cash += total
        self.f_xp += sold * 2
        self.total_sold += sold
        self._emit(f"Sold {sold} fish for ${total} (+{sold * 2} Fishing XP)!", "positive")
        self.check_fishing_level_up()

    def sell_fishing_bait(self, name: str, amount: int = 1):
        if name not in self.bait or self.bait[name] < amount:
            return self._emit(f"You don't have {amount}x {name.title()}!", "warning")
        earnings = BAIT_SELL_PRICES[name] * amount
        self.bait[name] -= amount
        self.cash += earnings
        self.f_xp += 2 * amount
        self._emit(f"Sold {amount}x {name.title()} for ${earnings}!", "positive")
        self.check_fishing_level_up()

    def exchange_gold_to_cash(self, amount: int = 100):
        if self.lvl < 10:
            return self._emit("Unlocks at Farm Level 10!", "warning")
        if self.g < amount:
            return self._emit(f"You need {amount} Farm Gold!", "warning")
        self.g -= amount
        self.cash += amount
        self._emit(f"Exchanged {amount} Farm Gold → ${amount} Fishing Cash!", "positive")
        self.check_fishing_level_up()

    def exchange_cash_to_gold(self, amount: int = 100):
        if self.lvl < 10:
            return self._emit("Unlocks at Farm Level 10!", "warning")
        if self.cash < amount:
            return self._emit(f"You need ${amount} Fishing Cash!", "warning")
        self.cash -= amount
        self.g += amount
        self._emit(f"Exchanged ${amount} Fishing Cash → {amount} Farm Gold!", "positive")
        self.check_level_up()
