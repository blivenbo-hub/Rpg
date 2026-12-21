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
    """Popup modal for creating a new party."""
    STATS = "strength", "dexterity", "charisma", "intelligence", "wisdom"

    def __init__(
        self,
        on_create=None,
        races=None,
        classes=None,
        initial_specs=None,
        on_confirm=None,
        **kwargs,
    ):
        self.point_pool = 20
        super().__init__(
            title="Create Party",
            size_hint=(0.96, 0.9),
            auto_dismiss=False,
            **kwargs,
        )
        self.on_create = on_create
        self.on_confirm = on_confirm
        self.races = list(races) if races else ["Human", "Elf", "Dwarf"]
        self.classes = list(classes) if classes else ["Soldier", "Ninja", "Archer", "Mage"]
        default_stats = {k: 4 for k in self.STATS}
        normalized = []
        for item in (initial_specs or []):
            if isinstance(item, dict):
                normalized.append(item)
            else:
                cls_attr = getattr(item, "char_class", "Soldier")
                normalized.append({
                    "name": getattr(item, "name", "Adventurer"),
                    "race": getattr(item, "race", "Human"),
                    "gender": getattr(item, "gender", "M"),
                    "char_class": getattr(cls_attr, "value", getattr(cls_attr, "name", str(cls_attr))),
                    "stats": dict(getattr(item, "stats", None) or default_stats),
                })
        self.specs = normalized
        container = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(10))
        self.status_label = Label(text='Configure party members', size_hint_y=None, height=dp(32))
        container.add_widget(self.status_label)
        btn_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        save_btn = Button(text='Create')
        cancel_btn = Button(text='Cancel')
        save_btn.bind(on_release=self._submit)
        cancel_btn.bind(on_release=self.dismiss)
        btn_row.add_widget(save_btn)
        btn_row.add_widget(cancel_btn)
        container.add_widget(btn_row)
        self.content = container

    def _submit(self, *_args):
        cb = self.on_confirm if callable(self.on_confirm) else self.on_create
        if callable(cb):
            cb(self.specs)
        self.dismiss()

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
