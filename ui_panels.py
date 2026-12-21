from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.gridlayout import GridLayout
"""UI panels and popups for PocketPartyRPG."""

from collections import deque
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView


from kivy.uix.popup import Popup


from kivy.clock import Clock
from kivy.metrics import dp
class TopBar(BoxLayout):
    """Top action bar for party creation, persistence, and XP."""
    def __init__(self, on_save, on_load_catchup, on_grant_xp, on_create_party=None, **kwargs):
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(52),
            padding=[dp(8), dp(6), dp(8), dp(6)],
            spacing=dp(6),
            **kwargs,
        )
        items = []
        if callable(on_create_party):
            items.append(("New Party", on_create_party))
        items.extend((
            ("Save Party", on_save),
            ("Load / Catch Up", on_load_catchup),
            ("Grant XP", on_grant_xp),
        ))
        for text, cb in items:
            btn = Button(
                text=text,
                font_size=dp(13),
                halign="center",
                valign="middle",
                shorten=True,
                shorten_from="right",
            )
            btn.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - dp(8), s[1])))
            btn.bind(on_release=lambda _, fn=cb: fn())
            self.add_widget(btn)


class LogPanel(ScrollView):
    """Scrollable log output panel."""
    def __init__(self, max_lines=120, **kwargs):
        super().__init__(do_scroll_x=False, **kwargs)
        self._lines = deque(maxlen=max_lines)
        self._label = Label(
            text="",
            font_size=dp(13),
            size_hint_y=None,
            halign="left",
            valign="top",
            padding=[dp(10), dp(8)],
        )
        self._label.bind(width=lambda w, val: setattr(w, "text_size", (val, None)))
        self._label.bind(texture_size=lambda w, val: setattr(w, "height", val[1]))
        self.add_widget(self._label)

    def set_lines(self, lines):
        maxlen = self._lines.maxlen
        self._lines.clear()
        if maxlen is not None:
            self._lines = deque(maxlen=maxlen)
        self._label.text = ""
        for line in lines:
            self.append(str(line))

    def append(self, line: str):
        self._lines.append(line)
        self._label.text = "\n".join(self._lines)
        Clock.schedule_once(lambda _dt: setattr(self, "scroll_y", 0), 0)


class PartyCreatorPopup(Popup):
    """Popup modal for creating a party with custom names, classes, and point-buy stats."""

    STATS = ("strength", "dexterity", "charisma", "intelligence", "wisdom")

    def __init__(
        self,
        on_create=None,
        races=None,
        classes=None,
        initial_specs=None,
        on_confirm=None,
        point_pool: int = 20,
        **kwargs,
    ):
        self.point_pool = point_pool
        super().__init__(
            title="Create Party",
            size_hint=(0.96, 0.92),
            auto_dismiss=False,
            **kwargs,
        )
        self.on_create = on_create
        self.on_confirm = on_confirm
        self.races = list(races) if races else ["Human", "Elf", "Dwarf", "Halfling", "Orc"]
        self.classes = list(classes) if classes else ["Soldier", "Ninja", "Archer", "Mage"]
        self.specs = self._normalize_specs(initial_specs)
        self.slot_idx = 0
        self._stat_labels = {}
        self._slot_btns = []

        root = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))

        slot_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        for idx in range(len(self.specs)):
            btn = Button(text=f"Slot {idx + 1}", font_size=dp(12))
            btn.bind(on_release=lambda _w, i=idx: self._select_slot(i))
            self._slot_btns.append(btn)
            slot_row.add_widget(btn)
        root.add_widget(slot_row)

        meta_grid = GridLayout(cols=2, size_hint_y=None, height=dp(128), spacing=dp(6))
        meta_grid.add_widget(Label(text="Name", size_hint_x=0.35))
        self.name_input = TextInput(multiline=False, write_tab=False)
        meta_grid.add_widget(self.name_input)

        meta_grid.add_widget(Label(text="Race", size_hint_x=0.35))
        self.race_spinner = Spinner(values=self.races)
        meta_grid.add_widget(self.race_spinner)

        meta_grid.add_widget(Label(text="Gender", size_hint_x=0.35))
        self.gender_spinner = Spinner(values=("M", "F", "NB"))
        meta_grid.add_widget(self.gender_spinner)

        meta_grid.add_widget(Label(text="Class", size_hint_x=0.35))
        self.class_spinner = Spinner(values=self.classes)
        meta_grid.add_widget(self.class_spinner)
        root.add_widget(meta_grid)

        self.status_label = Label(text="", size_hint_y=None, height=dp(30), font_size=dp(13))
        root.add_widget(self.status_label)

        scroll = ScrollView(do_scroll_x=False)
        stat_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        stat_box.bind(minimum_height=stat_box.setter("height"))
        for stat in self.STATS:
            row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
            row.add_widget(Label(text=stat.capitalize(), halign="left"))
            minus_btn = Button(text="-", size_hint_x=None, width=dp(48))
            val_lbl = Label(text="0", size_hint_x=None, width=dp(44))
            plus_btn = Button(text="+", size_hint_x=None, width=dp(48))
            minus_btn.bind(on_release=lambda _w, s=stat: self._adjust_stat(s, -1))
            plus_btn.bind(on_release=lambda _w, s=stat: self._adjust_stat(s, 1))
            self._stat_labels[stat] = val_lbl
            row.add_widget(minus_btn)
            row.add_widget(val_lbl)
            row.add_widget(plus_btn)
            stat_box.add_widget(row)
        scroll.add_widget(stat_box)
        root.add_widget(scroll)

        btn_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        save_btn = Button(text="Create")
        cancel_btn = Button(text="Cancel")
        save_btn.bind(on_release=self._submit)
        cancel_btn.bind(on_release=self.dismiss)
        btn_row.add_widget(save_btn)
        btn_row.add_widget(cancel_btn)
        root.add_widget(btn_row)

        self.content = root
        self._load_slot(0)

    def _normalize_specs(self, initial_specs):
        defaults = [
            {"name": "Alden", "race": "Human", "gender": "M", "char_class": "Soldier",
             "stats": {"strength": 6, "dexterity": 4, "charisma": 4, "intelligence": 3, "wisdom": 3}},
            {"name": "Kiri", "race": "Elf", "gender": "F", "char_class": "Ninja",
             "stats": {"strength": 4, "dexterity": 8, "charisma": 4, "intelligence": 2, "wisdom": 2}},
            {"name": "Sera", "race": "Elf", "gender": "F", "char_class": "Archer",
             "stats": {"strength": 4, "dexterity": 7, "charisma": 4, "intelligence": 1, "wisdom": 4}},
            {"name": "Lyra", "race": "Human", "gender": "F", "char_class": "Mage",
             "stats": {"strength": 2, "dexterity": 2, "charisma": 4, "intelligence": 8, "wisdom": 4}},
        ]
        if not initial_specs:
            return defaults
        out = []
        for idx, item in enumerate(initial_specs[:4]):
            base = defaults[idx % len(defaults)]
            if isinstance(item, dict):
                stats = {k: int(item.get("stats", {}).get(k, base["stats"][k])) for k in self.STATS}
                out.append({
                    "name": str(item.get("name", base["name"])),
                    "race": str(item.get("race", base["race"])),
                    "gender": str(item.get("gender", base["gender"])),
                    "char_class": str(item.get("char_class", base["char_class"])),
                    "stats": stats,
                })
            else:
                cls_attr = getattr(item, "char_class", base["char_class"])
                raw_stats = getattr(item, "stats", None) or base["stats"]
                stats = {k: int(raw_stats.get(k, base["stats"][k])) for k in self.STATS}
                out.append({
                    "name": str(getattr(item, "name", base["name"])),
                    "race": str(getattr(item, "race", base["race"])),
                    "gender": str(getattr(item, "gender", base["gender"])),
                    "char_class": str(getattr(cls_attr, "value", getattr(cls_attr, "name", cls_attr))),
                    "stats": stats,
                })
        return out

    def _remaining_points(self, stats: dict) -> int:
        return self.point_pool - sum(int(stats.get(k, 0)) for k in self.STATS)

    def _adjust_stat(self, stat: str, delta: int):
        cur = self.specs[self.slot_idx]["stats"]
        new_val = int(cur.get(stat, 0)) + delta
        if new_val < 0:
            return
        if delta > 0 and self._remaining_points(cur) <= 0:
            self.status_label.text = "No points left — lower another stat first."
            return
        cur[stat] = new_val
        self._refresh_stats()

    def _flush_current_meta(self):
        cur = self.specs[self.slot_idx]
        name = self.name_input.text.strip()
        if name:
            cur["name"] = name
        cur["race"] = self.race_spinner.text
        cur["gender"] = self.gender_spinner.text
        cur["char_class"] = self.class_spinner.text

    def _select_slot(self, idx: int):
        self._flush_current_meta()
        self._load_slot(idx)

    def _load_slot(self, idx: int):
        self.slot_idx = idx
        for i, btn in enumerate(self._slot_btns):
            btn.disabled = i == idx
        cur = self.specs[idx]
        self.name_input.text = cur["name"]
        self.race_spinner.text = cur["race"] if cur["race"] in self.races else self.races[0]
        self.gender_spinner.text = cur["gender"] if cur["gender"] in ("M", "F", "NB") else "M"
        self.class_spinner.text = (
            cur["char_class"] if cur["char_class"] in self.classes else self.classes[0]
        )
        self._refresh_stats()

    def _refresh_stats(self):
        stats = self.specs[self.slot_idx]["stats"]
        rem = self._remaining_points(stats)
        for stat in self.STATS:
            self._stat_labels[stat].text = str(stats.get(stat, 0))
        self.status_label.text = f"Points remaining: {rem} / {self.point_pool}"

    def _submit(self, *_args):
        self._flush_current_meta()
        cb = self.on_confirm if callable(self.on_confirm) else self.on_create
        if callable(cb):
            cb(self.specs)
        self.dismiss()

