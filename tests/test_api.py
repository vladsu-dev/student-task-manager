from datetime import datetime, timezone


BASE = {"title": "Лаба по математике", "description": "Работа №3", "deadline": "2026-11-10", "status": "todo", "priority": "high"}


def create(client, **overrides):
    """Создаёт тестовую задачу с заданными полями и проверяет ответ сервера"""
    payload = {**BASE, **overrides}
    response = client.post("/tasks", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_full_lifecycle(client):
    """Проверяет создание, чтение, изменение и удаление задачи"""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

    posted = client.post("/tasks", json={"title": "  Учить FastAPI  "})
    assert posted.status_code == 201
    task = posted.json()
    task_id = task["id"]
    assert posted.headers["Location"] == f"/tasks/{task_id}"
    assert task["title"] == "Учить FastAPI"
    assert task["status"] == "todo"
    assert task["priority"] == "medium"
    assert task["deadline"] is None
    assert datetime.fromisoformat(task["created_at"]).tzinfo == timezone.utc
    assert task["created_at"] == task["updated_at"]
    assert client.get(f"/tasks/{task_id}").json() == task
    assert len(client.get("/tasks").json()) == 1

    edited = client.patch(f"/tasks/{task_id}", json={"status": "completed", "deadline": "2026-11-15"})
    assert edited.status_code == 200
    assert edited.json()["status"] == "completed"
    assert edited.json()["title"] == "Учить FastAPI"
    assert edited.json()["deadline"] == "2026-11-15"

    cleared = client.patch(f"/tasks/{task_id}", json={"description": None, "deadline": None})
    assert cleared.status_code == 200
    assert cleared.json()["deadline"] is None
    assert cleared.json()["description"] is None

    deleted = client.delete(f"/tasks/{task_id}")
    assert deleted.status_code == 204
    assert not deleted.content
    assert client.get(f"/tasks/{task_id}").status_code == 404
    assert client.delete(f"/tasks/{task_id}").status_code == 404
    assert client.patch(f"/tasks/{task_id}", json={"priority": "low"}).status_code == 404


def test_filters_combined_and_unicode(client):
    """Проверяет совместную фильтрацию и регистронезависимый поиск на русском"""
    a = create(client, title="ЛАБОРАТОРНАЯ по МАТЕМАТИКЕ", deadline="2026-11-10", status="in_progress", priority="high")
    create(client, title="Лабораторная по математике", deadline="2026-11-11", status="todo", priority="high")
    create(client, title="Прочитать книгу", deadline="2026-11-10", status="in_progress", priority="low")

    query = client.get("/tasks", params={"title": "лабораторная", "status": "in_progress", "priority": "high", "deadline_from": "2026-11-09", "deadline_to": "2026-11-10"})
    assert query.status_code == 200
    assert [item["id"] for item in query.json()] == [a["id"]]

    assert len(client.get("/tasks", params={"title": "ЛАБОРАТОРНАЯ"}).json()) == 2
    assert len(client.get("/tasks", params={"deadline": "2026-11-10"}).json()) == 2
    assert len(client.get("/tasks", params={"priority": "low"}).json()) == 1
    assert len(client.get("/tasks").json()) == 3


def test_literal_like_wildcards(client):
    """Проверяет поиск буквальных процентов и подчёркиваний в названиях"""
    special = create(client, title="Сдать 100% отчёта_1")
    create(client, title="Сдать 1000 отчётов")
    create(client, title="Другой отчёт")
    assert [t["id"] for t in client.get("/tasks", params={"title": "100%"}).json()] == [special["id"]]
    assert [t["id"] for t in client.get("/tasks", params={"title": "отчёта_1"}).json()] == [special["id"]]


def test_created_date_filters_and_combination(client):
    """Проверяет фильтры по дате создания и их совместную работу"""
    one = create(client)
    day = datetime.fromisoformat(one["created_at"]).date().isoformat()
    assert len(client.get("/tasks", params={"created_date": day}).json()) == 1
    assert len(client.get("/tasks", params={"created_from": day, "created_to": day}).json()) == 1
    assert len(client.get("/tasks", params={"created_to": "2000-01-01"}).json()) == 0
    assert len(client.get("/tasks", params={"created_date": "2000-01-01"}).json()) == 0


def test_validation_and_bad_ranges(client):
    """Проверяет отказ на некорректные данные и диапазоны дат"""
    for invalid in [
        {"title": ""},
        {"title": "    "},
        {"title": None},
        {"title": "x", "status": "almost"},
        {"title": "x", "priority": "urgent"},
        {"title": "x", "deadline": "tomorrow"},
        {"title": "x", "unexpected": 123},
    ]:
        assert client.post("/tasks", json=invalid).status_code == 422, invalid

    task_id = create(client)["id"]
    for patch in [{}, {"title": None}, {"status": None}, {"priority": None}, {"title": "  "}, {"unknown": 123}, {"status": "almost"}]:
        response = client.patch(f"/tasks/{task_id}", json=patch)
        assert response.status_code == 422, (patch, response.text)

    assert client.get(f"/tasks/{task_id}").status_code == 200
    for params in [
        {"deadline_from": "2026-11-12", "deadline_to": "2026-11-01"},
        {"created_from": "2026-11-12", "created_to": "2026-11-01"},
    ]:
        assert client.get("/tasks", params=params).status_code == 400
    assert client.get("/tasks", params={"priority": "maybe"}).status_code == 422
    assert client.get("/tasks", params={"created_date": "not-a-date"}).status_code == 422
    assert client.get("/tasks/0").status_code == 422


def test_put_backwards_compatibility(client):
    """Проверяет старый маршрут PUT, сохранённый для совместимости"""
    task = create(client)
    response = client.put(f"/tasks/{task['id']}", json={"title": "Исправленное название"})
    assert response.status_code == 200
    assert response.json()["title"] == "Исправленное название"
    assert response.json()["priority"] == "high"


def test_restart_preserves_tasks(tmp_path):
    """Убеждается, что задачи остаются после перезапуска приложения"""
    from fastapi.testclient import TestClient
    from app.main import create_app

    url = f"sqlite:///{tmp_path / 'persist.db'}"
    with TestClient(create_app(url)) as first:
        identifier = create(first)["id"]
    with TestClient(create_app(url)) as second:
        assert second.get(f"/tasks/{identifier}").status_code == 200


def test_pagination_and_edge_dates(client):
    """Проверяет ограничение списка и крайние даты"""
    one = create(client, title="Первая")
    two = create(client, title="Вторая")
    all_tasks = client.get("/tasks").json()
    assert len(all_tasks) == 2
    assert [t["id"] for t in client.get("/tasks", params={"limit": 1, "offset": 1}).json()] == [all_tasks[1]["id"]]
    assert client.get("/tasks", params={"limit": 0}).status_code == 422
    assert client.get("/tasks", params={"offset": -1}).status_code == 422
    # В Python у даты 9999-12-31 нет "следующего дня" — фильтр не должен падать
    assert client.get("/tasks", params={"created_to": "9999-12-31"}).status_code == 200
    assert client.get("/tasks", params={"created_date": "9999-12-31"}).json() == []


def test_legacy_database_read_and_update(tmp_path):
    """Проверяет чтение и изменение базы от первой версии проекта"""
    import sqlite3
    from fastapi.testclient import TestClient
    from app.main import create_app

    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                deadline TEXT,
                status TEXT NOT NULL,
                priority TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO tasks (title, description, deadline, status, priority, created_at, updated_at)
            VALUES ('ПРАКТИЧЕСКАЯ работа', 'Перенос v1', '2026-10-10', 'todo', 'high',
                    '2026-09-19T12:00:00.000001+00:00', '2026-09-19T12:00:00.000001+00:00');
        """)
    with TestClient(create_app(f"sqlite:///{path}")) as client:
        response = client.get("/tasks", params={"title": "практическая", "created_date": "2026-09-19"})
        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["id"] == 1
        assert client.patch("/tasks/1", json={"priority": "medium"}).status_code == 200
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT priority FROM tasks WHERE id = 1").fetchone()[0] == "medium"


def test_html_ui_page(client):
    """Проверяет доступность HTML-интерфейса через FastAPI"""
    assert client.get("/", follow_redirects=False).headers["location"] == "/ui"
    response = client.get("/ui")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert 'id="task-form"' in response.text
    assert 'id="search-form"' in response.text
    assert 'id="tasks-list"' in response.text
    assert 'id="stat-total"' in response.text
    assert 'name="deadline_from"' in response.text
    assert 'id="sort-order"' in response.text
    assert 'fetch(url, options)' in response.text
    assert 'method: editing ? "PATCH" : "POST"' in response.text
    assert 'method: "DELETE"' in response.text
    # Старые API-адреса продолжают работать
    task = create(client, title="Через интерфейс")
    assert client.get("/tasks", params={"title": "Через"}).json()[0]["id"] == task["id"]
