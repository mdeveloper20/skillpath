from typing import Any

from fastapi.testclient import TestClient

PYTHON = 75


def create(client: TestClient, **goal: str) -> int:
    response = client.post("/api/profiles", json={"name": "Ada", **goal})
    assert response.status_code == 201
    profile_id: int = response.json()["id"]
    return profile_id


def goal_skills(client: TestClient, profile_id: int) -> dict[str, dict[str, Any]]:
    rows = client.get(f"/api/profiles/{profile_id}/goal-skills").json()
    return {row["name"]: row for row in rows}


def test_stack_goal_suggests_the_stack_and_its_children(client: TestClient) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")

    rows = goal_skills(client, profile_id)

    assert rows["Python"]["target_level"] == 2
    assert rows["FastAPI"]["target_level"] == 1
    assert all(row["source"] == "suggested" for row in rows.values())


def test_role_goal_uses_the_role_template(client: TestClient) -> None:
    profile_id = create(client, goal_kind="role", goal_title="Senior back-end developer")

    rows = goal_skills(client, profile_id)

    assert rows["REST API"]["target_level"] == 3
    assert "PostgreSQL" in rows


def test_project_goal_picks_up_skills_named_in_the_details(client: TestClient) -> None:
    profile_id = create(
        client,
        goal_kind="project",
        goal_title="Support chatbot",
        goal_details="A RAG service on FastAPI and PostgreSQL, shipped with Docker.",
    )

    assert set(goal_skills(client, profile_id)) == {"RAG", "FastAPI", "PostgreSQL", "Docker"}


def test_stack_the_developer_moves_away_from_is_not_a_goal(client: TestClient) -> None:
    profile_id = create(
        client,
        goal_kind="stack",
        goal_title="Python backend",
        goal_details="Move from Node.js and Express to FastAPI and PostgreSQL.",
    )

    rows = goal_skills(client, profile_id)

    assert {"Python", "FastAPI", "PostgreSQL"} <= set(rows)
    assert not {"Node.js", "Express.js", "Nest.js"} & set(rows)


def test_goal_with_no_known_skill_suggests_nothing(client: TestClient) -> None:
    profile_id = create(client, goal_kind="project", goal_title="Write a novel")

    assert goal_skills(client, profile_id) == {}


def test_status_follows_the_profile(client: TestClient) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")
    assert goal_skills(client, profile_id)["Python"]["status"] == "missing"

    client.put(f"/api/profiles/{profile_id}/skills/{PYTHON}", json={"level": 1})
    assert goal_skills(client, profile_id)["Python"]["status"] == "below"

    client.put(f"/api/profiles/{profile_id}/skills/{PYTHON}", json={"level": 3})
    row = goal_skills(client, profile_id)["Python"]
    assert (row["status"], row["current_level"]) == ("met", 3)


def test_goal_skill_can_be_added_and_removed_by_hand(client: TestClient) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")
    docker = client.get("/api/skills", params={"q": "docker"}).json()[0]["id"]
    url = f"/api/profiles/{profile_id}/goal-skills/{docker}"

    added = client.put(url, json={"target_level": 3})
    assert added.status_code == 200
    assert goal_skills(client, profile_id)["Docker"]["source"] == "manual"

    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert "Docker" not in goal_skills(client, profile_id)


def test_changing_the_goal_replaces_suggestions_but_keeps_manual_skills(
    client: TestClient,
) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")
    docker = client.get("/api/skills", params={"q": "docker"}).json()[0]["id"]
    client.put(f"/api/profiles/{profile_id}/goal-skills/{docker}", json={"target_level": 3})

    client.patch(f"/api/profiles/{profile_id}", json={"goal_title": "PHP"})

    rows = goal_skills(client, profile_id)
    assert "Laravel" in rows
    assert "FastAPI" not in rows
    assert rows["Docker"]["target_level"] == 3


def test_editing_other_fields_keeps_removed_suggestions_removed(client: TestClient) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")
    pandas = client.get("/api/skills", params={"q": "pandas"}).json()[0]["id"]
    client.delete(f"/api/profiles/{profile_id}/goal-skills/{pandas}")

    client.patch(f"/api/profiles/{profile_id}", json={"weekly_hours": 10})

    assert "Pandas" not in goal_skills(client, profile_id)


def test_suggest_again_restores_removed_suggestions(client: TestClient) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")
    pandas = client.get("/api/skills", params={"q": "pandas"}).json()[0]["id"]
    client.delete(f"/api/profiles/{profile_id}/goal-skills/{pandas}")

    response = client.post(f"/api/profiles/{profile_id}/goal-skills/suggest")

    assert "Pandas" in {row["name"] for row in response.json()}


def test_path_orders_steps_and_reports_totals(client: TestClient) -> None:
    profile_id = create(client, goal_kind="project", goal_title="An API", goal_details="FastAPI")

    path = client.get(f"/api/profiles/{profile_id}/path").json()

    names = [step["name"] for step in path["steps"]]
    assert names.index("Python") < names.index("FastAPI")
    assert path["total_hours"] == sum(step["hours"] for step in path["steps"])
    assert path["weeks"] >= 1


def test_path_shrinks_when_a_skill_is_learned(client: TestClient) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")
    before = client.get(f"/api/profiles/{profile_id}/path").json()

    client.put(f"/api/profiles/{profile_id}/skills/{PYTHON}", json={"level": 2})
    after = client.get(f"/api/profiles/{profile_id}/path").json()

    assert "Python" not in [step["name"] for step in after["steps"]]
    assert after["total_hours"] < before["total_hours"]


def test_foundation_is_met_through_a_skill_built_on_it(client: TestClient) -> None:
    profile_id = create(client, goal_kind="role", goal_title="Backend developer")
    mysql = client.get("/api/skills", params={"q": "mysql"}).json()[0]["id"]

    client.put(f"/api/profiles/{profile_id}/skills/{mysql}", json={"level": 3})

    sql = goal_skills(client, profile_id)["SQL"]
    assert (sql["status"], sql["current_level"], sql["inferred_from"]) == ("met", 3, "MySQL")
    path = client.get(f"/api/profiles/{profile_id}/path").json()
    assert "SQL" not in [step["name"] for step in path["steps"]]


def test_closest_roles_follow_the_profile(client: TestClient) -> None:
    profile_id = create(client, goal_kind="stack", goal_title="Python")
    base = f"/api/profiles/{profile_id}"
    before = client.get(f"{base}/roles").json()

    for name in ("React", "TypeScript", "JavaScript", "HTML", "CSS"):
        skill = client.get("/api/skills", params={"q": name}).json()[0]["id"]
        client.put(f"{base}/skills/{skill}", json={"level": 3})
    after = client.get(f"{base}/roles").json()

    assert len(before) == len(after) == 8
    assert [role["hours"] for role in after] == sorted(role["hours"] for role in after)
    assert after[0]["name"] == "Frontend developer"
    assert "Closest roles" in client.get(f"/profiles/{profile_id}").text
