"""Pydantic-контракты HTTP API: входящие данные и ответы"""

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# Браузер должен различать соседние ID после разбора JSON
MAX_TASK_ID = 2**53 - 1
MAX_OFFSET = 2**63 - 1


class TaskStatus(str, Enum):
    """Допустимые состояния учебной задачи"""
    todo = "todo"
    in_progress = "in_progress"
    completed = "completed"


class TaskPriority(str, Enum):
    """Уровни важности учебной задачи"""
    low = "low"
    medium = "medium"
    high = "high"


class TaskBase(BaseModel):
    """Общие поля и правила проверки учебной задачи"""
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    subject: str | None = Field(default=None, max_length=120)
    deadline: date | None = None
    status: TaskStatus = TaskStatus.todo
    priority: TaskPriority = TaskPriority.medium

    @field_validator("title")
    @classmethod
    def nonblank_title(cls, value: str) -> str:
        """Убирает пробелы по краям и запрещает пустое название"""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Название не может состоять только из пробелов")
        return cleaned


    @field_validator("subject")
    @classmethod
    def clean_subject(cls, value: str | None) -> str | None:
        """Убирает лишние пробелы в названии предмета"""
        if value is None:
            return None
        return value.strip() or None


class TaskCreate(TaskBase):
    """Данные для создания новой задачи"""
    pass


class TaskUpdate(BaseModel):
    """Необязательные поля для частичного изменения задачи"""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    subject: str | None = Field(default=None, max_length=120)
    deadline: date | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None

    @field_validator("title")
    @classmethod
    def nonblank_title(cls, value: str | None) -> str | None:
        """Убирает пробелы по краям и запрещает пустое название"""
        if value is None:
            return None  # Явный null отклоняется валидатором модели ниже
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Название не может состоять только из пробелов")
        return cleaned

    @field_validator("subject")
    @classmethod
    def clean_subject(cls, value: str | None) -> str | None:
        """Удаляет пробелы вокруг названия предмета при изменении"""
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def check_patch(self):
        """Не разрешает пустое обновление и null для обязательных полей"""
        if not self.model_fields_set:
            raise ValueError("Передайте хотя бы одно поле для обновления")
        for field in ("title", "status", "priority"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Поле {field} не может быть null")
        return self


class TaskOut(BaseModel):
    """Данные задачи в ответе HTTP API"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    subject: str | None
    deadline: date | None
    status: TaskStatus
    priority: TaskPriority
    created_at: datetime
    updated_at: datetime


class TaskFilters(BaseModel):
    """Параметры поиска задач через GET /tasks"""
    # Без limit возвращаем весь список, как и в первой версии приложения
    limit: int | None = Field(default=None, ge=1, le=500)
    offset: int = Field(default=0, ge=0, le=MAX_OFFSET)
    title: str | None = None
    subject: str | None = Field(default=None, max_length=120)
    deadline: date | None = None
    deadline_from: date | None = None
    deadline_to: date | None = None
    created_date: date | None = None
    created_from: date | None = None
    created_to: date | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    overdue: bool = False
    upcoming: bool = False
