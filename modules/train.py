import random

import flet as ft

from architecture_bridge import can_claim_daily_lock, utc_day_state
from modules import record_module_exp_isolated


def sync_training_exhaustion(
    player: object,
    daily_locks: dict[str, str] | None,
    now=None,
) -> bool:
    """Sync player.exhausted with the UTC-midnight daily_locks entry for 'train'."""
    locks = daily_locks if isinstance(daily_locks, dict) else {}
    available = can_claim_daily_lock(locks.get("train"), now=now)
    exhausted = not available
    if hasattr(player, "exhausted"):
        player.exhausted = exhausted
    return exhausted


def consume_training_daily_lock(
    player: object,
    daily_locks: dict[str, str] | None,
    module_ledger: dict[str, int] | None = None,
    exp_gain: int = 20,
    now=None,
) -> str:
    """Mark training exhausted for the current UTC day and record isolated module EXP."""
    day_key = utc_day_state(now)["day_key"]
    if isinstance(daily_locks, dict):
        daily_locks["train"] = day_key
    if hasattr(player, "exhausted"):
        player.exhausted = True
    if isinstance(module_ledger, dict):
        record_module_exp_isolated(module_ledger, "train", max(0, int(exp_gain)))
    return day_key

def build_training_tab(page: ft.Page, player, current_town, add_faction_xp):
    # UI elements
    activity_dropdown = ft.Dropdown(
        label="Choose Training Activity",
        options=[
            ft.dropdown.Option("Weightlifting", "Weightlifting (+Str, Guards XP)"),
            ft.dropdown.Option("Knife-Juggling", "Knife-Juggling (+Dex, Merchants XP)"),
            ft.dropdown.Option("Studying", "Studying (+Int, Crown XP)"),
        ],
        value="Weightlifting",
        width=280,
    )
    npc_log = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, height=200)
    status_text = ft.Text(weight=ft.FontWeight.BOLD)

    # Check if the town has the right facility (customize these names to match your game)
    def has_facility(activity: str) -> bool:
        if activity in ("Weightlifting", "Knife-Juggling"):
            return current_town.has_training_center
        if activity == "Studying":
            return current_town.has_library
        return False

    def run_training(e):
        npc_log.controls.clear()

        if player.exhausted:
            npc_log.controls.append(
                ft.Text("You are too tired to work out today, come back tomorrow.")
            )
            page.update()
            return

        choice = activity_dropdown.value
        if not has_facility(choice):
            npc_log.controls.append(
                ft.Text(f"There is nowhere in {current_town.name} to do {choice.lower()}.")
            )
            page.update()
            return

        # Map each activity to its stat, faction, and flavor text
        config = {
            "Weightlifting": {
                "stat": "str",
                "stat_name": "Strength",
                "faction": "Guards",
                "hit": "That was a good lift.",
                "miss": "Not quite, you almost got it.",
                "done": "You had a good workout and your Strength improved by 1!",
            },
            "Knife-Juggling": {
                "stat": "dex",
                "stat_name": "Dexterity",
                "faction": "Merchants",
                "hit": "That was a great bit of knife juggling.",
                "miss": "Ooh you had a couple of mistakes, but you are getting the hang of it.",
                "done": "You did some great knife juggling and your Dexterity improved by 1!",
            },
            "Studying": {
                "stat": "int",
                "stat_name": "Intelligence",
                "faction": "Crown",
                "hit": "You did some awesome studying and learned something.",
                "miss": "You tried, but your studying didn't sink in.",
                "done": "Your study session really paid off; your Intelligence increased by 1!",
            },
        }[choice]

        # Scale target safely using current level
        lvl = player.lvl
        i = lvl + 5
        j = i * 2
        target = random.randint(i, j)
        rep = 0
        attempts = 0
        max_attempts = target * 3  # Prevents an infinite loop freezing Flet

        while rep < target and attempts < max_attempts:
            attempts += 1
            stat_val = getattr(player, config["stat"])
            if stat_val + random.randint(lvl, i) >= target:
                rep += 1
                npc_log.controls.append(ft.Text(config["hit"]))
            else:
                npc_log.controls.append(ft.Text(config["miss"]))

        if rep >= target:
            setattr(player, config["stat"], getattr(player, config["stat"]) + 1)
            npc_log.controls.append(ft.Text(config["done"], color=ft.Colors.GREEN))
            # Hook into your existing faction system (triggers downstream effects)
            add_faction_xp(config["faction"], amount=10)
            npc_log.controls.append(
                ft.Text(f"+10 {config['faction']} faction reputation.", italic=True)
            )
            consume_training_daily_lock(player, getattr(player, "daily_locks", None), getattr(player, "module_exp_ledger", None), exp_gain=25)
            status_text.value = "Status: Exhausted (resets at midnight)"
        else:
            npc_log.controls.append(
                ft.Text("You gave it your best shot, but ran out of steam for today.")
            )
            consume_training_daily_lock(player, getattr(player, "daily_locks", None), getattr(player, "module_exp_ledger", None), exp_gain=5)

        page.update()

    status_text.value = (
        "Status: Exhausted (resets at midnight)" if player.exhausted else "Status: Ready to train"
    )

    return ft.Container(
        content=ft.Column([
            ft.Text("Training Center / Library", size=18, weight=ft.FontWeight.BOLD),
            status_text,
            activity_dropdown,
            ft.ElevatedButton("Train", on_click=run_training),
            ft.Divider(),
            ft.Text("Trainer / Librarian:", weight=ft.FontWeight.W_600),
            npc_log,
        ]),
        padding=12,
    )

# Whenever your game clock advances to a new day:
def on_new_day(player):
    player.exhausted = False
