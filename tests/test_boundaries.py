"""Границы значений при поиске и переносе задач"""

import pytest

from app.models.task import Task
from app.schemas.backup import MAX_BACKUP_TASKS
from .test_backup import create, export, restore


@pytest.mark.parametrize("url", ["/tasks/9223372036854775808", "/tasks?offset=9223372036854775808"])
def test_query_outside_sqlite_range(client, url):
    assert client.get(url).status_code == 422


@pytest.mark.parametrize("fields", [
    {"id": 2**63},
    {"id": True},
    {"id": 2**53},
    {"created_at": "0001-01-01T00:00:00+03:00"},
    {"updated_at": "9999-12-31T23:59:59-03:00"},
])
def test_bad_backup_preserves_original(client, fields):
    original = create(client)
    backup = export(client)
    backup["tasks"][0].update(title="Замена", **fields)
    assert restore(client, backup).status_code == 422
    assert client.get("/tasks").json() == [original]


def test_export_limit(client):
    with client.app.state.database.session_factory() as session:
        session.add_all(Task(title=str(i), status="todo", priority="low") for i in range(MAX_BACKUP_TASKS))
        session.commit()
    assert len(export(client)["tasks"]) == MAX_BACKUP_TASKS
    create(client)
    assert client.get("/backup").status_code == 413
    assert len(client.get("/tasks").json()) == MAX_BACKUP_TASKS + 1


def test_restore_normalizes_time_before_export(client):
    create(client)
    backup = export(client)
    backup["tasks"][0].update(created_at="2025-01-02T01:00:00+03:00", updated_at="2025-01-02T02:00:00+03:00")
    assert restore(client, backup).status_code == 200
    assert len(client.get("/tasks?created_date=2025-01-01").json()) == 1
    assert export(client)["tasks"][0]["created_at"] == "2025-01-01T22:00:00Z"


def test_invalid_backup_version(client):
    original = create(client)
    backup = export(client)
    backup["version"] = True
    assert restore(client, backup).status_code == 422
    assert client.get("/tasks").json() == [original]
