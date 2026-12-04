# -*- coding: utf-8 -*-
"""
НАГАШАР — настольный симулятор ведущего, версия 1.6.0
Python 3.10+ · только стандартная библиотека · Tkinter

Пакет разбит на слои: constants/theme — данные, core — модель без tkinter,
ui — экраны. Здесь реэкспортируется публичный API модели, чтобы прежние
импорты вида `from nagashar import Engine, FLOORS, ...` продолжали работать.
"""
from .constants import (
    VERSION, FLOORS, INITIAL_FLOORS, CORNERS, SIZES, INTERVALS, STARTS,
    BOSS_ROOMS, BONUS_ROOMS, PASSAGE_COUNT, BOSS_ROOM, MINIBOSS_ROOMS,
    GENERATOR_MODEL, GENERATOR_VERSION, SCHEMA_VERSION, HISTORY_MINUTES,
    CENTER, OPPOSITE, DIR_FROM_DELTA, SPECIAL, GEN_CENTER, MODES
)
from .theme import C
from .core.geometry import (
    ring_coords, RCOORD, INITIAL_POS, room_layer_room, normalize_floor,
    coords, R, INDEX, IN, special_slots, side_slots
)
from .core.generator import shuffled, gap, reconstruct, makegraph
from .core.validation import boss, distances, fightdist, check, graph_from_edges, valid_saved_maps
from .core.engine import Engine
