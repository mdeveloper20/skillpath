from datetime import UTC, date, datetime
from typing import Any

from fastapi.testclient import TestClient

from skillpath.exports import as_calendar, as_markdown
from skillpath.models import GoalKind, Level, Profile
from skillpath.paths import LearningPath, Step, StepReason
from skillpath.schedule import next_monday, weekly_plan

NOW = datetime(2026, 12, 8, 9, 30, tzinfo=UTC)


def path_of(*hours: int) -> LearningPath:
    steps = [
        Step(
            position=position,
            skill_id=position,
            name=f"Skill {position}",
            from_level=None,
            to_level=Level.BEGINNER,
            hours=amount,
            reason=StepReason.GOAL,
            needed_for=[],
            blocked_by=[],
            shortened_by=None,
        )
        for position, amount in enumerate(hours, start=1)
    ]
    return LearningPath(steps=steps, total_hours=sum(hours), weeks=0)


def ada() -> Profile:
    return Profile(id=7, name="Ada", goal_kind=GoalKind.STACK, goal_title="Python", weekly_hours=5)


def unfolded(calendar: str) -> list[str]:
    return calendar.replace("\r\n ", "").split("\r\n")


def test_a_step_that_does_not_fit_runs_into_the_next_week() -> None:
    first, second = weekly_plan(path_of(3, 4), weekly_hours=5)

    assert [(step.name, step.hours, step.finishes) for step in first.steps] == [
        ("Skill 1", 3, True),
        ("Skill 2", 2, False),
    ]
    assert [(step.name, step.hours, step.finishes) for step in second.steps] == [
        ("Skill 2", 2, True)
    ]
    assert (first.hours, second.hours) == (5, 2)


def test_fractional_hours_add_up_without_drift() -> None:
    weeks = weekly_plan(path_of(33), weekly_hours=3.3)

    assert len(weeks) == 10
    assert {week.hours for week in weeks} == {3.3}


def test_nothing_left_means_no_weeks() -> None:
    assert weekly_plan(path_of(), weekly_hours=5) == []


def test_a_plan_starts_on_a_monday() -> None:
    assert next_monday(date(2026, 12, 8)) == date(2026, 12, 14)
    assert next_monday(date(2026, 12, 14)) == date(2026, 12, 14)


def test_markdown_lists_the_steps_and_the_weeks() -> None:
    path = path_of(3, 4)

    text = as_markdown(ada(), path, weekly_plan(path, weekly_hours=5))

    assert text.startswith("# Learning path: Python\n")
    assert "1. Skill 1: Not started to Beginner, 3 h" in text
    assert "### Week 2 (2 h)\n\n- Skill 2, 2 h" in text


def test_markdown_says_when_nothing_is_left() -> None:
    assert "No steps left" in as_markdown(ada(), path_of(), [])


def test_calendar_has_one_all_day_event_per_week() -> None:
    weeks = weekly_plan(path_of(3, 4), weekly_hours=5)

    lines = unfolded(as_calendar(ada(), weeks, first_day=date(2026, 12, 14), now=NOW))

    assert (lines[0], lines[-2], lines[-1]) == ("BEGIN:VCALENDAR", "END:VCALENDAR", "")
    assert lines.count("BEGIN:VEVENT") == 2
    assert "DTSTART;VALUE=DATE:20261214" in lines
    assert "DTEND;VALUE=DATE:20261221" in lines
    assert "DTSTART;VALUE=DATE:20261221" in lines
    assert "DTSTAMP:20261208T093000Z" in lines
    # Commas and line breaks are escaped in text values.
    assert "SUMMARY:Week 1: Skill 1\\, Skill 2" in lines
    assert "DESCRIPTION:Skill 1: 3 h\\nSkill 2: 2 h" in lines


def test_long_calendar_lines_are_folded() -> None:
    weeks = weekly_plan(path_of(*[1] * 12), weekly_hours=12)

    calendar = as_calendar(ada(), weeks, first_day=date(2026, 12, 14), now=NOW)

    assert all(len(line.encode()) <= 75 for line in calendar.split("\r\n"))
    summary = next(line for line in unfolded(calendar) if line.startswith("SUMMARY:"))
    assert summary.endswith("Skill 12")


def test_weeks_cover_the_whole_path(client: TestClient, profile: dict[str, Any]) -> None:
    base = f"/api/profiles/{profile['id']}"
    path = client.get(f"{base}/path").json()

    weeks = client.get(f"{base}/path/weeks").json()

    assert sum(week["hours"] for week in weeks) == path["total_hours"]
    assert len(weeks) == path["weeks"]
    assert all(week["hours"] <= profile["weekly_hours"] for week in weeks)


def test_plan_can_be_downloaded(client: TestClient, profile: dict[str, Any]) -> None:
    base = f"/api/profiles/{profile['id']}/path"

    markdown = client.get(f"{base}/weeks.md")
    calendar = client.get(f"{base}/weeks.ics", params={"start": "2027-01-04"})

    assert markdown.headers["content-type"] == "text/markdown; charset=utf-8"
    assert "## Week by week" in markdown.text
    assert calendar.headers["content-type"] == "text/calendar; charset=utf-8"
    assert "attachment" in calendar.headers["content-disposition"]
    assert "DTSTART;VALUE=DATE:20270104\r\n" in calendar.text
    assert client.get(f"{base}/weeks.ics", params={"start": "soon"}).status_code == 422


def test_page_shows_the_weeks_and_the_downloads(
    client: TestClient, profile: dict[str, Any]
) -> None:
    page = client.get(f"/profiles/{profile['id']}").text

    assert "Week by week" in page
    assert f"/api/profiles/{profile['id']}/path/weeks.ics" in page
