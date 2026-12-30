"""Игровой цикл, физика робота, сбор пыли и таймеры реплик."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .quotes import PANIC_QUOTE, pick_quote
from .sprites import (
    BONK_TEXT,
    CAT_SPRITE_KIND,
    DEFAULT_SPRITE_KIND,
    RobotState,
    get_sprite_lines,
    sprite_height,
    sprite_width,
)


@dataclass(frozen=True)
class Dust:
    """Одна частица текстовой пыли."""

    x: int
    y: int
    symbol: str


@dataclass(frozen=True)
class Spark:
    """Короткоживущая искра."""

    x: int
    y: int
    symbol: str
    life: float


@dataclass(frozen=True)
class Bubble:
    """Реплика над роботом."""

    x: int
    y: int
    text: str


@dataclass(frozen=True)
class Frame:
    """Неизменяемый снимок состояния для Renderer."""

    cols: int
    rows: int
    x: float
    y: float
    sprite_kind: str
    sprite_lines: tuple[str, ...]
    state: RobotState
    dust: tuple[Dust, ...]
    sparks: tuple[Spark, ...]
    bubble: Bubble | None
    bonk: str | None
    finished: bool
    collected: int


class RoombaEngine:
    """Симуляция уборки без вывода в stdout."""

    MIN_COLS = 40
    MIN_ROWS = 12

    BASE_SPEED_X = 18.0
    BASE_SPEED_Y = 9.0
    TURBO_FACTOR = 2.0
    PANIC_FACTOR = 1.8

    BUMP_DURATION = 0.35
    RETURN_DURATION = 0.8
    BUBBLE_INTERVAL = 2.5
    BUBBLE_DURATION = 1.5
    FRAME_EYE_INTERVAL = 0.12

    SPARK_INTERVAL_NORMAL = 0.5
    SPARK_INTERVAL_TURBO = 0.12
    SPARK_LIFETIME = 0.22
    MAX_MOVE_STEP = 0.5

    TOP_RESERVED_ROWS = 1
    DUST_SYMBOLS: tuple[str, ...] = (".", ",", "*", "~", "@")

    def __init__(
        self,
        cols: int,
        rows: int,
        duration: float = 6.0,
        *,
        turbo: bool = False,
        panic: bool = False,
        quiet: bool = False,
        force_cat: bool | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.cols = max(1, int(cols))
        self.rows = max(1, int(rows))
        self.duration = max(0.0, float(duration))
        self.turbo = bool(turbo)
        self.quiet = bool(quiet)

        self._rng = rng if rng is not None else random.Random()
        if force_cat is None:
            self.is_cat = self._rng.random() < 0.05
        else:
            self.is_cat = bool(force_cat)

        self.sprite_kind = CAT_SPRITE_KIND if self.is_cat else DEFAULT_SPRITE_KIND
        self.sprite_width = sprite_width(self.sprite_kind)
        self.sprite_height = sprite_height(self.sprite_kind)

        self.x = 0.0
        self._recompute_bounds()
        self.y = self._rng.uniform(self._y_min, self._max_y)

        self.dir_x = 1.0
        self.dir_y = -1.0 if self._rng.random() < 0.5 else 1.0
        if self.y <= self._y_min + 0.01 and self.dir_y < 0:
            self.dir_y = 1.0
        elif self.y >= self._max_y - 0.01 and self.dir_y > 0:
            self.dir_y = -1.0

        self._elapsed = 0.0
        self._collected = 0
        self._bump_timer = 0.0
        self._panic = False
        self._finished = False

        self._bubble_text: str | None = None
        self._bubble_until = 0.0
        self._next_bubble_at = self.BUBBLE_INTERVAL
        self._last_quote: str | None = None

        self._returning = False
        self._return_elapsed = 0.0
        self._return_start_x = 0.0

        self._sparks: list[Spark] = []
        self._spark_emission = self.SPARK_INTERVAL_NORMAL

        self._dust: list[Dust] = []
        self._spawn_dust()

        if panic:
            self.trigger_panic()

    @property
    def max_x(self) -> int:
        """Максимальный допустимый X левого верхнего угла спрайта."""
        return self._max_x

    @property
    def max_y(self) -> int:
        """Максимальный допустимый Y левого верхнего угла спрайта."""
        return self._max_y

    @property
    def y_min(self) -> int:
        """Верхняя граница игрового поля (верхняя строка зарезервирована)."""
        return self._y_min

    @property
    def dust(self) -> tuple[Dust, ...]:
        """Текущие частицы пыли."""
        return tuple(self._dust)

    @property
    def collected(self) -> int:
        """Количество собранной пыли."""
        return self._collected

    @property
    def state(self) -> RobotState:
        """Текущее визуальное состояние робота."""
        if self._panic:
            return RobotState.PANIC
        if self._bump_timer > 0.0:
            return RobotState.BUMP
        return RobotState.NORMAL

    @property
    def finished(self) -> bool:
        """Завершился ли сеанс уборки."""
        return self._finished

    @property
    def is_finished(self) -> bool:
        """Псевдоним ``finished`` для удобства тестов."""
        return self._finished

    @property
    def returning(self) -> bool:
        """Идёт ли выезд к левому краю после сбора всей пыли."""
        return self._returning

    @property
    def bubble_text(self) -> str | None:
        """Текущая реплика без координат."""
        return self._bubble_text

    def trigger_panic(self) -> None:
        """Переводит робота в PANIC и показывает стартовую реплику."""
        first = not self._panic
        self._panic = True
        if first and not self.quiet:
            self._show_quote(PANIC_QUOTE)

    def resize(self, cols: int, rows: int) -> None:
        """Меняет размер поля и зажимает координаты робота."""
        self.cols = max(1, int(cols))
        self.rows = max(1, int(rows))
        self._recompute_bounds()
        self._clamp_position()

    def frame(self) -> Frame:
        """Собирает текущий неизменяемый кадр."""
        state = self.state
        panic_frame = int(self._elapsed / self.FRAME_EYE_INTERVAL)
        lines = get_sprite_lines(self.sprite_kind, state, panic_frame)

        bubble: Bubble | None = None
        if self._bubble_text is not None:
            text = self._bubble_text
            bubble_x = int(round(self.x + self.sprite_width / 2 - len(text) / 2))
            bubble_x = max(0, min(bubble_x, self.cols - len(text)))
            bubble_y = max(0, int(round(self.y)) - 1)
            bubble = Bubble(bubble_x, bubble_y, text)

        bonk = BONK_TEXT if state is RobotState.BUMP else None
        return Frame(
            cols=self.cols,
            rows=self.rows,
            x=self.x,
            y=self.y,
            sprite_kind=self.sprite_kind,
            sprite_lines=lines,
            state=state,
            dust=tuple(self._dust),
            sparks=tuple(self._sparks),
            bubble=bubble,
            bonk=bonk,
            finished=self._finished,
            collected=self._collected,
        )

    def tick(self, dt: float) -> Frame:
        """Продвигает симуляцию на ``dt`` секунд и возвращает кадр."""
        dt = max(0.0, float(dt))
        if self._finished:
            return self.frame()

        self._elapsed += dt
        if self._bump_timer > 0.0:
            self._bump_timer = max(0.0, self._bump_timer - dt)

        if self._returning:
            self._update_returning(dt)
        else:
            self._move(dt)
            self._collect_dust()

        self._update_sparks(dt)
        self._update_bubble()

        if not self._finished and self._elapsed >= self.duration:
            self._finished = True
        return self.frame()

    def _recompute_bounds(self) -> None:
        self._max_x = max(0, self.cols - self.sprite_width)
        if self.rows > self.sprite_height + 1:
            self._y_min = self.TOP_RESERVED_ROWS
        else:
            self._y_min = 0
        self._max_y = max(self._y_min, self.rows - self.sprite_height)

    def _clamp_position(self) -> None:
        self.x = min(max(self.x, 0.0), float(self._max_x))
        self.y = min(max(self.y, float(self._y_min)), float(self._max_y))

    def _spawn_dust(self) -> None:
        available = [
            (x, y)
            for y in range(self._y_min, self.rows)
            for x in range(self.cols)
        ]
        if not available:
            return

        initial_x0 = 0
        initial_x1 = min(self.sprite_width, self.cols)
        initial_y0 = int(self.y)
        initial_y1 = min(self.rows, initial_y0 + self.sprite_height)
        occupied = {
            (x, y)
            for y in range(max(0, initial_y0), max(initial_y0 + 1, initial_y1))
            for x in range(initial_x0, initial_x1)
        }
        reachable = [cell for cell in available if cell not in occupied]
        if len(reachable) < min(15, len(available)):
            reachable = available

        count = min(self._rng.randint(30, 50), len(reachable))
        chosen = self._rng.sample(reachable, count)
        self._dust = [
            Dust(x=x, y=y, symbol=self._rng.choice(self.DUST_SYMBOLS))
            for x, y in chosen
        ]

    def _speeds(self) -> tuple[float, float]:
        factor = self.TURBO_FACTOR if self.turbo else 1.0
        if self._panic:
            factor *= self.PANIC_FACTOR
        return self.BASE_SPEED_X * factor, self.BASE_SPEED_Y * factor

    def _move(self, dt: float) -> None:
        if dt <= 0.0:
            return
        speed_x, speed_y = self._speeds()
        max_speed = max(speed_x, speed_y, 1e-9)
        max_step = self.MAX_MOVE_STEP / max_speed
        remaining = dt

        while remaining > 0.0 and not self._returning:
            step = min(remaining, max_step)
            self.x += self.dir_x * speed_x * step
            self.y += self.dir_y * speed_y * step
            self._clamp_and_reflect()
            self._collect_dust()
            remaining -= step

    def _clamp_and_reflect(self) -> None:
        hit = False

        if self.x < 0.0:
            self.x = 0.0
            self.dir_x = abs(self.dir_x)
            hit = True
        elif self.x > self._max_x:
            self.x = float(self._max_x)
            self.dir_x = -abs(self.dir_x)
            hit = True

        if self.y < self._y_min:
            self.y = float(self._y_min)
            self.dir_y = abs(self.dir_y)
            hit = True
        elif self.y > self._max_y:
            self.y = float(self._max_y)
            self.dir_y = -abs(self.dir_y)
            hit = True

        if hit:
            self._bump_timer = self.BUMP_DURATION
            self._perturb_direction()

    def _perturb_direction(self) -> None:
        angle = self._rng.uniform(-0.25, 0.25)
        cosine = math.cos(angle)
        sine = math.sin(angle)
        new_x = self.dir_x * cosine - self.dir_y * sine
        new_y = self.dir_x * sine + self.dir_y * cosine
        length = math.hypot(new_x, new_y)
        if length < 1e-9:
            new_x, new_y = self.dir_x, self.dir_y
            length = math.hypot(new_x, new_y)
        new_x /= length
        new_y /= length

        if self.x <= 0.0 and new_x < 0.0:
            new_x = abs(new_x)
        elif self.x >= self._max_x and new_x > 0.0:
            new_x = -abs(new_x)

        if self.y <= self._y_min and new_y < 0.0:
            new_y = abs(new_y)
        elif self.y >= self._max_y and new_y > 0.0:
            new_y = -abs(new_y)

        self.dir_x = new_x
        self.dir_y = new_y

    def _collect_dust(self) -> None:
        if self._returning or not self._dust:
            return

        x0 = self.x
        x1 = self.x + self.sprite_width
        y0 = self.y
        y1 = self.y + self.sprite_height
        kept: list[Dust] = []
        for particle in self._dust:
            if x0 <= particle.x < x1 and y0 <= particle.y < y1:
                self._collected += 1
                self._sparks.append(
                    Spark(
                        x=particle.x,
                        y=particle.y,
                        symbol="*",
                        life=self.SPARK_LIFETIME,
                    )
                )
            else:
                kept.append(particle)
        self._dust = kept

        if not self._dust:
            self._start_returning()

    def _start_returning(self) -> None:
        if self._returning:
            return
        self._returning = True
        self._return_elapsed = 0.0
        self._return_start_x = self.x

    def _update_returning(self, dt: float) -> None:
        self._return_elapsed += dt
        progress = min(1.0, self._return_elapsed / self.RETURN_DURATION)
        self.x = self._return_start_x * (1.0 - progress)
        if progress >= 1.0:
            self.x = 0.0
            self._finished = True

    def _update_sparks(self, dt: float) -> None:
        updated: list[Spark] = []
        for spark in self._sparks:
            life = spark.life - dt
            if life > 0.0:
                updated.append(
                    Spark(x=spark.x, y=spark.y, symbol=spark.symbol, life=life)
                )
        self._sparks = updated

        if self._returning or self._finished:
            return

        self._spark_emission -= dt
        if self._spark_emission > 0.0:
            return

        interval = self.SPARK_INTERVAL_TURBO if self.turbo else self.SPARK_INTERVAL_NORMAL
        if self._panic:
            interval = min(interval, 0.15)
        self._spark_emission = interval

        spark_x = self.x - self.dir_x * self.sprite_width
        spark_y = self.y + self.sprite_height / 2
        symbol = self._rng.choice(("'", "`", ".", "*"))
        self._sparks.append(
            Spark(
                x=int(round(spark_x)),
                y=int(round(spark_y)),
                symbol=symbol,
                life=self.SPARK_LIFETIME,
            )
        )

    def _update_bubble(self) -> None:
        if self.quiet:
            self._bubble_text = None
            return

        if self._bubble_text is not None and self._elapsed >= self._bubble_until:
            self._bubble_text = None

        if self._bubble_text is None and self._elapsed >= self._next_bubble_at:
            self._show_quote(pick_quote(self._rng, exclude=self._last_quote))

    def _show_quote(self, text: str) -> None:
        if self.quiet:
            return
        self._bubble_text = text
        self._last_quote = text
        self._bubble_until = self._elapsed + self.BUBBLE_DURATION
        self._next_bubble_at = max(
            self._next_bubble_at,
            self._elapsed + self.BUBBLE_INTERVAL,
        )
