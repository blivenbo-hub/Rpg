import os
import sys
import time
import traceback

def _crash_log_paths():

    candidates = []

    for env_key in ("ANDROID_ARGUMENT", "P4A_APK_ROOT"):

        val = os.environ.get(env_key)

        if val:

            candidates.append(os.path.join(val, "pocketparty_crash.txt"))

    candidates.append("/storage/emulated/0/Download/pocketparty_crash.txt")

    candidates.append(os.path.join(os.getcwd(), "pocketparty_crash.txt"))

    return candidates

def _write_crash_log(exc_type, exc_val, exc_tb):

    text = "".join(traceback.format_exception(exc_type, exc_val, exc_tb))

    header = f"timestamp={time.time()}\nargv={sys.argv}\n"

    for path in _crash_log_paths():

        try:

            parent = os.path.dirname(path)

            if parent:

                os.makedirs(parent, exist_ok=True)

            with open(path, "a", encoding="utf-8") as fh:

                fh.write(header + text + "\n---\n")

                fh.flush()

                break

        except OSError:

            continue

def _excepthook(exc_type, exc_val, exc_tb):

    _write_crash_log(exc_type, exc_val, exc_tb)

    sys.__excepthook__(exc_type, exc_val, exc_tb)

sys.excepthook = _excepthook


from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from rpg_combat import CombatEngine, CombatantState, EnemyCombatant
from rpg_engine import GameEngine
from rpg_equipment import MaterialSpec, execute_crafting
from rpg_party_factory import MemberCreationSpec
from rpg_quests_flows import (
    DialogueOption,
    start_interpersonal_session,
    start_puzzle_session,
    start_search_session,
)
from game_runtime import default_party_specs
from rpg_core import ClassName
from ui_panels import LogPanel, PartyCreatorPopup, TopBar


def _default_specs():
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


class CrashScreen(ScrollView):
    def __init__(self, tb_text: str, **kwargs):
        super().__init__(do_scroll_x=False, **kwargs)
        lbl = Label(
            text=tb_text,
            font_size=dp(12),
            size_hint_y=None,
            halign="left",
            valign="top",
            padding=[dp(12), dp(36)],
        )
        lbl.bind(width=lambda w, val: setattr(w, "text_size", (val, None)))
        lbl.bind(texture_size=lambda w, val: setattr(w, "height", val[1]))
        self.add_widget(lbl)


class RpgRoot(BoxLayout):
    def __init__(self, engine: GameEngine, **kwargs):
        super().__init__(
            orientation="vertical",
            padding=[dp(8), dp(36), dp(8), dp(12)],
            spacing=dp(6),
            **kwargs,
        )
        self.engine = engine
        self.current_key = None
        self.active_party = None
        self.combat = None
        self.quest_session = None
        self.mode = "Party"
        self._busy = False
        self._last_action_ts = 0.0

        self.top_bar = TopBar(
            on_create_party=self.open_party_creator,
            on_save=self.on_save_party,
            on_load_catchup=self.on_load_party,
            on_grant_xp=self.on_grant_xp,
        )
        self.add_widget(self.top_bar)

        self.tabs = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self._tab_buttons = {}
        for mode_name in ("Party", "Quests", "Combat", "Log"):
            btn = Button(text=mode_name, font_size=dp(12))
            btn.bind(on_release=lambda _w, m=mode_name: self.switch_mode(m))
            self._tab_buttons[mode_name] = btn
            self.tabs.add_widget(btn)
        self.add_widget(self.tabs)

        self.status = Label(
            text="Ready — tap New Party or Load/Sync.",
            size_hint_y=None,
            height=dp(36),
            font_size=dp(13),
            halign="left",
            valign="middle",
        )
        self.status.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - dp(6), val[1])))
        self.add_widget(self.status)

        self.action_bar = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.add_widget(self.action_bar)

        self.panel = LogPanel(max_lines=140)
        self.add_widget(self.panel)

        self.switch_mode("Party")

    def _can_run(self, cooldown: float = 0.35) -> bool:
        now = time.monotonic()
        if self._busy or (now - self._last_action_ts) < cooldown:
            return False
        self._busy = True
        self._last_action_ts = now
        return True

    def _log(self, tag: str, msg: str):
        telemetry = getattr(self.engine, "telemetry", None)
        if telemetry is not None and hasattr(telemetry, "log"):
            telemetry.log(tag, msg)
        if self.mode == "Log":
            self._render_log()

    def _ensure_party(self):
        if self.active_party is not None:
            return self.active_party
        parties = self.engine.list_parties()
        if not parties:
            return None
        key = self.current_key or parties[0][0]
        party, _ = self.engine.load_and_catch_up(key)
        self.current_key = party.party_id
        self.active_party = party
        return party

    def _persist_party(self, party) -> bool:
        for attr in ("save_manager", "saver", "storage", "saves"):
            mgr = getattr(self.engine, attr, None)
            if mgr is not None and callable(getattr(mgr, "save_party", None)):
                mgr.save_party(party)
                return True
        fn = getattr(self.engine, "save_party", None)
        if callable(fn):
            fn(party)
            return True
        return False

    def switch_mode(self, mode: str):
        self.mode = mode
        tabs_setter = getattr(self.tabs, "set_active", None)
        if callable(tabs_setter):
            tabs_setter(mode)
        else:
            for child in getattr(self.tabs, "children", ()):
                label = getattr(child, "text", None)
                if label is not None:
                    if hasattr(child, "state"):
                        child.state = "down" if label == mode else "normal"
                    if hasattr(child, "disabled"):
                        child.disabled = (label == mode)
        for label, btn in getattr(self, "_tab_buttons", {}).items():
            if hasattr(btn, "state"):
                btn.state = "down" if label == mode else "normal"
            if hasattr(btn, "disabled"):
                btn.disabled = (label == mode)
        self.action_bar.clear_widgets()

        if mode == "Party":
            actions = (
                ("Roster", self._render_party),
                ("Craft", self.on_craft_action),
                ("Saves", self.on_list_saves),
            )
        elif mode == "Quests":
            actions = (
                ("Puzzle", self.on_start_puzzle),
                ("Search", self.on_start_search),
                ("Talk", self.on_start_talk),
                ("Resolve", self.on_resolve_quest),
            )
        elif mode == "Combat":
            actions = (
                ("Start Fight", self.on_start_combat),
                ("Weapon Atk", self.on_weapon_attack),
                ("Enemy Turn", self.on_enemy_turn),
            )
        else:
            actions = (("Clear View", lambda: self.panel.set_lines([])),)

        for label, fn in actions:
            b = Button(text=label, font_size=dp(12))
            b.bind(on_release=lambda _, f=fn: f())
            self.action_bar.add_widget(b)

        if mode == "Party":
            self._render_party()
        elif mode == "Quests":
            self._render_quests()
        elif mode == "Combat":
            self._render_combat()
        else:
            self._render_log()

    def _render_party(self):
        party = self._ensure_party()
        if not party:
            self.panel.set_lines(["No party loaded. Tap 'New Party' in the top bar."])
            return
        silver = getattr(getattr(party, "wallet", None), "silver", 0)
        lines = [f"Party: {party.party_id} | Silver: {silver}"]
        for m in party.members:
            cls_name = getattr(m.char_class, 'value', m.char_class)
            lines.append(f"- {m.name} ({cls_name}) L{m.level} XP:{m.xp}")
        self.panel.set_lines(lines)

    def _render_quests(self):
        if self.quest_session is None:
            self.panel.set_lines(["No active quest session. Tap Puzzle, Search, or Talk."])
            return
        self.panel.set_lines([f"Active session: {type(self.quest_session).__name__}", repr(self.quest_session)])

    def _render_combat(self):
        if self.combat is None:
            self.panel.set_lines(["No active encounter. Tap 'Start Fight'."])
            return
        lines = [f"Round {getattr(self.combat, 'round_num', 1)}"]
        for c in getattr(self.combat, "combatants", []):
            lines.append(f"- {c.name}: HP {c.hp}/{c.max_hp}")
        for e in getattr(self.combat, "enemies", []):
            lines.append(f"! {e.name}: HP {e.hp}/{e.max_hp}")
        self.panel.set_lines(lines or [repr(self.combat)])

    def _render_log(self):
        telemetry = getattr(self.engine, "telemetry", None)
        if telemetry is None or not hasattr(telemetry, "recent"):
            self.panel.set_lines(["No telemetry log available."])
            return
        lines = [f"[{r.tag}] {r.message}" for r in telemetry.recent(60)]
        self.panel.set_lines(lines)

    def open_party_creator(self):
        races = ["Human", "Elf", "Dwarf", "Halfling", "Orc"]
        classes = [getattr(c, "value", c.name) for c in ClassName]

        def _apply(rows):
            if not self._can_run():
                return
            try:
                from game_runtime import specs_from_dicts

                payload = rows if rows else default_party_specs()
                specs = specs_from_dicts(payload)
                party, action = self.engine.create_and_save_party(specs)
                self.current_key = party.party_id
                self.active_party = party
                self.combat = None
                self.status.text = f"Party {action}: {len(self.engine.list_parties())} saved"
                self._persist_party(party)
                self._log("ui", f"{action} roster {self.current_key} — open Quests or Combat")
                if self.mode == "Party":
                    try:
                        self._render_party()
                    except Exception as render_exc:
                        self._log("ui", f"render error: {render_exc}")
                        self.panel.set_lines([f"Saved {party.party_id}; render error: {render_exc}"])
            except Exception as exc:
                self.status.text = f"Create failed: {exc}"
                self._log("ui", f"party create error: {exc}")
                self.panel.set_lines([f"Party creation error: {exc}"])
            finally:
                self._busy = False

        popup = PartyCreatorPopup(
            initial_specs=default_party_specs(),
            races=races,
            classes=classes,
            on_confirm=_apply,
        )
        popup.open()

    def on_create_party(self):
        if not self._can_run():
            return
        try:
            party, action = self.engine.create_and_save_party(_default_specs())
            self.current_key = party.party_id
            self.active_party = party
            self.combat = None
            self.status.text = f"Party {action}: {len(self.engine.list_parties())} saved"
            self._log("ui", f"{action} roster {self.current_key}")
            if self.mode == "Party":
                self._render_party()
        finally:
            self._busy = False

    def on_save_party(self):
        if not self._can_run():
            return
        try:
            party = self._ensure_party()
            if not party:
                self.status.text = "Nothing to save yet."
                return
            if self._persist_party(party):
                self.status.text = f"Saved {party.party_id}"
                self._log("save", f"saved {party.party_id}")
            else:
                self.status.text = "Engine has no save_party hook; re-saving via XP/create."
                self._log("save", "no save_manager hook on GameEngine")
        finally:
            self._busy = False

    def on_load_party(self):
        if not self._can_run():
            return
        try:
            parties = self.engine.list_parties()
            if not parties:
                self.status.text = "No saved parties found."
                return
            key = self.current_key or parties[0][0]
            party, report = self.engine.load_and_catch_up(key)
            self.current_key = party.party_id
            self.active_party = party
            self.status.text = f"Loaded {key} | ticks={report.ticks_simulated}"
            self._log("offline", f"+{report.xp_gained} XP, +{report.silver_gained} silver")
            self.switch_mode(self.mode)
        finally:
            self._busy = False

    def on_grant_xp(self):
        if not self._can_run():
            return
        try:
            party = self._ensure_party()
            if not party:
                self.status.text = "Create or load a party first."
                return
            self.engine.grant_xp_and_save(party, 120)
            lvls = ", ".join(f"{m.name}:L{m.level}" for m in party.members)
            self.status.text = lvls
            self._log("xp", f"+120 XP -> {lvls}")
            if self.mode == "Party":
                self._render_party()
        finally:
            self._busy = False

    def on_list_saves(self):
        saves = self.engine.list_parties()
        self.panel.set_lines([f"Saved keys ({len(saves)}):"] + [str(s) for s in saves])

    def on_craft_action(self):
        party = self._ensure_party()
        if not party:
            self.status.text = "Create or load a party first."
            return
        try:
            res = self.engine.craft_and_progress(party, "potion")
            self.status.text = f"Crafted: {res}"
            self._log("craft", str(res))
        except Exception as exc:
            try:
                spec = MaterialSpec("iron_ore", "Iron Ore", "SMITHING", 1)
                self.status.text = f"Crafted: {res}"
                self._log("craft", str(res))
            except Exception as exc2:
                self.status.text = f"Craft error: {exc2}"
                self._log("craft", f"{exc} / {exc2}")
        self._render_party()

    def _make_quest(self, quest_id: str, kind: str, title: str):
        party = self._ensure_party()
        if party is None:
            self.status.text = "Create or load a party first."
            return None, None
        defaults = {
            "puzzle": {
                "puzzle_prompt": "Align the sun and moon wards (north, east, south).",
                "search_clues_needed": 2,
                "interpersonal_rounds_left": 3,
                "interpersonal_npc": "Ward Keeper",
                "flag_key": f"FLAG_{quest_id.upper()}",
                "flag_found": False,
            },
            "search": {
                "puzzle_prompt": "",
                "search_clues_needed": 3,
                "interpersonal_rounds_left": 3,
                "interpersonal_npc": "Quartermaster",
                "flag_key": f"FLAG_{quest_id.upper()}",
                "flag_found": False,
            },
            "interpersonal": {
                "puzzle_prompt": "",
                "search_clues_needed": 2,
                "interpersonal_rounds_left": 4,
                "interpersonal_npc": "Gate Guard",
                "flag_key": f"FLAG_{quest_id.upper()}",
                "flag_found": False,
            },
        }.get(kind, {
            "puzzle_prompt": "",
            "search_clues_needed": 2,
            "interpersonal_rounds_left": 3,
            "interpersonal_npc": "Town Contact",
            "flag_key": f"FLAG_{quest_id.upper()}",
            "flag_found": False,
        })
        quest = type(
            "QuestContext",
            (),
            {
                "quest_id": quest_id,
                "title": title,
                "kind": kind,
                "objective": f"Complete {title.lower()}",
                "reward_xp": 25,
                "reward_silver": 15,
                **defaults,
            },
        )()
        return party, quest

    def on_start_puzzle(self):
        try:
            party, quest = self._make_quest("ruin_gate", "puzzle", "Ruin Gate Puzzle")
            if not party:
                self._render_quests()
                return
            self.quest_session = start_puzzle_session(party, quest)
            self.status.text = "Started puzzle session."
            self._log("quest", "puzzle started")
        except Exception as exc:
            self.status.text = f"Puzzle unavailable: {exc}"
        self._render_quests()

    def on_start_search(self):
        try:
            party, quest = self._make_quest("watchtower", "search", "Watchtower Search")
            if not party:
                self._render_quests()
                return
            self.quest_session = start_search_session(party, quest)
            self.status.text = "Started search session."
            self._log("quest", "search started")
        except Exception as exc:
            self.status.text = f"Search unavailable: {exc}"
        self._render_quests()

    def on_start_talk(self):
        try:
            party, quest = self._make_quest("guard", "interpersonal", "Gate Guard Parley")
            if not party:
                self._render_quests()
                return
            self.quest_session = start_interpersonal_session(party, quest)
            self.status.text = "Started dialogue session."
            self._log("quest", "dialogue started")
        except Exception as exc:
            self.status.text = f"Dialogue unavailable: {exc}"
        self._render_quests()

    def on_resolve_quest(self):
        if self.quest_session is None:
            self.status.text = "Start a Puzzle, Search, or Talk session first."
            self._render_quests()
            return
        party = self._ensure_party()
        try:
            resolved = False
            for method_name in ("resolve", "advance", "step", "complete"):
                fn = getattr(self.quest_session, method_name, None)
                if callable(fn):
                    fn()
                    resolved = True
                    break
            if not resolved and hasattr(self.quest_session, "completed"):
                self.quest_session.completed = True
                resolved = True
            grant_fn = getattr(self.engine, "grant_xp", None)
            if party is not None and callable(grant_fn):
                grant_fn(party, 25)
                self._persist_party(party)
            self.status.text = "Quest resolved (+25 XP)." if resolved else "Quest checked (+25 XP)."
            self._log("quest", self.status.text)
            self.quest_session = None
        except Exception as exc:
            self.status.text = f"Quest resolve error: {exc}"
            self._log("quest", str(exc))
        self._render_quests()

    def on_start_combat(self):
        party = self._ensure_party()
        if not party:
            self.status.text = "Create or load a party first."
            return
        try:
            self.combat_states = [CombatantState(character=m) for m in party.members]
            self.combat_enemies = [
                EnemyCombatant(name="Ash Stalker", archetype="stalker", hp=90, ac=12, dex=9)
            ]
            self.combat = CombatEngine()
            self.combat.build_turn_order(self.combat_states, self.combat_enemies)
            self.status.text = "Encounter started!"
            self._log("combat", "encounter started")
        except Exception as exc:
            self.status.text = f"Combat init error: {exc}"
            self._log("combat", str(exc))
        self._render_combat()

    def on_weapon_attack(self):
        if self.combat is None or not getattr(self, "combat_states", None) or not getattr(self, "combat_enemies", None):
            self.on_start_combat()
            return
        try:
            actor = self.combat_states[0]
            target = self.combat_enemies[0]
            self.combat.resolve_party_weapon_attack(actor, target)
            self.status.text = f"{actor.character.name} hit {target.name} ({target.hp} HP)"
            self._log("combat", f"{actor.character.name} -> {target.name}")
        except Exception as exc:
            self.status.text = f"Attack error: {exc}"
        self._render_combat()

    def on_enemy_turn(self):
        if self.combat is None or not getattr(self, "combat_states", None) or not getattr(self, "combat_enemies", None):
            self.status.text = "Start a fight first."
            return
        try:
            self.combat.resolve_enemy_turn(self.combat_enemies[0], self.combat_states)
            self.combat.tick_end_of_round(self.combat_states)
            self.status.text = "Enemy turn resolved."
            self._log("combat", "enemy turn")
        except Exception as exc:
            self.status.text = f"Enemy turn error: {exc}"
        self._render_combat()


class RpgApkApp(App):
    def _stage(self, msg: str):
        try:
            os.makedirs(self.user_data_dir, exist_ok=True)
            log_path = os.path.join(self.user_data_dir, "rpg_boot.log")
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(f"{time.time():.3f} {msg}\n")
                fh.flush()
        except OSError:
            pass

    def build(self):
        self._stage("build:start")
        try:
            os.makedirs(self.user_data_dir, exist_ok=True)
            save_path = os.path.join(self.user_data_dir, "parties.dat")
            self._stage("engine:init")
            engine = GameEngine(save_path=save_path)
            self._stage("root:init")
            root = RpgRoot(engine)
            self._stage("build:done")
            return root
        except Exception:
            tb = traceback.format_exc()
            self._stage("build:error\n" + tb)
            return CrashScreen(tb)


if __name__ == "__main__":
    _write_crash_log(RuntimeError("BOOT_MARKER"), RuntimeError("entered __main__"), None)
    app = RpgApkApp()
    try:
        app.run()
    except BaseException as exc:
        app._stage(f"run:exit:{type(exc).__name__}:{exc}")
        _write_crash_log(type(exc), exc, exc.__traceback__)
        raise
