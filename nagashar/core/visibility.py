# -*- coding: utf-8 -*-
"""Туман войны экрана игроков: посещённые и текущая комнаты, поворот карты.

Модель без tkinter. Состояние — {этаж: {"visited": set, "current": rid|None}};
текущая комната всегда входит в посещённые, а текущая позиция партии одна на
весь демиплан: отметка новой текущей снимает статус текущей с других этажей.
"""
import random

from ..constants import FLOORS

ROTATIONS = (0, 90, 180, 270)

HIDDEN, VISITED, CURRENT = "hidden", "visited", "current"

STATE_LABELS = {CURRENT: "текущая комната партии", VISITED: "посещённая", HIDDEN: "скрыта"}


class Visibility:
    """По каждому этажу: множество посещённых комнат и текущая комната."""

    def __init__(self, data=None):
        self._floors = {}
        if data is not None:
            self._floors = self._parse(data)

    @staticmethod
    def _parse(data):
        floors = {}
        if not isinstance(data, dict):
            return floors
        for floor, entry in data.items():
            if floor not in FLOORS or not isinstance(entry, dict):
                continue
            visited = entry.get("visited")
            current = entry.get("current")
            clean = set()
            if isinstance(visited, (list, tuple, set, frozenset)):
                clean = {r for r in visited if isinstance(r, str)}
            if not isinstance(current, str):
                current = None
            if current is not None:
                clean.add(current)
            floors[str(floor)] = {"visited": clean, "current": current}
        return floors

    @classmethod
    def from_dict(cls, data):
        """Терпим к мусору: не-словарь и битые поля дают пустое состояние."""
        return cls(data)

    def to_dict(self):
        """JSON-совместимый снимок: множества превращаются в отсортированные списки."""
        return {
            floor: {"visited": sorted(entry["visited"]), "current": entry["current"]}
            for floor, entry in self._floors.items()
        }

    def toggle(self, floor, rid):
        """Новая → посещённая+текущая; текущая → посещённая; посещённая → скрыта.

        Возвращает новое состояние комнаты: CURRENT, VISITED или HIDDEN.
        """
        entry = self._floors.setdefault(floor, {"visited": set(), "current": None})
        if entry["current"] == rid:
            entry["current"] = None
            return VISITED
        if rid in entry["visited"]:
            entry["visited"].discard(rid)
            return HIDDEN
        entry["visited"].add(rid)
        entry["current"] = rid
        for other_floor, other in self._floors.items():
            if other_floor != floor:
                other["current"] = None
        return CURRENT

    def room_state(self, floor, rid):
        entry = self._floors.get(floor)
        if entry is None:
            return HIDDEN
        if entry["current"] == rid:
            return CURRENT
        if rid in entry["visited"]:
            return VISITED
        return HIDDEN

    def floor_state(self, floor):
        """(множество посещённых, текущая комната|None) для этажа."""
        entry = self._floors.get(floor)
        if entry is None:
            return set(), None
        return entry["visited"], entry["current"]

    def current_floor(self):
        """Этаж текущей комнаты партии или None, если позиция не отмечена."""
        for floor, entry in self._floors.items():
            if entry["current"] is not None:
                return floor
        return None


def rotation_for(seed, cycle, floor, maze_version):
    """Детерминированный поворот карты игроков, кратный 90°.

    Один и тот же поворот при перерисовках; новая конфигурация (maze_version)
    может дать новый поворот. Экран мастера не поворачивается.
    """
    return random.Random(f"{seed}:rot:{cycle}:{floor}:{maze_version}").choice(ROTATIONS)


def rotate_pos(x, y, rotation):
    """Поворот координат квадратной сетки 7×7 на rotation градусов по часовой."""
    if rotation == 90:
        return 6 - y, x
    if rotation == 180:
        return 6 - x, 6 - y
    if rotation == 270:
        return y, 6 - x
    return x, y
