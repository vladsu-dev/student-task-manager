"""Проверка структуры JSON-резервной копии задач"""

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.task import MAX_TASK_ID, TaskBase

BACKUP_VERSION = 1
MAX_BACKUP_TASKS = 2000
MAX_BACKUP_BYTES = 8 * 1024 * 1024


class BackupTask(TaskBase):
    """Описывает задачу с сохранёнными ID и датами создания и изменения"""

    id: int = Field(strict=True, ge=1, le=MAX_TASK_ID)
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        """Не разрешает восстановить время без информации о часовом поясе"""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Дата и время должны содержать часовой пояс")
        try:
            return value.astimezone(timezone.utc)
        except OverflowError as error:
            raise ValueError("Дата выходит за допустимые границы UTC") from error

    @model_validator(mode="after")
    def valid_timestamp_order(self):
        """Проверяет что время изменения не предшествует времени создания"""
        if self.updated_at < self.created_at:
            raise ValueError("Дата изменения не может быть раньше даты создания")
        return self


class BackupDocument(BaseModel):
    """Формат JSON-файла с резервной копией всей базы задач"""

    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=BACKUP_VERSION, le=BACKUP_VERSION)
    exported_at: datetime
    tasks: list[BackupTask] = Field(max_length=MAX_BACKUP_TASKS)

    @field_validator("exported_at")
    @classmethod
    def require_export_timezone(cls, value: datetime) -> datetime:
        """Проверяет наличие часового пояса у даты резервного копирования"""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Дата создания копии должна содержать часовой пояс")
        return value

    @model_validator(mode="after")
    def unique_ids(self):
        """Запрещает одинаковые идентификаторы у разных задач в копии"""
        ids = [task.id for task in self.tasks]
        if len(ids) != len(set(ids)):
            raise ValueError("В копии найдены повторяющиеся ID задач")
        return self


class RestoreResult(BaseModel):
    """Ответ сервера после успешного восстановления задач"""

    restored: int = Field(ge=0)
