"""Юнит-тесты физики, коллизий, пыли и таймеров."""

from __future__ import annotations

import random
import unittest

from rmb.engine import Dust, RoombaEngine
from rmb.quotes import PANIC_QUOTE, QUOTES
from rmb.sprites import RobotState


class EngineTests(unittest.TestCase):
    def make_engine(self, **kwargs: object) -> RoombaEngine:
        kwargs.setdefault("rng", random.Random(12345))
        kwargs.setdefault("force_cat", False)
        return RoombaEngine(80, 24, **kwargs)  # type: ignore[arg-type]

    def test_dust_generation_uses_allowed_symbols(self) -> None:
        engine = self.make_engine()
        self.assertGreaterEqual(len(engine.dust), 30)
        self.assertLessEqual(len(engine.dust), 50)
        allowed = set(RoombaEngine.DUST_SYMBOLS)
        self.assertTrue(all(particle.symbol in allowed for particle in engine.dust))
        self.assertTrue(
            all(0 <= particle.x < engine.cols for particle in engine.dust)
        )
        self.assertTrue(
            all(engine.y_min <= particle.y < engine.rows for particle in engine.dust)
        )

    def test_x_speed_is_twice_y_speed(self) -> None:
        engine = self.make_engine()
        engine.x = 0.0
        engine.y = (engine.y_min + engine.max_y) / 2
        engine.dir_x = 1.0
        engine.dir_y = 1.0
        start_y = engine.y

        frame = engine.tick(0.05)
        delta_x = frame.x
        delta_y = abs(frame.y - start_y)

        self.assertGreater(delta_x, 0.0)
        self.assertGreater(delta_y, 0.0)
        self.assertAlmostEqual(delta_x / delta_y, 2.0, delta=0.05)

    def test_turbo_and_panic_speed_multipliers(self) -> None:
        normal = self.make_engine()
        turbo = self.make_engine(turbo=True)
        panic = self.make_engine(panic=True)

        for engine in (normal, turbo, panic):
            engine.x = 0.0
            engine.y = (engine.y_min + engine.max_y) / 2
            engine.dir_x = 1.0
            engine.dir_y = 1.0

        normal.tick(0.05)
        turbo.tick(0.05)
        panic.tick(0.05)

        self.assertAlmostEqual(turbo.x / normal.x, 2.0, delta=0.05)
        self.assertAlmostEqual(panic.x / normal.x, 1.8, delta=0.05)

    def test_wall_collision_reflects_and_sets_bump(self) -> None:
        engine = self.make_engine()
        engine.x = float(engine.max_x) - 0.001
        engine.y = (engine.y_min + engine.max_y) / 2
        engine.dir_x = 1.0
        engine.dir_y = 1.0

        frame = engine.tick(0.05)

        self.assertLessEqual(engine.x, float(engine.max_x))
        self.assertLess(engine.dir_x, 0.0)
        self.assertEqual(frame.state, RobotState.BUMP)
        self.assertEqual(frame.bonk, "*bonk*")

    def test_bump_timer_expires(self) -> None:
        engine = self.make_engine()
        engine._dust = []
        engine.x = 20.0
        engine.y = (engine.y_min + engine.max_y) / 2
        engine.dir_x = 1.0
        engine.dir_y = 1.0
        engine._bump_timer = 0.1

        frame = engine.tick(0.2)

        self.assertEqual(frame.state, RobotState.NORMAL)
        self.assertIsNone(frame.bonk)

    def test_dust_collection_increments_counter(self) -> None:
        engine = self.make_engine()
        particle = engine.dust[0]
        engine._dust = [particle]
        engine.x = float(particle.x)
        engine.y = float(particle.y)

        frame = engine.tick(0.0)

        self.assertEqual(frame.collected, 1)
        self.assertEqual(len(frame.dust), 0)
        self.assertTrue(engine.returning)

    def test_all_dust_triggers_return_home(self) -> None:
        engine = self.make_engine()
        particle = engine.dust[0]
        engine._dust = [particle]
        engine.x = float(particle.x)
        engine.y = float(particle.y)
        engine.tick(0.0)

        frame = engine.tick(0.8)

        self.assertEqual(frame.collected, 1)
        self.assertTrue(frame.finished)
        self.assertAlmostEqual(frame.x, 0.0, places=5)

    def test_duration_finishes_session(self) -> None:
        engine = RoombaEngine(
            80,
            24,
            duration=0.1,
            force_cat=False,
            rng=random.Random(1),
        )

        frame = engine.tick(0.1)

        self.assertTrue(frame.finished)

    def test_resize_clamps_coordinates(self) -> None:
        engine = self.make_engine()
        engine.x = 1000.0
        engine.y = 1000.0

        engine.resize(40, 12)

        self.assertLessEqual(engine.x, float(engine.max_x))
        self.assertLessEqual(engine.y, float(engine.max_y))
        self.assertGreaterEqual(engine.y, float(engine.y_min))

    def test_panic_state_and_start_quote(self) -> None:
        engine = RoombaEngine(
            80,
            24,
            panic=True,
            force_cat=False,
            rng=random.Random(1),
        )
        frame = engine.frame()

        self.assertEqual(frame.state, RobotState.PANIC)
        self.assertIsNotNone(frame.bubble)
        self.assertEqual(frame.bubble.text, PANIC_QUOTE)

        quiet = RoombaEngine(
            80,
            24,
            panic=True,
            quiet=True,
            force_cat=False,
            rng=random.Random(1),
        )
        self.assertIsNone(quiet.frame().bubble)

    def test_quiet_suppresses_regular_bubbles(self) -> None:
        engine = self.make_engine(quiet=True)

        frame = engine.tick(2.5)

        self.assertIsNone(frame.bubble)

    def test_regular_bubbles_appear_and_disappear(self) -> None:
        engine = self.make_engine(quiet=False)
        engine._dust = []

        first = engine.tick(2.5)
        second = engine.tick(1.5)

        self.assertIsNotNone(first.bubble)
        self.assertIn(first.bubble.text, QUOTES)
        self.assertIsNone(second.bubble)

    def test_cat_easter_egg_sprite_height(self) -> None:
        robot = self.make_engine(force_cat=False)
        cat = self.make_engine(force_cat=True)

        self.assertEqual(len(robot.frame().sprite_lines), 5)
        self.assertEqual(len(cat.frame().sprite_lines), 5)
        self.assertEqual(cat.frame().sprite_kind, "cat")

    def test_panic_eye_frames_change(self) -> None:
        engine = RoombaEngine(
            80,
            24,
            panic=True,
            force_cat=False,
            rng=random.Random(1),
        )

        first = engine.frame().sprite_lines[2]
        engine.tick(0.13)
        second = engine.frame().sprite_lines[2]

        self.assertNotEqual(first, second)

    def test_dust_type_is_immutable(self) -> None:
        particle = Dust(x=1, y=2, symbol=".")
        with self.assertRaises(Exception):
            particle.x = 3  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
