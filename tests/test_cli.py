"""Тесты CLI, флагов, неизвестных аргументов и non-TTY поведения."""

from __future__ import annotations

import io
import os
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from rmb.cli import (
    NON_TTY_MESSAGE,
    TOO_SMALL_MESSAGE,
    InterruptController,
    has_panic_trigger,
    main,
    parse_config,
    summary_line,
)


class FakeStream(io.StringIO):
    def __init__(self, tty: bool = False) -> None:
        super().__init__()
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


class CliTests(unittest.TestCase):
    def test_parse_own_flags_and_unknown_args(self) -> None:
        config = parse_config(
            ["-d", "2.5", "-t", "-q", "--allow-interrupt", "-r", "file.txt"]
        )

        self.assertEqual(config.duration, 2.5)
        self.assertTrue(config.turbo)
        self.assertTrue(config.quiet)
        self.assertTrue(config.allow_interrupt)
        self.assertFalse(config.panic)
        self.assertEqual(config.unknown, ("-r", "file.txt"))

    def test_unknown_flags_do_not_raise(self) -> None:
        config = parse_config(["--whatever", "-x", "positional"])

        self.assertEqual(config.unknown, ("--whatever", "-x", "positional"))

    def test_cat_flag_forces_cat_easter_egg(self) -> None:
        config = parse_config(["--cat"])

        self.assertTrue(config.cat)

    def test_cat_flag_defaults_to_false(self) -> None:
        config = parse_config([])

        self.assertFalse(config.cat)

    def test_panic_trigger_tokens(self) -> None:
        for token in ("-rf", "-fr", "/", "--no-preserve-root", "prod"):
            with self.subTest(token=token):
                self.assertTrue(has_panic_trigger([token]))

    def test_panic_trigger_case_insensitive_prod(self) -> None:
        self.assertTrue(has_panic_trigger(["PRODUCTION"]))

    def test_normal_args_are_not_panic(self) -> None:
        config = parse_config(["-d", "3", "file.txt"])

        self.assertFalse(config.panic)
        self.assertEqual(config.unknown, ("file.txt",))

    def test_non_tty_returns_zero_without_ansi(self) -> None:
        stream = FakeStream(tty=False)

        with patch("sys.stdout", stream):
            code = main([])

        output = stream.getvalue()
        self.assertEqual(code, 0)
        self.assertEqual(output, NON_TTY_MESSAGE + "\n")
        self.assertNotIn("\033", output)

    def test_too_small_terminal_message(self) -> None:
        stream = FakeStream(tty=True)
        size = os.terminal_size((30, 10))

        with patch("sys.stdout", stream), patch(
            "rmb.cli.shutil.get_terminal_size", return_value=size
        ):
            code = main([])

        output = stream.getvalue()
        self.assertEqual(code, 0)
        self.assertEqual(output, TOO_SMALL_MESSAGE + "\n")
        self.assertNotIn("\033", output)

    def test_version_prints_and_exits(self) -> None:
        stream = FakeStream(tty=False)

        with patch("sys.stdout", stream), self.assertRaises(SystemExit) as context:
            main(["--version"])

        self.assertEqual(context.exception.code, 0)
        self.assertIn("rmb 0.1.0", stream.getvalue())

    def test_help_prints_and_exits(self) -> None:
        stream = FakeStream(tty=False)

        with patch("sys.stdout", stream), self.assertRaises(SystemExit) as context:
            main(["-h"])

        self.assertEqual(context.exception.code, 0)
        self.assertIn("usage: rmb", stream.getvalue())

    def test_negative_duration_is_rejected(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as context:
            parse_config(["-d", "-1"])

        self.assertEqual(context.exception.code, 2)

    def test_interrupt_controller_double_press(self) -> None:
        clock_values = [0.0]
        controller = InterruptController(clock=lambda: clock_values[0])

        self.assertEqual(controller.press(), "panic")
        clock_values[0] = 0.3
        self.assertEqual(controller.press(), "exit")

        clock_values[0] = 1.0
        second = InterruptController(clock=lambda: clock_values[0])
        self.assertEqual(second.press(), "panic")
        clock_values[0] = 1.6
        self.assertEqual(second.press(), "panic")
        clock_values[0] = 1.9
        self.assertEqual(second.press(), "exit")

    def test_allow_interrupt_exits_on_first_press(self) -> None:
        controller = InterruptController(allow_interrupt=True)

        self.assertEqual(controller.press(), "exit")

    def test_summary_line_matches_spec(self) -> None:
        self.assertEqual(
            summary_line(7),
            "rmb: убрано 7 пылинок, удалено 0 реальных файлов.",
        )


if __name__ == "__main__":
    unittest.main()
