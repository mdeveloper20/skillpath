from typing import Any

from fastapi.testclient import TestClient

JAVASCRIPT, MYSQL, DOCKER, FLASK, PYTHON, SQL, FASTAPI, PROMPTS = 7, 5, 13, 58, 75, 92, 430, 559


def progress(client: TestClient, profile_id: int) -> dict[str, Any]:
    data: dict[str, Any] = client.get(f"/api/profiles/{profile_id}/progress").json()
    return data


def finish(client: TestClient, profile_id: int, skill_id: int) -> dict[str, Any]:
    response = client.post(f"/api/profiles/{profile_id}/path/steps/{skill_id}/done")
    assert response.status_code == 201, response.text
    data: dict[str, Any] = response.json()
    return data


def listed_levels(client: TestClient, profile_id: int) -> dict[int, int]:
    skills = client.get(f"/api/profiles/{profile_id}").json()["skills"]
    return {skill["skill_id"]: skill["level"] for skill in skills}


def test_progress_starts_at_the_first_step(client: TestClient, profile: dict[str, Any]) -> None:
    data = progress(client, profile["id"])

    assert data["next_step"]["position"] == 1
    assert data["finished"] == []
    assert (data["done_hours"], data["percent"]) == (0, 0)


def test_finishing_a_step_moves_it_from_the_path_to_the_profile(
    client: TestClient, profile: dict[str, Any]
) -> None:
    outcome = finish(client, profile["id"], PYTHON)

    assert outcome["change"]["finished"] == ["Python"]
    assert outcome["change"]["removed"] == []
    assert listed_levels(client, profile["id"])[PYTHON] == 2
    steps = client.get(f"/api/profiles/{profile['id']}/path").json()["steps"]
    assert PYTHON not in [step["skill_id"] for step in steps]
    (finished,) = outcome["progress"]["finished"]
    assert (finished["name"], finished["from_level"], finished["to_level"]) == ("Python", None, 2)


def test_progress_counts_finished_hours(client: TestClient, profile: dict[str, Any]) -> None:
    data = finish(client, profile["id"], PYTHON)["progress"]

    assert (data["done_hours"], data["remaining_hours"], data["percent"]) == (68, 135, 33)


def test_finishing_a_step_unlocks_what_was_waiting_for_it(
    client: TestClient, profile: dict[str, Any]
) -> None:
    url = f"/api/profiles/{profile['id']}/path"
    flask_before = next(s for s in client.get(url).json()["steps"] if s["name"] == "Flask")

    finish(client, profile["id"], PYTHON)

    flask_after = next(s for s in client.get(url).json()["steps"] if s["name"] == "Flask")
    assert flask_before["blocked_by"] == ["Python"]
    assert flask_after["blocked_by"] == []


def test_locked_step_cannot_be_finished(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(f"/api/profiles/{profile['id']}/path/steps/{FASTAPI}/done")

    assert response.status_code == 409
    assert "Python" in response.json()["detail"]
    assert progress(client, profile["id"])["finished"] == []


def test_skill_off_the_path_cannot_be_finished(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(f"/api/profiles/{profile['id']}/path/steps/{DOCKER}/done")

    assert response.status_code == 404


def test_step_cannot_be_finished_twice(client: TestClient, profile: dict[str, Any]) -> None:
    finish(client, profile["id"], PYTHON)

    response = client.post(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 404
    assert len(progress(client, profile["id"])["finished"]) == 1


def test_undo_removes_a_skill_the_step_added(client: TestClient, profile: dict[str, Any]) -> None:
    finish(client, profile["id"], PYTHON)

    response = client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 204
    assert PYTHON not in listed_levels(client, profile["id"])
    assert progress(client, profile["id"])["finished"] == []


def test_undo_restores_the_listed_level(client: TestClient, profile: dict[str, Any]) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 1, "years": 2})
    finish(client, profile["id"], PYTHON)

    client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    skills = client.get(f"/api/profiles/{profile['id']}").json()["skills"]
    assert [(s["skill_id"], s["level"], s["years"]) for s in skills] == [(PYTHON, 1, 2)]


def test_undo_does_not_list_a_level_that_was_only_inferred(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{MYSQL}", json={"level": 1})
    client.put(f"/api/profiles/{profile['id']}/goal-skills/{SQL}", json={"target_level": 2})
    outcome = finish(client, profile["id"], SQL)
    assert outcome["progress"]["finished"][0]["from_level"] == 1

    client.delete(f"/api/profiles/{profile['id']}/path/steps/{SQL}/done")

    assert SQL not in listed_levels(client, profile["id"])


def test_undo_without_a_finished_step_is_a_404(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 404


def test_skill_can_be_finished_again_after_the_target_rises(
    client: TestClient, profile: dict[str, Any]
) -> None:
    finish(client, profile["id"], PYTHON)
    client.put(f"/api/profiles/{profile['id']}/goal-skills/{PYTHON}", json={"target_level": 3})
    finish(client, profile["id"], PYTHON)

    latest, first = progress(client, profile["id"])["finished"]
    assert (latest["to_level"], latest["can_undo"]) == (3, True)
    assert (first["to_level"], first["can_undo"]) == (2, False)

    client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert listed_levels(client, profile["id"])[PYTHON] == 2
    (left,) = progress(client, profile["id"])["finished"]
    assert left["can_undo"] is True


def test_lowering_a_skill_by_hand_reopens_its_step(
    client: TestClient, profile: dict[str, Any]
) -> None:
    finish(client, profile["id"], PYTHON)

    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 1})

    data = progress(client, profile["id"])
    assert data["finished"] == []
    steps = client.get(f"/api/profiles/{profile['id']}/path").json()["steps"]
    assert PYTHON in [step["skill_id"] for step in steps]


def test_removing_a_skill_by_hand_reopens_its_step(
    client: TestClient, profile: dict[str, Any]
) -> None:
    finish(client, profile["id"], PYTHON)

    client.delete(f"/api/profiles/{profile['id']}/skills/{PYTHON}")

    assert progress(client, profile["id"])["finished"] == []


def test_raising_a_skill_by_hand_keeps_the_step_but_blocks_undo(
    client: TestClient, profile: dict[str, Any]
) -> None:
    finish(client, profile["id"], PYTHON)
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 4})

    response = client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 409
    (finished,) = progress(client, profile["id"])["finished"]
    assert finished["can_undo"] is False


def test_editing_a_finished_skill_by_hand_keeps_it_out_of_undo(
    client: TestClient, profile: dict[str, Any]
) -> None:
    finish(client, profile["id"], PYTHON)
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 2, "years": 7})

    response = client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 409
    skills = client.get(f"/api/profiles/{profile['id']}").json()["skills"]
    assert [(s["skill_id"], s["years"]) for s in skills] == [(PYTHON, 7)]


def test_only_the_newest_step_can_be_undone(client: TestClient, profile: dict[str, Any]) -> None:
    finish(client, profile["id"], PYTHON)
    finish(client, profile["id"], FLASK)

    response = client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 409
    flask, python = progress(client, profile["id"])["finished"]
    assert (flask["can_undo"], python["can_undo"]) == (True, False)

    client.delete(f"/api/profiles/{profile['id']}/path/steps/{FLASK}/done")
    client.delete(f"/api/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert progress(client, profile["id"])["finished"] == []
    assert listed_levels(client, profile["id"]) == {}


def test_step_is_not_locked_behind_a_skill_already_listed(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 1})

    steps = client.get(f"/api/profiles/{profile['id']}/path").json()["steps"]

    order = [step["name"] for step in steps]
    assert order.index("Python") < order.index("Flask")
    assert next(step for step in steps if step["name"] == "Flask")["blocked_by"] == []
    finish(client, profile["id"], FLASK)


def test_finishing_a_step_can_shorten_a_similar_one(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/goal-skills/{JAVASCRIPT}", json={"target_level": 2})

    change = finish(client, profile["id"], PYTHON)["change"]

    (resized,) = change["resized"]
    assert resized["name"] == "JavaScript"
    assert resized["hours_after"] < resized["hours_before"]


def test_steps_from_an_earlier_goal_do_not_count(
    client: TestClient, profile: dict[str, Any]
) -> None:
    finish(client, profile["id"], PROMPTS)

    client.patch(f"/api/profiles/{profile['id']}", json={"goal_title": "Docker"})

    data = progress(client, profile["id"])
    (finished,) = data["finished"]
    assert finished["on_goal"] is False
    assert (data["done_hours"], data["percent"]) == (0, 0)


def test_goal_met_from_the_start_is_complete(client: TestClient, profile: dict[str, Any]) -> None:
    rows = client.get(f"/api/profiles/{profile['id']}/goal-skills").json()
    for row in rows:
        client.put(f"/api/profiles/{profile['id']}/skills/{row['skill_id']}", json={"level": 4})

    data = progress(client, profile["id"])

    assert data["next_step"] is None
    assert data["percent"] == 100


def test_deleting_a_profile_removes_its_finished_steps(
    client: TestClient, profile: dict[str, Any]
) -> None:
    finish(client, profile["id"], PYTHON)

    assert client.delete(f"/api/profiles/{profile['id']}").status_code == 204
