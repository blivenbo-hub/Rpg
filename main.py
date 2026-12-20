import os
import time
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from rpg_core import ClassName
from rpg_engine import GameEngine
from rpg_party_factory import MemberCreationSpec
from ui_panels import LogPanel, TopBar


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


class RpgRoot(BoxLayout):
    def __init__(self, engine: GameEngine, **kwargs):
        super().__init__(
            orientation="vertical",
            padding=[dp(8), dp(36), dp(8), dp(12)],
            spacing=dp(8),
            **kwargs,
        )
        self.engine = engine
        self.current_key = None
        self._busy = False
        self._last_action_ts = 0.0

        self.top_bar = TopBar(
            on_save=self.on_create_party,
            on_load_catchup=self.on_load_party,
            on_grant_xp=self.on_grant_xp,
        )
        self.add_widget(self.top_bar)

        self.status = Label(
            text="Ready.",
            size_hint_y=None,
            height=dp(36),
            font_size=dp(14),
            halign="left",
            valign="middle",
        )
        self.status.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - dp(6), val[1])))
        self.add_widget(self.status)

        self.log_panel = LogPanel(max_lines=120)
        self.add_widget(self.log_panel)
        self._refresh_log()

    def _can_run(self, cooldown: float = 0.75) -> bool:
        now = time.monotonic()
        if self._busy or (now - self._last_action_ts) < cooldown:
            return False
        self._busy = True
        self._last_action_ts = now
        return True

    def _append_log(self, line: str):
        self.engine.telemetry.log("ui", line)
        self._refresh_log()

    def _refresh_log(self):
        lines = [f"[{r.tag}] {r.message}" for r in self.engine.telemetry.recent(40)]
        self.log_panel._lines.clear()
        self.log_panel._lines.extend(lines if lines else ["No events yet."])
        self.log_panel._label.text = "\n".join(self.log_panel._lines)

    def on_create_party(self):
        if not self._can_run():
            return
        try:
            party, action = self.engine.create_and_save_party(_default_specs())
            self.current_key = party.party_id
            self.status.text = f"Party {action}: {len(self.engine.list_parties())} saved"
            self._append_log(f"{action} roster {self.current_key}")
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
            self.status.text = f"Loaded {key} | ticks={report.ticks_simulated}"
            self._append_log(f"Offline +{report.xp_gained} XP, +{report.silver_gained} silver")
        finally:
            self._busy = False

    def on_grant_xp(self):
        if not self._can_run():
            return
        try:
            parties = self.engine.list_parties()
            if not parties:
                self.status.text = "Create or load a party first."
                return
            key = self.current_key or parties[0][0]
            party, _ = self.engine.load_and_catch_up(key)
            self.engine.grant_xp_and_save(party, 120)
            lvls = ", ".join(f"{m.name}:L{m.level}" for m in party.members)
            self.status.text = lvls
            self._append_log(f"Granted 120 XP -> {lvls}")
        finally:
            self._busy = False


class RpgApkApp(App):
    def build(self):
        app_dir = self.user_data_dir if os.path.isdir(self.user_data_dir) else os.path.dirname(os.path.abspath(__file__))
        save_path = os.path.join(app_dir, "parties.dat")
        return RpgRoot(GameEngine(save_path=save_path))


if __name__ == "__main__":
    RpgApkApp().run()
