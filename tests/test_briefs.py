from typing import Any

import httpx2
import openai
from fakes import FakeClient, llm_with, response
from fastapi.testclient import TestClient

from skillpath.briefs import Brief

JAVASCRIPT, EXPRESS, DOCKER, PYTHON, FASTAPI = 7, 49, 13, 75, 430

BRIEF = Brief(
    carries_over=["Functions are values in both.", "Both have a package manager."],
    traps=["Indentation is syntax.", "No implicit type coercion.", "Truthiness differs."],
    first_exercise="Write a script that reads a JSON file and prints one field.",
)
TIMEOUT = openai.APITimeoutError(
    request=httpx2.Request("POST", "https://api.openai.com/v1/responses")
)


def agent_says(client: TestClient, outcome: object) -> FakeClient:
    fake = FakeClient(outcome)
    client.app.state.llm = llm_with(fake)  # type: ignore[attr-defined]
    return fake


def brief(client: TestClient, profile_id: int, skill_id: int) -> dict[str, Any]:
    result = client.post(f"/api/profiles/{profile_id}/path/steps/{skill_id}/brief")
    assert result.status_code == 200, result.text
    data: dict[str, Any] = result.json()
    return data


def test_brief_builds_on_the_strongest_similar_skill(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{JAVASCRIPT}", json={"level": 3})
    client.put(f"/api/profiles/{profile['id']}/skills/{DOCKER}", json={"level": 4})
    fake = agent_says(client, response(BRIEF))

    data = brief(client, profile["id"], PYTHON)

    assert (data["source"], data["anchor"], data["fallback_reason"]) == (
        "agent",
        "JavaScript",
        None,
    )
    assert data["traps"] == BRIEF.traps
    (call,) = fake.calls
    assert "Skill to learn: Python" in call["input"]
    assert "Anchor: JavaScript, known at Advanced level" in call["input"]
    assert "Ada" not in call["input"]


def test_brief_is_stored_and_survives_an_outage(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{JAVASCRIPT}", json={"level": 3})
    agent_says(client, response(BRIEF))
    brief(client, profile["id"], PYTHON)
    fake = agent_says(client, TIMEOUT)

    data = brief(client, profile["id"], PYTHON)

    assert (data["source"], data["traps"]) == ("agent", BRIEF.traps)
    assert fake.calls == []


def test_brief_is_written_again_when_the_anchor_changes(
    client: TestClient, profile: dict[str, Any]
) -> None:
    agent_says(client, response(BRIEF))
    assert brief(client, profile["id"], PYTHON)["anchor"] is None
    client.put(f"/api/profiles/{profile['id']}/skills/{JAVASCRIPT}", json={"level": 3})
    fake = agent_says(client, response(BRIEF))

    data = brief(client, profile["id"], PYTHON)

    assert data["anchor"] == "JavaScript"
    assert len(fake.calls) == 1


def test_failed_call_gives_a_brief_from_the_rules(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{EXPRESS}", json={"level": 3})
    client.put(f"/api/profiles/{profile['id']}/skills/{PYTHON}", json={"level": 2})
    agent_says(client, TIMEOUT)

    data = brief(client, profile["id"], FASTAPI)

    assert (data["source"], data["anchor"]) == ("rules", "Express.js")
    assert data["fallback_reason"] == "the model took too long to answer"
    assert data["traps"] == []
    assert "Express.js at advanced level" in data["carries_over"][0]
    assert data["carries_over"][1] == "It builds on Python, REST API, which you already have."
    assert "FastAPI" in data["first_exercise"]


def test_rules_brief_is_not_stored(client: TestClient, profile: dict[str, Any]) -> None:
    brief(client, profile["id"], PYTHON)
    fake = agent_says(client, response(BRIEF))

    data = brief(client, profile["id"], PYTHON)

    assert data["source"] == "agent"
    assert len(fake.calls) == 1


def test_agent_builds_on_the_strongest_listed_skill_when_none_is_similar(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{EXPRESS}", json={"level": 3})
    client.put(f"/api/profiles/{profile['id']}/goal-skills/{DOCKER}", json={"target_level": 1})
    linux = client.get("/api/skills", params={"q": "linux"}).json()[0]["id"]

    # The rules cannot bridge from an unrelated skill, so they do not name one.
    agent_says(client, TIMEOUT)
    assert brief(client, profile["id"], linux)["anchor"] is None

    agent_says(client, response(BRIEF))
    assert brief(client, profile["id"], linux)["anchor"] == "Express.js"


def test_rules_brief_with_nothing_related_says_so(
    client: TestClient, profile: dict[str, Any]
) -> None:
    data = brief(client, profile["id"], PYTHON)

    assert (data["source"], data["anchor"]) == ("rules", None)
    assert data["carries_over"] == [
        "Nothing on your profile is closely related, so plan for the full time."
    ]


def test_rules_exercise_does_not_assume_an_install(
    client: TestClient, profile: dict[str, Any]
) -> None:
    prompts = client.get("/api/skills", params={"q": "prompt engineering"}).json()[0]["id"]

    data = brief(client, profile["id"], prompts)

    assert data["first_exercise"].startswith("Find the smallest Prompt Engineering example")


def test_brief_for_a_skill_off_the_path_is_a_404(
    client: TestClient, profile: dict[str, Any]
) -> None:
    api = client.post(f"/api/profiles/{profile['id']}/path/steps/{DOCKER}/brief")
    page = client.post(f"/profiles/{profile['id']}/path/steps/{2**63}/brief")

    assert (api.status_code, page.status_code) == (404, 404)


def test_page_shows_the_brief_under_the_step(client: TestClient, profile: dict[str, Any]) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{JAVASCRIPT}", json={"level": 3})
    agent_says(client, response(BRIEF))

    page = client.get(f"/profiles/{profile['id']}").text
    partial = client.post(f"/profiles/{profile['id']}/path/steps/{PYTHON}/brief").text

    assert f'id="brief-{PYTHON}"' in page
    assert "From the agent" in partial
    assert "<strong>JavaScript</strong>" in partial
    assert "Indentation is syntax." in partial


def test_page_brief_without_the_agent_says_why(client: TestClient, profile: dict[str, Any]) -> None:
    partial = client.post(f"/profiles/{profile['id']}/path/steps/{PYTHON}/brief").text

    assert "Rule-based" in partial
    assert "The agent was not used: no API key is set." in partial
    assert "Traps" not in partial


def test_deleting_a_profile_removes_its_briefs(client: TestClient, profile: dict[str, Any]) -> None:
    agent_says(client, response(BRIEF))
    brief(client, profile["id"], PYTHON)

    assert client.delete(f"/api/profiles/{profile['id']}").status_code == 204
