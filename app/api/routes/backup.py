"""HTTP-маршруты скачивания и восстановления резервных копий"""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db.session import get_session
from app.schemas.backup import MAX_BACKUP_BYTES, BackupDocument, RestoreResult
from app.services.backup import BackupService
from app.services.exceptions import BackupLimitError

router = APIRouter(prefix="/backup", tags=["backup"])
DbSession = Annotated[Session, Depends(get_session)]


@router.get("", summary="Скачать резервную копию задач в JSON")
def export_backup(session: DbSession) -> Response:
    """Отдаёт полный JSON-файл с задачами без фильтрации и пагинации"""
    try:
        backup = BackupService(session).export()
    except BackupLimitError as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    data = backup.model_dump_json(indent=2).encode("utf-8")
    if len(data) > MAX_BACKUP_BYTES:
        raise HTTPException(status_code=413, detail="Размер копии превышает 8 МБ")
    return Response(
        content=data,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="student_tasks_backup.json"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/restore",
    response_model=RestoreResult,
    summary="Восстановить задачи с полной заменой существующих",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": BackupDocument.model_json_schema()}},
        },
    },
)
async def restore_backup(
    request: Request,
    session: DbSession,
    confirmation: Annotated[str | None, Header(alias="X-Confirm-Restore")] = None,
) -> RestoreResult:
    """Проверяет размер и формат копии, затем атомарно заменяет задачи"""
    if confirmation != "replace":
        raise HTTPException(status_code=409, detail="Для замены передайте X-Confirm-Restore: replace")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Ожидается JSON-файл")

    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_BACKUP_BYTES:
            raise HTTPException(status_code=413, detail="Размер копии превышает 8 МБ")
        content.extend(chunk)

    return await run_in_threadpool(_restore, content, session)


def _restore(content: bytearray, session: Session) -> RestoreResult:
    """Разбирает файл и записывает данные вне цикла событий"""
    try:
        raw = json.loads(content.decode("utf-8-sig"))
    except (RecursionError, ValueError) as error:
        raise HTTPException(status_code=400, detail="Файл не является корректным JSON") from error

    try:
        backup = BackupDocument.model_validate(raw)
    except ValidationError as error:
        # Показываем только первые ошибки без содержимого пользовательских данных
        problems = [" / ".join(map(str, item["loc"])) + ": " + item["msg"] for item in error.errors()[:3]]
        raise HTTPException(status_code=422, detail="Неверный формат резервной копии: " + "; ".join(problems)) from error

    return RestoreResult(restored=BackupService(session).restore(backup))
