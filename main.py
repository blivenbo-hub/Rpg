import os
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from rpg_core import ClassName
from rpg_engine import GameEngine
from rpg_party_factory import MemberCreationSpec

def _default_specs():
    return [
        MemberCreationSpec("Alden", "Human", "M", ClassName.SOLDIER, {"strength": 6, "dexterity": 4, "charisma": 4, "intelligence": 3, "wisdom": 3}),
        MemberCreationSpec("Kiri", "Elf", "F", ClassName.NINJA, {"dexterity": 8, "strength": 4, "charisma": 4, "intelligence": 2, "wisdom": 2}),
        MemberCreationSpec("Sera", "Elf", "F", ClassName.ARCHER, {"dexterity": 7, "wisdom": 5, "strength": 4, "intelligence": 4}),
        MemberCreationSpec("Lyra", "Human", "F", ClassName.MAGE, {"intelligence": 8, "wisdom": 4, "charisma": 4, "strength": 2, "dexterity": 2}),
    ]

class RpgRoot(BoxLayout):
    def __init__(self, engine: GameEngine, **kwargs):
        super().__init__(orientation="vertical", padding=12, spacing=8, **kwargs)
        self.engine = engine
        self.current_key = None

        controls = BoxLayout(size_hint_y=None, height=56, spacing=8)
        for label, fn in [
            ("New/Save Party", self.on_create_party),
            ("Load & Catch Up", self.on_load_party),
            ("Grant XP", self.on_grant_xp),
        ]:
            btn = Button(text=label)
            btn.bind(on_press=fn)
            controls.add_widget(btn)
        self.add_widget(controls)

        self.status = Label(text="Ready.", size_hint_y=None, height=44)
        self.add_widget(self.status)

        scroller = ScrollView()
        self.log_label = Label(text="", size_hint_y=None, halign="left", valign="top")
        self.log_label.bind(texture_size=lambda inst, val: setattr(inst, "height", val[1]))
        self.log_label.bind(width=lambda inst, val: setattr(inst, "text_size", (val, None)))
        scroller.add_widget(self.log_label)
        self.add_widget(scroller)
        self._refresh_log()

    def _append_log(self, line: str):
        self.engine.telemetry.log("ui", line)
        self._refresh_log()

    def _refresh_log(self):
        lines = [f"[{r.tag}] {r.message}" for r in self.engine.telemetry.recent(30)]
        self.log_label.text = "\n".join(lines) if lines else "No events yet."

    def on_create_party(self, _btn):
        party, action = self.engine.create_and_save_party(_default_specs())
        self.current_key = party.party_id
        self.status.text = f"Party {action}: {len(self.engine.list_parties())} saved"
        self._append_log(f"{action} roster {self.current_key}")

    def on_load_party(self, _btn):
        parties = self.engine.list_parties()
        if not parties:
            self.status.text = "No saved parties found."
            return
        key = self.current_key or parties[0][0]
        party, report = self.engine.load_and_catch_up(key)
        self.current_key = party.party_id
        self.status.text = f"Loaded {key} | ticks={report.ticks_simulated}"
        self._append_log(f"Offline +{report.xp_gained} XP, +{report.silver_gained} silver")

    def on_grant_xp(self, _btn):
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

class RpgApkApp(App):
    def build(self):
        app_dir = self.user_data_dir if os.path.isdir(self.user_data_dir) else os.path.dirname(os.path.abspath(__file__))
        save_path = os.path.join(app_dir, "parties.dat")
        return RpgRoot(GameEngine(save_path=save_path))

if __name__ == "__main__":
    RpgApkApp().run()
