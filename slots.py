import random
from collections.abc import Callable

import flet as ft

CURRENCIES = ("silver", "gold", "platinum", "gem")

SYMBOLS = [
    "sword", "sword", "sword", "sword", "sword", "sword", "sword",
    "book", "book", "book", "book", "book", "book",
    "silver", "silver", "silver", "silver", "silver",
    "gold", "gold", "gold", "gold",
    "gem", "gem", "gem",
    "dragon", "dragon",
    "jackpot", "jackpot", "jackpot",
]

CAULDRON_WHEEL = [
    "dragon", "dragon", "dragon", "dragon", "dragon", "dragon",
    "jackpot", "jackpot", "jackpot", "jackpot",
]

SYMBOL_MULT = {
    "sword": 1,
    "book": 2,
    "silver": 3,
    "gold": 4,
    "gem": 5,
    "dragon": 6,
    "jackpot": 10,
}

TIER_RULES = {
    "silver": {"pool": ("silver", "gold"), "bet_mult": 1},
    "gold": {"pool": ("gold", "platinum"), "bet_mult": 1},
    "platinum": {"pool": ("platinum", "gem"), "bet_mult": 1},
    "gem": {"pool": ("silver", "gold", "platinum", "gem"), "bet_mult": 10},
}

NON_JACKPOT_PREFERRED = {
    "sword": "silver",
    "book": "silver",
    "silver": "silver",
    "gold": "gold",
    "gem": "platinum",
    "dragon": "platinum",
}

LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),  # Rows
    (0, 3, 6), (1, 4, 7), (2, 5, 8),  # Columns
    (0, 4, 8), (2, 4, 6),              # Diagonals
]

CAULDRON_LINES = LINES + [
    (1, 4, 7),
]


def new_cauldron() -> dict[str, int]:
    return {c: 0 for c in CURRENCIES}


def evaluate_line(line: tuple[str, str, str]) -> tuple[str | None, int, bool]:
    wilds = line.count("jackpot")
    if wilds == 3:
        return "jackpot", 0, False
    if wilds == 0:
        if len(set(line)) == 1:
            return line[0], 0, False
        return None, 0, False
    if wilds == 1:
        non_wilds = [s for s in line if s != "jackpot"]
        if non_wilds[0] == non_wilds[1]:
            return non_wilds[0], 1, True
    return None, 0, False


def resolve_reward_currency(symbol: str, wager_currency: str) -> str:
    if wager_currency == "gem":
        if symbol == "jackpot":
            return "gem"
        preferred = NON_JACKPOT_PREFERRED.get(symbol, "platinum")
        return preferred if preferred in ("silver", "gold", "platinum") else "platinum"
    pool = TIER_RULES[wager_currency]["pool"]
    preferred = NON_JACKPOT_PREFERRED.get(symbol, pool[0])
    return preferred if preferred in pool else pool[-1]


def build_slots_tab(
    page: ft.Page,
    wallet: object,
    cauldron: dict[str, int],
    on_mutated: Callable[[str], None] | None = None,
) -> ft.Control:
    """Build a non-blocking Flet 1.x Slots tab bound directly to party.wallet."""
    grid_state: list[str] = ["sword"] * 9
    cauldron_grid: list[str] | None = None

    wallet_text = ft.Text("", size=12, color=ft.Colors.AMBER_300)
    cauldron_text = ft.Text("", size=12, color=ft.Colors.CYAN_200)
    feedback_text = ft.Text("Choose a currency and wager to spin.", size=12, color=ft.Colors.GREY_200)
    cauldron_banner = ft.Text("", size=12, color=ft.Colors.ORANGE_300)

    currency_dd = ft.Dropdown(
        label="Spend Currency",
        width=180,
        value="silver",
        options=[ft.dropdown.Option(c, c.capitalize()) for c in CURRENCIES],
    )
    bet_input = ft.TextField(
        label="Wager",
        value="1",
        width=120,
        keyboard_type=ft.KeyboardType.NUMBER,
    )

    grid_column = ft.Column(spacing=6)
    cauldron_column = ft.Column(spacing=4)

    def _get_bal(curr: str) -> int:
        return int(getattr(wallet, curr, 0))

    def _set_bal(curr: str, value: int) -> None:
        setattr(wallet, curr, max(0, int(value)))

    def _render_3x3(target_col: ft.Column, cells: list[str], title: str | None = None) -> None:
        target_col.controls.clear()
        if title:
            target_col.controls.append(ft.Text(title, weight=ft.FontWeight.BOLD, color=ft.Colors.ORANGE_300))
        for r in range(0, 9, 3):
            row_tiles = [
                ft.Container(
                    width=96,
                    height=52,
                    alignment=ft.Alignment.CENTER,
                    bgcolor=ft.Colors.BLUE_GREY_900,
                    border=ft.Border.all(1, ft.Colors.BLUE_GREY_600),
                    border_radius=8,
                    content=ft.Text(
                        cells[i].upper(),
                        size=11,
                        weight=ft.FontWeight.BOLD,
                        color=ft.Colors.AMBER_200 if cells[i] == "jackpot" else ft.Colors.WHITE,
                    ),
                )
                for i in range(r, r + 3)
            ]
            target_col.controls.append(ft.Row(spacing=6, controls=row_tiles))

    def _refresh_balances_ui() -> None:
        wallet_text.value = (
            f"Wallet: {_get_bal('silver')}S / {_get_bal('gold')}G / "
            f"{_get_bal('platinum')}P / {_get_bal('gem')} Gem"
        )
        cauldron_text.value = (
            f"Dragon Cauldron: {cauldron.get('silver', 0)}S / {cauldron.get('gold', 0)}G / "
            f"{cauldron.get('platinum', 0)}P / {cauldron.get('gem', 0)} Gem"
        )

    def _run_cauldron_spin() -> None:
        nonlocal cauldron_grid
        cauldron_grid = [random.choice(CAULDRON_WHEEL) for _ in range(9)]
        _render_3x3(cauldron_column, cauldron_grid, "Dragon Cauldron Bonus Spin")

        line_wins = sum(1 for a, b, c in CAULDRON_LINES if cauldron_grid[a] == cauldron_grid[b] == cauldron_grid[c])
        blackout = 1 if len(set(cauldron_grid)) == 1 else 0
        total_wins = line_wins + blackout

        if total_wins >= 10:
            mult, bonus_gems = 5, 50
        elif total_wins >= 6:
            mult, bonus_gems = 2, 0
        elif total_wins >= 3:
            mult, bonus_gems = 1, 0
        else:
            cauldron_banner.value = f"Cauldron Spin: {total_wins} wins — cauldron stays charged."
            return

        claimed: dict[str, int] = {}
        for c in CURRENCIES:
            amt = cauldron.get(c, 0) * mult
            if c == "gem":
                amt += bonus_gems
            if amt > 0:
                _set_bal(c, _get_bal(c) + amt)
                claimed[c] = amt
            cauldron[c] = 0

        cauldron_banner.value = f"Cauldron Spin ({total_wins} wins) claimed: {claimed}"

    def _on_spin(_: ft.ControlEvent) -> None:
        nonlocal grid_state, cauldron_grid
        curr = (currency_dd.value or "silver").lower()
        if curr not in TIER_RULES:
            feedback_text.value = "Select a valid currency."
            page.update()
            return

        balance = _get_bal(curr)
        try:
            bet = int((bet_input.value or "0").strip())
        except ValueError:
            feedback_text.value = "Enter a whole number wager."
            page.update()
            return

        if bet <= 0 or bet > balance:
            feedback_text.value = f"Invalid wager (1-{balance} {curr})."
            page.update()
            return

        _set_bal(curr, balance - bet)
        if curr != "gem":
            cauldron[curr] = cauldron.get(curr, 0) + bet

        grid_state = [random.choice(SYMBOLS) for _ in range(9)]
        _render_3x3(grid_column, grid_state)

        rule = TIER_RULES[curr]
        payouts: dict[str, int] = {}
        triggered_cauldron = False
        notes: list[str] = []

        def add_win(symbol: str, wilds: int, used_wildcard: bool, line_mult: int) -> None:
            nonlocal triggered_cauldron
            reward_curr = resolve_reward_currency(symbol, curr)
            amount = bet * SYMBOL_MULT[symbol] * rule["bet_mult"] * line_mult
            payouts[reward_curr] = payouts.get(reward_curr, 0) + amount
            if used_wildcard and wilds > 0:
                payouts["gem"] = payouts.get("gem", 0) + wilds
                cauldron["gem"] = cauldron.get("gem", 0) + wilds
                notes.append(f"wild {symbol} (+{wilds} gem)")
            elif symbol == "dragon":
                triggered_cauldron = True
                notes.append("dragon!")

        if len(set(grid_state)) == 1:
            add_win(grid_state[0], wilds=0, used_wildcard=False, line_mult=10)
            notes.append("BLACKOUT!")
        else:
            for a, b, c in LINES:
                sym, wilds, used_wildcard = evaluate_line((grid_state[a], grid_state[b], grid_state[c]))
                if sym is not None:
                    add_win(sym, wilds, used_wildcard, line_mult=1)

        for reward_curr, amt in payouts.items():
            _set_bal(reward_curr, _get_bal(reward_curr) + amt)

        cauldron_banner.value = ""
        cauldron_column.controls.clear()
        if triggered_cauldron:
            _run_cauldron_spin()

        summary = f"Won: {payouts}" if payouts else "No winning lines."
        if notes:
            summary += " | " + ", ".join(notes)
        feedback_text.value = summary

        _refresh_balances_ui()
        if on_mutated:
            on_mutated(summary)
        page.update()

    _render_3x3(grid_column, grid_state)
    _refresh_balances_ui()

    return ft.Column(
        spacing=8,
        controls=[
            ft.Text("9-Wheel Jackpot & Dragon Cauldron", size=16, weight=ft.FontWeight.BOLD),
            wallet_text,
            cauldron_text,
            ft.Row(
                wrap=True,
                controls=[
                    currency_dd,
                    bet_input,
                    ft.Button("Spin", on_click=_on_spin),
                ],
            ),
            feedback_text,
            grid_column,
            cauldron_banner,
            cauldron_column,
        ],
    )
