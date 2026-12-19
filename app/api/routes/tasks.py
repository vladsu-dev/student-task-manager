"""HTTP-маршруты задач. SQL и бизнес-правила находятся в других слоях"""

import csv
from datetime import date
from io import StringIO
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.schemas.task import (
    MAX_OFFSET, MAX_TASK_ID, TaskCreate, TaskFilters, TaskOut, TaskPriority, TaskStatus, TaskUpdate,
)
from app.services.task import TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])
DbSession = Annotated[Session, Depends(get_session)]
TaskId = Annotated[int, Path(ge=1, le=MAX_TASK_ID, description="Технический идентификатор задачи")]


def query_filters(
    title: str | None = Query(default=None, max_length=200, description="Подстрока названия"),
    subject: str | None = Query(default=None, max_length=120, description="Подстрока учебной дисциплины"),
    limit: int | None = Query(default=None, ge=1, le=500, description="Число записей (необязательно)"),
    offset: int = Query(default=0, ge=0, le=MAX_OFFSET, description="Пропустить первые N записей"),
    deadline: date | None = Query(default=None, description="Точный дедлайн"),
    deadline_from: date | None = Query(default=None, description="Дедлайн от"),
    deadline_to: date | None = Query(default=None, description="Дедлайн до, включительно"),
    created_date: date | None = Query(default=None, description="Дата создания в UTC"),
    created_from: date | None = Query(default=None, description="Создано с даты в UTC"),
    created_to: date | None = Query(default=None, description="Создано до даты в UTC, включительно"),
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    overdue: bool = Query(default=False, description="Только просроченные и не завершённые задачи"),
    upcoming: bool = Query(default=False, description="Невыполненные задачи на ближайшие 7 дней"),
) -> TaskFilters:
    """Преобразует параметры URL в единую модель фильтров"""
    return TaskFilters(
        title=title,
        subject=subject,
        limit=limit,
        offset=offset,
        deadline=deadline,
        deadline_from=deadline_from,
        deadline_to=deadline_to,
        created_date=created_date,
        created_from=created_from,
        created_to=created_to,
        status=status_filter,
        priority=priority,
        overdue=overdue,
        upcoming=upcoming,
    )


Filters = Annotated[TaskFilters, Depends(query_filters)]


def safe_csv_text(value: str | None) -> str:
    """Защищает экспортируемый текст от выполнения формул в таблицах"""
    result = value or ""
    if result.lstrip().startswith(("=", "+", "-", "@")) or result.startswith(("\t", "\r", "\n")):
        return "'" + result
    return result


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, session: DbSession, response: Response):
    """Создаёт задачу и возвращает HTTP 201 с адресом ресурса"""
    task = TaskService(session).create(payload)
    response.headers["Location"] = f"/tasks/{task.id}"
    return task


@router.get("", response_model=list[TaskOut])
def list_tasks(session: DbSession, filters: Filters):
    """Отдаёт список задач по переданным условиям поиска"""
    return TaskService(session).list(filters)


@router.get("/export.csv", response_class=Response, summary="Скачать задачи в CSV")
def export_tasks(session: DbSession, filters: Filters) -> Response:
    """Выгружает найденные задачи в CSV с поддержкой кириллицы"""
    tasks = TaskService(session).list(filters)
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(["ID", "Название", "Описание", "Срок", "Статус", "Приоритет", "Создано (UTC)", "Изменено (UTC)", "Дисциплина"])
    for task in tasks:
        writer.writerow([
            task.id,
            safe_csv_text(task.title),
            safe_csv_text(task.description),
            task.deadline.isoformat() if task.deadline else "",
            task.status,
            task.priority,
            task.created_at,
            task.updated_at,
            safe_csv_text(task.subject),
        ])
    # BOM помогает Excel корректно прочитать кириллицу в UTF-8
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="student_tasks.csv"', "Cache-Control": "no-store"},
    )


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: TaskId, session: DbSession):
    """Возвращает задачу по её внутреннему идентификатору"""
    return TaskService(session).get(task_id)


@router.patch("/{task_id}", response_model=TaskOut)
def patch_task(task_id: TaskId, payload: TaskUpdate, session: DbSession):
    """Частично обновляет поля выбранной задачи"""
    return TaskService(session).update(task_id, payload)


@router.put("/{task_id}", response_model=TaskOut, deprecated=True)
def put_task_legacy(task_id: TaskId, payload: TaskUpdate, session: DbSession):
    """Сохраняет старый маршрут PUT для совместимости первой версии"""
    return TaskService(session).update(task_id, payload)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: TaskId, session: DbSession):
    """Удаляет задачу и возвращает HTTP 204 без тела ответа"""
    TaskService(session).delete(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
