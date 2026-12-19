"""Минимальная конфигурация без сторонних библиотек настроек"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = f"sqlite:///{PROJECT_ROOT / 'tasks.db'}"


def database_url() -> str:
    """Берёт адрес БД из окружения или использует локальный tasks.db"""
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
