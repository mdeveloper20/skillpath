from collections.abc import Iterator
from datetime import date, timedelta
from itertools import groupby
from typing import NamedTuple

from pydantic import BaseModel

from skillpath.paths import LearningPath, Step


class WeekStep(BaseModel):
    skill_id: int
    name: str
    hours: float
    # False when the step runs on into the next week.
    finishes: bool


class Week(BaseModel):
    number: int
    hours: float
    steps: list[WeekStep]


class _Slice(NamedTuple):
    week: int
    step: Step
    minutes: int
    finishes: bool


def weekly_plan(path: LearningPath, weekly_hours: float) -> list[Week]:
    """The path laid out week by week. Like the path, it is computed and never stored."""
    # Whole minutes, so that hours such as 2.5 a week add up without float drift.
    capacity = max(1, round(weekly_hours * 60))
    weeks = []
    for number, group in groupby(_slices(path, capacity), key=lambda part: part.week):
        parts = list(group)
        steps = [
            WeekStep(
                skill_id=part.step.skill_id,
                name=part.step.name,
                hours=part.minutes / 60,
                finishes=part.finishes,
            )
            for part in parts
        ]
        hours = sum(part.minutes for part in parts) / 60
        weeks.append(Week(number=number, hours=hours, steps=steps))
    return weeks


def next_monday(today: date) -> date:
    """The day a plan made today starts. A Monday starts the same day."""
    return today + timedelta(days=-today.weekday() % 7)


def _slices(path: LearningPath, capacity: int) -> Iterator[_Slice]:
    """Fill each week in path order. A step that does not fit runs on into the next one."""
    week, free = 1, capacity
    for step in path.steps:
        left = step.hours * 60
        while left:
            if not free:
                week, free = week + 1, capacity
            spent = min(left, free)
            left -= spent
            free -= spent
            yield _Slice(week, step, spent, finishes=not left)
