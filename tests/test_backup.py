"""Проверки полного JSON-экспорта и безопасного восстановления задач"""

from copy import deepcopy
from datetime import datetime

import pytest

from app.repositories.task import TaskRepository
from app.schemas.backup import MAX_BACKUP_BYTES
from .test_api import create


RESTORE_HEADERS = {"Content-Type": "application/json", "X-Confirm-Restore": "replace"}


def export(client):
    """Получает и проверяет JSON-резервную копию всех задач"""
    response = client.get("/backup")
    assert response.status_code == 200, response.text
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def restore(client, data, headers=None):
    """Отправляет резервную копию для полного восстановления"""
    return client.post("/backup/restore", json=data, headers=RESTORE_HEADERS if headers is None else headers)


def test_backup_roundtrip_preserves_fields_and_ids(client):
    """Проверяет сохранение и восстановление всех полей и исходных ID"""
    a = create(client, title="Программирование", subject="Python", deadline="2026-11-08", priority="high")
    b = create(client, title="Физика", description="", subject=None, status="completed", deadline=None)
    backup = export(client)
    assert backup["version"] == 1
    assert datetime.fromisoformat(backup["exported_at"]).tzinfo is not None
    assert [row["id"] for row in backup["tasks"]] == [a["id"], b["id"]]
    assert backup["tasks"][0]["subject"] == "Python"

    client.delete(f"/tasks/{a['id']}")
    create(client, title="Временная задача")
    result = restore(client, backup)
    assert result.status_code == 200, result.text
    assert result.json() == {"restored": 2}
    assert {task["id"] for task in client.get("/tasks").json()} == {a["id"], b["id"]}
    for row in backup["tasks"]:
        assert client.get(f"/tasks/{row['id']}").json() == row
    new = create(client, title="Новая задача после восстановления")
    assert new["id"] > b["id"]


def test_export_all_ignores_filters_and_does_not_change_data(client):
    """Резервная копия охватывает все задачи, а не только найденные"""
    create(client, title="Первая", subject="Математика")
    create(client, title="Вторая", subject="Физика")
    assert len(client.get("/tasks", params={"title": "Первая"}).json()) == 1
    assert len(export(client)["tasks"]) == 2
    assert len(client.get("/tasks").json()) == 2


def test_restore_rejects_bad_confirmation_and_media_type(client):
    """Не разрешает случайную замену без подтверждения и правильного Content-Type"""
    create(client)
    backup = export(client)
    no_header = restore(client, backup, headers={"Content-Type": "application/json"})
    assert no_header.status_code == 409
    wrong_type = client.post("/backup/restore", content="{}", headers={"Content-Type": "text/plain", "X-Confirm-Restore": "replace"})
    assert wrong_type.status_code == 415
    assert len(client.get("/tasks").json()) == 1


def test_restore_rejects_corrupt_json_and_does_not_erase_tasks(client):
    """Неверный JSON не приводит к удалению уже существующих записей"""
    original = create(client)
    bad = client.post("/backup/restore", content=b'{"version": 1,', headers=RESTORE_HEADERS)
    assert bad.status_code == 400
    assert client.get(f"/tasks/{original['id']}").status_code == 200


@pytest.mark.parametrize("change", [
    lambda b: b.update(version=999),
    lambda b: b["tasks"][0].update(title=" "),
    lambda b: b["tasks"][0].update(status="almost"),
    lambda b: b["tasks"][0].update(created_at="2026-10-20T09:00:00"),
    lambda b: b["tasks"][0].update(updated_at="2000-10-20T09:00:00+00:00"),
    lambda b: b["tasks"].append(deepcopy(b["tasks"][0])),
    lambda b: b["tasks"][0].update(extra_field="secret"),
    lambda b: b["tasks"][0].update(id=-1),
])
def test_restore_invalid_records_are_rejected_atomically(client, change):
    """Некорректные поля и дублирующие ID не должны менять содержимое базы"""
    previous = create(client)
    backup = export(client)
    change(backup)
    result = restore(client, backup)
    assert result.status_code == 422, result.text
    assert client.get(f"/tasks/{previous['id']}").json() == previous


def test_restore_empty_backup_requires_confirmation(client):
    """Пустая копия намеренно удаляет все записи только при подтверждении"""
    create(client)
    backup = export(client)
    backup["tasks"] = []
    assert restore(client, backup, headers={"Content-Type": "application/json"}).status_code == 409
    assert len(client.get("/tasks").json()) == 1
    assert restore(client, backup).json() == {"restored": 0}
    assert client.get("/tasks").json() == []


def test_restore_too_large_is_rejected_before_parsing(client):
    """Ограничивает размер импортируемого файла во избежание перегрузки"""
    create(client)
    response = client.post("/backup/restore", content=b"x" * (MAX_BACKUP_BYTES + 1), headers=RESTORE_HEADERS)
    assert response.status_code == 413
    assert len(client.get("/tasks").json()) == 1


def test_restore_db_failure_rolls_back_deletion(client, monkeypatch):
    """Проверяет rollback если ошибка возникла после удаления старых записей"""
    existing = create(client)
    backup = export(client)
    original_replace = TaskRepository.replace_all

    def fail_after_deletion(self, tasks):
        """Имитирует сбой между удалением старых записей и сохранением новых"""
        original_replace(self, tasks)
        raise RuntimeError("Сбой записи")

    monkeypatch.setattr(TaskRepository, "replace_all", fail_after_deletion)
    with pytest.raises(RuntimeError):
        restore(client, backup)
    assert client.get(f"/tasks/{existing['id']}").json() == existing


def test_backup_route_and_ui_controls(client):
    """Проверяет наличие маршрутов и кнопок в HTML-интерфейсе"""
    page = client.get("/ui")
    assert page.status_code == 200
    for marker in ["backup-file", "backup-download", "backup-restore", "/backup/restore"]:
        assert marker in page.text
    routes = client.get("/openapi.json").json()["paths"]
    assert "/backup" in routes
    assert "/backup/restore" in routes
