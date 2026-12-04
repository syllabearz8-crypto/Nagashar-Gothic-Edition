# -*- coding: utf-8 -*-
"""Игровые константы Нагашара: схемы этажей, комнаты, версии форматов."""

VERSION = "1.6.0"
FLOORS = list("АБВГДЕЖ")  # постоянные идентификаторы схем, не номера позиций
INITIAL_FLOORS = FLOORS[::-1]  # позиции сверху вниз: Ж Е Д Г В Б А
CORNERS = ((0, 0), (6, 0), (6, 6), (0, 6))
SIZES = {1: 8, 2: 16, 3: 24}
INTERVALS = {1: 60, 2: 240, 3: 480}
STARTS = (4, 10, 16, 22)
BOSS_ROOMS = ("С1-02", "С1-04", "С1-06", "С1-08")
BONUS_ROOMS = ("С1-01", "С1-03", "С1-05", "С1-07")
PASSAGE_COUNT = 54
BOSS_ROOM = "С1-04"  # совместимое значение по умолчанию
MINIBOSS_ROOMS = {
    2: (3, 7, 11, 15),
    3: (5, 11, 17, 23),
}
GENERATOR_MODEL = "R"
GENERATOR_VERSION = 6
SCHEMA_VERSION = 14
HISTORY_MINUTES = 1440
CENTER = "ЦЕНТР"
OPPOSITE = {"N": "S", "E": "W", "S": "N", "W": "E"}
DIR_FROM_DELTA = {(0, -1): "N", (1, 0): "E", (0, 1): "S", (-1, 0): "W"}

SPECIAL = {1: {2, 4, 6, 8}, 2: {3, 7, 11, 15}, 3: {5, 11, 17, 23}}
GEN_CENTER = (0, 0)
MODES = ('A', 'B', 'C')
