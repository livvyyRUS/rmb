"""ASCII-спрайты робота и кота, состояния и ANSI-цвета."""

from __future__ import annotations

from enum import Enum

ROBOT_WIDTH = 15
ROBOT_HEIGHT = 5
CAT_WIDTH = 9
CAT_HEIGHT = 5

DEFAULT_SPRITE_KIND = "robot"
CAT_SPRITE_KIND = "cat"
EYE_TOKEN = "[o_o]"
BONK_TEXT = "*bonk*"

ROBOT_LINES: tuple[str, ...] = (
    "  .---------.  ",
    " /           \\ ",
    "|    [o_o]    |",
    " \\   =(=)=   / ",
    "  '---------'  ",
)

CAT_LINES: tuple[str, ...] = (
    " /\\_/\\   ",
    "( [o_o] )",
    "  > ^ <  ",
    " /=====\\ ",
    " \\_____/ ",
)

PANIC_EYES: tuple[str, ...] = ("[O_O]", "[>_<]")


class RobotState(str, Enum):
    """Визуальное состояние робота."""

    NORMAL = "normal"
    BUMP = "bump"
    PANIC = "panic"


STATE_COLORS: dict[RobotState, str] = {
    RobotState.NORMAL: "\033[32m",
    RobotState.BUMP: "\033[33m",
    RobotState.PANIC: "\033[31m",
}

DUST_COLOR = "\033[90m"
SPARK_COLOR = "\033[33m"
BUBBLE_COLOR = "\033[1;36m"


def sprite_height(kind: str) -> int:
    """Высота указанного спрайта в строках терминала."""
    return CAT_HEIGHT if kind == CAT_SPRITE_KIND else ROBOT_HEIGHT


def get_sprite_lines(kind: str, state: RobotState, panic_frame: int = 0) -> tuple[str, ...]:
    """Возвращает строки спрайта для состояния и кадра паники."""
    source = CAT_LINES if kind == CAT_SPRITE_KIND else ROBOT_LINES
    eye = EYE_TOKEN
    if state is RobotState.PANIC:
        eye = PANIC_EYES[panic_frame % len(PANIC_EYES)]
    return tuple(line.replace(EYE_TOKEN, eye) for line in source)


def state_color(state: RobotState) -> str:
    """ANSI-цвет индикатора для состояния робота."""
    return STATE_COLORS[state]


def sprite_width(kind: str) -> int:
    """Ширина спрайта для указанного типа персонажа."""
    return CAT_WIDTH if kind == CAT_SPRITE_KIND else ROBOT_WIDTH
