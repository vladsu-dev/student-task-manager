"""Минимальный интерфейс для локальной работы с задачами через браузер"""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter(tags=["interface"])
HTML_PATH = Path(__file__).resolve().parents[2] / "static" / "index.html"


@router.get("/ui", include_in_schema=False)
def task_page() -> FileResponse:
    """Возвращает HTML-файл с интерфейсом управления задачами"""
    return FileResponse(HTML_PATH, media_type="text/html")
