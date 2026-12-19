"""Новые сценарии: просроченные задачи, CSV и HTML-панель"""

import csv
from datetime import date, timedelta
from io import StringIO

from .test_api import create


def test_overdue_filter_and_combination(client):
    """Проверяет просроченные задачи и совместимость фильтров"""
    past = (date.today() - timedelta(days=5)).isoformat()
    future = (date.today() + timedelta(days=5)).isoformat()
    overdue = create(client, title="Просроченная лаба", deadline=past, status="in_progress", priority="high")
    create(client, title="Выполненная лаба", deadline=past, status="completed", priority="high")
    create(client, title="Будущая лаба", deadline=future, status="todo", priority="high")
    create(client, title="Без срока", deadline=None, status="todo", priority="high")

    response = client.get("/tasks", params={"overdue": "true"})
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [overdue["id"]]
    assert [item["id"] for item in client.get("/tasks", params={"overdue": "true", "title": "ЛАБА", "priority": "high"}).json()] == [overdue["id"]]
    assert client.get("/tasks", params={"overdue": "true", "status": "completed"}).json() == []


def test_csv_export_unicode_filter_and_formula_protection(client):
    """Проверяет CSV, кириллицу, фильтры и защиту от формул"""
    create(client, title="Отчёт; лабораторная", description="Текст с ; и кириллицей", status="todo")
    malicious = create(client, title="=1+2", description=" @SUM(A1:A2)", status="todo")
    create(client, title="Не в экспорте", status="completed")

    response = client.get("/tasks/export.csv", params={"status": "todo"})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.content.startswith(b"\xef\xbb\xbf")
    records = list(csv.reader(StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert records[0][1:3] == ["Название", "Описание"]
    assert len(records) == 3
    assert any(row[1] == "Отчёт; лабораторная" and row[2] == "Текст с ; и кириллицей" for row in records[1:])
    assert any(row[0] == str(malicious["id"]) and row[1] == "'=1+2" and row[2] == "' @SUM(A1:A2)" for row in records[1:])


def test_csv_invalid_date_range_and_empty_result(client):
    """Проверяет ошибочные диапазоны и CSV без задач"""
    response = client.get("/tasks/export.csv", params={"deadline_from": "2026-12-01", "deadline_to": "2026-11-01"})
    assert response.status_code == 400
    response = client.get("/tasks/export.csv")
    rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert len(rows) == 1  # Заголовок для пустой базы данных


def test_html_has_new_controls_and_single_root(client):
    """Проверяет элементы новой страницы и единственный маршрут главной страницы"""
    response = client.get("/ui")
    assert response.status_code == 200
    for marker in ('id="stat-overdue"', 'id="search-overdue"', 'id="export-button"', 'name="created_from"', 'name="created_to"', 'function toggleCompleted(', 'function downloadCsv('):
        assert marker in response.text
    assert client.get("/", follow_redirects=False).status_code == 307
    routes = [r for r in client.app.routes if getattr(r, "path", None) == "/" and "GET" in getattr(r, "methods", set())]
    assert len(routes) == 1
