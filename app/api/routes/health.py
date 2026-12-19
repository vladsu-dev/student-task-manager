from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_session

router = APIRouter(tags=["system"])


@router.get("/health")
def health(session: Session = Depends(get_session)):
    """Проверяет, что приложение может выполнить запрос к SQLite"""
    session.execute(text("SELECT 1"))
    return {"status": "ok"}
