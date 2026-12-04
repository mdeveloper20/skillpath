from typing import Any

from fastapi.testclient import TestClient

PYTHON = 75


def test_home_lists_profiles(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Ada" in response.text


def test_profile_form_creates_and_redirects(client: TestClient) -> None:
    response = client.post(
        "/profiles",
        data={
            "name": "Grace",
            "years_experience": "10",
            "goal_kind": "role",
            "goal_title": "Data engineer",
            "goal_details": "",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    page = client.get(response.headers["location"])
    assert "Grace" in page.text
    assert "Data engineer" in page.text


def test_skill_form_returns_the_updated_section(
    client: TestClient, profile: dict[str, Any]
) -> None:
    response = client.post(
        f"/profiles/{profile['id']}/skills",
        data={"skill_id": str(PYTHON), "level": "3", "years": "2"},
    )

    assert response.status_code == 200
    assert response.text.lstrip().startswith('<section id="skills">')
    assert "Advanced" in response.text


def test_skill_can_be_removed_from_the_page(client: TestClient, profile: dict[str, Any]) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 2})

    response = client.delete(f"/profiles/{profile['id']}/skills/{PYTHON}")

    assert response.status_code == 200
    assert "No skills yet" in response.text


def test_missing_profile_is_a_404(client: TestClient) -> None:
    assert client.get("/profiles/12345").status_code == 404
