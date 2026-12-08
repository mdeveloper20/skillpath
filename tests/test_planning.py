from typing import Any

import httpx2
import openai
from fakes import FakeClient, llm_with, response
from fastapi.testclient import TestClient

from skillpath.models import Level
from skillpath.planning import Action, AgentAnswer, AgentEdit

DOCKER, POSTGRESQL, FLASK, PYTHON = 13, 14, 58, 75


def agent_says(client: TestClient, outcome: object) -> FakeClient:
    fake = FakeClient(outcome)
    client.app.state.llm = llm_with(fake)  # type: ignore[attr-defined]
    return fake


def edit(skill: str, action: Action = Action.SET, level: Level = Level.INTERMEDIATE) -> AgentEdit:
    return AgentEdit(skill=skill, action=action, target_level=level, reason=f"About {skill}.")


def propose(client: TestClient, profile_id: int, text: str) -> dict[str, Any]:
    response = client.post(f"/api/profiles/{profile_id}/goal-skills/propose", json={"text": text})
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


def targets(client: TestClient, profile_id: int) -> dict[int, int]:
    rows = client.get(f"/api/profiles/{profile_id}/goal-skills").json()
    return {row["skill_id"]: row["target_level"] for row in rows}


def test_agent_edits_are_proposed_with_their_reasons(
    client: TestClient, profile: dict[str, Any]
) -> None:
    answer = AgentAnswer(
        summary="Services first.",
        edits=[edit("Docker", level=Level.BEGINNER), edit("Flask", Action.REMOVE)],
    )
    agent_says(client, response(answer))

    proposal = propose(client, profile["id"], "Services first, and containers.")

    assert (proposal["source"], proposal["fallback_reason"]) == ("agent", None)
    docker, flask = proposal["edits"]
    assert (docker["skill_id"], docker["target_level"], docker["current_target"]) == (
        DOCKER,
        1,
        None,
    )
    assert (flask["skill_id"], flask["target_level"], flask["current_target"]) == (FLASK, None, 1)
    assert docker["reason"] == "About Docker."


def test_proposing_saves_nothing(client: TestClient, profile: dict[str, Any]) -> None:
    before = targets(client, profile["id"])
    agent_says(client, response(AgentAnswer(summary="", edits=[edit("Docker")])))

    propose(client, profile["id"], "Add containers.")

    assert targets(client, profile["id"]) == before


def test_agent_edits_are_checked_against_the_rules(
    client: TestClient, profile: dict[str, Any]
) -> None:
    answer = AgentAnswer(
        summary="",
        edits=[
            edit("Quantum Basket Weaving"),
            edit("Postgres"),
            edit("PostgreSQL", level=Level.EXPERT),
            edit("Python"),
            edit("Docker", Action.REMOVE),
        ],
    )
    agent_says(client, response(answer))

    proposal = propose(client, profile["id"], "Anything.")

    # Left out: an invented skill, a repeat, a level already set, a removal of nothing.
    assert [(e["skill_id"], e["target_level"]) for e in proposal["edits"]] == [(POSTGRESQL, 2)]


def test_prompt_carries_the_request_but_not_the_name(
    client: TestClient, profile: dict[str, Any]
) -> None:
    fake = agent_says(client, response(AgentAnswer(summary="", edits=[])))

    propose(client, profile["id"], "Focus on web services.")

    (call,) = fake.calls
    assert "Focus on web services." in call["input"]
    assert "Kubernetes" in call["input"]
    assert "Ada" not in call["input"]


def test_without_a_key_the_rules_answer(client: TestClient, profile: dict[str, Any]) -> None:
    proposal = propose(client, profile["id"], "I also need docker and python.")

    assert proposal["source"] == "rules"
    assert proposal["fallback_reason"] == "no API key is set"
    # Python is already part of the goal.
    assert [e["skill_id"] for e in proposal["edits"]] == [DOCKER]


def test_failed_call_falls_back_to_the_rules(client: TestClient, profile: dict[str, Any]) -> None:
    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
    agent_says(client, openai.APITimeoutError(request=request))

    proposal = propose(client, profile["id"], "Add k8s.")

    assert proposal["source"] == "rules"
    assert proposal["fallback_reason"] == "the model took too long to answer"
    assert [e["name"] for e in proposal["edits"]] == ["Kubernetes"]


def test_rules_leave_out_where_the_developer_comes_from(
    client: TestClient, profile: dict[str, Any]
) -> None:
    proposal = propose(client, profile["id"], "I come from Node and want Docker first.")

    assert [e["name"] for e in proposal["edits"]] == ["Docker"]


def test_rules_leave_out_what_the_developer_knows(
    client: TestClient, profile: dict[str, Any]
) -> None:
    client.put(f"/api/profiles/{profile['id']}/skills/{DOCKER}", json={"level": 3})

    proposal = propose(client, profile["id"], "Add docker and k8s.")

    assert [e["name"] for e in proposal["edits"]] == ["Kubernetes"]


def test_rules_say_so_when_nothing_is_named(client: TestClient, profile: dict[str, Any]) -> None:
    proposal = propose(client, profile["id"], "Make it faster somehow.")

    assert proposal["edits"] == []
    assert "No new skill" in proposal["summary"]


def test_edits_are_applied_together(client: TestClient, profile: dict[str, Any]) -> None:
    edits = [
        {"skill_id": DOCKER, "target_level": 3},
        {"skill_id": PYTHON, "target_level": 4},
        {"skill_id": FLASK, "target_level": None},
    ]

    response = client.post(
        f"/api/profiles/{profile['id']}/goal-skills/apply", json={"edits": edits}
    )

    assert response.status_code == 200
    after = targets(client, profile["id"])
    assert (after[DOCKER], after[PYTHON]) == (3, 4)
    assert FLASK not in after
    sources = {row["skill_id"]: row["source"] for row in response.json()}
    assert sources[DOCKER] == "manual"


def test_one_unknown_skill_stops_every_edit(client: TestClient, profile: dict[str, Any]) -> None:
    before = targets(client, profile["id"])
    edits = [{"skill_id": DOCKER, "target_level": 3}, {"skill_id": 2**63, "target_level": 1}]

    response = client.post(
        f"/api/profiles/{profile['id']}/goal-skills/apply", json={"edits": edits}
    )

    assert response.status_code == 422
    assert targets(client, profile["id"]) == before


def test_blank_request_is_rejected(client: TestClient, profile: dict[str, Any]) -> None:
    response = client.post(
        f"/api/profiles/{profile['id']}/goal-skills/propose", json={"text": "   "}
    )

    assert response.status_code == 422


def test_page_shows_the_proposal_and_applies_the_ticked_edits(
    client: TestClient, profile: dict[str, Any]
) -> None:
    agent_says(client, response(AgentAnswer(summary="Containers.", edits=[edit("Docker")])))

    proposal = client.post(
        f"/profiles/{profile['id']}/goal-skills/propose", data={"text": "Add containers."}
    )

    assert "From the agent" in proposal.text
    assert "About Docker." in proposal.text
    value = '{"skill_id": 13, "target_level": 2}'
    assert f"value='{value}'" in proposal.text

    applied = client.post(f"/profiles/{profile['id']}/goal-skills/apply", data={"edits": [value]})

    assert applied.status_code == 200
    assert "<strong>Added:</strong>" in applied.text
    assert targets(client, profile["id"])[DOCKER] == 2


def test_page_says_when_it_runs_on_rules_alone(client: TestClient, profile: dict[str, Any]) -> None:
    page = client.get(f"/profiles/{profile['id']}").text
    proposal = client.post(
        f"/profiles/{profile['id']}/goal-skills/propose", data={"text": "Add docker."}
    )

    assert "Rule-based mode: no API key is set." in page
    assert "The agent was not used: no API key is set." in proposal.text


def test_applying_nothing_changes_nothing(client: TestClient, profile: dict[str, Any]) -> None:
    before = targets(client, profile["id"])

    response = client.post(f"/profiles/{profile['id']}/goal-skills/apply", data={})

    assert response.status_code == 200
    assert targets(client, profile["id"]) == before
