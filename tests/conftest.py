from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from skillpath.config import Settings
from skillpath.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(database_url=f"sqlite:///{tmp_path / 'test.db'}")
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def profile(client: TestClient) -> dict[str, Any]:
    response = client.post(
        "/api/profiles",
        json={
            "name": "Ada",
            "years_experience": 6,
            "goal_kind": "stack",
            "goal_title": "Python",
        },
    )
    assert response.status_code == 201
    data: dict[str, Any] = response.json()
    return data
