import inspect
import traceback

import farm_backend as fb
import flet as ft


def build_casino_view(page: ft.Page, backend, on_return_to_farm):
    # 1. Immediate Level 10 Gate
    if backend.lvl < 10:
        levels_left = 10 - backend.lvl
        return ft.Container(
            expand=True,
            padding=24,
            alignment=ft.Alignment(0, 0),
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=16,
                controls=[
                    ft.Icon(ft.Icons.LOCK_OUTLINE, size=64, color=ft.Colors.AMBER_400),
                    ft.Text("Tavern Casino Locked", size=24, weight=ft.FontWeight.BOLD),
                    ft.Text(
                        f"Reach Farm Level 10 to unlock Sweat, Faro, Roulette, and Baccarat.\n"
                        f"Current Farm Level: {backend.lvl} ({levels_left} level{'s' if levels_left != 1 else ''} to go)",
                        text_align=ft.TextAlign.CENTER,
                        color=ft.Colors.GREY_300,
                    ),
                    ft.ProgressBar(
                        value=min(backend.lvl / 10, 1.0),
                        width=260,
                        color=ft.Colors.AMBER_400,
                    ),
                    ft.FilledButton(
                        "Return to Farm",
                        icon=ft.Icons.ARROW_BACK,
                        on_click=lambda _: on_return_to_farm(),
                    ),
                ],
            ),
        )

    # 2. Unlocked Casino State
    state = {"active_game": "sweat"}

    gold_text = ft.Text(size=16, weight=ft.FontWeight.BOLD, color=ft.Colors.AMBER_300)
    level_text = ft.Text(size=14, color=ft.Colors.CYAN_200)
    xp_bar = ft.ProgressBar(width=280, color=ft.Colors.AMBER_400)
    result_banner = ft.Container(
        padding=12,
        border_radius=8,
        bgcolor=ft.Colors.BLUE_GREY_900,
        content=ft.Text("Place a wager to begin.", size=14, color=ft.Colors.WHITE),
    )

    wager_input = ft.TextField(
        label="Wager (Gold)",
        value="10",
        width=150,
        keyboard_type=ft.KeyboardType.NUMBER,
    )

    def set_wager(amount):
        wager_input.value = str(max(1, int(amount)))
        page.update()

    wager_row = ft.Row(
        wrap=True,
        spacing=8,
        controls=[
            wager_input,
            ft.OutlinedButton("10", on_click=lambda _: set_wager(10)),
            ft.OutlinedButton("50", on_click=lambda _: set_wager(50)),
            ft.OutlinedButton("100", on_click=lambda _: set_wager(100)),
            ft.OutlinedButton("Max", on_click=lambda _: set_wager(backend.gold)),
        ],
    )

    def refresh_casino_header():
        status = backend.casino.get_status()
        gold_text.value = f"Gold: {status['gold']}"
        level_text.value = (
            f"Casino Lvl {status['casino_level']}  |  "
            f"Total Won: {status['total_won']} / {status['next_level_goal']}"
        )
        prev_goal = status["next_level_goal"] - 500
        span_progress = (status["total_won"] - prev_goal) / 500
        xp_bar.value = max(0.0, min(1.0, span_progress))

    def show_result(res):
        result_banner.content.value = res["message"]
        if not res.get("ok"):
            result_banner.bgcolor = ft.Colors.RED_900
        elif res.get("won"):
            result_banner.bgcolor = ft.Colors.GREEN_900
        else:
            result_banner.bgcolor = ft.Colors.BLUE_GREY_900
        refresh_casino_header()
        page.update()

    # --- Game Panels ---
    # A. SWEAT
    sweat_num = ft.TextField(
        label="Target Roll (2-12)",
        value="7",
        width=160,
        keyboard_type=ft.KeyboardType.NUMBER,
    )

    def on_play_sweat(_):
        res = backend.casino.play_sweat(sweat_num.value, wager_input.value)
        show_result(res)

    sweat_panel = ft.Column(
        spacing=12,
        controls=[
            ft.Text("Sweat (2d6 Dice)", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(
                "2/12: 34x | 3/11: 16x | 4/10: 10x | 5/9: 7x | 6/8: 5x | 7: 4x",
                size=12,
                color=ft.Colors.GREY_400,
            ),
            sweat_num,
            ft.FilledButton("Roll Dice", icon=ft.Icons.CASINO, on_click=on_play_sweat),
        ],
    )

    # B. FARO
    faro_type = ft.Dropdown(
        label="Bet Category",
        value="suit",
        width=160,
        options=[
            ft.DropdownOption("suit", "Suit (4x)"),
            ft.DropdownOption("value", "Value (4x)"),
            ft.DropdownOption("card", "Exact Card (50x)"),
        ],
    )
    faro_pick = ft.TextField(
        label="Selection (e.g. Hearts, K, AS)",
        value="Hearts",
        width=220,
    )

    def on_play_faro(_):
        res = backend.casino.play_faro(faro_type.value, faro_pick.value, wager_input.value)
        show_result(res)

    faro_panel = ft.Column(
        spacing=12,
        controls=[
            ft.Text("Faro Card Draw", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(
                "Suit: Spades/Hearts/Diamonds/Clubs | Value: A, K, Q, J, 10-2 | Card: AS, 10H, KD",
                size=12,
                color=ft.Colors.GREY_400,
            ),
            ft.Row(wrap=True, spacing=10, controls=[faro_type, faro_pick]),
            ft.FilledButton("Draw Card", icon=ft.Icons.STYLE, on_click=on_play_faro),
        ],
    )

    # C. ROULETTE
    roulette_type = ft.Dropdown(
        label="Bet Type",
        value="color",
        width=170,
        options=[
            ft.DropdownOption("color", "Color (2x)"),
            ft.DropdownOption("parity", "Even/Odd (2x)"),
            ft.DropdownOption("half", "Low/High (2x)"),
            ft.DropdownOption("dozen", "Dozen 1st-3rd (3x)"),
            ft.DropdownOption("column", "Column 1-3 (3x)"),
            ft.DropdownOption("line", "Six-Line 1-11 (6x)"),
            ft.DropdownOption("corner", "Corner 1-32 (9x)"),
            ft.DropdownOption("street", "Street 1-12 (12x)"),
            ft.DropdownOption("split", "Split a,b (18x)"),
            ft.DropdownOption("straight", "Straight 0-36 (36x)"),
        ],
    )
    roulette_pick = ft.TextField(
        label="Pick (red, even, 1st, 14,15, 7)",
        value="red",
        width=220,
    )
    active_bets_text = ft.Text("Active Table Bets: None", size=12, color=ft.Colors.AMBER_200)

    def sync_roulette_list():
        bets = backend.casino.roulette_bets
        if not bets:
            active_bets_text.value = "Active Table Bets: None"
        else:
            summary = ", ".join(f"{b['label']} ({b['wager']}g @ {b['mult']}x)" for b in bets)
            active_bets_text.value = f"Active Table Bets: {summary}"

    def on_add_roulette(_):
        res = backend.casino.place_roulette_bet(
            roulette_type.value, roulette_pick.value, wager_input.value
        )
        sync_roulette_list()
        show_result(res)

    def on_clear_roulette(_):
        res = backend.casino.clear_roulette_bets()
        sync_roulette_list()
        show_result(res)

    def on_spin_roulette(_):
        res = backend.casino.spin_roulette()
        sync_roulette_list()
        show_result(res)

    roulette_panel = ft.Column(
        spacing=12,
        controls=[
            ft.Text("European Roulette (0-36)", size=18, weight=ft.FontWeight.BOLD),
            ft.Row(wrap=True, spacing=10, controls=[roulette_type, roulette_pick]),
            active_bets_text,
            ft.Row(
                wrap=True,
                spacing=8,
                controls=[
                    ft.FilledButton("Add Bet", icon=ft.Icons.ADD, on_click=on_add_roulette),
                    ft.FilledButton("Spin Wheel", icon=ft.Icons.REFRESH, on_click=on_spin_roulette),
                    ft.OutlinedButton("Clear & Refund", on_click=on_clear_roulette),
                ],
            ),
        ],
    )

    # D. BACCARAT
    def on_play_baccarat(side):
        res = backend.casino.play_baccarat(side, wager_input.value)
        show_result(res)

    baccarat_panel = ft.Column(
        spacing=12,
        controls=[
            ft.Text("Baccarat (Punto Banco)", size=18, weight=ft.FontWeight.BOLD),
            ft.Text(
                "Auto-deals 8-deck shoe. Ties push Player/Banker; Banker 3-card 6 pushes.",
                size=12,
                color=ft.Colors.GREY_400,
            ),
            ft.Row(
                wrap=True,
                spacing=10,
                controls=[
                    ft.FilledButton("Bet Player (2x)", on_click=lambda _: on_play_baccarat("player")),
                    ft.FilledButton("Bet Banker (2x)", on_click=lambda _: on_play_baccarat("banker")),
                    ft.OutlinedButton("Bet Tie (10x)", on_click=lambda _: on_play_baccarat("tie")),
                ],
            ),
        ],
    )

    panels = {
        "sweat": sweat_panel,
        "faro": faro_panel,
        "roulette": roulette_panel,
        "baccarat": baccarat_panel,
    }
    game_container = ft.Container(
        padding=16,
        border_radius=12,
        bgcolor=ft.Colors.GREY_900,
        content=panels["sweat"],
    )

    def switch_game(game_key):
        state["active_game"] = game_key
        game_container.content = panels[game_key]
        for key, btn in nav_buttons.items():
            btn.bgcolor = ft.Colors.AMBER_700 if key == game_key else ft.Colors.BLUE_GREY_800
        page.update()

    nav_buttons = {
        "sweat": ft.FilledButton("Sweat", on_click=lambda _: switch_game("sweat")),
        "faro": ft.FilledButton("Faro", on_click=lambda _: switch_game("faro")),
        "roulette": ft.FilledButton("Roulette", on_click=lambda _: switch_game("roulette")),
        "baccarat": ft.FilledButton("Baccarat", on_click=lambda _: switch_game("baccarat")),
    }
    switch_game("sweat")
    refresh_casino_header()

    return ft.Column(
        expand=True,
        scroll=ft.ScrollMode.AUTO,
        spacing=14,
        controls=[
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Text("Tavern Casino", size=22, weight=ft.FontWeight.BOLD),
                    ft.OutlinedButton(
                        "Return to Farm",
                        icon=ft.Icons.ARROW_BACK,
                        on_click=lambda _: on_return_to_farm(),
                    ),
                ],
            ),
            gold_text,
            level_text,
            xp_bar,
            ft.Row(wrap=True, spacing=8, controls=list(nav_buttons.values())),
            wager_row,
            game_container,
            result_banner,
        ],
    )



    # ============================================================
    # MAIN LAYOUT
    # ============================================================


def main(page: ft.Page):
    try:
        try:
            page.title = "Farm, Bakery & Fishing Simulator"
            page.scroll = ft.ScrollMode.AUTO
            page.padding = 12
            page.theme_mode = ft.ThemeMode.LIGHT

            ui_state = {
                "tab": "farm",
                "location": "small pond",
                "bait": "auto",
                "logs": [],
            }

            log_column = ft.Column(spacing=2)
            content_area = ft.Column(spacing=12)

            def notify(msg: str, kind: str = "info"):
                colors = {
                    "positive": ft.Colors.GREEN_800,
                    "warning": ft.Colors.ORANGE_800,
                    "negative": ft.Colors.RED_800,
                    "info": ft.Colors.BLUE_GREY_800,
                }
                ui_state["logs"].insert(0, msg)
                ui_state["logs"] = ui_state["logs"][:15]
                log_column.controls = [
                    ft.Text(line, size=12, color=ft.Colors.GREY_800)
                    for line in ui_state["logs"]
                ]

                snack = ft.SnackBar(
                    content=ft.Text(msg, color=ft.Colors.WHITE),
                    bgcolor=colors.get(kind, ft.Colors.BLUE_GREY_800),
                    duration=2000,
                )
                if hasattr(page, "show_dialog"):
                    page.show_dialog(snack)
                else:
                    page.overlay.append(snack)
                    snack.open = True

            game_ready = False

            def refresh_all():
                if not game_ready:
                    return
                build_view()
                page.update()


            async def trigger(fn, *args):
                result = fn(*args)
                if inspect.isawaitable(result):
                    await result

            def action_btn(label: str, fn, *args, bgcolor=None):
                return ft.Button(
                    label,
                    bgcolor=bgcolor,
                    color=ft.Colors.WHITE if bgcolor else None,
                    on_click=lambda e, f=fn, a=args: page.run_task(trigger, f, *a),
                )

            def card(title: str, controls: list):
                return ft.Container(
                    padding=12,
                    border_radius=10,
                    border=ft.Border.all(1, ft.Colors.GREY_300),
                    bgcolor=ft.Colors.WHITE,
                    content=ft.Column(
                        spacing=8,
                        controls=[
                            ft.Text(title, weight=ft.FontWeight.BOLD, size=16),
                            *controls,
                        ],
                    ),
                )

            def switch_tab(tab_name: str):
                ui_state["tab"] = tab_name
                refresh_all()

            # ============================================================
            # FARM & BAKERY VIEW
            # ============================================================
            def build_farm_view():
                inv_items = [
                    f"Wheat: {game.w}/{fb.MAX_WHEAT}",
                    f"Flour: {game.f}/{fb.MAX_FLOUR}",
                    f"Bread: {game.b}/{fb.MAX_BREAD}",
                ]
                if game.lvl >= 2:
                    inv_items += [
                        f"Eggs: {game.eg}/{fb.MAX_EGG}",
                        f"Sugar: {game.su}/{fb.MAX_SUGAR}",
                        f"Cream: {game.cre}/{fb.MAX_CREAM}",
                        f"Whipped Cream: {game.wc}/{fb.MAX_WHIPPED_CREAM}",
                        f"Cake: {game.ca}/{fb.MAX_CAKE}",
                    ]
                if game.lvl >= 3:
                    inv_items.append(f"Coops: {game.coop}")
                if game.lvl >= 5:
                    inv_items.append(f"Cow Sheds: {game.barn}")
                if game.lvl >= 9:
                    inv_items += [
                        f"Corn: {game.corn}/{fb.MAX_CORN}",
                        f"Corn Bread: {game.corn_b}/{fb.MAX_CORN_BREAD}",
                    ]
                if game.lvl >= 10:
                    inv_items.append(f"Gems: {game.gem}/{fb.MAX_GEM}")

                stats_card = card(
                    f"Farm Level {game.lvl}  |  Active Tasks: {game.active_tasks}",
                    [
                        ft.Text(
                            f"Gold: {game.g} / {fb.WIN_GOLD * game.lvl}   •   "
                            f"XP: {game.xp} / {500 * game.lvl}",
                            weight=ft.FontWeight.W_600,
                            color=ft.Colors.AMBER_900,
                        ),
                        ft.Divider(height=1),
                        ft.Text("  |  ".join(inv_items), size=13),
                    ],
                )

                # Farm & Animals buttons
                farm_btns = [
                    action_btn("Plant Wheat (1g)", game.wheat),
                    action_btn("Mill Flour (1w, 4g)", game.flour),
                ]
                if game.lvl >= 3:
                    lbl = "Buy Coop (200g)" if game.coop == 0 else "Collect Eggs (10g)"
                    farm_btns.append(action_btn(lbl, game.f_egg))
                if game.lvl >= 5:
                    lbl = "Buy Cow Shed (250g)" if game.barn == 0 else "Collect Cream (15g)"
                    farm_btns.append(action_btn(lbl, game.f_cream))
                if game.lvl >= 9:
                    farm_btns.append(action_btn("Plant Corn (25g)", game.plant_corn))
                if game.lvl >= 10:
                    farm_btns.append(action_btn("Mine Gems (5g)", game.mine))

                # Bakery buttons
                bakery_btns = [action_btn("Bake Bread", game.bread)]
                if game.lvl >= 2:
                    bakery_btns.append(action_btn("Make Whipped Cream", game.whipped_cream))
                    bakery_btns.append(action_btn("Bake Cake", game.cake))
                if game.lvl >= 9:
                    bakery_btns.append(action_btn("Bake Corn Bread", game.corn_bread))

                # Sell buttons
                sell_btns = [action_btn("Sell Bread (+20g)", game.sell_bread, bgcolor=ft.Colors.AMBER_700)]
                if game.lvl >= 2:
                    sell_btns.append(action_btn("Sell Cake (+150g)", game.sell_cake, bgcolor=ft.Colors.AMBER_700))
                if game.lvl >= 9:
                    sell_btns.append(action_btn("Sell Corn Bread (+220g)", game.sell_corn_b, bgcolor=ft.Colors.AMBER_700))
                if game.lvl >= 10:
                    sell_btns.append(action_btn("Sell Gem (+500g)", game.sell_gem, bgcolor=ft.Colors.AMBER_700))

                # Shop & Upgrades
                shop_btns = []
                if game.lvl >= 2:
                    shop_btns += [
                        action_btn("Buy Egg (20g)", game.buy_egg, bgcolor=ft.Colors.TEAL_700),
                        action_btn("Buy Cream (30g)", game.buy_cream, bgcolor=ft.Colors.TEAL_700),
                        action_btn("Buy Sugar (10g)", game.buy_sugar, bgcolor=ft.Colors.TEAL_700),
                    ]
                if game.lvl >= 4:
                    f_cost = 500 + game.f_upgrade * 500
                    shop_btns.append(
                        action_btn(f"Upgrade Farm Lv.{game.f_upgrade + 1} ({f_cost}g)", game.upgrade_farm, bgcolor=ft.Colors.PURPLE_700)
                    )
                if game.lvl >= 5:
                    b_cost = 500 + game.b_upgrade * 500
                    shop_btns.append(
                        action_btn(f"Upgrade Bakery Lv.{game.b_upgrade + 1} ({b_cost}g)", game.upgrade_bakery, bgcolor=ft.Colors.PURPLE_700)
                    )
                if not shop_btns:
                    shop_btns.append(ft.Text("Shop unlocks at Farm Level 2.", italic=True))

                return [
                    stats_card,
                    card("Farm & Animals", [ft.Row(farm_btns, wrap=True, spacing=8)]),
                    card("Bakery", [ft.Row(bakery_btns, wrap=True, spacing=8)]),
                    card("Sell Goods", [ft.Row(sell_btns, wrap=True, spacing=8)]),
                    card("Shop & Upgrades", [ft.Row(shop_btns, wrap=True, spacing=8)]),
                ]

            # ============================================================
            # FISHING VIEW (UNLOCKS AT FARM LEVEL 10)
            # ============================================================
            def build_fishing_view():
                if game.lvl < 10:
                    return [
                        card(
                            "Fishing Adventure Locked",
                            [
                                ft.Text(
                                    f"Reach Farm Level 10 to unlock the lake & tackle shop "
                                    f"(Current Farm Level: {game.lvl})."
                                )
                            ],
                        )
                    ]

                fish_stats = card(
                    f"Fishing Level {game.f_lvl}  |  Active Tasks: {game.active_tasks}",
                    [
                        ft.Text(
                            f"Cash: ${game.cash} / ${500 * game.f_lvl}   •   "
                            f"Fishing XP: {game.f_xp} / {500 * game.f_lvl}",
                            weight=ft.FontWeight.W_600,
                            color=ft.Colors.GREEN_800,
                        ),
                        ft.Divider(height=1),
                        ft.Text(
                            f"Depth: {game.depth} | Accuracy: {game.accuracy} | "
                            f"Strength: {game.strength} | Skill: {game.skill}",
                            size=13,
                        ),
                        ft.Text(
                            f"Rod: {(game.rod or 'None').title()} | Line: {game.line.title()} | "
                            f"Boat: {(game.boat or 'None').title()} | Caught: {game.total_caught}",
                            size=13,
                        ),
                    ],
                )

                # Location & Bait Dropdowns
                avail_locs = game.available_locations()
                if ui_state["location"] not in avail_locs:
                    ui_state["location"] = avail_locs[0]

                loc_dd = ft.Dropdown(
                    label="Location",
                    value=ui_state["location"],
                    width=180,
                    options=[ft.DropdownOption(key=loc, text=loc.title()) for loc in avail_locs],
                )

                bait_opts = [ft.DropdownOption(key="auto", text="Auto Bait")]
                valid_bait_keys = {"auto"}
                for b_name, qty in game.bait.items():
                    if qty > 0:
                        valid_bait_keys.add(b_name)
                        bait_opts.append(ft.DropdownOption(key=b_name, text=f"{b_name.title()} ({qty})"))
                if ui_state["bait"] not in valid_bait_keys:
                    ui_state["bait"] = "auto"

                bait_dd = ft.Dropdown(
                    label="Bait",
                    value=ui_state["bait"],
                    width=190,
                    options=bait_opts,
                )

                def on_cast(e):
                    ui_state["location"] = loc_dd.value or "small pond"
                    ui_state["bait"] = bait_dd.value or "auto"
                    page.run_task(trigger, game.fish_at, ui_state["location"], ui_state["bait"])

                owned_bait = [f"{k.title()}: {v}" for k, v in game.bait.items() if v > 0]
                dock_card = card(
                    "Dock & Bait Gathering",
                    [
                        ft.Row([loc_dd, bait_dd], wrap=True, spacing=8),
                        ft.Row(
                            [
                                ft.Button("Cast Line (3.0s)", bgcolor=ft.Colors.BLUE_700, color=ft.Colors.WHITE, on_click=on_cast),
                                action_btn("Gather Worms (2.0s)", game.gather_bait, "worms", bgcolor=ft.Colors.BROWN_600),
                                action_btn("Gather Insects (2.0s)", game.gather_bait, "insects", bgcolor=ft.Colors.BROWN_600),
                            ],
                            wrap=True,
                            spacing=8,
                        ),
                        ft.Text(
                            f"Bait Box ({game.bait_used()}/{game.bait_capacity}): "
                            + (", ".join(owned_bait) if owned_bait else "Empty"),
                            size=12,
                        ),
                    ],
                )

                # Live Fish Tanks & Market
                tank_summary = "  |  ".join(
                    f"{fam.title()}: {game.fish_used(fam)}/{cap}"
                    for fam, cap in game.fish_capacity.items()
                )
                total_val = sum(fb.FISH[n]["value"] * q for n, q in game.fish.items())

                sell_fish_btns = [
                    action_btn(f"Sell All Fish (+${total_val})", game.sell_all_fish, bgcolor=ft.Colors.AMBER_700),
                    action_btn("100g → $100", game.exchange_gold_to_cash, 100, bgcolor=ft.Colors.GREEN_700),
                    action_btn("$100 → 100g", game.exchange_cash_to_gold, 100, bgcolor=ft.Colors.GREEN_700),
                ]
                for name, qty in game.fish.items():
                    if qty > 0:
                        val = fb.FISH[name]["value"]
                        sell_fish_btns.append(
                            action_btn(f"Sell 1 {name.title()} (${val}) [{qty}]", game.sell_individual_fish, name, 1)
                        )

                market_card = card(
                    "Live Tanks & Fish Market",
                    [
                        ft.Text(tank_summary, size=13),
                        ft.Row(sell_fish_btns, wrap=True, spacing=8),
                    ],
                )

                # Tackle, Boats & Licenses
                gear_btns = []
                for name, info in fb.RODS.items():
                    if game.f_lvl >= info["level"]:
                        lbl = f"{name.title()} (Owned)" if game.rod == name else f"{name.title()} (${info['price']})"
                        gear_btns.append(action_btn(lbl, game.buy_rod, name))

                for name, info in fb.LINES.items():
                    if game.f_lvl >= info["level"] and info["price"] > 0:
                        lbl = f"{name.title()} Line (Owned)" if game.line == name else f"{name.title()} Line (${info['price']})"
                        gear_btns.append(action_btn(lbl, game.buy_line, name))

                for name, info in fb.BOATS.items():
                    if game.f_lvl >= info["level"]:
                        lbl = f"{name.title()} (Owned)" if game.boat == name else f"{name.title()} (${info['price']})"
                        gear_btns.append(action_btn(lbl, game.buy_boat, name))

                for loc, req in fb.LOCATION_REQUIREMENTS.items():
                    if game.f_lvl >= req["level"] and loc not in game.licenses:
                        gear_btns.append(
                            action_btn(f"{loc.title()} License (${req['price']})", game.buy_license, loc, bgcolor=ft.Colors.TEAL_700)
                        )

                up_cost = 200 + game.storage_upgrades * 200
                gear_btns.append(
                    action_btn(f"Upgrade Tanks/Box (${up_cost})", game.buy_fishing_storage, bgcolor=ft.Colors.PURPLE_700)
                )

                tackle_card = card(
                    "Tackle, Boats & Licenses",
                    [ft.Row(gear_btns, wrap=True, spacing=8)],
                )

                # Bait Shop
                bait_shop_btns = [
                    action_btn(f"Buy {name.title()} (${price})", game.buy_fishing_bait, name, 1, bgcolor=ft.Colors.TEAL_700)
                    for name, price in fb.BAIT_BUY_PRICES.items()
                ]
                for name, qty in game.bait.items():
                    if qty > 0:
                        sp = fb.BAIT_SELL_PRICES[name]
                        bait_shop_btns.append(
                            action_btn(f"Sell 1 {name.title()} (+${sp})", game.sell_fishing_bait, name, 1, bgcolor=ft.Colors.AMBER_700)
                        )

                bait_card = card("Bait Shop", [ft.Row(bait_shop_btns, wrap=True, spacing=8)])

                return [fish_stats, dock_card, market_card, tackle_card, bait_card]


        except Exception:
            page.scroll = ft.ScrollMode.AUTO
            page.controls.clear()
            page.add(
                ft.SafeArea(
                    ft.Column(
                        [
                            ft.Text('Startup Crash:', color=ft.Colors.RED_700, weight=ft.FontWeight.BOLD, size=16),
                            ft.Text(traceback.format_exc(), selectable=True, size=12),
                        ]
                    )
                )
            )
            page.update()

        def build_view():
            top_bar = ft.Container(
                padding=10,
                border_radius=10,
                bgcolor=ft.Colors.GREEN_800,
                content=ft.Column(
                    spacing=8,
                    controls=[
                        ft.Text("Farm, Bakery & Fishing", size=18, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                        ft.Row(
                            wrap=True,
                            spacing=6,
                            controls=[
                                ft.Button("Save", on_click=lambda e: game.save_game()),
                                ft.Button("Load", on_click=lambda e: game.load_game()),
                                ft.Button("New", on_click=lambda e: game.reset()),
                                ft.Button(
                                    "Farm & Bakery",
                                    bgcolor=ft.Colors.AMBER_700 if ui_state["tab"] == "farm" else None,
                                    color=ft.Colors.WHITE if ui_state["tab"] == "farm" else None,
                                    on_click=lambda e: switch_tab("farm"),
                                ),
                                ft.Button(
                                    "Fishing (Lv. 10)",
                                    bgcolor=ft.Colors.BLUE_700 if ui_state["tab"] == "fish" else None,
                                    color=ft.Colors.WHITE if ui_state["tab"] == "fish" else None,
                                    on_click=lambda e: switch_tab("fish"),
                                ),
                                ft.Button(
                                    "Casino (Lv. 10)",
                                    bgcolor=ft.Colors.PURPLE_700 if ui_state["tab"] == "casino" else None,
                                    color=ft.Colors.WHITE if ui_state["tab"] == "casino" else None,
                                    on_click=lambda e: switch_tab("casino"),
                                ),
                            ],
                        ),
                    ],
                ),
            )

            if ui_state["tab"] == "farm":
                body = build_farm_view()
            elif ui_state["tab"] == "fish":
                body = build_fishing_view()
            elif ui_state["tab"] == "casino":
                casino_view = build_casino_view(page, game, lambda: switch_tab("farm"))
                body = casino_view if isinstance(casino_view, list) else [casino_view]
            else:
                body = build_farm_view()
            log_card = card("Activity Log", [log_column])

            content_area.controls = [top_bar, *body, log_card]

        game = fb.FarmGame(on_update=refresh_all, on_notify=notify)
        game_ready = True

        if game.has_save():
            game.load_game()
        else:
            build_view()

        page.add(ft.SafeArea(content=content_area))


    except Exception:
        page.scroll = ft.ScrollMode.AUTO
        page.controls.clear()
        page.add(
            ft.SafeArea(
                ft.Column(
                    [
                        ft.Text('Startup Crash:', color=ft.Colors.RED_700, weight=ft.FontWeight.BOLD, size=16),
                        ft.Text(traceback.format_exc(), selectable=True, size=12),
                    ]
                )
            )
        )
        page.update()

if __name__ == "__main__":
    if hasattr(ft, "run"):
        ft.run(main)
    else:
        ft.app(main)

