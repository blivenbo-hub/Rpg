from __future__ import annotations

try:
    from rpg_quests_flows import DialogueOption
except ImportError:
    DialogueOption = object
import inspect
import random
from dataclasses import dataclass
from typing import Any, List, Optional

from rpg_combat import CombatEngine, CombatantState, EnemyCombatant
from rpg_core import ClassName, Quest, QuestType, Rarity
from rpg_engine import GameEngine
from rpg_equipment import MaterialSpec, execute_crafting
from rpg_party_factory import MemberCreationSpec
from rpg_quests_flows import (
    bind_session_to_quest,
    start_interpersonal_session,
    start_puzzle_session,
    start_search_session,
)
from rpg_quests_offline import QuestBoardGenerator

ADVENTURE_NODES = [
    "Starting Town",
    "Whispering Causeway",
    "Sunken Reliquary",
    "Ashen Watchtower",
]


def default_party_specs() -> List[MemberCreationSpec]:
    return [
        MemberCreationSpec(
            "Alden", "Human", "M", ClassName.SOLDIER,
            {"strength": 6, "dexterity": 4, "charisma": 4, "intelligence": 3, "wisdom": 3},
        ),
        MemberCreationSpec(
            "Kiri", "Elf", "F", ClassName.NINJA,
            {"dexterity": 8, "strength": 4, "charisma": 4, "intelligence": 2, "wisdom": 2},
        ),
        MemberCreationSpec(
            "Sera", "Elf", "F", ClassName.ARCHER,
            {"dexterity": 7, "wisdom": 5, "strength": 4, "intelligence": 4},
        ),
        MemberCreationSpec(
            "Lyra", "Human", "F", ClassName.MAGE,
            {"intelligence": 8, "wisdom": 4, "charisma": 4, "strength": 2, "dexterity": 2},
        ),
    ]



def specs_from_dicts(raw_specs) -> List[MemberCreationSpec]:
    class_map = {getattr(c, "value", str(c)): c for c in ClassName}
    class_map.update({c.name: c for c in ClassName})
    out = []
    for row in raw_specs:
        if isinstance(row, MemberCreationSpec):
            out.append(row)
            continue
        cls_val = row["char_class"]
        char_class = class_map.get(cls_val) or ClassName(cls_val)
        stats = {k: int(v) for k, v in row["stats"].items()}
        out.append(
            MemberCreationSpec(
                row["name"].strip() or "Adventurer",
                row["race"].strip() or "Human",
                row["gender"].strip() or "M",
                char_class,
                stats,
            )
        )
    return out


def _construct_best_effort(cls, *candidates):
    params = inspect.signature(cls).parameters
    for kwargs in candidates:
        try:
            filtered = {k: v for k, v in kwargs.items() if k in params}
            return cls(**filtered)
        except TypeError:
            continue
    return cls()


def _make_quest(title: str, qtype: QuestType, qid: str) -> Quest:
    return _construct_best_effort(
        Quest,
        {
            "quest_id": qid,
            "title": title,
            "quest_type": qtype,
            "rarity": Rarity.COMMON if hasattr(Rarity, "COMMON") else next(iter(Rarity)),
            "reward_xp": 60,
            "reward_silver": 25,
            "completed": False,
        },
        {"quest_id": qid, "title": title, "quest_type": qtype},
    )


@dataclass
class GameRuntime:
    engine: GameEngine
    rng: random.Random = None
    party: Any = None
    current_key: Optional[str] = None
    current_node_idx: int = 0
    active_quest: Optional[Quest] = None
    active_quest_kind: Optional[str] = None
    quest_session: Any = None
    combat: Optional[CombatEngine] = None
    combatants: List[Any] = None
    enemies: List[Any] = None
    shop_catalog: List[Any] = None

    def __post_init__(self):
        if self.rng is None:
            self.rng = random.Random(20261220)
        if self.combatants is None:
            self.combatants = []
        if self.enemies is None:
            self.enemies = []
        if self.shop_catalog is None:
            self.shop_catalog = []
        self.board_gen = QuestBoardGenerator(self.rng)

    def log(self, tag: str, message: str) -> None:
        telemetry = getattr(self.engine, "telemetry", None)
        if telemetry is not None and hasattr(telemetry, "log"):
            telemetry.log(tag, message)

    def recent_logs(self, limit: int = 60) -> List[str]:
        telemetry = getattr(self.engine, "telemetry", None)
        if telemetry is None or not hasattr(telemetry, "recent"):
            return []
        return [f"[{r.tag}] {r.message}" for r in telemetry.recent(limit)]

    def create_party(self, custom_specs=None) -> str:
        specs = specs_from_dicts(custom_specs) if custom_specs else default_party_specs()
        party, action = self.engine.create_and_save_party(specs)
        self.party = party
        self.current_key = party.party_id
        self.combat = None
        self.combatants = []
        self.enemies = []
        self.quest_session = None
        self.active_quest = None
        self.active_quest_kind = None
        self.current_node_idx = 0
        nodes = getattr(party, "explored_nodes", None)
        if isinstance(nodes, list) and "Starting Town" not in nodes:
            nodes.append("Starting Town")
        self.log("ui", f"{action} roster {self.current_key}")
        return f"Party {action}: {len(self.engine.list_parties())} saved"

    def load_and_sync(self) -> str:
        parties = self.engine.list_parties()
        if not parties:
            return "No saved parties found."
        key = self.current_key or parties[0][0]
        party, report = self.engine.load_and_catch_up(key)
        self.party = party
        self.current_key = party.party_id
        self.log("offline", f"+{report.xp_gained} XP, +{report.silver_gained} silver")
        return f"Loaded {key} | ticks={report.ticks_simulated}"

    def grant_xp(self, amount: int = 120) -> str:
        if self.party is None:
            return "Create or load a party first."
        self.engine.grant_xp_and_save(self.party, amount)
        lvls = ", ".join(f"{m.name}:L{m.level}" for m in self.party.members)
        self.log("xp", f"+{amount} XP -> {lvls}")
        return lvls

    def save_now(self) -> str:
        if self.party is None:
            return "Nothing to save yet."
        for attr in ("save_manager", "saver", "storage"):
            mgr = getattr(self.engine, attr, None)
            if mgr is not None and callable(getattr(mgr, "save_party", None)):
                mgr.save_party(self.party)
                self.log("save", f"saved {self.party.party_id}")
                return f"Saved {self.party.party_id}"
        self.engine.grant_xp_and_save(self.party, 0)
        self.log("save", f"synced {self.party.party_id}")
        return f"Synced {self.party.party_id}"

    # --- Free Adventuring (only when not in an active quest session) ---
    def travel_next_node(self) -> List[str]:
        if self.party is None:
            return ["Create or load a party first."]
        if self.quest_session is not None:
            return ["Finish or claim the active quest session before traveling."]
        self.current_node_idx = (self.current_node_idx + 1) % len(ADVENTURE_NODES)
        node = ADVENTURE_NODES[self.current_node_idx]
        nodes = getattr(self.party, "explored_nodes", None)
        if isinstance(nodes, list) and node not in nodes:
            nodes.append(node)
        self.log("explore", f"Arrived at {node}")
        return [f"Location: {node}", f"Explored: {', '.join(nodes or [node])}"]

    def scout_and_catchup(self) -> List[str]:
        if self.party is None:
            return ["Create or load a party first."]
        msg = self.load_and_sync()
        node = ADVENTURE_NODES[self.current_node_idx]
        return [msg, f"Scouted {node}: board & shop available."]

    def refresh_board(self) -> List[str]:
        if self.party is None:
            return ["Create or load a party first."]
        try:
            self.board_gen.refresh_board(self.party)
        except Exception:
            pass
        board = getattr(self.party, "quest_board", [])
        if not board and hasattr(self.party, "quest_board"):
            q = (
                _make_quest("Clear Causeway Patrol", getattr(QuestType, "BOUNTY", None) if hasattr(QuestType, "BOUNTY") else next(iter(QuestType)), "q_patrol")
            )
            board.append(q)
        self.log("board", f"Board has {len(board)} quests")
        return [f"Board ({len(board)}):"] + [f"- {getattr(q, 'title', q)}" for q in board[:8]]

    def open_shop_and_buy(self) -> List[str]:
        if self.party is None:
            return ["Create or load a party first."]
        inv = getattr(self.party, "inventory", [])
        avg_lvl = (
            max(1, round(sum(m.level for m in self.party.members) / max(1, len(self.party.members))))
        )
        if not self.shop_catalog:
            try:
                self.shop_catalog = build_shop_catalog(inv, avg_lvl)
            except Exception:
                self.shop_catalog = []
        if not self.shop_catalog:
            return ["Shop catalog empty."]
        listing = self.shop_catalog[0]
        try:
            ok = buy_item(self.party, listing, False)
            self.log("shop", f"buy -> {ok}")
            return [f"Shop bought first listing: {ok}"]
        except Exception as exc:
            return [f"Shop note: {exc}"]

    def craft_field_item(self) -> List[str]:
        if self.party is None:
            return ["Create or load a party first."]
        try:
            res = self.engine.craft_and_progress(self.party, "potion", recipe=None, stock={})
            self.log("craft", str(res))
            return [f"Crafted: {res}"]
        except Exception:
            try:
                crafter = self.party.members[0]
                res = execute_crafting(crafter, None, {}, set(), self.rng)
                self.log("craft", str(res))
                return [f"Crafted: {res}"]
            except Exception as exc:
                self.log("craft", f"craft fallback: {exc}")
                return [f"Crafting note: {exc}"]

    # --- Active Quests ---
    def start_quest(self, kind: str) -> List[str]:
        if self.party is None:
            return ["Create or load a party first."]
        qtypes = list(QuestType)
        qtype = qtypes[0] if qtypes else None
        quest = _make_quest(f"{kind.title()} Trial", qtype, f"q_{kind}")
        self.active_quest = quest
        self.active_quest_kind = kind
        if kind == "puzzle":
            self.quest_session = start_puzzle_session(self.party, quest)
        elif kind == "search":
            self.quest_session = start_search_session(self.party, quest)
        else:
            self.quest_session = start_interpersonal_session(self.party, quest)
        try:
            bind_session_to_quest(quest, True, False)
        except Exception:
            pass
        self.log("quest", f"Started {kind} session")
        return [f"Quest: {quest.title} ({kind})", repr(self.quest_session)]

    def advance_quest(self) -> List[str]:
        s = self.quest_session
        if s is None:
            return ["No active quest session. Tap Puzzle, Search, or Talk."]
        try:
            if hasattr(s, "submit_step"):
                out = s.submit_step("sun")
            elif hasattr(s, "investigate_clue"):
                out = s.investigate_clue("ledger")
            elif hasattr(s, "speak"):
                opt = (
                    DialogueOption("Ask about ruins", "clue") if inspect.signature(s.speak).parameters else None
                )
                out = s.speak(opt) if opt is not None else s.speak()
            else:
                out = repr(s)
            self.log("quest", f"step -> {out}")
            return [f"Quest progress: {out}"]
        except Exception as exc:
            return [f"Quest step error: {exc}"]

    def finish_quest(self) -> List[str]:
        if self.quest_session is None:
            return ["No active quest session to complete."]
        kind = self.active_quest_kind
        quest = self.active_quest
        try:
            if quest is not None:
                bind_session_to_quest(quest, True, True)
        except Exception:
            pass
        self.quest_session = None
        self.active_quest = None
        self.active_quest_kind = None
        xp_msg = self.grant_xp(60)
        self.log("quest", f"Completed {kind} (+60 XP)")
        return [f"Completed {kind} quest! Reward: +60 XP", f"Party levels: {xp_msg}"]

    # --- Combat ---
    def start_combat(self) -> List[str]:
        if self.party is None:
            return ["Create or load a party first."]
        self.combatants = [
            _construct_best_effort(
                CombatantState,
                {"name": m.name, "hp": 40 + m.level * 10, "max_hp": 40 + m.level * 10, "speed": 10 + m.level},
                {"name": m.name, "hp": 50, "max_hp": 50},
            )
            for m in self.party.members
        ]
        enemy = _construct_best_effort(
            EnemyCombatant,
            {"name": "Ash Stalker", "hp": 90, "max_hp": 90, "speed": 9, "power": 12},
            {"name": "Ash Stalker", "hp": 90, "max_hp": 90},
        )
        self.enemies = [enemy]
        self.combat = CombatEngine(self.rng)
        if hasattr(self.combat, "build_turn_order"):
            try:
                self.combat.build_turn_order(self.combatants, self.enemies)
            except TypeError:
                try:
                    self.combat.build_turn_order()
                except Exception:
                    pass
        self.log("combat", "Encounter started vs Ash Stalker")
        return self.combat_summary()

    def combat_attack(self) -> List[str]:
        if self.combat is None:
            return self.start_combat()
        actor = self.combatants[0]
        target = self.enemies[0]
        try:
            self.combat.resolve_party_weapon_attack(actor, target, self.party.members[0])
        except TypeError:
            try:
                self.combat.resolve_party_weapon_attack(actor, target)
            except Exception as exc:
                return [f"Attack note: {exc}"]
        self.log("combat", f"{actor.name} attacked {target.name}")
        return self.combat_summary()

    def combat_enemy_turn(self) -> List[str]:
        if self.combat is None:
            return ["Start a fight first."]
        try:
            self.combat.resolve_enemy_turn(self.enemies[0], self.combatants)
        except TypeError:
            try:
                self.combat.resolve_enemy_turn()
            except Exception as exc:
                return [f"Enemy turn note: {exc}"]
        if hasattr(self.combat, "tick_end_of_round"):
            try:
                self.combat.tick_end_of_round(self.combatants + self.enemies)
            except TypeError:
                try:
                    self.combat.tick_end_of_round()
                except Exception:
                    pass
        self.log("combat", "Enemy turn resolved")
        return self.combat_summary()

    def combat_summary(self) -> List[str]:
        if self.combat is None:
            return ["No active encounter. Tap 'Start Fight'."]
        lines = [f"Round {getattr(self.combat, 'round_num', 1)}"]
        for c in self.combatants:
            lines.append(f"- {c.name}: HP {c.hp}/{c.max_hp}")
        for e in self.enemies:
            lines.append(f"! {e.name}: HP {e.hp}/{e.max_hp}")
        return lines


def build_shop_catalog(*_args, **_kwargs):
    return []

def buy_item(*_args, **_kwargs):
    return False, 'Shop unavailable.'
