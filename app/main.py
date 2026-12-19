"""Создание FastAPI-приложения и связывание всех слоёв"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.api.routes import backup, health, tasks, ui
from app.core.config import database_url as default_database_url
from app.db.session import Database
from app.services.exceptions import InvalidDateRangeError, TaskNotFoundError


def create_app(database_url: str | None = None) -> FastAPI:
    """Создаёт FastAPI-приложение и регистрирует все маршруты и обработчики ошибок"""
    url = database_url or default_database_url()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        """При старте подключает базу данных, а при остановке освобождает ресурсы"""
        database = Database(url)
        application.state.database = database
        database.create_tables()
        try:
            yield
        finally:
            database.close()

    application = FastAPI(
        title="Student Task Manager API",
        description="Учебный backend-сервис для управления задачами студентов",
        version="1.3.0",
        lifespan=lifespan,
    )

    @application.exception_handler(TaskNotFoundError)
    async def not_found(request: Request, exc: TaskNotFoundError):
        """Преобразует отсутствие задачи в ответ HTTP 404"""
        return JSONResponse(status_code=404, content={"detail": "Задача не найдена"})

    @application.exception_handler(InvalidDateRangeError)
    async def invalid_range(request: Request, exc: InvalidDateRangeError):
        """Возвращает HTTP 400 при неверном диапазоне дат"""
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @application.get("/", include_in_schema=False)
    def home() -> RedirectResponse:
        """Перенаправляет с главного адреса на HTML-интерфейс"""
        return RedirectResponse(url="/ui", status_code=307)

    application.include_router(health.router)
    application.include_router(tasks.router)
    application.include_router(backup.router)
    application.include_router(ui.router)
    return application


app = create_app()
