"""Тесты ANSI-рендерера и восстановления терминала."""

from __future__ import annotations

import random
import unittest
from dataclasses import replace

from rmb.engine import Bubble, Dust, RoombaEngine
from rmb.renderer import (
    ENTER_SEQUENCE,
    EXIT_SEQUENCE,
    render_frame,
    terminal_session,
    write_frame,
)


class FakeOutput:
    def __init__(self) -> None:
        self.parts: list[str] = []
        self.flushes = 0

    def write(self, text: str) -> int:
        self.parts.append(text)
        return len(text)

    def flush(self) -> None:
        self.flushes += 1

    @property
    def text(self) -> str:
        return "".join(self.parts)


class RendererTests(unittest.TestCase):
    def make_frame(self):
        engine = RoombaEngine(
            80,
            24,
            force_cat=False,
            rng=random.Random(1),
        )
        engine.x = 0.0
        engine.y = 1.0
        return engine.frame()

    def test_render_contains_robot_and_color(self) -> None:
        output = render_frame(self.make_frame())

        self.assertIn("[o_o]", output)
        self.assertIn("\033[32m", output)
        self.assertIn("\033[H", output)

    def test_render_is_one_line(self) -> None:
        output = render_frame(self.make_frame())

        self.assertNotIn("\n", output)

    def test_render_clips_edge_objects(self) -> None:
        engine = RoombaEngine(
            80,
            24,
            force_cat=False,
            rng=random.Random(1),
        )
        engine.x = float(engine.max_x)
        engine.y = float(engine.max_y)
        frame = replace(
            engine.frame(),
            bubble=Bubble(0, 0, "Очень длинная реплика для проверки границ " * 4),
            dust=(Dust(-10, 99, "@"),),
        )

        output = render_frame(frame)

        self.assertIsInstance(output, str)

    def test_terminal_session_restores_on_success(self) -> None:
        output = FakeOutput()

        with terminal_session(output):
            output.write("frame")

        self.assertIn(ENTER_SEQUENCE, output.text)
        self.assertIn(EXIT_SEQUENCE, output.text)
        self.assertLess(
            output.text.index(ENTER_SEQUENCE),
            output.text.index(EXIT_SEQUENCE),
        )

    def test_terminal_session_restores_on_exception(self) -> None:
        output = FakeOutput()

        with self.assertRaises(RuntimeError):
            with terminal_session(output):
                raise RuntimeError("boom")

        self.assertIn(EXIT_SEQUENCE, output.text)

    def test_write_frame_uses_single_write_and_flush(self) -> None:
        output = FakeOutput()

        write_frame(self.make_frame(), output)

        self.assertEqual(len(output.parts), 1)
        self.assertEqual(output.flushes, 1)


if __name__ == "__main__":
    unittest.main()
