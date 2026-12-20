from collections import deque
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView


class TopBar(BoxLayout):
    def __init__(self, on_save, on_load_catchup, on_grant_xp, **kwargs):
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(52),
            padding=[dp(8), dp(6), dp(8), dp(6)],
            spacing=dp(6),
            **kwargs,
        )
        for text, cb in (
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
