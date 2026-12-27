from __future__ import annotations


def _gates_open_dialog(page, dlg):
    if hasattr(page, 'show_dialog'):
        page.show_dialog(dlg)
        return
    if hasattr(page, 'open'):
        _gates_open_dialog(page, dlg)
        return
    if dlg not in page.overlay:
        page.overlay.append(dlg)
    dlg.open = True
    page.update()

def _gates_close_dialog(page, dlg):
    dlg.open = False
    if hasattr(page, 'close'):
        _gates_close_dialog(page, dlg)
        return
    page.update()


import flet as ft

from game_engine import GameState
from shop_system import EquipmentShopManager, ShopEconomyState, format_gate_preview


def build_shop_tab_with_gates(
    page: ft.Page,
    state: GameState,
    economy: ShopEconomyState,
    shop_mgr: EquipmentShopManager,
    current_city: str,
    on_mutated: callable,
) -> ft.Control:
    shop = shop_mgr.ensure_city_shop(economy, current_city)
    merchant_key = f"Merchants:{current_city}"
    merchant_fac = economy.get_faction(merchant_key)
    status_text = ft.Text(economy.last_message or f"Refreshes at: {shop.next_refresh_iso}", size=12)

    selected_faction_dd = ft.Dropdown(
        label="Faction to Upgrade / Lock",
        value=merchant_key,
        options=[
            ft.dropdown.Option(k)
            for k in sorted({merchant_key, "Merchants", "Wardens", "Syndicate", "Arcanum", "Ironclads"})
        ],
        width=260,
    )

    def refresh_ui() -> None:
        on_mutated()
        page.update()

    def open_gates_dialog(_: ft.ControlEvent) -> None:
        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("Merchant Faction Gates (Lv.0–10)"),
            content=ft.Container(
                content=ft.Text(format_gate_preview(max_level=10), selectable=True, size=11),
                width=520,
                height=340,
            ),
            actions=[ft.TextButton("Close", on_click=lambda _: close_dlg(dlg))],
        )
        _gates_open_dialog(page, dlg)

    def close_dlg(dlg: ft.AlertDialog) -> None:
        _gates_close_dialog(page, dlg)

    def on_buy(item_id: str) -> None:
        ok, new_gold, msg = shop_mgr.purchase_item(economy, current_city, item_id, state.gold, state.stash)
        if ok:
            state.gold = new_gold
        status_text.value = msg
        refresh_ui()

    def on_convert_sapphire(_: ft.ControlEvent) -> None:
        _ok, msg = shop_mgr.spend_sapphires_for_faction_exp(economy, current_city, 1)
        status_text.value = msg
        refresh_ui()

    def on_level_up(_: ft.ControlEvent) -> None:
        _ok, msg = shop_mgr.upgrade_faction_with_sapphires(economy, selected_faction_dd.value or merchant_key)
        status_text.value = msg
        refresh_ui()

    def on_lock_max(_: ft.ControlEvent) -> None:
        _ok, msg = shop_mgr.lock_faction_at_max_with_sapphires(economy, selected_faction_dd.value or merchant_key)
        status_text.value = msg
        refresh_ui()

    rows = [
        ft.ListTile(
            title=ft.Text(f"[{item.rarity}] {item.name} (x{item.stock})"),
            subtitle=ft.Text(f"{item.category} · {item.price_gold}g · +{item.faction_exp_value} merchant EXP"),
            trailing=ft.Button(
                "Buy",
                disabled=item.stock <= 0 or state.gold < item.price_gold,
                on_click=lambda _, iid=item.item_id: on_buy(iid),
            ),
        )
        for item in shop.listings
    ]

    gates_tile = ft.ExpansionTile(
        title=ft.Text("Rarity Gate Preview (Inline)"),
        controls=[
            ft.Container(
                padding=10,
                content=ft.Column(
                    [
                        ft.Text(format_gate_preview(max_level=10), size=11, selectable=True),
                        ft.Button("Open Full Gates Dialog", on_click=open_gates_dialog),
                    ],
                    spacing=8,
                ),
            )
        ],
    )

    return ft.Column(
        [
            ft.Row(
                [
                    ft.Text(
                        f"{current_city} Equipment Shop — {merchant_key} Lv.{merchant_fac.level}",
                        size=18,
                        weight=ft.FontWeight.BOLD,
                    ),
                    ft.OutlinedButton("Gates", on_click=open_gates_dialog),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            ft.Text(f"Gold: {state.gold} | Platinum: {economy.platinum} | Star Sapphires: {economy.star_sapphires}"),
            status_text,
            ft.Row(
                [
                    selected_faction_dd,
                    ft.Button("1 Sapphire -> 1 Plat EXP", on_click=on_convert_sapphire),
                    ft.Button("Level Up (Sapphires)", on_click=on_level_up),
                    ft.Button("Lock Max (10)", on_click=on_lock_max),
                ],
                wrap=True,
            ),
            gates_tile,
            ft.Divider(),
            *rows,
        ],
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )
