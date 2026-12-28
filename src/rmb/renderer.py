"""ANSI-рендеринг кадров и изоляция экрана терминала."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import Iterator, TextIO

from .engine import Frame
from .sprites import BUBBLE_COLOR, DUST_COLOR, SPARK_COLOR, state_color

RESET = "\033[0m"
HOME = "\033[H"
ENTER_SEQUENCE = "\033[?1049h\033[?25l\033[2J\033[H"
EXIT_SEQUENCE = "\033[0m\033[?25h\033[?1049l"


def _put_char(
    chars: list[list[str]],
    styles: list[list[str | None]],
    x: int,
    y: int,
    char: str,
    style: str | None,
) -> None:
    if 0 <= y < len(chars) and 0 <= x < len(chars[y]):
        chars[y][x] = char
        styles[y][x] = style


def _put_text(
    chars: list[list[str]],
    styles: list[list[str | None]],
    x: int,
    y: int,
    text: str,
    style: str | None,
) -> None:
    for offset, char in enumerate(text):
        _put_char(chars, styles, x + offset, y, char, style)


def _render_row(row_chars: list[str], row_styles: list[str | None]) -> str:
    parts: list[str] = []
    active: str | None = None
    for char, style in zip(row_chars, row_styles):
        if style != active:
            if active is not None:
                parts.append(RESET)
            if style is not None:
                parts.append(style)
            active = style
        parts.append(char)
    if active is not None:
        parts.append(RESET)
    return "".join(parts)


def render_frame(frame: Frame) -> str:
    """Собирает один кадр в единую строку без обращения к stdout."""
    cols = max(1, frame.cols)
    rows = max(1, frame.rows)
    chars: list[list[str]] = [[" " for _ in range(cols)] for _ in range(rows)]
    styles: list[list[str | None]] = [[None for _ in range(cols)] for _ in range(rows)]

    for particle in frame.dust:
        _put_char(chars, styles, particle.x, particle.y, particle.symbol, DUST_COLOR)

    for spark in frame.sparks:
        _put_char(chars, styles, spark.x, spark.y, spark.symbol, SPARK_COLOR)

    robot_x = int(round(frame.x))
    robot_y = int(round(frame.y))
    robot_style = state_color(frame.state)
    for row_offset, line in enumerate(frame.sprite_lines):
        for col_offset, char in enumerate(line):
            if char != " ":
                _put_char(
                    chars,
                    styles,
                    robot_x + col_offset,
                    robot_y + row_offset,
                    char,
                    robot_style,
                )

    if frame.bonk is not None:
        sprite_width = len(frame.sprite_lines[0]) if frame.sprite_lines else 0
        bonk_x = robot_x + sprite_width
        bonk_x = max(0, min(bonk_x, cols - len(frame.bonk)))
        _put_text(chars, styles, bonk_x, robot_y, frame.bonk, robot_style)

    if frame.bubble is not None:
        text = frame.bubble.text[:cols]
        bubble_x = max(0, min(frame.bubble.x, cols - len(text)))
        _put_text(chars, styles, bubble_x, frame.bubble.y, text, BUBBLE_COLOR)

    parts: list[str] = [HOME]
    for row_index in range(rows):
        parts.append(f"\033[{row_index + 1};1H")
        parts.append(_render_row(chars[row_index], styles[row_index]))
    return "".join(parts)


def write_frame(frame: Frame, out: TextIO | None = None) -> None:
    """Отправляет готовый кадр одним вызовом write + flush."""
    stream = sys.stdout if out is None else out
    stream.write(render_frame(frame))
    stream.flush()


@contextmanager
def terminal_session(out: TextIO | None = None) -> Iterator[TextIO]:
    """Переключает терминал в alternate screen и гарантирует восстановление."""
    stream = sys.stdout if out is None else out
    stream.write(ENTER_SEQUENCE)
    stream.flush()
    try:
        yield stream
    finally:
        try:
            stream.write(EXIT_SEQUENCE)
            stream.flush()
        except Exception:
            pass
