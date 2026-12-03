"""Версія застосунку: статична (APP_VERSION) + git-хеш, визначений автоматично."""
import os
import subprocess
from functools import lru_cache
from pathlib import Path

from app.config import settings

# Корінь репозиторію (папка над app/) — тут виконуємо git-команди
PROJECT_DIR = Path(__file__).resolve().parent.parent


def _git(*args: str) -> str | None:
    """Виконати git-команду і повернути її вивід або None, якщо не вдалось."""
    try:
        result = subprocess.run(
            ["git", *args], cwd=PROJECT_DIR, capture_output=True, text=True, timeout=2
        )
    except (OSError, subprocess.SubprocessError):
        return None  # git не встановлено або завис
    if result.returncode != 0:
        return None  # не git-репозиторій або інша помилка
    return result.stdout.strip() or None


@lru_cache  # рахуємо один раз: код не змінюється, поки сервіс працює
def get_version_info() -> dict:
    # 1) env GIT_COMMIT — його записує deploy.sh (сервіс працює від іншого
    #    користувача, і git може відмовитись читати чужий репозиторій);
    # 2) інакше питаємо git напряму; 3) інакше "unknown".
    commit = os.getenv("GIT_COMMIT") or _git("rev-parse", "--short", "HEAD") or "unknown"
    branch = os.getenv("GIT_BRANCH") or _git("rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    return {
        "version": settings.app_version,
        "git_commit": commit,
        "git_branch": branch,
    }
