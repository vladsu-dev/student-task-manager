"""ORM-модель существующей таблицы tasks (совместима с SQLite проекта v1)"""

from datetime import date, datetime, timezone

from sqlalchemy import Date, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def now_utc_iso() -> str:
    """Возвращает текущее время в UTC в формате ISO 8601"""
    return datetime.now(timezone.utc).isoformat()


class Task(Base):
    """Таблица учебных задач в SQLite"""
    __tablename__ = "tasks"
    __table_args__ = (
        Index("idx_tasks_title", "title"),
        Index("idx_tasks_subject", "subject"),
        Index("idx_tasks_deadline", "deadline"),
        Index("idx_tasks_status", "status"),
        Index("idx_tasks_priority", "priority"),
        Index("idx_tasks_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(Text, nullable=False)
    # ISO 8601 в UTC хранится в TEXT, чтобы читать и прежние строки из tasks.db v1
    created_at: Mapped[str] = mapped_column(Text, nullable=False, default=now_utc_iso)
    updated_at: Mapped[str] = mapped_column(
        Text, nullable=False, default=now_utc_iso, onupdate=now_utc_iso
    )
