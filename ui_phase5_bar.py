"""Flet 1.x header bar for UTC-midnight module locks, isolated EXP, and loadout presets."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import flet as ft

from phase5_scaling_affixes import (
    LoadoutPreset,
    LoadoutPresetBank,
    build_reset_strip_items,
)


def build_phase5_header_bar(
    page: ft.Page,
    game_state: Any,
    preset_bank: LoadoutPresetBank,
    on_apply_preset: Callable[[LoadoutPreset], None] | None = None,
) -> ft.Container:
    """Build a compact top strip showing module UTC-midnight locks and preset switcher."""
    daily_locks = getattr(game_state, "daily_locks", None)
    module_ledger = getattr(game_state, "module_exp_ledger", None)
    strip_items = build_reset_strip_items(daily_locks, module_ledger)

    chips: list[ft.Control] = []
    for item in strip_items:
        color = ft.Colors.GREEN_700 if item["available"] else ft.Colors.AMBER_800
        label = (
            f"{item['module'].title()}: {item['status_label']} "
            f"| {item['isolated_exp']} {item['exp_badge']}"
        )
        chips.append(
            ft.Container(
                content=ft.Text(label, size=11, color=ft.Colors.WHITE),
                bgcolor=color,
                border_radius=8,
                padding=ft.padding.symmetric(horizontal=8, vertical=4),
            )
        )

    preset_options = [
        ft.dropdown.Option(name, name) for name in preset_bank.presets
    ]
    preset_dropdown = ft.Dropdown(
        label="Preset",
        options=preset_options,
        value=preset_options[0].key if preset_options else None,
        width=160,
        dense=True,
    )

    def _on_apply(_e: ft.ControlEvent) -> None:
        selected = preset_dropdown.value
        if not selected:
            return
        preset = preset_bank.get_preset(selected)
        if preset is not None and callable(on_apply_preset):
            on_apply_preset(preset)
            page.update()

    apply_btn = ft.ElevatedButton(
        "Apply",
        on_click=_on_apply,
        height=36,
    )

    return ft.Container(
        content=ft.Row(
            controls=[
                ft.Row(controls=chips, spacing=6, wrap=True, expand=True),
                preset_dropdown,
                apply_btn,
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        padding=ft.padding.symmetric(horizontal=10, vertical=6),
    )
