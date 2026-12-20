from collections import deque
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView


class TopBar(BoxLayout):
    def __init__(self, on_create_party, on_save, on_load_catchup, on_grant_xp, **kwargs):
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(52),
            padding=[dp(8), dp(6), dp(8), dp(6)],
            spacing=dp(6),
            **kwargs,
        )
        for text, cb in (
            ("New Party", on_create_party),
            ("Save Party", on_save),
            ("Load / Catch Up", on_load_catchup),
            ("Grant XP", on_grant_xp),
        ):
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


class ModeTabs(BoxLayout):
    MODES = ("Party", "Quests", "Combat", "Log")

    def __init__(self, on_select, **kwargs):
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(42),
            spacing=dp(4),
            **kwargs,
        )
        self._buttons = {}
        for mode in self.MODES:
            button = Button(text=mode, font_size=dp(12))
            button.bind(on_release=lambda _, selected=mode: on_select(selected))
            self._buttons[mode] = button
            self.add_widget(button)

    def set_active(self, mode: str):
        for name, button in self._buttons.items():
            button.disabled = name == mode


class LogPanel(ScrollView):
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

    def append(self, line: str):
        self._lines.append(line)
        self._label.text = "\n".join(self._lines)
        Clock.schedule_once(lambda _dt: setattr(self, "scroll_y", 0), 0)


from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput


class PartyCreatorPopup(Popup):
    STATS = ("strength", "dexterity", "charisma", "intelligence", "wisdom")

    def __init__(self, initial_specs, races, classes, on_confirm, **kwargs):
        super().__init__(
            title="Create Party",
            size_hint=(0.96, 0.9),
            auto_dismiss=False,
            **kwargs,
        )
        self.specs = [
            {
                "name": s.name,
                "race": str(s.race),
                "gender": str(s.gender),
                "char_class": getattr(s.char_class, "value", str(s.char_class)),
                "stats": dict(s.stats),
            }
            for s in initial_specs
        ]
        self.races = list(races) or ["Human", "Elf", "Dwarf"]
        self.classes = list(classes)
        self.on_confirm = on_confirm
        self.slot_idx = 0
        self.point_pool = 0
        self._stat_labels = {}

        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))

        slot_bar = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(4))
        self._slot_btns = []
        for i in range(len(self.specs)):
            b = Button(text=f"Slot {i + 1}", font_size=dp(12))
            b.bind(on_release=lambda _, idx=i: self._select_slot(idx))
            self._slot_btns.append(b)
            slot_bar.add_widget(b)
        root.add_widget(slot_bar)

        meta_grid = GridLayout(cols=2, size_hint_y=None, height=dp(126), spacing=dp(6))
        meta_grid.add_widget(Label(text="Name", font_size=dp(13)))
        self.name_input = TextInput(multiline=False, font_size=dp(13))
        meta_grid.add_widget(self.name_input)

        meta_grid.add_widget(Label(text="Race / Gender", font_size=dp(13)))
        rg_row = BoxLayout(spacing=dp(4))
        self.race_spinner = Spinner(values=self.races, font_size=dp(12))
        self.gender_spinner = Spinner(values=["M", "F", "NB"], font_size=dp(12))
        rg_row.add_widget(self.race_spinner)
        rg_row.add_widget(self.gender_spinner)
        meta_grid.add_widget(rg_row)

        meta_grid.add_widget(Label(text="Class", font_size=dp(13)))
        self.class_spinner = Spinner(values=self.classes, font_size=dp(12))
        meta_grid.add_widget(self.class_spinner)
        root.add_widget(meta_grid)

        self.pool_label = Label(
            text="Unspent points: 0",
            size_hint_y=None,
            height=dp(28),
            font_size=dp(13),
        )
        root.add_widget(self.pool_label)

        stat_grid = GridLayout(cols=4, spacing=dp(4))
        for stat in self.STATS:
            stat_grid.add_widget(Label(text=stat[:3].upper(), font_size=dp(12)))
            minus_btn = Button(text="-", font_size=dp(14))
            val_lbl = Label(text="0", font_size=dp(13))
            plus_btn = Button(text="+", font_size=dp(14))
            minus_btn.bind(on_release=lambda _, k=stat: self._adjust_stat(k, -1))
            plus_btn.bind(on_release=lambda _, k=stat: self._adjust_stat(k, 1))
            self._stat_labels[stat] = val_lbl
            stat_grid.add_widget(minus_btn)
            stat_grid.add_widget(val_lbl)
            stat_grid.add_widget(plus_btn)
        root.add_widget(stat_grid)

        footer = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        cancel_btn = Button(text="Cancel", font_size=dp(13))
        cancel_btn.bind(on_release=lambda _b: self.dismiss())
        ok_btn = Button(text="Create Party", font_size=dp(13))
        ok_btn.bind(on_release=lambda _b: self._confirm())
        footer.add_widget(cancel_btn)
        footer.add_widget(ok_btn)
        root.add_widget(footer)

        self.content = root
        self._load_slot(0)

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
            btn.disabled = (i == idx)
        cur = self.specs[idx]
        self.name_input.text = cur["name"]
        self.race_spinner.text = cur["race"] if cur["race"] in self.races else self.races[0]
        self.gender_spinner.text = cur["gender"] if cur["gender"] in ("M", "F", "NB") else "M"
        self.class_spinner.text = cur["char_class"] if cur["char_class"] in self.classes else self.classes[0]
        self._refresh_stats()

    def _refresh_stats(self):
        stats = self.specs[self.slot_idx]["stats"]
        for stat in self.STATS:
            self._stat_labels[stat].text = str(stats.get(stat, 0))
        self.pool_label.text = f"Slot {self.slot_idx + 1} | Unspent points: {self.point_pool}"

    def _adjust_stat(self, stat: str, delta: int):
        stats = self.specs[self.slot_idx]["stats"]
        cur = int(stats.get(stat, 0))
        if delta > 0:
            if self.point_pool <= 0:
                return
            stats[stat] = cur + 1
            self.point_pool -= 1
        else:
            if cur <= 1:
                return
            stats[stat] = cur - 1
            self.point_pool += 1
        self._refresh_stats()

    def _confirm(self):
        self._flush_current_meta()
        self.dismiss()
        self.on_confirm(self.specs)
