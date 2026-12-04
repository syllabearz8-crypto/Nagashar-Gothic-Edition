# -*- coding: utf-8 -*-
"""Экран мастера: главное окно Нагашара."""
import json
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, simpledialog

from ..constants import CENTER, CORNERS, FLOORS, INTERVALS, SIZES, VERSION
from ..core.engine import Engine
from ..core.visibility import STATE_LABELS
from ..theme import C
from .maze_widget import render_maze
from .player_view import PlayerWindow

AUTOSAVE_DEBOUNCE_MS = 800


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"НАГАШАР — магическая тюрьма · Gothic Edition v{VERSION}")
        self.geometry("1600x940")
        if sys.platform == "win32":
            self.state("zoomed")
        self.minsize(1280, 800)
        self.configure(bg=C["bg"])
        try:
            self.iconbitmap(str(Path(getattr(sys, "_MEIPASS", self.app_dir())) / "nagashar.ico"))
        except Exception:
            pass
        self.e = Engine()
        self.level = tk.IntVar(value=5)
        self.player_window = None
        self.player_window_geometry = None
        self.running = False
        self.after_id = None
        self._autosave_job = None
        self.real_seconds_accum = 0.0
        self.last_tick_monotonic = None
        self.floor_var = tk.StringVar()
        self.next_labels = {}
        self.floor_board_rects = {}
        self.room_hitboxes = []
        self.token_hitboxes = []
        self.dragging_prisoner = None
        self.drag_preview_items = []
        self.art = {}
        for name in ("citadel", "arcane"):
            try:
                self.art[name] = tk.PhotoImage(file=str(Path(getattr(sys, "_MEIPASS", self.app_dir())) / (name + ".png")))
            except tk.TclError:
                pass
        self._style()
        self._ui()
        self._load()
        self.refresh()
        self.after_idle(self._warm_start)
        self.protocol("WM_DELETE_WINDOW", self.close)

    def app_dir(self):
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parents[2]

    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", font=("Segoe UI", 9))
        s.configure("TFrame", background=C["bg"])
        s.configure("Panel.TFrame", background=C["panel"], relief="flat")
        s.configure("FrameBorder.TFrame", background=C["panel"], borderwidth=2, relief="ridge", bordercolor="#815b59", lightcolor="#815b59", darkcolor="#3b242b")
        s.configure("TLabel", background=C["bg"], foreground=C["text"], font=("Segoe UI", 9))
        s.configure("Muted.TLabel", background=C["panel"], foreground=C["muted"], font=("Segoe UI", 8))
        s.configure("Head.TLabel", background=C["bg"], foreground="#f5e6df",
                    font=("Georgia", 23, "bold"))
        s.configure("Timer.TLabel", background=C["panel"], foreground=C["gold"],
                    font=("Georgia", 38, "bold"))
        s.configure("TimerMeta.TLabel", background=C["panel"], foreground=C["muted"],
                    font=("Segoe UI", 9, "bold"))
        s.configure("PanelHead.TLabel", background=C["panel"], foreground=C["gold"],
                    font=("Georgia", 10, "bold"))
        s.configure("TButton", background="#33202a", foreground=C["text"],
                    bordercolor="#80505a", lightcolor="#80505a", darkcolor="#1a1016",
                    padding=(6, 4), font=("Segoe UI", 9))
        s.map("TButton",
              background=[("pressed", "#6a2738"), ("active", "#4b2632"), ("disabled", "#21161d")],
              foreground=[("disabled", "#806f73")],
              bordercolor=[("active", C["gold"])])
        s.configure("Accent.TButton", background="#49311f", foreground="#ffe1a3",
                    bordercolor="#d1a35c", lightcolor="#9e7540", darkcolor="#23150d",
                    padding=(8, 7), font=("Georgia", 9, "bold"))
        s.map("Accent.TButton",
              background=[("pressed", "#70502c"), ("active", "#624529")],
              bordercolor=[("active", "#e0b46f")])
        s.configure("Danger.TButton", background="#4b1423", foreground="#fff0e8",
                    bordercolor="#b84660", lightcolor="#8c2c43", darkcolor="#210a12",
                    padding=(8, 7), font=("Georgia", 8, "bold"))
        s.map("Danger.TButton",
              background=[("pressed", "#8d233d"), ("active", "#6a1d32")],
              bordercolor=[("active", "#e0b46f")])
        s.configure("TCombobox", fieldbackground="#120c12", background="#39232c",
                    foreground=C["text"], arrowcolor=C["gold"], bordercolor=C["line"],
                    lightcolor=C["line"], darkcolor=C["deep"], padding=4)
        s.map("TCombobox", fieldbackground=[("readonly", "#120c12")],
              foreground=[("readonly", C["text"])])
        s.configure("TRadiobutton", background=C["panel"], foreground=C["text"],
                    font=("Segoe UI", 8))
        s.map("TRadiobutton", background=[("active", C["panel"])],
              foreground=[("selected", C["gold"])])
        s.configure("TSeparator", background="#5a303b")
        s.configure("TNotebook", background=C["panel"], borderwidth=1, bordercolor="#815b59", lightcolor="#815b59", darkcolor="#38232c", tabmargins=(2, 2, 2, 0))
        s.configure("TNotebook.Tab", background="#281720", foreground=C["muted"],
                    padding=(9, 6), bordercolor="#815b59", lightcolor="#815b59", darkcolor="#38232c", font=("Georgia", 8, "bold"))
        s.map("TNotebook.Tab",
              background=[("selected", "#67283a"), ("active", "#44232e")],
              foreground=[("selected", "#fff0e8"), ("active", C["gold"])])
        s.configure("Treeview", background="#120b11", fieldbackground="#120b11",
                    foreground=C["text"], rowheight=27, bordercolor="#56313b",
                    lightcolor="#56313b", darkcolor="#120b11", font=("Segoe UI", 9))
        s.configure("Treeview.Heading", background="#3a202a", foreground=C["gold"],
                    relief="flat", font=("Georgia", 8, "bold"))
        s.map("Treeview",
              background=[("selected", "#702a40")],
              foreground=[("selected", "#fff4ec")])

    def panel(self, parent, title):
        frame = ttk.Frame(parent, style="FrameBorder.TFrame", padding=10)
        ttk.Label(frame, text=title, style="PanelHead.TLabel").pack(anchor="w", pady=(0, 8))
        return frame

    def _ui(self):
        head = ttk.Frame(self, padding=(14, 5, 14, 5))
        head.pack(fill="x")
        emblem = ttk.Label(head, text="✥", foreground=C["gold"],
                           background=C["bg"], font=("Georgia", 28, "bold"))
        emblem.pack(side="left", padx=(0, 10))
        title_box = ttk.Frame(head)
        title_box.pack(side="left")
        ttk.Label(title_box, text="НАГАШАР  —  МАГИЧЕСКАЯ ТЮРЬМА", style="Head.TLabel",
                  foreground=C["gold"], font=("Georgia", 20, "bold")).pack(anchor="w")
        ttk.Label(title_box, text=f"СИСТЕМА УПРАВЛЕНИЯ ЛАБИРИНТОМ  /  D&D  /  GOTHIC EDITION {VERSION}",
                  foreground=C["muted"], font=("Segoe UI", 8)).pack(anchor="w", pady=(1, 0))
        if "citadel" in self.art:
            art = tk.Canvas(head, height=60, bg=C["bg"], highlightthickness=0)
            art.pack(side="left", fill="x", expand=True, padx=8)
            art.bind("<Configure>", lambda ev: (art.delete("all"), art.create_image(ev.width/2, ev.height/2, image=self.art["citadel"])))
        ttk.Separator(self).pack(fill="x", padx=12)

        body = ttk.Frame(self, padding=(10, 0, 10, 10))
        body.pack(fill="both", expand=True)

        left = self.panel(body, "◈  ВРЕМЯ И УПРАВЛЕНИЕ")
        left.pack(side="left", fill="y", padx=(0, 7))
        left.configure(width=270)
        left.pack_propagate(False)

        timer_box = ttk.Frame(left, style="Panel.TFrame")
        timer_box.pack(fill="x", pady=(0, 5))
        self.time_label = ttk.Label(timer_box, text="00:00", style="Timer.TLabel")
        self.time_label.pack(anchor="center", pady=(2, 0))
        self.timer_meta_label = ttk.Label(timer_box, text="ЦИКЛ 01 · ДО СБРОСА 24:00",
                                          style="TimerMeta.TLabel")
        self.timer_meta_label.pack(anchor="center")
        self.timer_seconds_label = ttk.Label(timer_box, text="РЕАЛЬНОЕ ВРЕМЯ · 1:1",
                                             style="Muted.TLabel")
        self.timer_seconds_label.pack(anchor="center", pady=(2, 6))

        self.run_btn = ttk.Button(left, text="▶ Запустить цикл", style="Accent.TButton", command=self.toggle)
        self.run_btn.pack(fill="x", pady=(2, 4))
        ttk.Label(left, text="1 игровая минута = 1 реальная минута",
                  style="Muted.TLabel", wraplength=245).pack(anchor="center", pady=(0, 5))

        ttk.Label(left, text="РУЧНОЕ УПРАВЛЕНИЕ ВРЕМЕНЕМ", style="PanelHead.TLabel").pack(anchor="w", pady=(3, 3))
        jumps = ttk.Frame(left, style="Panel.TFrame")
        jumps.pack(fill="x")
        for i, (label, mins) in enumerate([
            ("+1 мин", 1), ("+1 час", 60), ("+4 часа", 240), ("+8 часов", 480)
        ]):
            ttk.Button(jumps, text=label, command=lambda m=mins: self.step(m)).grid(
                row=i//2, column=i%2, sticky="ew", padx=2, pady=2
            )
        jumps.columnconfigure(0, weight=1); jumps.columnconfigure(1, weight=1)
        ttk.Button(left, text="↶  Назад на 1 час", command=self.rewind_hour).pack(fill="x", pady=(4, 2))
        ttk.Button(left, text="+24 часа · следующий цикл", command=lambda: self.step(1440)).pack(fill="x", pady=2)
        ttk.Button(left, text="↻  Суточный сброс", style="Accent.TButton",
                   command=self.manual_reset).pack(fill="x", pady=(5, 2))
        ttk.Button(left, text="ПОЛНЫЙ СБРОС ЛАБИРИНТА", style="Danger.TButton",
                   command=self.full_reset).pack(fill="x", pady=(3, 1))
        ttk.Label(left, text="Стирает прогресс, память и журнал.",
                  style="Muted.TLabel", wraplength=245).pack(anchor="w", pady=(0, 4))

        ttk.Separator(left).pack(fill="x", pady=6)
        ttk.Label(left, text="ВЫБОР ЭТАЖА", style="PanelHead.TLabel").pack(anchor="w")
        self.floor_select = ttk.Combobox(left, textvariable=self.floor_var, state="readonly")
        self.floor_select.pack(fill="x", pady=(4, 3))
        self.floor_select.bind("<<ComboboxSelected>>", self.on_floor_select)
        self.floor_label = ttk.Label(left, text="", style="Muted.TLabel", wraplength=245)
        self.floor_label.pack(anchor="w", pady=(2, 5))

        ttk.Separator(left).pack(fill="x", pady=5)
        ttk.Label(left, text="РЕКОНФИГУРАЦИЯ СЛОЁВ", style="PanelHead.TLabel").pack(anchor="w")
        self.next_labels = {}
        for layer, color, desc in [
            (1, C["s1"], "С1 · 8 секций · 1 час"),
            (2, C["s2"], "С2 · 16 секций · 4 часа"),
            (3, C["s3"], "С3 · 24 секции · 8 часов")
        ]:
            row = ttk.Frame(left, style="Panel.TFrame")
            row.pack(fill="x", pady=2)
            tk.Label(row, bg=color, width=2).pack(side="left", padx=(0, 6))
            ttk.Label(row, text=desc, style="Muted.TLabel").pack(side="left")
            label = ttk.Label(left, text="", style="Muted.TLabel")
            label.pack(anchor="w", padx=(26, 0))
            self.next_labels[layer] = label

        ttk.Separator(left).pack(fill="x", pady=5)
        self.cycle_status = ttk.Label(left, text="До общего сброса: 24:00",
                                      style="Muted.TLabel", wraplength=245)
        self.cycle_status.pack(anchor="w")
        ttk.Label(left, text="4-й этаж неподвижен; специальных стартовых комнат нет.",
                  style="Muted.TLabel", wraplength=245).pack(anchor="w", pady=(5, 0))

        center = ttk.Frame(body, style="FrameBorder.TFrame", padding=7)
        center.pack(side="left", fill="both", expand=True, padx=7)
        bar = ttk.Frame(center, style="Panel.TFrame")
        bar.pack(fill="x", pady=(0, 8))
        self.map_title = ttk.Label(bar, text="◈  ТЕКУЩИЙ ЭТАЖ", style="PanelHead.TLabel")
        self.map_title.pack(side="left")
        ttk.Label(bar, text="Б — босс · мБ — мини-босс · + — бонус",
                  style="Muted.TLabel").pack(side="right")
        self.canvas = tk.Canvas(center, bg="#0d080d", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.draw())
        self.canvas.bind("<ButtonPress-1>", self.on_canvas_press)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<Button-3>", self.on_canvas_right_click)

        right = ttk.Frame(body, style="FrameBorder.TFrame", padding=7, width=350)
        right.pack(side="right", fill="y", padx=(7, 0))
        right.pack_propagate(False)
        ptab = ttk.Frame(right, style="Panel.TFrame", padding=7)
        ptab.pack(fill="both", expand=True)
        ltab = ttk.Frame(right, style="FrameBorder.TFrame", padding=5)
        ltab.pack(fill="both", expand=True, pady=(6,3))
        ntab = ttk.Frame(right, style="FrameBorder.TFrame", padding=5)
        ntab.pack(fill="both", expand=True, pady=(3,0))

        ttk.Label(ptab, text="Список заключённых", style="PanelHead.TLabel").pack(anchor="w")
        self.tree = ttk.Treeview(ptab, columns=("name", "start", "now", "group"),
                                 show="headings", height=4)
        for col, title, width in [
            ("name", "Имя", 82), ("start", "Возврат", 75),
            ("now", "Сейчас", 90), ("group", "Группа", 62)
        ]:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="center")
        self.tree.pack(fill="both", expand=True, pady=7)
        actions = ttk.Frame(ptab, style="Panel.TFrame")
        actions.pack(fill="x")
        for i, (title, command) in enumerate([
            ("+ Добавить", self.add_prisoner), ("Переместить", self.move_prisoner),
            ("Точка возврата", self.assign_return_point), ("Контрольная точка партии", self.secure_party_checkpoint),
            ("Активировать центр ↓", self.activate_center), ("Смерть / возврат", self.return_selected_prisoner),
            ("Память заключённого", self.edit_prisoner_memory), ("Удалить", self.delete_prisoner)
        ]):
            ttk.Button(actions, text=title, command=command).grid(row=i//2,column=i%2,sticky="ew",padx=1,pady=1)
        actions.columnconfigure(0,weight=1); actions.columnconfigure(1,weight=1)
        self.party_info = ttk.Label(ptab, text="", style="Muted.TLabel", wraplength=320)
        self.party_info.pack(anchor="w", pady=(4,0))
        self.prisoner_info = ttk.Label(ptab, text="Выбери заключённого.",
                                       style="Muted.TLabel", wraplength=295)
        self.prisoner_info.pack(anchor="w", pady=7)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.show_prisoner_info())

        ttk.Label(ltab, text="◈  ИСТОРИЯ СОБЫТИЙ", style="PanelHead.TLabel").pack(anchor="w")
        self.logbox = tk.Text(ltab, bg="#100a10", fg="#eadbd7", relief="flat",
                              height=5, wrap="word", font=("Consolas", 9), insertbackground=C["gold"],
                              selectbackground="#702a40", highlightthickness=1,
                              highlightbackground="#58313b", highlightcolor=C["gold"])
        self.logbox.pack(fill="both", expand=True, pady=7)
        self.logbox.configure(state="disabled")
        ttk.Button(ltab, text="Очистить журнал", command=self.clear_log).pack(fill="x")

        ttk.Label(ntab, text="◈  ЗАМЕТКИ ВЕДУЩЕГО", style="PanelHead.TLabel").pack(anchor="w")
        ttk.Label(ntab, text="Память сохраняется между суточными циклами.",
                  style="Muted.TLabel", wraplength=295).pack(anchor="w", pady=(0, 6))
        self.notes_box = tk.Text(ntab, bg="#100a10", fg="#eadbd7", relief="flat",
                                 height=4, wrap="word", font=("Segoe UI", 10), insertbackground=C["gold"],
                                 selectbackground="#702a40", highlightthickness=1,
                                 highlightbackground="#58313b", highlightcolor=C["gold"])
        self.notes_box.pack(fill="both", expand=True)
        self.notes_box.bind("<KeyRelease>", self.notes_changed)

        foot = ttk.Frame(self, padding=(12, 0, 12, 7))
        foot.pack(fill="x")
        self.status = ttk.Label(foot, text="Готово", foreground=C["muted"])
        self.status.pack(side="left")
        ttk.Button(foot, text="Экран игроков", command=self.toggle_player_view).pack(side="right", padx=3)
        ttk.Button(foot, text="Сохранить", command=self.save).pack(side="right", padx=3)
        ttk.Button(foot, text="Загрузить", command=self.load_dialog).pack(side="right", padx=3)

    def _room_position(self, layer, room):
        if layer == 0:
            return (3, 3)
        return self.e.current_layout(self.e.floors[self.level.get()-1])[1][f"С{layer}-{room:02d}"]

    def _room_id_at(self, x, y):
        pos_to_room, _ = self.e.current_layout(self.e.floors[self.level.get()-1])
        return pos_to_room[(x, y)]

    def draw(self):
        level = self.level.get()
        floor_id = self.e.floors[level-1]
        completed = floor_id in self.e.completed_floors
        title = f"ЭТАЖ {level} · {floor_id}"
        if level == 4:
            title += " · НЕПОДВИЖНЫЙ"
        if completed:
            title += " · ПРОЙДЕН"
        self.map_title.configure(text=f"◈  {title}")
        selection = self.tree.selection()
        self.room_hitboxes, self.token_hitboxes, board = render_maze(
            self.canvas, self.e, floor_id,
            art=self.art.get("arcane"),
            selected_prisoner=int(selection[0]) if selection else None,
        )
        self.floor_board_rects[level] = board

    def on_canvas_press(self, event):
        """Выбирает токен под курсором и начинает его перетаскивание."""
        for hit in reversed(self.token_hitboxes):
            if hit["x1"] <= event.x <= hit["x2"] and hit["y1"] <= event.y <= hit["y2"]:
                index = hit["index"]
                if index >= len(self.e.prisoners):
                    break
                self.dragging_prisoner = index
                if self.tree.exists(str(index)):
                    self.tree.selection_set(str(index))
                    self.tree.focus(str(index))
                self.draw()
                self.canvas.configure(cursor="fleur")
                p = self.e.prisoners[index]
                radius = 11
                self.drag_preview_items = [
                    self.canvas.create_oval(
                        event.x-radius, event.y-radius, event.x+radius, event.y+radius,
                        fill=C["prisoner"], outline="#ffffff", width=2,
                        stipple="gray50", tags=("drag_preview",)
                    ),
                    self.canvas.create_text(
                        event.x, event.y, text=p["name"][:1].upper(),
                        fill="#241c0a", font=("Segoe UI", 9, "bold"),
                        tags=("drag_preview",)
                    )
                ]
                self.status.configure(
                    text=f'Перемещение {p["name"]}: отпусти токен в нужной комнате.'
                )
                return
        self.select_floor_at(event)

    def on_canvas_drag(self, event):
        """Визуально ведёт токен за курсором."""
        if self.dragging_prisoner is None or not self.drag_preview_items:
            return
        radius = 11
        self.canvas.coords(
            self.drag_preview_items[0],
            event.x-radius, event.y-radius, event.x+radius, event.y+radius
        )
        self.canvas.coords(self.drag_preview_items[1], event.x, event.y)

    def on_canvas_release(self, event):
        """Фиксирует ручное перемещение токена в комнате под курсором."""
        if self.dragging_prisoner is None:
            return
        index = self.dragging_prisoner
        self.dragging_prisoner = None
        for item_id in self.drag_preview_items:
            self.canvas.delete(item_id)
        self.drag_preview_items = []
        self.canvas.configure(cursor="")

        destination = None
        for box in reversed(self.room_hitboxes):
            x1, y1, x2, y2, floor_id, room_id, level = box
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                destination = (floor_id, room_id, level)
                break

        if destination is None or index >= len(self.e.prisoners):
            self.status.configure(text="Перемещение отменено: отпусти токен внутри комнаты.")
            return

        prisoner = self.e.prisoners[index]
        floor_id, room_id, level = destination
        if room_id == CENTER:
            new_layer, new_room = 0, 0
        else:
            new_layer = int(room_id[1])
            new_room = int(room_id[3:])

        old_place = f'{prisoner["floor"]}/' + (
            "ЦЕНТР" if int(prisoner["layer"]) == 0
            else f'С{int(prisoner["layer"])}-{int(prisoner["room"]):02d}'
        )
        new_place = f'{floor_id}/' + (
            "ЦЕНТР" if new_layer == 0 else f'С{new_layer}-{new_room:02d}'
        )

        if old_place != new_place:
            prisoner.update({
                "floor": floor_id,
                "layer": new_layer,
                "room": new_room
            })
            self.e.log_event(
                f'{prisoner["name"]}: ведущий перетащил токен {old_place} → {new_place}.'
            )
            if self.e.can_secure(prisoner):
                self.e.secure_checkpoint(prisoner)
            self.level.set(level)
            self.refresh()
            self.autosave_later()
            if new_layer == 0:
                self.activate_center(prisoner)
        else:
            self.status.configure(text=f'{prisoner["name"]}: токен остался в той же комнате.')

    def on_floor_select(self, _event=None):
        value = self.floor_var.get()
        try:
            number = int(value.split("·", 1)[0].replace("Этаж", "").strip())
        except (ValueError, IndexError):
            return
        if 1 <= number <= 7 and number != self.level.get():
            self.level.set(number)
            self.refresh()

    def select_floor_at(self, event):
        # На карте отображается только выбранный этаж; переключение выполняется списком слева.
        return

    def on_canvas_right_click(self, event):
        """ПКМ по комнате карты мастера: отметка видимости для экрана игроков."""
        for box in reversed(self.room_hitboxes):
            x1, y1, x2, y2, floor_id, room_id, level = box
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                state = self.e.toggle_room_visibility(floor_id, room_id)
                self.status.configure(
                    text=f"Экран игроков: {self.e.floor_name(floor_id)}/{room_id} — {STATE_LABELS[state]}."
                )
                self.refresh()
                self.autosave_later()
                return
        # Клик мимо комнат — no-op.

    def toggle_player_view(self):
        """Открывает окно игроков на втором мониторе или закрывает его."""
        if self.player_window is not None and self.player_window.winfo_exists():
            self.player_window.close()
            return
        self.player_window = PlayerWindow(self)
        self.status.configure(text="Экран игроков открыт: перетащи окно на второй монитор.")

    def refresh(self):
        self.time_label.configure(text=self.e.clock)
        remaining = self.e.remaining
        self.timer_meta_label.configure(
            text=f"ЦИКЛ {self.e.cycle:02d} · ДО СБРОСА {remaining//60:02d}:{remaining%60:02d}"
        )
        self.update_real_time_label()

        level = self.level.get()
        floor_id = self.e.floors[level-1]
        choices = [f"Этаж {i+1} · {fid}" for i, fid in enumerate(self.e.floors)]
        self.floor_select.configure(values=choices)
        self.floor_var.set(choices[level-1])
        suffix = " · центральный, неподвижный" if level == 4 else ""
        starts_suffix = " · без стартовых комнат" if floor_id == "Г" else ""
        dest = self.e.next_floor(floor_id)
        route = "Выход из тюрьмы" if dest is None else f"Центр → этаж {self.e.floor_name(dest)}"
        self.floor_label.configure(
            text=f"{self.e.floor_name(floor_id)}{suffix}{starts_suffix}\n{route}"
        )
        for layer, interval in INTERVALS.items():
            rem = interval - (self.e.elapsed % interval)
            self.next_labels[layer].configure(
                text=f"Следующая генерация через {rem//60:02d}:{rem%60:02d}"
            )
        self.cycle_status.configure(
            text=f"До общего сброса: {remaining//60:02d} ч {remaining%60:02d} мин"
        )
        self.draw()
        self.refresh_prisoners()
        self.refresh_log()
        self.refresh_notes()
        if not self.running:
            self.run_btn.configure(
                text="▶ Продолжить цикл" if self.e.cycle_started else "▶ Запустить цикл"
            )
        self.status.configure(
            text="Симуляция идёт · 1:1 с реальным временем" if self.running
            else "Пауза · изменения сохраняются автоматически"
        )
        # Смена этажа мастером не порождает события Engine — окно игроков
        # без отмеченной позиции показывает этаж мастера и могло устареть.
        if self.player_window is not None and self.player_window.winfo_exists():
            self.player_window.refresh()

    def update_real_time_label(self):
        if self.running:
            seconds = int(self.real_seconds_accum)
            self.timer_seconds_label.configure(
                text=f"РЕАЛЬНОЕ ВРЕМЯ 1:1 · следующая минута через {60-seconds:02d} сек."
            )
        else:
            self.timer_seconds_label.configure(text="ПАУЗА · 1 игровая минута = 1 реальная минута")

    def refresh_prisoners(self):
        cp = self.e.party_checkpoint
        if cp:
            layer = int(cp.get("layer", 3))
            room = CENTER if layer == 0 else f"С{layer}-{int(cp['room']):02d}"
            point = f"{self.e.floor_name(cp['floor'])}/{room}"
        else:
            point = "индивидуальные точки возврата"
        remaining = [f for f in self.e.route if f not in self.e.completed_floors]
        self.party_info.configure(
            text=f"Общая точка: {point} · пройдено {len(self.e.completed_floors)}/6\n"
                 f"Маршрут: " + " → ".join(self.e.floor_name(f) for f in remaining)
        )
        old = self.tree.selection()
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, p in enumerate(self.e.prisoners):
            now = "На свободе" if p.get("escaped") else self.e.floor_name(p["floor"]) + "/" + (
                CENTER if int(p["layer"]) == 0 else f'С{p["layer"]}-{int(p["room"]):02d}'
            )
            f, layer, n = self.e.respawn_location(p)
            start_room = CENTER if layer == 0 else f'С{layer}-{n:02d}'
            start = f'{self.e.floor_name(f)}/{start_room}'
            self.tree.insert("", "end", iid=str(i),
                             values=(p["name"], start, now, p.get("group", "")))
        if old and self.tree.exists(old[0]):
            self.tree.selection_set(old[0])
        self.show_prisoner_info()

    def selected_prisoner(self):
        sel = self.tree.selection()
        return self.e.prisoners[int(sel[0])] if sel else None

    def show_prisoner_info(self):
        p = self.selected_prisoner()
        if not p:
            self.prisoner_info.configure(text="Выбери заключённого.")
            return
        now = CENTER if int(p["layer"]) == 0 else f'С{int(p["layer"])}-{int(p["room"]):02d}'
        place = "На свободе" if p.get("escaped") else f'{self.e.floor_name(p["floor"])}/{now}'
        return_floor, return_layer, return_number = self.e.respawn_location(p)
        return_room = CENTER if return_layer == 0 else f'С{return_layer}-{return_number:02d}'
        self.prisoner_info.configure(
            text=f'{p["name"]}\nТочка возврата: {self.e.floor_name(return_floor)}/{return_room}'
                 f'\nСейчас: {place}\nГруппа: {p.get("group", "—") or "—"}'
        )

    def refresh_log(self):
        self.logbox.configure(state="normal")
        self.logbox.delete("1.0", "end")
        self.logbox.insert("end", "\n".join(reversed(self.e.log[-180:])))
        self.logbox.configure(state="disabled")

    def refresh_notes(self):
        current = self.notes_box.get("1.0", "end-1c")
        if current != self.e.notes:
            self.notes_box.delete("1.0", "end")
            self.notes_box.insert("1.0", self.e.notes)

    def notes_changed(self, _event=None):
        self.e.notes = self.notes_box.get("1.0", "end-1c")
        self.autosave_later()

    def toggle(self):
        self.running = not self.running
        if self.running:
            if not self.e.cycle_started:
                self.e.cycle_started = True
                self.e.log_event("Начался общий 24-часовой цикл.")
            self.last_tick_monotonic = time.monotonic()
            self.run_btn.configure(text="Ⅱ Пауза")
            self.tick()
        else:
            self.run_btn.configure(text="▶ Продолжить цикл")
            self.last_tick_monotonic = None
            if self.after_id:
                self.after_cancel(self.after_id)
                self.after_id = None
        self.refresh()

    def tick(self):
        if not self.running:
            return
        now = time.monotonic()
        if self.last_tick_monotonic is None:
            self.last_tick_monotonic = now
        delta = max(0.0, now - self.last_tick_monotonic)
        self.last_tick_monotonic = now
        self.real_seconds_accum += delta

        # Exact 1:1 pacing: 60 real seconds advance one in-game minute.
        minutes = int(self.real_seconds_accum // 60)
        if minutes:
            self.real_seconds_accum -= minutes * 60
            self.e.advance(minutes)
            self.refresh()
            self.autosave_later()
        else:
            self.update_real_time_label()

        self.after_id = self.after(1000, self.tick)

    def step(self, minutes):
        if self.running:
            self.status.configure(
                text="Ручной шаг времени доступен на паузе — сначала останови цикл кнопкой «Ⅱ Пауза»."
            )
            return
        self.e.advance(minutes)
        self.refresh()
        self.autosave_later()

    def rewind_hour(self):
        """Останавливает симуляцию и возвращает все игровые изменения на 60 минут."""
        if self.running:
            self.running = False
            self.last_tick_monotonic = None
            if self.after_id:
                self.after_cancel(self.after_id)
                self.after_id = None
        if len(self.e.history) <= 60:
            messagebox.showinfo(
                "Откат времени",
                "В истории ещё нет полного часа для отката. Минимум 60 игровых минут должны быть записаны.",
                parent=self
            )
            self.refresh()
            return
        if not messagebox.askyesno(
            "Откат на один час",
            "Вернуть симуляцию ровно на 60 игровых минут назад?\n\n"
            "Будут восстановлены часы, этажи, кольца, порталы, конфигурация лабиринта, "
            "положения заключённых, контрольная точка, прогресс, заметки и журнал событий. Все изменения после выбранного момента отменятся.",
            icon="warning", parent=self
        ):
            self.refresh()
            return
        if not self.e.rewind(60):
            messagebox.showwarning("Откат времени", "Не удалось восстановить предыдущий час.", parent=self)
            return
        self.refresh()
        self.autosave()
        messagebox.showinfo(
            "Откат выполнен",
            f"Симуляция возвращена на один час назад.\nТекущий момент: цикл {self.e.cycle} · {self.e.clock}.",
            parent=self
        )

    def full_reset(self):
        warning = (
            "Это полный необратимый сброс симулятора.\n\n"
            "Будут созданы новые схемы, восстановлен исходный порядок этажей; "
            "таймер и номер цикла вернутся к 00:00 и циклу 1.\n\n"
            "Контрольная точка и прогресс будут удалены. Все заключённые вернутся к своим индивидуальным точкам возврата, их память будет очищена. "
            "Заметки и прежний журнал событий будут удалены.\n\n"
            "Список заключённых сохранится. Продолжить?"
        )
        if not messagebox.askyesno("ПОЛНЫЙ СБРОС ЛАБИРИНТА", warning, icon="warning", parent=self):
            return

        if self.running:
            self.running = False
            if self.after_id:
                self.after_cancel(self.after_id)
                self.after_id = None

        self.e.full_reset()
        self.real_seconds_accum = 0.0
        self.last_tick_monotonic = None
        self.level.set(5)
        self.refresh()
        self.autosave()
        messagebox.showinfo(
            "Нагашар",
            "Полный сброс выполнен. Лабиринт возвращён к исходному состоянию.",
            parent=self
        )

    def manual_reset(self):
        if messagebox.askyesno("Суточный сброс", "Начать следующий 24-часовой цикл сейчас? Шесть этажей перемешаются, комнаты перестроятся, заключённые вернутся к последней общей контрольной точке. Память сохранится."):

            if self.running:
                self.running = False
                self.last_tick_monotonic = None
                if self.after_id:
                    self.after_cancel(self.after_id)
                    self.after_id = None
            self.real_seconds_accum = 0.0
            self.e.reset_cycle(automatic=False)
            self.run_btn.configure(text="▶ Продолжить цикл")
            self.refresh()
            self.autosave()

    def test_floor_shift(self):
        if messagebox.askyesno(
            "Тест перестановки этажей",
            "Перемешать шесть этажей, оставив 4-й этаж неподвижным? "
            "Только положение этажей изменится; маршрут текущей попытки сохранится."
        ):
            self.e.shift_floors_for_test()
            self.refresh()
            self.autosave()

    def activate_center(self, prisoner=None):
        p = prisoner if prisoner is not None else self.selected_prisoner()
        if not p or p.get("escaped") or int(p["layer"]) != 0:
            messagebox.showinfo("Нагашар", "Выбери заключённого в центральной комнате.", parent=self)
            return
        # Пока выбирается угол, часы не должны менять положение этажей.
        if self.running:
            self.toggle()
        dest = self.e.next_floor(p["floor"])
        corner = None
        if dest is None:
            if not messagebox.askyesno("Выход из Нагашара", f'Подтвердить побег: {p["name"]}?', parent=self):
                return
        else:
            layout, _ = self.e.current_layout(dest)
            labels = ("верхний левый", "верхний правый", "нижний правый", "нижний левый")
            options = "\n".join(f"{i+1} — {label}: {layout[CORNERS[i]]}" for i, label in enumerate(labels))
            corner = simpledialog.askinteger("Переход через центр", f"Этаж {self.e.floor_name(dest)}. Выбери угол:\n{options}", minvalue=1, maxvalue=4, parent=self)
            if corner is None:
                return
        result = self.e.center_transition(p, corner)
        if result is not None:
            self.level.set(self.e.floor_number(result[0]))
        self.refresh()
        self.autosave()

    def ask_location(self, title, default_floor, default_layer=3, default_room=4):
        floor = self.ask_floor(title + " · этаж", default_floor)
        if not floor:
            return None
        layer = simpledialog.askinteger(
            title, "Слой: 0 — центральная комната, 1 — внутренний, 2 — средний, 3 — внешний.",
            initialvalue=int(default_layer), minvalue=0, maxvalue=3, parent=self
        )
        if layer is None:
            return None
        if layer == 0:
            return floor, 0, 0
        room = simpledialog.askinteger(
            title, f"Номер комнаты С{layer} (1–{SIZES[layer]}):",
            initialvalue=max(1, min(SIZES[layer], int(default_room))),
            minvalue=1, maxvalue=SIZES[layer], parent=self
        )
        if room is None:
            return None
        return floor, layer, room

    def secure_party_checkpoint(self):
        p = self.selected_prisoner()
        if not p:
            messagebox.showinfo("Контрольная точка", "Выбери заключённого для задания общей точки партии.", parent=self)
            return
        location = self.ask_location(
            "Контрольная точка партии", p["floor"], int(p["layer"]), int(p["room"])
        )
        if location is None:
            return
        floor, layer, room = location
        label = CENTER if layer == 0 else f"С{layer}-{room:02d}"
        if messagebox.askyesno(
            "Ручная контрольная точка",
            f"Установить общую точку возврата для всей партии: {self.e.floor_name(floor)}/{label}?\n"
            "Ограничений по этажу и комнате нет. Таймер не сбрасывается.",
            parent=self
        ):
            self.e.set_party_checkpoint(floor, layer, room, actor="Ведущий", automatic=False)
            self.refresh()
            self.autosave()

    def assign_return_point(self):
        p = self.selected_prisoner()
        if not p:
            messagebox.showinfo("Точка возврата", "Сначала выбери заключённого.", parent=self)
            return
        location = self.ask_location(
            f"Точка возврата · {p['name']}",
            p["start_floor"], int(p.get("start_layer", 3)), int(p["start_room"])
        )
        if location is None:
            return
        floor, layer, room = location
        p.update(return_floor=floor, return_layer=layer, return_room=room)
        label = CENTER if layer == 0 else f"С{layer}-{room:02d}"
        self.e.log_event(f'{p["name"]}: ведущий назначил индивидуальную точку возврата {self.e.floor_name(floor)}/{label}.')
        self.refresh()
        self.autosave()

    def ask_floor(self, title, default):
        mapping = " · ".join(f"{i+1}={f}" for i,f in enumerate(self.e.floors))
        raw = simpledialog.askstring(title, "Номер сверху вниз (1–7) или буква этажа:\n" + mapping,
                                     initialvalue=str(self.e.floor_number(default)), parent=self)
        if raw is None:
            return None
        raw = raw.strip().upper()
        if raw in FLOORS:
            return raw
        if raw in tuple(str(i) for i in range(1,8)):
            return self.e.floors[int(raw)-1]
        messagebox.showerror("Нагашар", "Неверный номер или буква этажа.", parent=self)
        return None

    def add_prisoner(self):
        name = simpledialog.askstring("Новый заключённый", "Имя заключённого:", parent=self)
        if not name or not name.strip():
            return
        default_floor = self.e.floors[self.level.get()-1]
        location = self.ask_location("Начальная позиция заключённого", default_floor, 3, 4)
        if location is None:
            return
        floor, layer, room = location
        group = simpledialog.askstring("Группа", "Название группы (необязательно):", parent=self) or ""
        self.e.set_initial_route(floor)
        self.e.prisoners.append({
            "name": name.strip(), "start_floor": floor, "start_layer": layer,
            "start_room": room, "floor": floor, "layer": layer, "room": room,
            "group": group.strip(), "memory": "", "escaped": False
        })
        place = CENTER if layer == 0 else f"С{layer}-{room:02d}"
        self.e.log_event(
            f"{name.strip()} добавлен: начальная позиция {self.e.floor_name(floor)}/{place}. "
            "Ведущий может назначить ему любую точку возврата."
        )
        self.refresh()
        self.autosave()

    def return_selected_prisoner(self):
        p = self.selected_prisoner()
        if not p:
            messagebox.showinfo("Нагашар", "Сначала выбери заключённого.")
            return
        if messagebox.askyesno("Возврат", f'Вернуть {p["name"]} к общей контрольной точке (или к его индивидуальной точке возврата)? Общий таймер продолжится.'):
            self.e.reset_prisoner(p, "смерть / возврат ведущим")
            self.refresh()
            self.autosave()

    def move_prisoner(self):
        p = self.selected_prisoner()
        if not p:
            messagebox.showinfo("Нагашар", "Сначала выбери заключённого.")
            return
        location = self.ask_location(
            f"Перемещение · {p['name']}", p["floor"], int(p["layer"]), int(p["room"])
        )
        if location is None:
            return
        floor, layer, room = location
        old_place = f'{self.e.floor_name(p["floor"])}/' + (
            CENTER if int(p["layer"]) == 0 else f'С{p["layer"]}-{int(p["room"]):02d}'
        )
        p.update({"floor": floor, "layer": layer, "room": room, "escaped": False})
        new_place = f'{self.e.floor_name(floor)}/' + (
            CENTER if layer == 0 else f"С{layer}-{room:02d}"
        )
        self.e.log_event(f'{p["name"]}: ведущий переместил {old_place} → {new_place}.')
        if self.e.can_secure(p):
            self.e.secure_checkpoint(p)
        self.level.set(self.e.floor_number(floor))
        self.refresh()
        self.autosave()
        if layer == 0:
            self.activate_center(p)

    def edit_prisoner_memory(self):
        p = self.selected_prisoner()
        if not p:
            messagebox.showinfo("Нагашар", "Сначала выбери заключённого.")
            return
        win = tk.Toplevel(self)
        win.title(f'Память: {p["name"]}')
        win.geometry("520x420")
        win.configure(bg=C["bg"])
        ttk.Label(win, text=f'Заметки о памяти — {p["name"]}', style="Head.TLabel").pack(anchor="w", padx=12, pady=7)
        box = tk.Text(win, bg="#111823", fg=C["text"], insertbackground="white",
                      height=4, wrap="word", font=("Segoe UI", 10))
        box.pack(fill="both", expand=True, padx=12, pady=5)
        box.insert("1.0", p.get("memory", ""))
        def save_memory():
            p["memory"] = box.get("1.0", "end-1c")
            self.e.log_event(f'Обновлены заметки памяти заключённого {p["name"]}.')
            self.autosave()
            win.destroy()
            self.refresh()
        ttk.Button(win, text="Сохранить заметки", command=save_memory).pack(fill="x", padx=12, pady=7)

    def delete_prisoner(self):
        p = self.selected_prisoner()
        if p and messagebox.askyesno("Удалить", f'Удалить {p["name"]} из списка заключённых?'):
            self.e.prisoners.remove(p)
            self.e.log_event(f'{p["name"]}: удалён из списка.')
            self.refresh()
            self.autosave()

    def clear_log(self):
        if messagebox.askyesno("Журнал", "Очистить журнал событий?"):
            self.e.log = []
            self.e.reset_history()
            self.refresh_log()
            self.autosave()

    def save_path(self):
        return self.app_dir() / "nagashar_save.json"

    def _warm_start(self):
        """Прогрев в простое: первый клик не платит за холодный путь сохранения."""
        try:
            json.dumps(self.e.save(), ensure_ascii=False, indent=2)
        except Exception:
            pass

    def autosave(self):
        """Немедленная запись сейва; отменяет запланированную отложенную."""
        if self._autosave_job is not None:
            self.after_cancel(self._autosave_job)
            self._autosave_job = None
        self.e.checkpoint_current()
        if self.player_window is not None and self.player_window.winfo_exists():
            self.player_window_geometry = self.player_window.geometry()
        path = self.save_path()
        temp = path.with_suffix(".tmp")
        try:
            data = self.e.save()
            data["player_window_geometry"] = self.player_window_geometry
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(path)
            return True
        except OSError as ex:
            self.status.configure(text=f"Ошибка сохранения: {ex}")
            return False

    def autosave_later(self):
        """Отложенная запись: серия действий схлопывается в одну запись после паузы."""
        if self._autosave_job is not None:
            self.after_cancel(self._autosave_job)
        self._autosave_job = self.after(AUTOSAVE_DEBOUNCE_MS, self._autosave_deferred)

    def _autosave_deferred(self):
        self._autosave_job = None
        self.autosave()

    def save(self):
        try:
            if self.autosave():
                messagebox.showinfo("Нагашар", f"Состояние сохранено:\n{self.save_path()}")
            else:
                messagebox.showerror("Нагашар", "Не удалось сохранить состояние. Проверьте права на папку приложения.")
        except Exception as ex:
            messagebox.showerror("Нагашар", f"Не удалось сохранить состояние:\n{ex}")

    def _load(self):
        # Отложенные изменения должны попасть в файл до чтения.
        if self._autosave_job is not None:
            self.autosave()
        path = self.save_path()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                geometry = data.get("player_window_geometry")
                if isinstance(geometry, str) and geometry:
                    self.player_window_geometry = geometry
                    if self.player_window is not None and self.player_window.winfo_exists():
                        try:
                            self.player_window.geometry(geometry)
                        except tk.TclError:
                            pass
                self.e.load(data)
            except Exception as ex:
                messagebox.showwarning("Нагашар", f"Не удалось загрузить сохранение: {ex}")

    def load_dialog(self):
        self._load()
        self.refresh()
        messagebox.showinfo("Нагашар", "Сохранение загружено.")

    def close(self):
        if self.player_window is not None and self.player_window.winfo_exists():
            self.player_window.close()
        self.autosave()
        self.last_tick_monotonic = None
        if self.after_id:
            self.after_cancel(self.after_id)
        self.destroy()
