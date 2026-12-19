"""Сценарии использования приложения, не зависящие от HTTP-фреймворка"""

from sqlalchemy.orm import Session

from app.models.task import Task, now_utc_iso
from app.repositories.task import TaskRepository
from app.schemas.task import TaskCreate, TaskFilters, TaskUpdate
from app.services.exceptions import InvalidDateRangeError, TaskNotFoundError


class TaskService:
    """Бизнес-операции с задачами и проверка ограничений"""
    def __init__(self, session: Session):
        """Связывает бизнес-операции с репозиторием задач и сессией БД"""
        self.session = session
        self.repo = TaskRepository(session)

    def create(self, payload: TaskCreate) -> Task:
        """Создаёт задачу с датами и значениями, проверенными схемой"""
        data = payload.model_dump()
        data["status"] = payload.status.value
        data["priority"] = payload.priority.value
        created_at = now_utc_iso()
        task = self.repo.add(Task(**data, created_at=created_at, updated_at=created_at))
        self.session.commit()
        self.session.refresh(task)
        return task

    def list(self, filters: TaskFilters) -> list[Task]:
        """Проверяет диапазоны дат и запрашивает задачи с фильтрацией"""
        if filters.deadline_from and filters.deadline_to and filters.deadline_from > filters.deadline_to:
            raise InvalidDateRangeError("deadline_from не может быть позже deadline_to")
        if filters.created_from and filters.created_to and filters.created_from > filters.created_to:
            raise InvalidDateRangeError("created_from не может быть позже created_to")
        if filters.overdue and filters.upcoming:
            raise InvalidDateRangeError("Выберите только один фильтр: overdue или upcoming")
        return self.repo.list(filters)

    def get(self, task_id: int) -> Task:
        """Находит задачу или сообщает, что записи с таким ID нет"""
        task = self.repo.get(task_id)
        if task is None:
            raise TaskNotFoundError
        return task

    def update(self, task_id: int, payload: TaskUpdate) -> Task:
        """Изменяет только переданные поля и сохраняет обновлённую запись"""
        task = self.get(task_id)
        updates = payload.model_dump(exclude_unset=True)
        for key, value in updates.items():
            if key in ("status", "priority") and value is not None:
                value = value.value
            setattr(task, key, value)
        self.session.commit()
        self.session.refresh(task)
        return task

    def delete(self, task_id: int) -> None:
        """Удаляет существующую задачу и подтверждает изменение в базе"""
        task = self.get(task_id)
        self.repo.remove(task)
        self.session.commit()
