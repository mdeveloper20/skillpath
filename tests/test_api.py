from typing import Any

from fastapi.testclient import TestClient

PYTHON = 75
FASTAPI_NAME = "FastAPI"


def skill_id(client: TestClient, name: str) -> int:
    matches = [s for s in client.get("/api/skills", params={"q": name}).json() if s["name"] == name]
    found: int = matches[0]["id"]
    return found


def test_skills_can_be_listed_and_searched(client: TestClient) -> None:
    assert len(client.get("/api/skills").json()) == 100

    names = [skill["name"] for skill in client.get("/api/skills", params={"q": "sql"}).json()]
    assert "PostgreSQL" in names
    assert "Docker" not in names


def test_profile_stores_goal_and_experience(client: TestClient, profile: dict[str, Any]) -> None:
    stored = client.get(f"/api/profiles/{profile['id']}").json()

    assert stored["name"] == "Ada"
    assert stored["years_experience"] == 6
    assert (stored["goal_kind"], stored["goal_title"]) == ("stack", "Python")
    assert stored["skills"] == []


def test_profile_rejects_an_unknown_goal_kind(client: TestClient) -> None:
    response = client.post(
        "/api/profiles", json={"name": "Ada", "goal_kind": "hobby", "goal_title": "Chess"}
    )

    assert response.status_code == 422


def test_goal_can_be_changed(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.patch(
        f"/api/profiles/{profile['id']}",
        json={"goal_kind": "role", "goal_title": "Backend developer"},
    )

    assert response.status_code == 200
    assert response.json()["goal_kind"] == "role"
    assert response.json()["name"] == "Ada"


def test_setting_a_skill_twice_updates_it(client: TestClient, profile: dict[str, Any]) -> None:
    url = f"/api/profiles/{profile['id']}/skills/{PYTHON}"

    client.put(url, json={"level": 1, "years": 0.5})
    response = client.put(url, json={"level": 3, "years": 2})

    assert response.status_code == 200
    assert response.json()["skills"] == [
        {"skill_id": PYTHON, "name": "Python", "category": "Python", "level": 3, "years": 2}
    ]


def test_skill_reports_its_category(client: TestClient, profile: dict[str, Any]) -> None:
    fastapi_id = skill_id(client, FASTAPI_NAME)

    response = client.put(f"/api/profiles/{profile['id']}/skills/{fastapi_id}", json={"level": 2})

    assert response.json()["skills"][0]["category"] == "Python"


def test_skill_outside_the_graph_is_rejected(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.put(f"/api/profiles/{profile['id']}/skills/999999", json={"level": 2})

    assert response.status_code == 404


def test_skill_level_must_be_known(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 9})

    assert response.status_code == 422


def test_skill_can_be_removed(client: TestClient, profile: dict[str, Any]) -> None:
    url = f"/api/profiles/{profile['id']}/skills/{PYTHON}"
    client.put(url, json={"level": 2})

    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert client.get(f"/api/profiles/{profile['id']}").json()["skills"] == []


def test_deleting_a_profile_removes_its_skills(client: TestClient, profile: dict[str, Any]) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 2})

    assert client.delete(f"/api/profiles/{profile['id']}").status_code == 204
    assert client.get(f"/api/profiles/{profile['id']}").status_code == 404
    assert client.get("/api/profiles").json() == []
