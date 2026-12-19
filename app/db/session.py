"""Создание движка SQLite и выдача короткоживущих SQLAlchemy Session"""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models import Task  # noqa: F401 — регистрация модели в metadata


def _casefold(value: str | None) -> str | None:
    """Приводит текст к форме для поиска без учёта регистра, включая кириллицу"""
    return value.casefold() if value is not None else None


class Database:
    """Управляет подключениями SQLite и временем жизни сессий"""
    def __init__(self, url: str):
        """Создаёт движок SQLite, подключает поддержку Unicode-поиска и фабрику сессий"""
        if not url.startswith("sqlite:///"):
            raise ValueError("В учебном проекте поддерживаются только sqlite:/// URL")
        self.engine: Engine = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 10},
        )
        # Встроенная LOWER() в SQLite не приводит кириллицу к нижнему регистру
        @event.listens_for(self.engine, "connect")
        def configure_connection(dbapi_connection, connection_record):
            """Добавляет SQL-функцию для сравнения текста и включает внешние ключи"""
            dbapi_connection.create_function("py_casefold", 1, _casefold, deterministic=True)
            dbapi_connection.execute("PRAGMA foreign_keys = ON")

        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)

    def create_tables(self) -> None:
        """Создаёт таблицы и добавляет предмет к базам предыдущих версий"""
        # create_all не добавляет новые поля в уже существующую таблицу
        # Для одной колонки выполняем небольшую совместимую миграцию SQLite
        with self.engine.begin() as connection:
            columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(tasks)")}
            if columns and "subject" not in columns:
                connection.exec_driver_sql("ALTER TABLE tasks ADD COLUMN subject TEXT")
        Base.metadata.create_all(self.engine)
        # Индекс нужен и для ранее созданной таблицы tasks
        with self.engine.begin() as connection:
            connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_tasks_subject ON tasks(subject)")

    def close(self) -> None:
        """Корректно завершает работу движка и освобождает подключения"""
        self.engine.dispose()


def get_session(request: Request) -> Iterator[Session]:
    """Выдаёт отдельную сессию на время обработки HTTP-запроса"""
    with request.app.state.database.session_factory() as session:
        yield session
