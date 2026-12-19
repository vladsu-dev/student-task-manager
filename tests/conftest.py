import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    """Поднимает тестовое приложение с отдельной временной базой SQLite"""
    # Для каждого теста выделяем свой файл, чтобы не менять пользовательские задачи
    app = create_app(f"sqlite:///{tmp_path / 'test.db'}")
    with TestClient(app) as client:
        yield client
