"""Экспорт и атомарное восстановление учебных задач"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.task import Task
from app.repositories.task import TaskRepository
from app.schemas.backup import BACKUP_VERSION, MAX_BACKUP_TASKS, BackupDocument, BackupTask
from app.services.exceptions import BackupLimitError


class BackupService:
    """Формирует резервную копию и восстанавливает задачи одной транзакцией"""

    def __init__(self, session: Session):
        """Получает сессию БД и репозиторий для работы с задачами"""
        self.session = session
        self.repo = TaskRepository(session)

    def export(self) -> BackupDocument:
        """Возвращает все задачи с исходными ID и временными метками"""
        tasks = self.repo.list_all(limit=MAX_BACKUP_TASKS + 1)
        if len(tasks) > MAX_BACKUP_TASKS:
            raise BackupLimitError(f"В копии может быть не более {MAX_BACKUP_TASKS} задач")
        return BackupDocument(
            version=BACKUP_VERSION,
            exported_at=datetime.now(timezone.utc),
            tasks=[BackupTask.model_validate(task, from_attributes=True) for task in tasks],
        )

    def restore(self, backup: BackupDocument) -> int:
        """Заменяет все задачи проверенными данными без частичной записи"""
        rows = []
        for item in backup.tasks:
            data = item.model_dump(exclude={"created_at", "updated_at"})
            data["status"] = item.status.value
            data["priority"] = item.priority.value
            data["created_at"] = item.created_at.isoformat()
            data["updated_at"] = item.updated_at.isoformat()
            rows.append(Task(**data))

        try:
            # Удаление старых записей и добавление новых проходят в одной транзакции
            self.repo.replace_all(rows)
            self.session.commit()
        except Exception:
            # Любая ошибка сохраняет исходные данные благодаря rollback
            self.session.rollback()
            raise
        return len(rows)
