"""Банк реплик робота."""

from __future__ import annotations

import random
from typing import Sequence

PANIC_QUOTE = "Я на такое не подписывался!"

QUOTES: tuple[str, ...] = (
    "Вжух, и нет кэша",
    "Опять node_modules...",
    "Осторожно, порожек!",
    "Не засосать бы прод...",
)


def pick_quote(rng: random.Random, exclude: str | None = None) -> str:
    """Выбирает случайную реплику, избегая немедленного повтора."""
    choices: Sequence[str] = [quote for quote in QUOTES if quote != exclude]
    if not choices:
        choices = QUOTES
    return rng.choice(list(choices))
