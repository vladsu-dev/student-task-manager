"""Проверки дисциплин, ближайших сроков и обновления старой базы"""

import csv
import sqlite3
from datetime import date, timedelta
from io import StringIO

from fastapi.testclient import TestClient

from app.main import create_app
from .test_api import create


def test_subject_crud_unicode_search_and_clear(client):
    """Проверяет создание, поиск по предмету и очистку поля"""
    task = create(client, title="Практическая", subject="  Программирование  ")
    other = create(client, title="Практическая", subject="Математика")
    assert task["subject"] == "Программирование"

    found = client.get("/tasks", params={"subject": "пРОГРАМ", "title": "практическая"})
    assert found.status_code == 200
    assert [row["id"] for row in found.json()] == [task["id"]]

    changed = client.patch(f"/tasks/{other['id']}", json={"subject": " Математика "})
    assert changed.status_code == 200
    assert changed.json()["subject"] == "Математика"
    assert client.patch(f"/tasks/{task['id']}", json={"subject": None}).json()["subject"] is None
    assert client.patch(f"/tasks/{other['id']}", json={"subject": "  "}).json()["subject"] is None


def test_subject_validation_and_literal_wildcards(client):
    """Проверяет длину предмета и буквальный поиск специальных знаков"""
    target = create(client, subject="Python_100%", title="Отчёт")
    create(client, subject="PythonX1000", title="Отчёт")
    found = client.get("/tasks", params={"subject": "_100%"})
    assert [row["id"] for row in found.json()] == [target["id"]]
    assert client.post("/tasks", json={"title": "Отчёт", "subject": "x" * 121}).status_code == 422
    assert client.patch(f"/tasks/{target['id']}", json={"subject": "x" * 121}).status_code == 422
    assert client.get("/tasks", params={"subject": "x" * 121}).status_code == 422


def test_upcoming_includes_today_and_six_more_days(client):
    """Проверяет точные границы ближайшей недели и исключение выполненных задач"""
    today = date.today()
    t0 = create(client, title="Сегодня", deadline=today.isoformat(), status="todo")
    t6 = create(client, title="Шестой день", deadline=(today + timedelta(days=6)).isoformat(), status="in_progress")
    create(client, title="Через 7 дней", deadline=(today + timedelta(days=7)).isoformat())
    create(client, title="Вчера", deadline=(today - timedelta(days=1)).isoformat())
    create(client, title="Сделано", deadline=today.isoformat(), status="completed")
    create(client, title="Без срока", deadline=None)
    found = client.get("/tasks", params={"upcoming": "true"})
    assert found.status_code == 200
    assert {row["id"] for row in found.json()} == {t0["id"], t6["id"]}
    assert [r["id"] for r in client.get("/tasks", params={"upcoming": "true", "title": "Сегодня"}).json()] == [t0["id"]]
    assert client.get("/tasks", params={"upcoming": "true", "overdue": "true"}).status_code == 400


def test_subject_in_csv(client):
    """Проверяет наличие дисциплины в CSV и экранирование формул"""
    create(client, title="Проверить CSV", subject="=HYPERLINK(1)")
    response = client.get("/tasks/export.csv")
    assert response.status_code == 200
    rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][-1] == "Дисциплина"
    assert rows[1][-1] == "'=HYPERLINK(1)"


def test_v3_database_auto_migration_without_losing_tasks(tmp_path):
    """Проверяет добавление предмета при переходе со старой SQLite-базы"""
    path = tmp_path / "old_tasks.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                deadline DATE,
                status TEXT NOT NULL,
                priority TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO tasks (title, description, deadline, status, priority, created_at, updated_at)
            VALUES ('Старая задача', NULL, NULL, 'todo', 'medium',
                    '2026-10-28T12:00:00+00:00', '2026-10-28T12:00:00+00:00');
        """)
    app = create_app(f"sqlite:///{path}")
    with TestClient(app) as client:
        response = client.get("/tasks")
        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["subject"] is None
        response = client.patch("/tasks/1", json={"subject": "Физика"})
        assert response.status_code == 200
        assert response.json()["subject"] == "Физика"
    # Повторное открытие не меняет структуру и не теряет обновления
    with TestClient(create_app(f"sqlite:///{path}")) as client:
        assert client.get("/tasks/1").json()["subject"] == "Физика"
    with sqlite3.connect(path) as connection:
        columns = {column[1] for column in connection.execute("PRAGMA table_info(tasks)")}
        assert "subject" in columns
        assert connection.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 1


def test_html_subject_and_upcoming_ui(client):
    """Проверяет поля дисциплины и ближайших сроков в HTML"""
    response = client.get("/ui")
    assert response.status_code == 200
    for marker in ('name="subject"', 'id="search-upcoming"', 'function isUpcoming(', 'subject: form.subject.trim() || null'):
        assert marker in response.text
