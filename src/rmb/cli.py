"""CLI: парсинг флагов, проверки окружения и главный игровой цикл."""

from __future__ import annotations

import argparse
import math
import signal
import shutil
import sys
import time
from dataclasses import dataclass
from typing import Callable, Sequence

from . import __version__
from .engine import RoombaEngine
from .renderer import terminal_session, write_frame

FRAME_INTERVAL = 1.0 / 25.0
MAX_FRAME_DT = 0.1
NON_TTY_MESSAGE = "[rmb] Пылесос выехал, но тут темно (не TTY)."
TOO_SMALL_MESSAGE = "rmb: слишком тесно для уборки (нужно минимум 40x12)"

PANIC_TOKENS: frozenset[str] = frozenset(
    {"-rf", "-fr", "/", "--no-preserve-root"}
)


@dataclass(frozen=True)
class CliConfig:
    """Разобранные параметры запуска."""

    duration: float
    turbo: bool
    quiet: bool
    allow_interrupt: bool
    panic: bool
    cat: bool
    unknown: tuple[str, ...]


def _duration_value(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"некорректная длительность: {value!r}"
        ) from exc
    if not math.isfinite(parsed) or parsed < 0.0:
        raise argparse.ArgumentTypeError(
            "длительность должна быть конечным неотрицательным числом"
        )
    return parsed


def build_parser() -> argparse.ArgumentParser:
    """Создаёт парсер собственных флагов."""
    parser = argparse.ArgumentParser(
        prog="rmb",
        description="Терминальный пылесос-пародия на rm (ничего не удаляет).",
        allow_abbrev=False,
    )
    parser.add_argument(
        "-d",
        "--duration",
        type=_duration_value,
        default=6.0,
        metavar="SECONDS",
        help="длительность анимации в секундах (по умолчанию: 6.0)",
    )
    parser.add_argument(
        "-t",
        "--turbo",
        action="store_true",
        help="турбо-уборка: скорость ×2 и чаще искры",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="отключить реплики и звуковой сигнал",
    )
    parser.add_argument(
        "--allow-interrupt",
        action="store_true",
        help="разрешить выход по первому Ctrl+C",
    )
    parser.add_argument(
        "--cat",
        action="store_true",
        help="гарантированно показать пасхалку «кот на пылесосе»",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"rmb {__version__}",
        help="вывести версию и выйти",
    )
    return parser


def has_panic_trigger(argv: Sequence[str]) -> bool:
    """Определяет опасные аргументы по исходному argv."""
    for token in argv:
        if token in PANIC_TOKENS or "prod" in token.lower():
            return True
    return False


def parse_config(argv: Sequence[str] | None = None) -> CliConfig:
    """Разбирает аргументы, не останавливаясь на неизвестных флагах."""
    raw = list(sys.argv[1:] if argv is None else argv)
    args, unknown = build_parser().parse_known_args(raw)
    return CliConfig(
        duration=args.duration,
        turbo=args.turbo,
        quiet=args.quiet,
        allow_interrupt=args.allow_interrupt,
        panic=has_panic_trigger(raw),
        cat=args.cat,
        unknown=tuple(unknown),
    )


class InterruptController:
    """Логика первого и второго Ctrl+C."""

    def __init__(
        self,
        allow_interrupt: bool = False,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.allow_interrupt = allow_interrupt
        self._clock = clock if clock is not None else time.monotonic
        self._last_press: float | None = None

    def press(self) -> str:
        """Возвращает ``panic`` или ``exit`` для очередного нажатия."""
        now = self._clock()
        if self.allow_interrupt:
            return "exit"
        if self._last_press is not None and now - self._last_press <= 0.5:
            return "exit"
        self._last_press = now
        return "panic"


def summary_line(collected: int) -> str:
    """Итоговая строка сеанса уборки."""
    return f"rmb: убрано {collected} пылинок, удалено 0 реальных файлов."


def _install_signal_handler(
    name: str,
    handler: object,
    old_handlers: dict[int, object],
) -> None:
    if not hasattr(signal, name):
        return
    signal_number = getattr(signal, name)
    try:
        old_handlers[signal_number] = signal.signal(signal_number, handler)  # type: ignore[arg-type]
    except (ValueError, OSError, RuntimeError, AttributeError, TypeError):
        pass


def _restore_signal_handlers(old_handlers: dict[int, object]) -> None:
    for signal_number, old_handler in old_handlers.items():
        try:
            signal.signal(signal_number, old_handler)  # type: ignore[arg-type]
        except (ValueError, OSError, RuntimeError, AttributeError, TypeError):
            pass


def run_animation(config: CliConfig) -> int:
    """Запускает анимацию в отдельном экране и печатает итог."""
    size = shutil.get_terminal_size(fallback=(80, 24))
    cols, rows = size.columns, size.lines
    if cols < RoombaEngine.MIN_COLS or rows < RoombaEngine.MIN_ROWS:
        print(TOO_SMALL_MESSAGE)
        return 0

    engine = RoombaEngine(
        cols,
        rows,
        duration=config.duration,
        turbo=config.turbo,
        panic=config.panic,
        quiet=config.quiet,
        force_cat=config.cat,
    )
    controller = InterruptController(allow_interrupt=config.allow_interrupt)

    old_handlers: dict[int, object] = {}
    resize_pending = False
    panic_pending = False
    bell_pending = False

    def on_sigwinch(signum: int, frame: object) -> None:
        del signum, frame
        nonlocal resize_pending
        resize_pending = True

    def on_sigint(signum: int, frame: object) -> None:
        del signum, frame
        nonlocal panic_pending, bell_pending
        if controller.press() == "exit":
            raise KeyboardInterrupt
        panic_pending = True
        bell_pending = True

    _install_signal_handler("SIGWINCH", on_sigwinch, old_handlers)
    _install_signal_handler("SIGINT", on_sigint, old_handlers)

    try:
        with terminal_session():
            last_time = time.monotonic()
            next_frame = last_time

            while not engine.finished:
                now = time.monotonic()

                if resize_pending:
                    resize_pending = False
                    new_size = shutil.get_terminal_size(fallback=(80, 24))
                    engine.resize(new_size.columns, new_size.lines)

                if panic_pending:
                    panic_pending = False
                    engine.trigger_panic()

                if bell_pending:
                    bell_pending = False
                    if not config.quiet:
                        sys.stdout.write("\a")
                        sys.stdout.flush()

                dt = max(0.0, now - last_time)
                last_time = now
                if dt > MAX_FRAME_DT:
                    dt = MAX_FRAME_DT

                frame = engine.tick(dt)
                write_frame(frame, sys.stdout)

                next_frame += FRAME_INTERVAL
                delay = next_frame - time.monotonic()
                if delay > 0.0:
                    time.sleep(delay)
                else:
                    next_frame = time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        _restore_signal_handlers(old_handlers)

    print(summary_line(engine.collected))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Точка входа для console-script и ``python -m rmb``."""
    config = parse_config(argv)

    if not sys.stdout.isatty():
        sys.stdout.write(NON_TTY_MESSAGE + "\n")
        return 0

    return run_animation(config)


if __name__ == "__main__":
    raise SystemExit(main())
