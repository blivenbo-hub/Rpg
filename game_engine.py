from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from boss_combat import BossTurnResult, apply_damage_to_boss, resolve_boss_turn
from boss_encounters import ActiveBossEncounter, BossEncounterRoller
from compendium_loader import MonsterCompendium, RPGMonster

CAULDRON_CURRENCIES: tuple[str, ...] = ("silver", "gold", "platinum", "gem")


def default_dragon_cauldron() -> dict[str, int]:
    """Return a fresh zeroed Dragon Cauldron mapping."""
    return {currency: 0 for currency in CAULDRON_CURRENCIES}


def normalize_dragon_cauldron(raw: Any) -> dict[str, int]:
    """Coerce a cauldron mapping into non-negative ints for all 4 currencies."""
    if not isinstance(raw, dict):
        return default_dragon_cauldron()
    normalized: dict[str, int] = {}
    for currency in CAULDRON_CURRENCIES:
        val = raw.get(currency, 0)
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            val = 0
        normalized[currency] = val
    return normalized


@dataclass
class PartyMember:
    name: str
    char_class: str
    level: int = 1
    hp: int = 40
    max_hp: int = 40
    speed: int = 30
    attack: int = 10
    defense: int = 10
    xp: int = 0
    stats: dict[str, int] = field(
        default_factory=lambda: {"STR": 12, "DEX": 12, "CON": 12, "INT": 12, "WIS": 12, "CHA": 12}
    )


@dataclass
class QuestState:
    active_line_id: str = "MQ_FROST_HARLEQUIN"
    locked_line_id: str | None = None
    line_completed: bool = False
    act_index: int = 0
    quest_index: int = 0
    completed_ids: list[str] = field(default_factory=list)
    last_puzzle: dict[str, Any] | None = None
    last_rarity_roll: str | None = None


@dataclass
class GameState:
    party: list[PartyMember]
    gold: int = 100
    loan_balance: int = 0
    stash: list[str] = field(default_factory=list)
    quest_state: QuestState = field(default_factory=QuestState)
    active_boss: ActiveBossEncounter | None = None
    recent_boss_ids: list[str] = field(default_factory=list)
    combat_log: list[str] = field(default_factory=list)
    dragon_cauldron: dict[str, int] = field(default_factory=default_dragon_cauldron)
    wallet: Any = None

    def __post_init__(self) -> None:
        self.dragon_cauldron = normalize_dragon_cauldron(self.dragon_cauldron)


def select_quest_line_for_party(
    party: list[PartyMember],
    quest_manager: QuestLineManager,
) -> str:
    classes = {m.char_class.strip().lower() for m in party}
    has_alchemist = "alchemist" in classes
    has_shaman = "shaman" in classes

    if has_alchemist and not has_shaman:
        target = "MQ_FROST_HARLEQUIN"
    elif has_shaman and not has_alchemist or has_alchemist and has_shaman:
        target = "MQ_GRIM_JESTER_NERULL"
    else:
        target = (
            "MQ_NERULL_FINALE"
            if "MQ_NERULL_FINALE" in quest_manager.lines_by_id
            else "MQ_GRIM_JESTER_NERULL"
        )

    return target if target in quest_manager.lines_by_id else quest_manager.lines[0]["quest_line_id"]


class QuestLineManager:
    def __init__(self, payload: dict[str, Any], compendium: MonsterCompendium) -> None:
        self.payload = payload
        self.compendium = compendium
        self.lines: list[dict[str, Any]] = payload.get("main_quest_lines", [])
        self.lines_by_id = {q["quest_line_id"]: q for q in self.lines}
        self.puzzle_pool: list[dict[str, Any]] = payload.get("random_puzzle_pool", [])
        rarity_weights = payload.get("rarity_config", {}).get(
            "weights", {"Common": 45, "Uncommon": 30, "Rare": 16, "Very Rare": 7, "Legendary": 2}
        )
        self.rarity_labels = list(rarity_weights.keys())
        self.rarity_weights = [float(rarity_weights[k]) for k in self.rarity_labels]

    @classmethod
    def from_json(
        cls,
        compendium: MonsterCompendium,
        path: str | Path = "rpg_main_quest_lines.json",
    ) -> QuestLineManager:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(payload, compendium)

    def get_current_quest(self, state: GameState) -> dict[str, Any] | None:
        line = self.lines_by_id.get(state.quest_state.active_line_id)
        if not line:
            return None
        acts = line.get("acts", [])
        if state.quest_state.act_index >= len(acts):
            return None
        quests = acts[state.quest_state.act_index].get("quests", [])
        if state.quest_state.quest_index >= len(quests):
            return None
        return quests[state.quest_state.quest_index]

    def roll_rarity(self, rng: random.Random) -> str:
        if not self.rarity_labels:
            return "Common"
        return rng.choices(self.rarity_labels, weights=self.rarity_weights, k=1)[0]

    def draw_random_puzzle(self, quest: dict[str, Any], rng: random.Random) -> dict[str, Any]:
        if self.puzzle_pool:
            chosen = dict(rng.choice(self.puzzle_pool))
        else:
            chosen = {
                "id": "PUZ_FALLBACK",
                "type": "skill_check",
                "stat": "WIS",
                "label": "Scout Ahead",
                "dc_base": 12,
            }
        if quest.get("stat_check"):
            chosen["stat"] = quest["stat_check"]
        return chosen

    def build_spawn_roster(self, quest: dict[str, Any]) -> list[dict[str, Any]]:
        roster: list[dict[str, Any]] = []
        for sp in quest.get("spawns", []):
            qty = int(sp.get("qty", 1))
            mon_id = sp.get("monster_id")
            mon: RPGMonster | None = self.compendium.by_id.get(mon_id) if mon_id else None
            if mon is not None:
                for i in range(qty):
                    roster.append(
                        {
                            "instance_id": f"{mon.id}_{i+1}",
                            "monster_id": mon.id,
                            "name": mon.name,
                            "tier": mon.tier,
                            "hp": mon.max_hp,
                            "max_hp": mon.max_hp,
                            "defense": mon.defense,
                            "speed": mon.speed,
                            "damage": mon.primary_action.damage,
                            "damage_type": mon.primary_action.damage_type,
                            "source": "compendium",
                        }
                    )
            else:
                base_hp = 35 if "boss" in quest.get("kind", "") else 12
                base_dmg = 8 if "boss" in quest.get("kind", "") else 4
                for i in range(qty):
                    roster.append(
                        {
                            "instance_id": f"CUSTOM_{i+1}",
                            "monster_id": None,
                            "name": sp.get("name", "Custom Foe"),
                            "tier": "Boss" if "boss" in quest.get("kind", "") else "Standard",
                            "hp": base_hp,
                            "max_hp": base_hp,
                            "defense": 12,
                            "speed": 28,
                            "damage": base_dmg,
                            "damage_type": "Physical",
                            "source": "campaign_custom",
                        }
                    )
        return roster

    def advance_quest(self, state: GameState, rng: random.Random) -> str:
        quest = self.get_current_quest(state)
        if quest:
            qid = quest["id"]
            if qid not in state.quest_state.completed_ids:
                state.quest_state.completed_ids.append(qid)
            if state.quest_state.locked_line_id is None:
                state.quest_state.locked_line_id = state.quest_state.active_line_id

            rarity = self.roll_rarity(rng) if quest.get("reward_rarity") == "roll_random" else "Common"
            state.quest_state.last_rarity_roll = rarity
            loot_items = list(quest.get("named_loot", []))
            reward_entry = f"[{rarity}] {quest['title']}"
            if loot_items:
                reward_entry += f" ({', '.join(loot_items)})"
            state.stash.append(reward_entry)

        line = self.lines_by_id.get(state.quest_state.active_line_id)
        if not line:
            return "Quest line not found."
        acts = line.get("acts", [])
        act = acts[state.quest_state.act_index]
        quests = act.get("quests", [])

        if state.quest_state.quest_index + 1 < len(quests):
            state.quest_state.quest_index += 1
            nxt = quests[state.quest_state.quest_index]
            return f"Quest complete! Next: {nxt['title']}"

        if state.quest_state.act_index + 1 < len(acts):
            state.quest_state.act_index += 1
            state.quest_state.quest_index = 0
            nxt_act = acts[state.quest_state.act_index]
            return f"Act complete! Entering Act {nxt_act['act']}: {nxt_act['title']}"

        state.quest_state.line_completed = True
        state.quest_state.locked_line_id = None
        return f"Main quest line '{line['title']}' completed! Questline lock released."


class RPGGameEngine:
    def __init__(
        self,
        compendium: MonsterCompendium,
        quest_manager: QuestLineManager,
        rng: random.Random | None = None,
    ) -> None:
        self.compendium = compendium
        self.quest_manager = quest_manager
        self.rng = rng or random.Random()
        self.boss_roller = BossEncounterRoller(compendium)

    def party_level(self, state: GameState) -> int:
        if not state.party:
            return 1
        return max(m.level for m in state.party)

    def add_cauldron_wager(self, state: GameState, currency: str, amount: int) -> None:
        """Feed non-gem slot bets into the Dragon Cauldron."""
        curr = currency.strip().lower()
        if curr == "gem" or curr not in CAULDRON_CURRENCIES or amount <= 0:
            return
        state.dragon_cauldron = normalize_dragon_cauldron(state.dragon_cauldron)
        state.dragon_cauldron[curr] += int(amount)

    def add_cauldron_wildcard_gem(self, state: GameState, wild_gems: int = 1) -> None:
        """Feed wildcard gem bonuses into the Dragon Cauldron."""
        if wild_gems <= 0:
            return
        state.dragon_cauldron = normalize_dragon_cauldron(state.dragon_cauldron)
        state.dragon_cauldron["gem"] += int(wild_gems)

    def claim_dragon_cauldron(
        self,
        state: GameState,
        multiplier: int,
        bonus_gems: int = 0,
    ) -> dict[str, int]:
        """Claim and zero out the Dragon Cauldron into state.wallet (and sync state.gold)."""
        state.dragon_cauldron = normalize_dragon_cauldron(state.dragon_cauldron)
        claimed: dict[str, int] = {}
        for curr in CAULDRON_CURRENCIES:
            total = state.dragon_cauldron[curr] * max(0, int(multiplier))
            if curr == "gem":
                total += max(0, int(bonus_gems))
            if total > 0:
                claimed[curr] = total
                if state.wallet is not None and hasattr(state.wallet, curr):
                    setattr(state.wallet, curr, int(getattr(state.wallet, curr, 0)) + total)
                if curr == "gold":
                    state.gold += total
            state.dragon_cauldron[curr] = 0
        if claimed:
            state.combat_log.append(f"Dragon Cauldron claimed ({multiplier}x): {claimed}.")
        return claimed

    def start_current_quest_encounter(self, state: GameState) -> dict[str, Any]:
        if state.quest_state.locked_line_id is not None:
            state.quest_state.active_line_id = state.quest_state.locked_line_id
        elif not state.quest_state.line_completed and not state.quest_state.completed_ids:
            state.quest_state.active_line_id = select_quest_line_for_party(
                state.party, self.quest_manager
            )

        quest = self.quest_manager.get_current_quest(state)
        if not quest:
            return {"status": "complete", "message": "No remaining quests in active line."}

        kind = quest.get("kind", "combat")
        if kind == "non_combat_puzzle":
            puzzle = self.quest_manager.draw_random_puzzle(quest, self.rng)
            state.quest_state.last_puzzle = puzzle
            msg = f"Quest Event [{quest['title']}]: Draw {puzzle['label']} ({puzzle['stat']} DC {puzzle['dc_base']})."
            state.combat_log.append(msg)
            return {"status": "puzzle", "quest": quest, "puzzle": puzzle, "message": msg}

        roster = self.quest_manager.build_spawn_roster(quest)
        boss_enc: ActiveBossEncounter | None = None
        if kind == "boss_combat":
            lvl = self.party_level(state)
            boss_enc = self.boss_roller.roll_boss(lvl, rng=self.rng, include_mythic=lvl >= 10)
            if boss_enc is not None:
                state.active_boss = boss_enc
                state.recent_boss_ids = list(self.boss_roller.recent_ids)

        msg = f"Encounter started: {quest['title']} ({len(roster)} spawns"
        msg += f" + Boss: {boss_enc.name} Ph.{boss_enc.phase})" if boss_enc else ")"
        state.combat_log.append(msg)
        return {"status": "combat", "quest": quest, "roster": roster, "boss": boss_enc, "message": msg}

    def resolve_puzzle_attempt(self, state: GameState, roll_total: int) -> dict[str, Any]:
        quest = self.quest_manager.get_current_quest(state)
        puzzle = state.quest_state.last_puzzle or {"stat": "WIS", "dc_base": 12, "label": "Check"}
        dc = int(puzzle.get("dc_base", 12))
        if roll_total >= dc:
            summary = self.quest_manager.advance_quest(state, self.rng)
            state.combat_log.append(f"Puzzle passed ({roll_total} vs DC {dc}). {summary}")
            return {"success": True, "message": summary}

        fail_spawns = quest.get("on_fail_spawn", []) if quest else []
        state.combat_log.append(
            f"Puzzle failed ({roll_total} vs DC {dc}); {len(fail_spawns)} hazard spawn(s) triggered."
        )
        return {"success": False, "fail_spawns": fail_spawns}

    def build_turn_order(self, state: GameState, roster: list[dict[str, Any]]) -> list[tuple[str, int, int]]:
        queue: list[tuple[str, int, int]] = []
        for idx, member in enumerate(state.party):
            if member.hp > 0:
                queue.append(("party", member.speed, idx))
        for idx, foe in enumerate(roster):
            if foe["hp"] > 0:
                queue.append(("mob", int(foe["speed"]), idx))
        if state.active_boss and state.active_boss.hp > 0:
            queue.append(("boss", state.active_boss.speed, 0))
        queue.sort(key=lambda entry: entry[1], reverse=True)
        return queue

    def apply_loan_garnishment(self, state: GameState, gross_gold: int) -> int:
        if state.loan_balance <= 0 or gross_gold <= 0:
            return gross_gold
        garnished = max(1, int(round(gross_gold * 0.15)))
        paid = min(state.loan_balance, garnished)
        state.loan_balance -= paid
        return max(0, gross_gold - paid)

    def grant_party_xp(self, state: GameState, xp: int) -> None:
        if not state.party or xp <= 0:
            return
        share = max(1, xp // len(state.party))
        for member in state.party:
            member.xp += share
            while member.xp >= member.level * 100:
                member.xp -= member.level * 100
                member.level += 1
                member.max_hp += 12
                member.hp = member.max_hp
                member.attack += 3
                member.defense += 2

    def step_boss_turn(self, state: GameState) -> BossTurnResult | None:
        if not state.active_boss or state.active_boss.hp <= 0:
            return None
        alive_indices = [i for i, m in enumerate(state.party) if m.hp > 0]
        res = resolve_boss_turn(state.active_boss, self.compendium, alive_indices, rng=self.rng)
        state.combat_log.append(f"{res.boss_name} uses {res.action_name} ({res.damage} {res.damage_type}).")
        for idx in res.target_indices:
            member = state.party[idx]
            mitigated = max(1, res.damage - max(0, member.defense // 4))
            member.hp = max(0, member.hp - mitigated)
            state.combat_log.append(f"  -> {member.name} takes {mitigated} dmg (HP {member.hp}/{member.max_hp}).")
        return res

    def apply_party_hit_to_boss(self, state: GameState, raw_damage: int) -> BossTurnResult | None:
        if not state.active_boss:
            return None
        res = apply_damage_to_boss(state.active_boss, self.compendium, raw_damage, rng=self.rng)
        if res.phase_changed and res.phase_message:
            state.combat_log.append(res.phase_message)
        elif res.defeated:
            net_gold = self.apply_loan_garnishment(state, res.gold_reward)
            state.gold += net_gold
            if state.wallet is not None and hasattr(state.wallet, "gold"):
                state.wallet.gold = int(getattr(state.wallet, "gold", 0)) + net_gold
            self.grant_party_xp(state, res.xp_reward)
            state.stash.extend(res.loot_drops)
            state.active_boss = None
            quest_msg = self.quest_manager.advance_quest(state, self.rng)
            state.combat_log.append(
                f"Defeated {res.boss_name}! +{net_gold}g, +{res.xp_reward} XP, Loot: {', '.join(res.loot_drops)}. {quest_msg}"
            )
        return res
