"""Только чтение и изменение БД, без HTTP-кодов и логики веб-интерфейса"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.task import Task
from app.schemas.task import TaskFilters


def _escape_like(term: str) -> str:
    """Экранирует символы SQL LIKE, чтобы искать их как обычный текст"""
    # %, _ и обратная косая черта не должны менять условия поиска
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _day_upper_bound(iso_day: str) -> str:
    """Формирует строковую верхнюю границу для выбранного дня"""
    # Значение охватывает всё время внутри дня, включая прежний формат даты
    # Не прибавляем следующий день, чтобы не получить ошибку для 9999-12-31
    return iso_day + "\uffff"


class TaskRepository:
    """Слой запросов к базе данных без HTTP-логики"""
    def __init__(self, session: Session):
        """Сохраняет сессию SQLAlchemy для запросов к таблице задач"""
        self.session = session

    def add(self, task: Task) -> Task:
        """Добавляет новую задачу в сессию и получает её идентификатор"""
        self.session.add(task)
        self.session.flush()  # id доступен ещё до commit
        return task

    def get(self, task_id: int) -> Task | None:
        """Находит задачу по её внутреннему идентификатору"""
        return self.session.get(Task, task_id)

    def list(self, filters: TaskFilters) -> list[Task]:
        """Собирает SQL-запрос из переданных фильтров и возвращает найденные задачи"""
        query = select(Task)

        if filters.title is not None:
            term = _escape_like(filters.title.casefold())
            query = query.where(func.py_casefold(Task.title).like(f"%{term}%", escape="\\"))
        if filters.subject is not None:
            term = _escape_like(filters.subject.casefold())
            query = query.where(func.py_casefold(Task.subject).like(f"%{term}%", escape="\\"))
        if filters.deadline is not None:
            query = query.where(Task.deadline == filters.deadline)
        if filters.deadline_from is not None:
            query = query.where(Task.deadline >= filters.deadline_from)
        if filters.deadline_to is not None:
            query = query.where(Task.deadline <= filters.deadline_to)

        # Временные метки храним в UTC с префиксом YYYY-MM-DD
        # Строковые границы обходят SQLite DATE(created_at) и применимы к legacy TEXT
        if filters.created_date is not None:
            query = query.where(Task.created_at >= filters.created_date.isoformat())
            query = query.where(Task.created_at < _day_upper_bound(filters.created_date.isoformat()))
        if filters.created_from is not None:
            query = query.where(Task.created_at >= filters.created_from.isoformat())
        if filters.created_to is not None:
            query = query.where(Task.created_at < _day_upper_bound(filters.created_to.isoformat()))
        if filters.status is not None:
            query = query.where(Task.status == filters.status.value)
        if filters.priority is not None:
            query = query.where(Task.priority == filters.priority.value)
        if filters.overdue:
            # Дедлайн прошёл, а задача ещё не выполнена. Сравнение по дате
            # локального компьютера, так как приложение предназначено для localhost
            query = query.where(Task.deadline.is_not(None))
            query = query.where(Task.deadline < date.today())
            query = query.where(Task.status != "completed")

        if filters.upcoming:
            # Семь календарных дней включая сегодня, без выполненных задач
            today = date.today()
            query = query.where(Task.deadline >= today)
            query = query.where(Task.deadline <= today + timedelta(days=6))
            query = query.where(Task.status != "completed")

        query = query.order_by(Task.created_at.desc(), Task.id.desc())
        if filters.offset:
            query = query.offset(filters.offset)
        if filters.limit is not None:
            query = query.limit(filters.limit)
        return list(self.session.scalars(query).all())

    def list_all(self, limit: int | None = None) -> list[Task]:
        """Получает все задачи для резервной копии без ограничений поиска"""
        return list(self.session.scalars(select(Task).order_by(Task.id).limit(limit)).all())

    def replace_all(self, tasks: list[Task]) -> None:
        """Удаляет старые и добавляет восстановленные задачи в текущей транзакции"""
        self.session.execute(delete(Task))
        self.session.add_all(tasks)

    def remove(self, task: Task) -> None:
        """Помечает задачу для удаления при следующем сохранении транзакции"""
        self.session.delete(task)
