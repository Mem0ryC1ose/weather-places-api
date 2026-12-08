"""Обмеження частоти запитів для кожного ключа (ковзне вікно 60 секунд).

Для кожного key_id зберігаємо в пам'яті час останніх запитів.
Якщо за останні 60 с їх уже `limit` — новий запит відхиляємо (429).
Зберігання в пам'яті просте і швидке; при перезапуску сервісу лічильники
обнуляються — для курсової це прийнятно (сервіс працює в одному процесі).
"""
import threading
import time
from collections import deque

WINDOW_SECONDS = 60.0

_hits: dict[int, deque] = {}
# Ендпоінти виконуються в кількох потоках, тому доступ до _hits — під замком
_lock = threading.Lock()


def hit(key_id: int, limit: int) -> tuple[bool, int, int]:
    """Зареєструвати запит ключа.

    Повертає (дозволено?, скільки ще лишилось, через скільки секунд повторити).
    """
    now = time.monotonic()  # monotonic не стрибає при зміні системного часу
    with _lock:
        hits = _hits.setdefault(key_id, deque())
        # Викидаємо запити, старші за 60 с — вони вже не рахуються
        while hits and now - hits[0] >= WINDOW_SECONDS:
            hits.popleft()

        if len(hits) >= limit:
            # Найстаріший запит "вийде" з вікна через стільки секунд
            retry_after = int(WINDOW_SECONDS - (now - hits[0])) + 1
            return False, 0, retry_after

        hits.append(now)
        return True, limit - len(hits), 0


def reset() -> None:
    """Очистити всі лічильники (використовується в тестах)."""
    with _lock:
        _hits.clear()
