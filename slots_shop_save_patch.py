from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

_SAVE_READ_ERRORS = (OSError, json.JSONDecodeError, TypeError, ValueError, KeyError)

import flet as ft

from save_load import (
    CAULDRON_CURRENCIES,
    extract_shop_economy,
    load_dragon_cauldron,
    save_game_atomic,
)
from shop_system import ShopEconomyState, import_shop_state
from slots import build_slots_tab

if TYPE_CHECKING:
    from game_engine import RPGGameEngine


def assert_matching_save_paths(
    shop_save_path: str | Path,
    slots_save_path: str | Path,
) -> Path:
    """Confirm Shop and Slots resolve to the exact same save file on startup."""
    shop_resolved = Path(shop_save_path).expanduser().resolve()
    slots_resolved = Path(slots_save_path).expanduser().resolve()
    assert shop_resolved == slots_resolved, (
        f"Save path mismatch between Shop ({shop_resolved}) and "
        f"Slots ({slots_resolved})."
    )
    return shop_resolved




def migrate_legacy_shop_save(legacy_path: str | Path) -> dict:
    """Load a legacy pocket_party_shop.json file and return a normalized dict payload."""
    target = Path(legacy_path)
    if not target.exists():
        return {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except _SAVE_READ_ERRORS:
        return {}
    if not isinstance(raw, dict):
        return {}
    migrated = dict(raw)
    migrated.setdefault("schema_version", 2)
    return migrated

def load_shop_economy_unified(save_path: Path, raw_payload: dict | None = None) -> ShopEconomyState:
    """Load shop_economy from save_path, with a one-time fallback to legacy pocket_party_shop.json."""
    if raw_payload and isinstance(raw_payload.get("shop_economy"), dict):
        return import_shop_state(raw_payload["shop_economy"])
    if save_path.exists():
        try:
            data = json.loads(save_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("shop_economy"), dict):
                return import_shop_state(data["shop_economy"])
        except _SAVE_READ_ERRORS:
            return ShopEconomyState()
    legacy_shop_path = save_path.with_name("pocket_party_shop.json")
    if legacy_shop_path.exists():
        return extract_shop_economy(legacy_shop_path)
    return ShopEconomyState()


def resolve_cauldron(game_state: object, save_path: Path) -> dict[str, int]:
    """Return GameState.dragon_cauldron, hydrating from save_path on first access."""
    cauldron = getattr(game_state, "dragon_cauldron", None)
    if isinstance(cauldron, dict):
        for curr in CAULDRON_CURRENCIES:
            cauldron.setdefault(curr, 0)
        return cauldron
    hydrated = load_dragon_cauldron(save_path)
    game_state.dragon_cauldron = hydrated
    return hydrated


def persist_engine_state(
    game_state: object,
    shop_economy: ShopEconomyState,
    engine: RPGGameEngine | None = None,
    save_path: Path | None = None,
    status_message: str | None = None,
    on_saved: Callable[[str], None] | None = None,
) -> Path:
    """Persist GameState, Dragon Cauldron, cooldowns, and shop_economy to save_path."""
    saved_path = save_game_atomic(
        game_state,
        path=save_path,
        engine=engine,
        shop_economy=shop_economy,
    )
    target = Path(saved_path)
    ledger = getattr(game_state, "module_exp_ledger", None)
    locks = getattr(game_state, "daily_locks", None)
    if isinstance(ledger, dict) or isinstance(locks, dict):
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                if isinstance(ledger, dict):
                    payload["module_exp_ledger"] = dict(ledger)
                if isinstance(locks, dict):
                    payload["daily_locks"] = dict(locks)
                target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except _SAVE_READ_ERRORS:
            pass
    if callable(on_saved):
        on_saved(status_message or f"Saved progress to {saved_path.name}.")
    return saved_path


def on_shop_mutated(
    page: ft.Page,
    game_state: object,
    shop_economy: ShopEconomyState,
    engine: RPGGameEngine | None = None,
    save_path: Path | None = None,
    on_status: Callable[[str], None] | None = None,
    on_refresh_views: Callable[[], None] | None = None,
) -> None:
    msg = shop_economy.last_message or "Shop updated."
    persist_engine_state(
        game_state=game_state,
        shop_economy=shop_economy,
        engine=engine,
        save_path=save_path,
        status_message=msg,
        on_saved=on_status,
    )
    if callable(on_refresh_views):
        on_refresh_views()
    page.update()


def refresh_slots_tab(
    page: ft.Page,
    game_state: object,
    shop_economy: ShopEconomyState,
    slots_container: ft.Container,
    engine: RPGGameEngine | None = None,
    save_path: Path | None = None,
    on_state_saved: Callable[[str], None] | None = None,
    on_refresh_views: Callable[[], None] | None = None,
) -> None:
    target_path = Path(save_path) if save_path is not None else Path("saves/rpg_save.json")
    cauldron = resolve_cauldron(game_state, target_path)

    def _on_mutated(summary: str) -> None:
        persist_engine_state(
            game_state=game_state,
            shop_economy=shop_economy,
            engine=engine,
            save_path=target_path,
            status_message=f"Slots: {summary}",
            on_saved=on_state_saved,
        )
        if callable(on_refresh_views):
            on_refresh_views()

    slots_container.content = build_slots_tab(
        page=page,
        wallet=game_state.wallet,
        cauldron=cauldron,
        on_mutated=_on_mutated,
    )
    page.update()
