# -*- coding: utf-8 -*-
"""Окно игроков: туман войны и часы цикла. Только просмотр, без управления."""
import re
import time
import tkinter as tk

from ..core.visibility import rotate_pos, rotation_for
from ..theme import C
from .maze_widget import render_maze

DEFAULT_GEOMETRY = "820x900"
ROTATE_ANIM_MS = 700  # длительность переезда комнат при повороте кольца
ROTATE_ANIM_FRAME_MS = 30


class PlayerWindow(tk.Toplevel):
    """Второй экран на монитор игроков.

    Подписан на Engine и перерисовывается при любом изменении партии в том же
    цикле событий. Показывает этаж текущей комнаты (иначе этаж мастера) с
    детерминированным поворотом карты; позиция окна запоминается в сейве.
    При повороте колец (реконфигурации лабиринта) видимые комнаты не
    перескакивают, а плавно переезжают из старых позиций в новые.
    """

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.engine = app.e
        self.title("НАГАШАР — экран игроков")
        self.configure(bg=C["bg"])
        self.minsize(420, 480)
        geometry = app.player_window_geometry
        if not geometry or not self._position_visible(geometry):
            geometry = DEFAULT_GEOMETRY
        try:
            self.geometry(geometry)
        except tk.TclError:
            self.geometry(DEFAULT_GEOMETRY)

        clock_box = tk.Frame(self, bg=C["panel"])
        clock_box.pack(fill="x")
        self.clock_label = tk.Label(clock_box, text="", bg=C["panel"], fg=C["gold"],
                                    font=("Georgia", 34, "bold"))
        self.clock_label.pack(pady=(8, 0))
        self.clock_meta = tk.Label(clock_box, text="", bg=C["panel"], fg=C["muted"],
                                   font=("Segoe UI", 10, "bold"))
        self.clock_meta.pack(pady=(0, 8))
        self.canvas = tk.Canvas(self, bg="#0d080d", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.draw())

        self.shown_floor = None
        self._view = None  # {"floor", "pos": {rid: (x, y)}} последнего кадра
        self._anim = None  # идущая анимация поворота кольца
        self._anim_job = None  # отложенный кадр анимации
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.engine.subscribe(self.refresh)
        self.refresh()

    def _position_visible(self, geometry):
        """Угол сохранённой позиции в пределах текущего экрана?

        Второй монитор мог быть отключён: окно не должно открываться вслепую.
        """
        match = re.match(r"^\d+x\d+([+-]\d+)([+-]\d+)$", geometry)
        if not match:
            return False
        x, y = int(match.group(1)), int(match.group(2))
        return 0 <= x < self.winfo_screenwidth() and 0 <= y < self.winfo_screenheight()

    def refresh(self):
        """Перерисовка по уведомлению Engine: часы и карта игроков."""
        if not self.winfo_exists():
            return
        e = self.engine
        remaining = e.remaining
        self.clock_label.configure(text=e.clock)
        self.clock_meta.configure(
            text=f"ЦИКЛ {e.cycle:02d} · ДО СБРОСА {remaining//60:02d}:{remaining%60:02d}"
        )
        self.draw()

    def draw(self):
        e = self.engine
        floor = e.visibility.current_floor() or e.floors[self.app.level.get()-1]
        self.shown_floor = floor
        rotation = rotation_for(e.seed, e.cycle, floor, e.maze_version)
        target = self._target_positions(floor, rotation)
        now = time.monotonic()
        override = None
        if self._anim and self._anim["floor"] == floor and self._anim["to"] == target:
            # Цель не изменилась: идущую анимацию не перезапускаем.
            override = self._anim_frame(now)
            if override is None:
                self._anim = None
        else:
            current = self._current_positions(floor, now)
            self._cancel_anim()
            movers = {rid: pos for rid, pos in current.items()
                      if rid in target and pos != target[rid]}
            if movers:
                self._anim = {"floor": floor, "t0": now,
                              "from": movers, "to": target}
                override = self._anim_frame(now)
                self._anim_job = self.after(ROTATE_ANIM_FRAME_MS, self._anim_tick)
        render_maze(self.canvas, e, floor, player_view=True,
                    visibility=e.visibility, rotation=rotation,
                    pos_override=override)
        override = override or {}
        self._view = {"floor": floor, "pos": {rid: override.get(rid, pos)
                                              for rid, pos in target.items()}}

    def _target_positions(self, floor, rotation):
        """Куда должны встать видимые комнаты: {rid: (x, y)} в повёрнутой сетке."""
        e = self.engine
        _, room_to_pos = e.current_layout(floor)
        visited, current = e.visibility.floor_state(floor)
        rooms = visited | ({current} if current else set())
        return {rid: rotate_pos(*room_to_pos[rid], rotation)
                for rid in rooms if rid in room_to_pos}

    def _current_positions(self, floor, now):
        """Где комнаты этажа отображаются сейчас, с учётом идущей анимации."""
        if not self._view or self._view["floor"] != floor:
            return {}
        pos = dict(self._view["pos"])
        if self._anim:
            pos.update(self._anim_frame(now) or {})
        return pos

    def _anim_frame(self, now):
        """Интерполированные позиции едущих комнат; None — анимация кончилась."""
        anim = self._anim
        t = (now - anim["t0"]) * 1000 / ROTATE_ANIM_MS
        if t >= 1:
            return None
        t = t * t * (3 - 2 * t)  # плавный разгон и остановка
        return {rid: (x + (anim["to"][rid][0] - x) * t,
                      y + (anim["to"][rid][1] - y) * t)
                for rid, (x, y) in anim["from"].items()}

    def _anim_tick(self):
        """Очередной кадр анимации; перепланируется, пока анимация идёт."""
        self._anim_job = None
        if not self.winfo_exists():
            return
        self.draw()
        if self._anim is not None and self._anim_job is None:
            self._anim_job = self.after(ROTATE_ANIM_FRAME_MS, self._anim_tick)

    def _cancel_anim(self):
        self._anim = None
        if self._anim_job is not None:
            self.after_cancel(self._anim_job)
            self._anim_job = None

    def close(self):
        """Закрытие без влияния на партию: отписка, запоминание позиции."""
        self._cancel_anim()
        self.engine.unsubscribe(self.refresh)
        self.app.player_window_geometry = self.geometry()
        self.app.player_window = None
        self.destroy()
