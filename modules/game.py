import json
import random
from pathlib import Path

Str = 10
Dex = 10
Cha = 10
Int = 10
Wis = 10

Silver = 100
Gold = 0
Platinum = 0
Gem = 0
Art = 0
Class = ""
Lvl = 1
Spd = Dex + Lvl // 2
Type = ""
defe = Dex + 5
action = ""
skill = ""
exp = 0
hp = Wis + defe + Lvl * 10
turn = 0
m_turn = 0
m_str = 0
m_hp = 0
m_def = 0
m_spd = 0
char = False

STATE_KEYS = (
    "Str", "Dex", "Cha", "Int", "Wis",
    "Silver", "Gold", "Platinum", "Gem", "Art",
    "Class", "Lvl", "Spd", "Type", "defe",
    "action", "skill", "exp", "hp",
    "turn", "m_turn", "m_str", "m_hp", "m_def", "m_spd",
    "char",
)


def save_state(filepath: str | Path = "savegame.json") -> None:
    state = {key: globals()[key] for key in STATE_KEYS}
    with Path(filepath).open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def load_state(filepath: str | Path = "savegame.json") -> bool:
    path = Path(filepath)
    if not path.exists():
        return False
    with path.open("r", encoding="utf-8") as f:
        state = json.load(f)
    for key in STATE_KEYS:
        if key in state:
            globals()[key] = state[key]
    return True


LOOT_TABLE = [
    "Silver", "Silver", "Silver", "Silver",
    "Gold", "Gold", "Gold",
    "Gem", "Gem",
    "Art",
]

GEM_TYPES = ["Ruby", "Sapphire", "Diamond", "Emerald", "Onyx"]
ART_TYPES = ["Magic", "Melee", "Ranged", "Martial"]


def Arty():
    global Art, Str, defe, Dex, Int, Wis
    amount = random.randint(1, 3)
    Art += amount
    for _ in range(amount):
        art_type = random.choice(ART_TYPES)
        if art_type == "Martial":
            Str += 5
            defe += 5
            print(f"Your Martial artifact raises your Strength to {Str} and your Defense to {defe}\n")
        elif art_type == "Ranged":
            Dex += 5
            Int += 5
            print(f"Your Ranged Artifact raised your Intelligence to {Int} and your Dexterity to {Dex}\n")
        elif art_type == "Magic":
            Wis += 5
            Int += 5
            print(f"Your Magical Artifact raised your Intelligence to {Int} and your Wisdom to {Wis}\n")
        elif art_type == "Melee":
            Str += 5
            Wis += 5
            print(f"Your Melee Artifact raised your Strength to {Str} and your Wisdom to {Wis}\n")


def creation():
    global Type, Class, Str, Dex, Int, Wis, defe, Spd, action, skill, hp
    chosen_type = input("What type of character are you playing? Melee or Ranged? ").lower().strip()
    if chosen_type not in ("melee", "ranged"):
        print("Invalid Selection")
        return
    Type = chosen_type
    action = Type
    if Type == "melee":
        bonus = random.randint(1, 7)
        Str += bonus
    elif Type == "ranged":
        bonus = random.randint(1, 7)
        Dex += bonus

    chosen_class = input("Which Class are you Playing: Magic or Martial? ").lower().strip()
    if chosen_class not in ("magic", "martial"):
        print("Invalid Selection")
        return
    Class = chosen_class
    if Class == "magic":
        bonus = random.randint(1, 7)
        if Type == "melee":
            Wis += bonus
            skill = "Beast"
        elif Type == "ranged":
            Int += bonus
            skill = "Spell"
    elif Class == "martial":
        bonus = random.randint(1, 7)
        if Type == "melee":
            defe += bonus
            skill = "Block"
        elif Type == "ranged":
            Spd += bonus
            skill = "Dodge"

    hp = Wis + defe + Lvl * 10


def kill():
    global exp, hp, Lvl, Str, defe, Wis, Int
    gained_exp = Cha * Lvl
    exp += gained_exp
    print(f"You gained {gained_exp} experience")
    healed_hp = Cha * Lvl
    hp += healed_hp
    print(f"You healed {healed_hp} Hit Points")

    if exp >= 100 * Lvl:
        exp = 0
        Lvl += 1
        choice = input("Choose a bonus: Strength, Defense, Magic, or Dexterity? ").lower().strip()
        if choice == "strength":
            Str += 1
            print(f"Your Strength is now {Str}")
        elif choice == "defense":
            defe += 1
            print(f"Your Defense is now {defe}")
        elif choice == "magic":
            if Type == "melee":
                Wis += 1
                print(f"Your Wisdom is now {Wis}")
            elif Type == "ranged":
                Int += 1
                print(f"Your Intelligence is now {Int}")


def Gems():
    global Gem, Str, Dex, Int, Wis, defe
    g = random.randint(1, 5)
    Gem += g
    for _ in range(g):
        gem_name = random.choice(GEM_TYPES)
        print(f"You just found a {gem_name} Gem")
        if gem_name == "Ruby":
            Str += 2
            print(f"Your Strength is now {Str}\n")
        elif gem_name == "Sapphire":
            Dex += 2
            print(f"Your Dexterity is now {Dex}\n")
        elif gem_name == "Diamond":
            Int += 2
            print(f"Your Intelligence is now {Int}\n")
        elif gem_name == "Emerald":
            Wis += 2
            print(f"Your Wisdom is now {Wis}\n")
        elif gem_name == "Onyx":
            defe += 2
            print(f"Your Defense is now {defe}\n")


def loot():
    global Silver, Str, defe, Gold, Dex, Wis, Int
    drop = random.choice(LOOT_TABLE).strip()
    bonus = random.randint(2, 101)

    if drop == "Silver":
        Silver += bonus
        print(f"You found {bonus} Silver!")
        if Silver >= 100:
            choice = input("Would you like to buy a bonus? Yes or No? ").lower().strip()
            if choice == "yes":
                c2 = input("What Silver Bonus would you like? Defense, Strength, or Dexterity? ").lower().strip()
                if c2 == "defense":
                    defe += 1
                    Silver -= 100
                elif c2 == "strength":
                    Str += 1
                    Silver -= 100
                elif c2 == "dexterity":
                    Dex += 1
                    Silver -= 100
                else:
                    print("Invalid Selection!")

    elif drop == "Gold":
        gained_gold = bonus // 2
        Gold += gained_gold
        print(f"You found {gained_gold} Gold!")
        if Gold >= 50:
            choice = input("Would you like to buy a bonus? yes or no: ").lower().strip()
            if choice == "yes":
                c2 = input("Which Gold bonus would you like to buy: Wisdom or Intelligence? ").lower().strip()
                if c2 == "wisdom":
                    Wis += 1
                    Gold -= 50
                elif c2 == "intelligence":
                    Int += 1
                    Gold -= 50

    elif drop == "Gem":
        Gems()

    elif drop == "Art":
        Arty()


def spawn():
    global m_hp, m_str, m_def, m_spd, m_turn
    m_turn = 0
    low_hp = Lvl * 20
    high_hp = low_hp + 100
    m_hp = random.randint(low_hp, high_hp)

    low_str = Str // 2
    high_str = low_str + 50
    m_str = random.randint(low_str, high_str)

    low_def = defe // 2
    high_def = defe + 50
    m_def = random.randint(low_def, high_def)

    m_spd = random.randint(1, 20)
    print(f"\nA monster appears! (HP: {m_hp}, STR: {m_str}, DEF: {m_def}, SPD: {m_spd})")


def m_atk(defense_mode: str | None = None):
    global m_hp, hp, m_turn

    if defense_mode == "dodge":
        roll = random.randint(1, 20) + Spd
        target = m_spd + 10
        if roll > target:
            print(f"You dodge the attack! (roll {roll} vs {target})")
            m_turn += 1
            return
        print(f"Your dodge failed! (roll {roll} vs {target})")

    effective_def = defe * 2 if defense_mode == "block" else defe

    if m_str > effective_def:
        dmg = m_str - effective_def
        hp -= dmg
        print(f"The enemy hits you for {dmg} damage! Your HP is {hp}")
    elif m_str < effective_def:
        dmg = effective_def - m_str
        m_hp -= dmg
        print(f"Your defense deflects the blow, dealing {dmg} damage back!")
    elif m_str == effective_def and m_str < Str:
        m_hp -= Str - m_str

    m_turn += 1
    if m_turn >= 6 and (Str >= m_str or m_def >= effective_def):
        enrage_dmg = (Lvl * 10) // 2 if defense_mode == "block" else Lvl * 10
        hp -= enrage_dmg
        print(f"The enemy enrages on turn {m_turn} for {enrage_dmg} damage!")


def status():
    print("■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■")
    print(f"Your Hit Point total is at {hp}")
    print(f"Your Speed is at {Spd}")
    print(f"Your Defense is at {defe}")
    print(f"Your Strength is at {Str}")
    print(f"Your Dexterity is at {Dex}")
    print(f"Your Intelligence is at {Int}")
    print(f"Your Wisdom is at {Wis}")
    print(f"You have {Silver} Silver")
    print(f"You have {Gold} Gold")
    print(f"You have {Platinum} Platinum")
    print(f"You have {Gem} Gems")
    print(f"You have {Art} Artifacts")
    print(f"You have {exp} Experience Points")
    print(f"You are at Level {Lvl}")
    print(f"It is currently turn {turn}")
    print(f"Your enemy is currently on turn {m_turn}")


def attack():
    global m_hp
    if Type == "melee":
        if Str >= m_def:
            m_hp -= max(1, Str - m_def)
            print(f"You hit your enemy; it is now at {m_hp} hit points\n")
        else:
            print("You miss your attack")
    elif Type == "ranged":
        if Dex >= m_def:
            m_hp -= max(1, Dex - m_def)
            print(f"You strike your enemy from afar; it's down to {m_hp} hit points\n")
        else:
            print("You miss your attack")


def magic():
    global m_hp
    if skill == "Beast":
        if Str >= m_def or Wis >= m_def:
            m_hp -= max(0, Str - m_def)
            m_hp -= max(0, Wis - m_def)
            print(f"You rend your enemy with your Beast claws; it's at {m_hp} hit points\n")
        else:
            print("Your Beast attack failed to pierce their defense!")
    elif skill == "Spell":
        if Int >= m_def or Int >= m_str:
            m_hp -= max(0, Int - m_def)
            m_hp -= max(0, Int - m_str)
            print(f"You blast your foe with magic; it's at {m_hp} hit points\n")
        else:
            print("Your Spell fizzled against the enemy!")


def _prompt_count(prompt: str, maximum: int) -> int:
    raw = input(prompt).lower().strip()
    if raw == "max":
        return maximum
    try:
        value = int(raw)
    except ValueError:
        return 0
    if value <= 0 or value > maximum:
        return 0
    return value


def _shop_convert():
    global Silver, Gold, Platinum
    print("\nRates: 10 Silver -> 1 Gold | 50 Gold -> 1 Platinum")
    choice = input("Convert [s]ilver to Gold, [g]old to Platinum, or [b]ack? ").lower().strip()
    if choice in ("s", "silver"):
        max_batches = Silver // 10
        if max_batches == 0:
            print("Need at least 10 Silver.")
            return
        batches = _prompt_count(f"How many batches of 10 Silver (1-{max_batches}, or max)? ", max_batches)
        if batches == 0:
            print("Invalid amount.")
            return
        Silver -= batches * 10
        Gold += batches
        print(f"Converted {batches * 10} Silver into {batches} Gold.")
    elif choice in ("g", "gold"):
        max_batches = Gold // 50
        if max_batches == 0:
            print("Need at least 50 Gold.")
            return
        batches = _prompt_count(f"How many batches of 50 Gold (1-{max_batches}, or max)? ", max_batches)
        if batches == 0:
            print("Invalid amount.")
            return
        Gold -= batches * 50
        Platinum += batches
        print(f"Converted {batches * 50} Gold into {batches} Platinum.")


def _shop_buy():
    global Platinum, hp
    stat_map = {
        "str": ("Str", "Strength"),
        "dex": ("Dex", "Dexterity"),
        "cha": ("Cha", "Charisma"),
        "int": ("Int", "Intelligence"),
        "wis": ("Wis", "Wisdom"),
        "spd": ("Spd", "Speed"),
        "def": ("defe", "Defense"),
    }
    print("\nPlatinum Upgrades:")
    print("  [1] +2 to a stat (1 Platinum): str, dex, cha, int, wis, spd, def")
    print("  [2] +25 Max/Current HP & Full Restore (1 Platinum)")
    print("  [3] Mystery Artifact roll (3 Platinum)")
    print("  [b] Back")
    pick = input("Choose upgrade: ").lower().strip()

    if pick == "1":
        if Platinum < 1:
            print("Not enough Platinum.")
            return
        stat_key = input("Which stat (str, dex, cha, int, wis, spd, def)? ").lower().strip()
        if stat_key not in stat_map:
            print("Invalid stat.")
            return
        var_name, label = stat_map[stat_key]
        Platinum -= 1
        globals()[var_name] += 2
        print(f"{label} increased by 2 (now {globals()[var_name]}).")
    elif pick == "2":
        if Platinum < 1:
            print("Not enough Platinum.")
            return
        Platinum -= 1
        max_hp = Wis + defe + Lvl * 10 + 25
        hp = max_hp
        print(f"HP restored and boosted to {hp}.")
    elif pick == "3":
        if Platinum < 3:
            print("Not enough Platinum.")
            return
        Platinum -= 3
        Arty()


def _shop_sell():
    global Gem, Gold
    if Gem <= 0:
        print("You have no Gems to sell.")
        return
    count = _prompt_count(f"Sell how many Gems for 15 Gold each (1-{Gem}, or max)? ", Gem)
    if count == 0:
        print("Invalid amount.")
        return
    Gem -= count
    earned = count * 15
    Gold += earned
    print(f"Sold {count} Gem(s) for {earned} Gold.")


def shop():
    while True:
        print(f"\n--- Platinum Shop | Silver: {Silver} | Gold: {Gold} | Platinum: {Platinum} | Gems: {Gem} ---")
        choice = input("[C]onvert, [B]uy, [S]ell Gems, or [L]eave? ").lower().strip()
        if choice in ("c", "convert"):
            _shop_convert()
        elif choice in ("b", "buy"):
            _shop_buy()
        elif choice in ("s", "sell"):
            _shop_sell()
        elif choice in ("l", "leave", "q", "quit"):
            break
        else:
            print("Invalid selection.")


def battle_loop():
    global turn
    spawn()

    if m_spd > Spd:
        print("The monster is faster and strikes first!")
        m_atk()
        if hp <= 0:
            print("Game Over! You have fallen in battle.")
            return

    while m_hp > 0 and hp > 0:
        print(f"\n--- Turn {turn + 1} | Your HP: {hp} | Enemy HP: {m_hp} ---")
        c = input(f"Action ({action} / {skill}) or [st]atus, [sa]ve, [f]lee: ").lower().strip()

        defense_mode: str | None = None

        if c in ("st", "status"):
            status()
            continue
        if c in ("sa", "save"):
            save_state()
            print("Game saved.")
            continue
        if c in ("f", "flee"):
            if random.randint(1, 20) + Spd > m_spd + 8:
                print("You escaped the battle!")
                return
            print("You couldn't escape!")
            m_atk()
            if hp <= 0:
                break
            continue

        if c in ("melee", "ranged"):
            attack()
            turn += 1
        elif c in ("beast", "spell"):
            magic()
            turn += 1
        elif c == "block":
            print("You brace your guard, doubling your effective defense for this turn!")
            defense_mode = "block"
            turn += 1
        elif c == "dodge":
            print("You shift your weight, preparing to dodge the next blow!")
            defense_mode = "dodge"
            turn += 1
        else:
            print("Unknown action; you hesitate and lose your opening!")
            m_atk()
            if hp <= 0:
                break
            continue

        if m_hp <= 0:
            kill()
            loot()
            break

        m_atk(defense_mode=defense_mode)
        if hp <= 0:
            break

    if hp <= 0:
        print("Game Over! You have fallen in battle.")


def game_loop():
    while hp > 0:
        cmd = input("\n[F]ight, [S]hop, [St]atus, [Sa]ve, or [Q]uit? ").lower().strip()
        if cmd in ("f", "fight"):
            battle_loop()
        elif cmd in ("s", "shop"):
            shop()
        elif cmd in ("st", "status"):
            status()
        elif cmd in ("sa", "save"):
            save_state()
            print("Game saved.")
        elif cmd in ("q", "quit"):
            save_state()
            print("Progress saved. Goodbye!")
            break
        else:
            print("Invalid choice.")



from dataclasses import dataclass
from typing import Any

from architecture_bridge import can_claim_daily_lock, utc_day_state
from modules import ModuleSessionResult, record_module_exp_isolated

GAUNTLET_TIERS: tuple[tuple[int, str, int, int], ...] = (
    (1, "COMMON", 15, 0),
    (3, "UNCOMMON", 40, 0),
    (5, "RARE", 85, 1),
    (8, "EPIC", 160, 3),
    (12, "LEGENDARY", 300, 6),
    (16, "MYTHIC", 500, 12),
)


@dataclass
class GauntletRunResult:
    allowed: bool
    reason: str
    kills: int
    tier: str
    silver_reward: int
    gold_reward: int
    module_exp: int
    day_key: str
    next_reset_iso: str


def reward_tier_for_kills(kills: int) -> tuple[str, int, int]:
    """Map consecutive kills before defeat to (tier_name, silver, gold)."""
    count = max(0, int(kills))
    chosen = ("COMMON", 0, 0)
    for min_kills, tier_name, silver, gold in GAUNTLET_TIERS:
        if count >= min_kills:
            chosen = (tier_name, silver, gold)
    return chosen


class GauntletSession:
    """UTC-midnight-gated Gauntlet runner with isolated module EXP."""

    def __init__(self, module_name: str = "gauntlet") -> None:
        self.module_name = module_name
        self.kills = 0
        self.defeated = False

    def can_start(self, daily_locks: dict[str, str] | None, now: Any = None) -> bool:
        locks = daily_locks or {}
        return can_claim_daily_lock(locks.get(self.module_name), now=now)

    def record_kill(self, module_ledger: dict[str, int] | None = None, base_exp: int = 25) -> int:
        self.kills += 1
        exp_gain = max(10, int(base_exp) + (self.kills - 1) * 10)
        if isinstance(module_ledger, dict):
            record_module_exp_isolated(module_ledger, self.module_name, exp_gain)
        return exp_gain

    def finish_run(
        self,
        daily_locks: dict[str, str] | None,
        module_ledger: dict[str, int] | None = None,
        now: Any = None,
    ) -> GauntletRunResult:
        day_info = utc_day_state(now)
        day_key = day_info["day_key"]
        next_reset_iso = day_info["next_reset_iso"]
        locks = daily_locks if isinstance(daily_locks, dict) else {}

        if not can_claim_daily_lock(locks.get(self.module_name), now=now):
            return GauntletRunResult(
                allowed=False,
                reason="Gauntlet already completed today (resets at UTC midnight).",
                kills=self.kills,
                tier="NONE",
                silver_reward=0,
                gold_reward=0,
                module_exp=0,
                day_key=day_key,
                next_reset_iso=next_reset_iso,
            )

        locks[self.module_name] = day_key
        tier, silver, gold = reward_tier_for_kills(self.kills)
        run_exp = self.kills * 15
        if isinstance(module_ledger, dict):
            record_module_exp_isolated(module_ledger, self.module_name, run_exp)

        self.defeated = True
        return GauntletRunResult(
            allowed=True,
            reason="Gauntlet reward claimed.",
            kills=self.kills,
            tier=tier,
            silver_reward=silver,
            gold_reward=gold,
            module_exp=run_exp,
            day_key=day_key,
            next_reset_iso=next_reset_iso,
        )

    def to_session_result(self, result: GauntletRunResult) -> ModuleSessionResult:
        return ModuleSessionResult(
            module_name=self.module_name,
            module_exp=result.module_exp,
            rpg_silver=result.silver_reward,
            rpg_gold=result.gold_reward,
            reward_tier=result.tier,
            completed=result.allowed,
        )

if __name__ == "__main__":
    if not load_state():
        creation()
    game_loop()
    save_state()
