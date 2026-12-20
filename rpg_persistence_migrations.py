from __future__ import annotations

from typing import Callable, Dict

CURRENT_SAVE_SCHEMA = 2

MigrationFn = Callable[[dict], dict]


def _migrate_v1_to_v2(blob: dict) -> dict:
    migrated = dict(blob)
    migrated.setdefault("materials_stock", {})
    migrated.setdefault("tutorial_skipped", bool(migrated.get("tutorial_completed", False)))
    for member in migrated.get("members", []):
        member.setdefault("active_duration_spell", None)
        member.setdefault("crafting_levels", {})
        member.setdefault("crafting_xp", {})
        member.setdefault("greater_classes", [])
    migrated["schema_version"] = 2
    return migrated


MIGRATIONS: Dict[int, MigrationFn] = {
    1: _migrate_v1_to_v2,
}


def migrate_save_container(container: Dict[str, dict]) -> Dict[str, dict]:
    """Upgrades every stored party blob in-place before SaveManager hydrates dataclasses."""
    upgraded: Dict[str, dict] = {}
    for roster_key, blob in container.items():
        current = dict(blob)
        version = int(current.get("schema_version", 1))
        while version < CURRENT_SAVE_SCHEMA and version in MIGRATIONS:
            current = MIGRATIONS[version](current)
            version = int(current.get("schema_version", version + 1))
        current["schema_version"] = CURRENT_SAVE_SCHEMA
        upgraded[roster_key] = current
    return upgraded

