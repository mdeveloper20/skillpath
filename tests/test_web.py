from typing import Any

from fastapi.testclient import TestClient

FLASK, PYTHON, FASTAPI = 58, 75, 430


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
    assert '<section id="skills">' in response.text
    assert "Advanced" in response.text


def test_skill_can_be_removed_from_the_page(client: TestClient, profile: dict[str, Any]) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 2})

    response = client.delete(f"/profiles/{profile['id']}/skills/{PYTHON}")

    assert response.status_code == 200
    assert "No skills yet" in response.text


def test_removing_an_unlisted_skill_on_the_page_changes_nothing(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 2})

    for kind in ("skills", "goal-skills"):
        for skill_id in (999999, 2**63, 10**30):
            response = client.delete(f"/profiles/{profile['id']}/{kind}/{skill_id}")

            assert response.status_code == 200
            assert "No skills yet" not in response.text


def test_whole_numbers_show_without_a_decimal(client: TestClient, profile: dict[str, Any]) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 2, "years": 3})
    client.put(f"/api/profiles/{profile['id']}/skills/{FLASK}", json={"level": 1, "years": 1.5})

    page = client.get(f"/profiles/{profile['id']}").text

    assert 'value="6" required' in page
    assert "at 5 hours a week" in page
    assert "<td>3</td>" in page
    assert "<td>1.5</td>" in page


def test_missing_profile_is_a_404(client: TestClient) -> None:
    assert client.get("/profiles/12345").status_code == 404


def test_profile_page_shows_gaps_and_path(client: TestClient, profile: dict[str, Any]) -> None:
    page = client.get(f"/profiles/{profile['id']}").text

    assert "Gap analysis" in page
    assert "Missing" in page
    assert "Learning path" in page
    assert "Goal skill." in page


def test_adding_a_skill_refreshes_gaps_and_path(
    client: TestClient, profile: dict[str, Any]
) -> None:
    response = client.post(
        f"/profiles/{profile['id']}/skills",
        data={"skill_id": str(PYTHON), "level": "4", "years": "5"},
    )

    assert 'id="gaps"' in response.text
    assert 'id="path"' in response.text
    assert "Met" in response.text


def test_goal_skill_form_adds_a_manual_target(client: TestClient, profile: dict[str, Any]) -> None:
    docker = client.get("/api/skills", params={"q": "docker"}).json()[0]["id"]

    response = client.post(
        f"/profiles/{profile['id']}/goal-skills",
        data={"skill_id": str(docker), "target_level": "3"},
    )

    assert response.status_code == 200
    assert "Docker" in response.text
    assert "Manual" in response.text


def test_goal_skill_can_be_removed_from_the_page(
    client: TestClient, profile: dict[str, Any]
) -> None:
    response = client.delete(f"/profiles/{profile['id']}/goal-skills/{PYTHON}")

    assert response.status_code == 200
    rows = client.get(f"/api/profiles/{profile['id']}/goal-skills").json()
    assert PYTHON not in [row["skill_id"] for row in rows]


def test_suggest_button_returns_the_plan(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(f"/profiles/{profile['id']}/goal-skills/suggest")

    assert response.status_code == 200
    assert "FastAPI" in response.text


def profile_form(**changes: str) -> dict[str, str]:
    return {
        "name": "Ada",
        "years_experience": "6",
        "weekly_hours": "5",
        "goal_kind": "stack",
        "goal_title": "Python",
        "goal_details": "",
        **changes,
    }


def test_profile_form_can_clear_goal_details(client: TestClient, profile: dict[str, Any]) -> None:
    url = f"/profiles/{profile['id']}"
    client.post(url, data=profile_form(goal_details="Services first, data later."))

    client.post(url, data=profile_form(goal_details=""))

    assert client.get(f"/api/profiles/{profile['id']}").json()["goal_details"] == ""


def test_saving_the_form_unchanged_keeps_removed_suggestions_removed(client: TestClient) -> None:
    created = client.post(
        "/api/profiles",
        json={
            "name": "Ada",
            "goal_kind": "stack",
            "goal_title": "Python",
            "goal_details": "line one\nline two",
        },
    ).json()
    pandas = client.get("/api/skills", params={"q": "pandas"}).json()[0]["id"]
    client.delete(f"/api/profiles/{created['id']}/goal-skills/{pandas}")

    # A browser sends the same text back with CRLF line ends.
    client.post(
        f"/profiles/{created['id']}",
        data=profile_form(goal_details="line one\r\nline two", years_experience="0"),
    )

    rows = client.get(f"/api/profiles/{created['id']}/goal-skills").json()
    assert "Pandas" not in [row["name"] for row in rows]


def test_form_with_an_unknown_skill_is_rejected(
    client: TestClient, profile: dict[str, Any]
) -> None:
    response = client.post(
        f"/profiles/{profile['id']}/skills",
        data={"skill_id": "999999", "level": "1", "years": "1"},
    )

    assert response.status_code == 422


def test_open_steps_have_a_done_button_and_locked_ones_say_why(
    client: TestClient, profile: dict[str, Any]
) -> None:
    page = client.get(f"/profiles/{profile['id']}").text

    assert "Next up:" in page
    assert f"/path/steps/{PYTHON}/done" in page
    assert f"/path/steps/{FASTAPI}/done" not in page
    assert "Opens after Python, REST API." in page
    assert 'class="notice"' not in page


def test_marking_a_step_done_reports_it(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(f"/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 200
    assert "<strong>Finished:</strong> Python." in response.text
    assert "<h3>Finished</h3>" in response.text
    assert "Undo" in response.text


def test_locked_step_is_refused_on_the_page(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(f"/profiles/{profile['id']}/path/steps/{FASTAPI}/done")

    assert response.status_code == 409


def test_unknown_step_on_the_page_is_a_404(client: TestClient, profile: dict[str, Any]) -> None:
    for skill_id in (999999, -1, 2**63):
        url = f"/profiles/{profile['id']}/path/steps/{skill_id}/done"

        assert client.post(url).status_code == 404
        assert client.delete(url).status_code == 404


def test_undo_out_of_order_is_refused_on_the_page(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.post(f"/profiles/{profile['id']}/path/steps/{PYTHON}/done")
    client.post(f"/profiles/{profile['id']}/path/steps/{FLASK}/done")

    response = client.delete(f"/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert response.status_code == 409


def test_undo_on_the_page_puts_the_step_back(client: TestClient, profile: dict[str, Any]) -> None:
    client.post(f"/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    response = client.delete(f"/profiles/{profile['id']}/path/steps/{PYTHON}/done")

    assert "<strong>Back on the path:</strong> Python." in response.text
    assert "<h3>Finished</h3>" not in response.text


def test_changing_the_goal_reports_what_happened_to_the_path(
    client: TestClient, profile: dict[str, Any]
) -> None:
    response = client.post(
        f"/profiles/{profile['id']}",
        data=profile_form(name="Ada L.", goal_title="Docker"),
        headers={"HX-Request": "true"},
    )

    assert response.status_code == 200
    assert "<strong>Added:</strong>" in response.text
    assert "<strong>Removed:</strong>" in response.text
    assert '<h1 id="profile-name" hx-swap-oob="true">Ada L.</h1>' in response.text


def test_edit_that_leaves_the_path_alone_shows_no_notice(
    client: TestClient, profile: dict[str, Any]
) -> None:
    response = client.post(f"/profiles/{profile['id']}/goal-skills/suggest")

    assert 'class="notice"' not in response.text
