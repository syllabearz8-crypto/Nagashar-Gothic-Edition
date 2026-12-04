# -*- coding: utf-8 -*-
"""Тесты экрана игроков: туман войны, поворот карты, персистентность, GUI-smoke."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from nagashar import Engine, FLOORS, CENTER, SCHEMA_VERSION
from nagashar.core.visibility import (
    CURRENT, HIDDEN, VISITED, Visibility, rotate_pos, rotation_for
)
from test_engine import player


class VisibilityTests(unittest.TestCase):
    def test_toggle_semantics(self):
        v = Visibility()
        self.assertEqual(v.room_state("В", "С3-04"), HIDDEN)
        # новая → посещённая + текущая
        self.assertEqual(v.toggle("В", "С3-04"), CURRENT)
        self.assertEqual(v.room_state("В", "С3-04"), CURRENT)
        self.assertEqual(v.current_floor(), "В")
        # новый клик: прежняя текущая остаётся посещённой
        self.assertEqual(v.toggle("В", "С3-05"), CURRENT)
        self.assertEqual(v.room_state("В", "С3-04"), VISITED)
        self.assertEqual(v.room_state("В", "С3-05"), CURRENT)
        # текущая → посещённая
        self.assertEqual(v.toggle("В", "С3-05"), VISITED)
        self.assertEqual(v.room_state("В", "С3-05"), VISITED)
        self.assertIsNone(v.current_floor())
        # посещённая → скрыта
        self.assertEqual(v.toggle("В", "С3-05"), HIDDEN)
        self.assertEqual(v.room_state("В", "С3-05"), HIDDEN)
        self.assertEqual(v.room_state("В", "С3-04"), VISITED)
        # центр отмечается так же
        self.assertEqual(v.toggle("В", CENTER), CURRENT)
        # текущая позиция партии одна на весь демиплан
        self.assertEqual(v.toggle("Б", "С1-02"), CURRENT)
        self.assertEqual(v.room_state("В", CENTER), VISITED)
        self.assertEqual(v.current_floor(), "Б")

    def test_dict_roundtrip_and_garbage(self):
        v = Visibility()
        v.toggle("В", "С3-04")
        v.toggle("В", "С3-05")
        v.toggle("Б", CENTER)
        data = json.loads(json.dumps(v.to_dict()))
        self.assertEqual(Visibility.from_dict(data).to_dict(), v.to_dict())
        for garbage in (None, "мусор", 42, ["С3-01"], {"В": "мусор"},
                        {"В": {"visited": "мусор", "current": 7}},
                        {"В": {"visited": [1, None], "current": ["С3-02"]}}):
            parsed = Visibility.from_dict(garbage)
            self.assertIsNone(parsed.current_floor())
            self.assertEqual(parsed.room_state("В", "С3-04"), HIDDEN)
        parsed = Visibility.from_dict(
            {"В": {"visited": [1, None, "С3-01"], "current": "С3-02"}})
        self.assertEqual(parsed.room_state("В", "С3-01"), VISITED)
        self.assertEqual(parsed.room_state("В", "С3-02"), CURRENT)

    def test_rotation_determinism_and_grid(self):
        for cycle in (1, 2):
            for floor in FLOORS:
                for version in range(4):
                    value = rotation_for(42, cycle, floor, version)
                    self.assertIn(value, (0, 90, 180, 270))
                    self.assertEqual(value, rotation_for(42, cycle, floor, version))
        # новая конфигурация может дать новый поворот
        self.assertGreaterEqual(
            len({rotation_for(42, 1, "В", v) for v in range(12)}), 2)
        # поворот — биекция сетки 7×7; 4×90° и 2×180° — тождественны
        for rot in (0, 90, 180, 270):
            mapped = {rotate_pos(x, y, rot) for x in range(7) for y in range(7)}
            self.assertEqual(len(mapped), 49)
        for x in range(7):
            for y in range(7):
                p = rotate_pos(*rotate_pos(*rotate_pos(*rotate_pos(x, y, 90), 90), 90), 90)
                self.assertEqual(p, (x, y))
                self.assertEqual(rotate_pos(*rotate_pos(x, y, 180), 180), (x, y))


class EngineVisibilityTests(unittest.TestCase):
    def test_toggle_logs_checkpoints_and_notifies(self):
        e = Engine(seed=20)
        calls = []
        e.subscribe(lambda: calls.append(1))
        self.assertEqual(e.toggle_room_visibility("В", "С3-04"), CURRENT)
        self.assertTrue(calls)
        self.assertIn("С3-04", e.log[-1])
        self.assertEqual(e.history[-1]["visibility"]["В"]["current"], "С3-04")

    def test_rewind_restores_visibility(self):
        e = Engine(seed=21)
        e.advance(1)
        e.advance(30)
        e.toggle_room_visibility("В", "С3-04")
        e.advance(30)
        e.toggle_room_visibility("В", "С3-05")
        self.assertTrue(e.rewind(60))
        self.assertEqual(e.visibility.to_dict(), {})
        # снапшоты без поля видимости → пустая видимость после отката
        e2 = Engine(seed=22)
        e2.advance(61)
        e2.toggle_room_visibility("В", "С3-04")
        for snap in e2.history:
            snap.pop("visibility", None)
        self.assertTrue(e2.rewind(60))
        self.assertEqual(e2.visibility.to_dict(), {})

    def test_visibility_survives_cycle_reset(self):
        # Пин поведения: видимость переживает суточный сброс, как память заключённых.
        e = Engine(seed=30)
        e.toggle_room_visibility("В", "С3-04")
        e.toggle_room_visibility("Б", "С1-02")
        e.reset_cycle()
        self.assertEqual(e.visibility.room_state("В", "С3-04"), VISITED)
        self.assertEqual(e.visibility.room_state("Б", "С1-02"), CURRENT)
        self.assertEqual(e.visibility.current_floor(), "Б")

    def test_save_load_roundtrip(self):
        e = Engine(seed=23)
        e.prisoners = [player()]
        e.toggle_room_visibility("В", "С3-04")
        e.toggle_room_visibility("В", "С3-05")
        e.toggle_room_visibility("Б", CENTER)
        e.advance(5)
        data = json.loads(json.dumps(e.save()))
        loaded = Engine(seed=24)
        loaded.load(data)
        self.assertEqual(loaded.visibility.to_dict(), e.visibility.to_dict())
        self.assertEqual(loaded.visibility.current_floor(), "Б")
        self.assertTrue(all("visibility" in snap for snap in loaded.history))

    def test_schema14_without_visibility_field(self):
        e = Engine(seed=25)
        e.advance(10)
        e.toggle_room_visibility("В", "С3-04")
        data = json.loads(json.dumps(e.save()))
        self.assertEqual(data["schema_version"], SCHEMA_VERSION)
        del data["visibility"]
        for snap in data["history"]:
            snap.pop("visibility", None)
        loaded = Engine(seed=26)
        loaded.load(data)
        self.assertEqual(loaded.visibility.to_dict(), {})
        # мусор в поле → пустой default
        data["visibility"] = {"В": {"visited": "мусор", "current": 42}, "мусор": 1}
        loaded2 = Engine(seed=27)
        loaded2.load(data)
        self.assertEqual(loaded2.visibility.room_state("В", "С3-04"), HIDDEN)
        self.assertIsNone(loaded2.visibility.current_floor())


class PlayerViewGuiTests(unittest.TestCase):
    """GUI-smoke с реальным Tk; без дисплея весь класс пропускается."""

    def setUp(self):
        import tkinter as tk
        from nagashar.ui.app import App
        self.tmp = Path(tempfile.mkdtemp(prefix="nagashar_pv_test_"))
        self._old_save_path = App.save_path
        App.save_path = lambda app: self.tmp / "nagashar_save.json"
        try:
            self.app = App()
        except tk.TclError as ex:
            App.save_path = self._old_save_path
            self.skipTest(f"нет дисплея Tk: {ex}")
        except Exception:
            App.save_path = self._old_save_path
            raise
        self.app.update_idletasks()
        self.app.update()
        self.app.draw()

    def tearDown(self):
        from nagashar.ui.app import App
        try:
            self.app.close()
        except Exception:
            pass
        App.save_path = self._old_save_path

    def _click_room(self, rid=None):
        for box in self.app.room_hitboxes:
            x1, y1, x2, y2, floor_id, room_id, level = box
            if (rid is None and room_id != CENTER) or (rid is not None and room_id == rid):
                self.app.on_canvas_right_click(
                    SimpleNamespace(x=(x1+x2)/2, y=(y1+y2)/2))
                return floor_id, room_id
        self.fail(f"комната {rid} не найдена на карте мастера")

    def _glow_items(self, window):
        from nagashar.theme import C
        items = []
        for item in window.canvas.find_all():
            if window.canvas.type(item) == "line" and \
                    window.canvas.itemcget(item, "fill") == C["glow"]:
                items.append(item)
        return items

    def test_player_window_full_flow(self):
        from nagashar.core.visibility import rotate_pos, rotation_for
        from nagashar.ui.maze_widget import render_maze
        app = self.app
        e = app.e

        # открытие окна не трогает партию
        app.toggle_player_view()
        pw = app.player_window
        self.assertIsNotNone(pw)
        app.update()
        self.assertFalse(e.cycle_started)
        self.assertEqual(e.elapsed, 0)
        self.assertEqual(pw.clock_label.cget("text"), e.clock)

        # ПКМ по комнате: текущая светится в том же цикле событий, запись в журнале
        floor_id, rid = self._click_room()
        self.assertEqual(e.visibility.room_state(floor_id, rid), CURRENT)
        self.assertTrue(self._glow_items(pw))
        self.assertEqual(pw.shown_floor, floor_id)
        self.assertIn("Экран игроков", e.log[-1])

        # светятся именно стены: число светящихся граней = 4 − число проходов комнаты
        graph = e._graph_from_edges(e.active_passages(floor_id))
        self.assertEqual(len(self._glow_items(pw)), 4 - len(graph[rid]))

        # повторные клики: текущая → посещённая → скрыта
        self._click_room(rid)
        self.assertEqual(e.visibility.room_state(floor_id, rid), VISITED)
        self.assertFalse(self._glow_items(pw))
        self._click_room(rid)
        self.assertEqual(e.visibility.room_state(floor_id, rid), HIDDEN)

        # клик мимо комнат — no-op
        before = e.visibility.to_dict()
        app.on_canvas_right_click(SimpleNamespace(x=1, y=1))
        self.assertEqual(e.visibility.to_dict(), before)

        # отметка на другом этаже уводит окно игроков на него
        app.level.set(1)
        app.refresh()
        app.draw()
        floor2, rid2 = self._click_room()
        self.assertNotEqual(floor2, floor_id)
        self.assertEqual(pw.shown_floor, floor2)
        self.assertEqual(e.visibility.room_state(floor_id, rid), HIDDEN)

        # часы игроков синхронны с мастером
        app.step(60)
        self.assertEqual(pw.clock_label.cget("text"), "01:00")
        self.assertIn("23:00", pw.clock_meta.cget("text"))

        # в окне игроков из подписей только номера комнат, без токенов и статистики
        rotation = rotation_for(e.seed, e.cycle, floor2, e.maze_version)
        hitboxes, tokens, board = render_maze(
            pw.canvas, e, floor2, player_view=True,
            visibility=e.visibility, rotation=rotation)
        self.assertEqual(tokens, [])
        self.assertEqual(len(hitboxes), 1)  # только текущая комната
        texts = set()
        for item in pw.canvas.find_all():
            if pw.canvas.type(item) == "text":
                texts.add(pw.canvas.itemcget(item, "text"))
        allowed = {f"{n:02d}" for n in range(1, 25)} | {CENTER}
        self.assertTrue(texts <= allowed, texts - allowed)

        # поворот: hitbox текущей комнаты стоит на повёрнутой позиции сетки
        _, room_to_pos = e.current_layout(floor2)
        x, y = room_to_pos[rid2]
        dx, dy = rotate_pos(x, y, rotation)
        cell = (board[2]-board[0]) / 7
        box = next(b for b in hitboxes if b[5] == rid2)
        self.assertAlmostEqual(box[0], board[0]+dx*cell)
        self.assertAlmostEqual(box[1], board[1]+dy*cell)

        # закрытие: подписка снята, действия мастера ничего не ломают
        app.toggle_player_view()
        self.assertIsNone(app.player_window)
        self.assertEqual(e._listeners, [])
        app.step(1)
        other = next(b[5] for b in app.room_hitboxes if b[5] not in (CENTER, rid2))
        self._click_room(other)
        self.assertEqual(e.visibility.room_state(floor2, other), CURRENT)
        self.assertTrue(app.player_window_geometry)

        # геометрия окна и видимость попадают в сейв
        self.assertTrue(app.autosave())
        data = json.loads((self.tmp / "nagashar_save.json").read_text(encoding="utf-8"))
        self.assertTrue(data["player_window_geometry"])
        self.assertIn("visibility", data)

        # повторное открытие восстанавливает картину
        app.toggle_player_view()
        pw2 = app.player_window
        app.update()
        self.assertTrue(self._glow_items(pw2))
        self.assertEqual(pw2.shown_floor, e.visibility.current_floor())

    def test_ring_rotation_animates_room_movement(self):
        import time
        from nagashar.core.visibility import rotate_pos, rotation_for
        app = self.app
        e = app.e
        app.toggle_player_view()
        pw = app.player_window
        app.update()

        # четыре разные комнаты одного этажа становятся видимыми
        clicked = []
        for box in list(app.room_hitboxes):
            rid = box[5]
            if rid == CENTER or rid in clicked:
                continue
            self._click_room(rid)
            clicked.append(rid)
            if len(clicked) == 4:
                break
        floor = pw.shown_floor
        self.assertEqual(pw._view["floor"], floor)
        self.assertEqual(set(pw._view["pos"]), set(clicked))
        # отметка видимости сама по себе комнаты не двигает
        self.assertIsNone(pw._anim)

        before = dict(pw._view["pos"])
        app.step(480)  # полная реконфигурация всех трёх колец
        rotation = rotation_for(e.seed, e.cycle, floor, e.maze_version)
        _, room_to_pos = e.current_layout(floor)
        target = {rid: rotate_pos(*room_to_pos[rid], rotation) for rid in clicked}
        movers = {rid for rid in clicked if before[rid] != target[rid]}
        if not movers:
            self.skipTest("случайная конфигурация оставила отмеченные комнаты на месте")
        self.assertIsNotNone(pw._anim)
        self.assertEqual(set(pw._anim["from"]), movers)

        # первый кадр: едущие комнаты стартуют с прежних позиций
        # (допуск 1 px: к моменту проверки анимация успевает сделать микрошаг)
        bx0, by0, bx1, _ = pw.canvas._maze_cache["board_outline"][1]
        cell = (bx1 - bx0) / 7
        for rid in movers:
            coords = pw.canvas._maze_cache[("room", rid)][1]
            self.assertAlmostEqual(coords[0], bx0 + before[rid][0]*cell, delta=1.0)
            self.assertAlmostEqual(coords[1], by0 + before[rid][1]*cell, delta=1.0)

        # по ходу анимации комнаты смещаются с места
        rid0 = next(iter(movers))
        fx, fy = before[rid0]
        deadline = time.monotonic() + 5
        moved = False
        while pw._anim is not None and time.monotonic() < deadline:
            app.update()
            time.sleep(0.01)
            coords = pw.canvas._maze_cache[("room", rid0)][1]
            if abs(coords[0]-(bx0+fx*cell)) > 1 or abs(coords[1]-(by0+fy*cell)) > 1:
                moved = True
        self.assertIsNone(pw._anim)
        self.assertTrue(moved)

        # финальный кадр: комнаты стоят точно на новых повёрнутых позициях
        bx0, by0, bx1, _ = pw.canvas._maze_cache["board_outline"][1]
        cell = (bx1 - bx0) / 7
        for rid in clicked:
            coords = pw.canvas._maze_cache[("room", rid)][1]
            self.assertAlmostEqual(coords[0], bx0 + target[rid][0]*cell)
            self.assertAlmostEqual(coords[1], by0 + target[rid][1]*cell)

        # смена этажа (отметка на другом этаже) не анимируется
        other = next(f for f in FLOORS if f != floor)
        e.toggle_room_visibility(other, "С3-01")
        self.assertEqual(pw.shown_floor, other)
        self.assertIsNone(pw._anim)

    def test_geometry_restored_via_load_in_second_app(self):
        from nagashar.ui.app import App
        app = self.app
        app.toggle_player_view()
        app.player_window.geometry("700x800+120+80")
        app.update()
        expected = app.player_window.geometry()
        self.assertTrue(app.autosave())
        app.close()  # «перезапуск»: первый экземпляр закрыт
        app2 = App()
        try:
            app2.update_idletasks()
            app2.update()
            self.assertEqual(app2.player_window_geometry, expected)
            app2.toggle_player_view()
            app2.update()
            self.assertTrue(
                app2.player_window.geometry().startswith(expected.split("+")[0]))
            # позиция за пределами экрана (второй монитор отключён) → default
            path = self.tmp / "nagashar_save.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["player_window_geometry"] = "700x800+100000+100000"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            app2.toggle_player_view()
            app2._load()
            app2.toggle_player_view()
            app2.update()
            self.assertTrue(app2.player_window.geometry().startswith("820x900"))
        finally:
            app2.close()

    def test_load_with_unknown_floor_keeps_player_window_alive(self):
        app = self.app
        app.toggle_player_view()
        pw = app.player_window
        app.update()
        data = json.loads(json.dumps(app.e.save()))
        data["visibility"] = {
            "X": {"visited": ["С3-01"], "current": "С3-01"},
            app.e.floors[4]: {"visited": ["С3-02"], "current": "С3-02"},
        }
        app.e.load(data)  # мусорный этаж отфильтрован, окно пережило _notify
        app.update()
        self.assertEqual(app.e.visibility.current_floor(), app.e.floors[4])
        self.assertEqual(pw.shown_floor, app.e.floors[4])
        self.assertTrue(self._glow_items(pw))

    def test_step_autosave_is_debounced(self):
        import time
        import nagashar.ui.app as appmod
        app = self.app
        path = self.tmp / "nagashar_save.json"
        old_delay = appmod.AUTOSAVE_DEBOUNCE_MS
        appmod.AUTOSAVE_DEBOUNCE_MS = 30
        try:
            app.step(60)
            # запись не на критическом пути клика
            self.assertFalse(path.exists())
            deadline = time.monotonic() + 2
            while not path.exists() and time.monotonic() < deadline:
                app.update()
            self.assertTrue(path.exists())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["elapsed"], 60)
        finally:
            appmod.AUTOSAVE_DEBOUNCE_MS = old_delay

    def test_close_flushes_pending_autosave(self):
        app = self.app
        path = self.tmp / "nagashar_save.json"
        app.step(120)
        self.assertFalse(path.exists())
        app.close()
        self.assertTrue(path.exists())
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["elapsed"], 120)

    def test_step_while_running_rejected_with_feedback(self):
        app = self.app
        app.running = True
        app.step(60)
        self.assertEqual(app.e.elapsed, 0)
        self.assertIn("паузе", app.status.cget("text"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
