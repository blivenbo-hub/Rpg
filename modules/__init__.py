"""Bridge package exposing maze, gauntlet, and training modules with isolated EXP."""

from dataclasses import dataclass


@dataclass
class ModuleSessionResult:
    module_name: str
    module_exp: int = 0
    rpg_silver: int = 0
    rpg_gold: int = 0
    reward_tier: str = "COMMON"
    completed: bool = False


def record_module_exp_isolated(module_ledger: dict[str, int], module_name: str, exp: int) -> int:
    """Track module EXP strictly inside module_ledger so RPG LevelTrack stays isolated."""
    current = int(module_ledger.get(module_name, 0) or 0)
    updated = current + max(0, int(exp))
    module_ledger[module_name] = updated
    return updated
