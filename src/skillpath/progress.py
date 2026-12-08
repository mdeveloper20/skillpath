from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from skillpath import paths
from skillpath.curriculum import Curriculum
from skillpath.goals import target_levels
from skillpath.models import CompletedStep, Level, Profile, ProfileSkill
from skillpath.paths import LearningPath, Step


class StepNotOpenError(Exception):
    """The skill is not a step on the current path."""


class StepLockedError(Exception):
    """Other steps have to be finished first."""

    def __init__(self, step: Step) -> None:
        super().__init__(f"{step.name} comes after {', '.join(step.blocked_by)}")
        self.step = step


class StepNotFinishedError(Exception):
    """There is no finished step for the skill."""


class UndoBlockedError(Exception):
    """A later step was finished, or the skill was edited by hand since."""


class FinishedStep(BaseModel):
    skill_id: int
    name: str
    from_level: Level | None
    to_level: Level
    hours: int
    completed_at: datetime
    on_goal: bool
    can_undo: bool


class Progress(BaseModel):
    next_step: Step | None
    finished: list[FinishedStep]
    done_hours: int
    remaining_hours: int
    percent: int
    weeks_left: int


class ResizedStep(BaseModel):
    name: str
    hours_before: int
    hours_after: int


class PathChange(BaseModel):
    """What one edit did to the path."""

    finished: list[str]
    reopened: list[str]
    added: list[str]
    removed: list[str]
    resized: list[ResizedStep]
    hours_before: int
    hours_after: int
    weeks_before: int
    weeks_after: int


class StepOutcome(BaseModel):
    progress: Progress
    change: PathChange | None


@dataclass(frozen=True, slots=True)
class Snapshot:
    path: LearningPath
    # Skill id of every finished step, by row id.
    finished: dict[int, int]


def snapshot(profile: Profile, curriculum: Curriculum) -> Snapshot:
    """Take this before an edit, and pass it to `change_since` after."""
    return Snapshot(
        path=paths.path_for(profile, curriculum),
        finished={row.id: row.skill_id for row in profile.completed_steps if row.id is not None},
    )


def change_since(before: Snapshot, profile: Profile, curriculum: Curriculum) -> PathChange | None:
    graph = curriculum.graph
    after = snapshot(profile, curriculum)
    old = {step.skill_id: step for step in before.path.steps}
    new = {step.skill_id: step for step in after.path.steps}
    finished = {after.finished[row_id] for row_id in after.finished.keys() - before.finished.keys()}
    reopened = {
        before.finished[row_id] for row_id in before.finished.keys() - after.finished.keys()
    } & new.keys()

    change = PathChange(
        finished=sorted(graph[skill_id].name for skill_id in finished if skill_id in graph),
        reopened=sorted(new[skill_id].name for skill_id in reopened),
        added=[step.name for step in new.values() if step.skill_id not in old.keys() | reopened],
        removed=[step.name for step in old.values() if step.skill_id not in new.keys() | finished],
        resized=[
            ResizedStep(name=step.name, hours_before=old[skill_id].hours, hours_after=step.hours)
            for skill_id, step in new.items()
            if skill_id in old and old[skill_id].hours != step.hours
        ],
        hours_before=before.path.total_hours,
        hours_after=after.path.total_hours,
        weeks_before=before.path.weeks,
        weeks_after=after.path.weeks,
    )
    unchanged = (
        before.finished == after.finished
        and old.keys() == new.keys()
        and not change.resized
        and change.weeks_before == change.weeks_after
    )
    return None if unchanged else change


def read_progress(profile: Profile, path: LearningPath, curriculum: Curriculum) -> Progress:
    """Where the profile stands on its path. Only steps on the current goal's skills count."""
    graph = curriculum.graph
    targets = target_levels(profile, graph)
    on_goal = set(targets)
    for skill_id in targets:
        on_goal |= curriculum.foundations(skill_id)
    rows = sorted(
        (row for row in profile.completed_steps if row.skill_id in graph),
        key=lambda row: row.id or 0,
        reverse=True,
    )
    newest = _newest_step(profile)
    finished = [
        FinishedStep(
            skill_id=row.skill_id,
            name=graph[row.skill_id].name,
            from_level=row.from_level,
            to_level=row.to_level,
            hours=row.hours,
            completed_at=row.completed_at,
            on_goal=row.skill_id in on_goal,
            can_undo=row is newest and not row.skill_edited,
        )
        for row in rows
    ]

    done = sum(step.hours for step in finished if step.on_goal)
    total = done + path.total_hours
    # With nothing left and nothing recorded, a goal that has skills was met from the start.
    percent = round(100 * done / total) if total else (100 if targets else 0)
    return Progress(
        next_step=path.steps[0] if path.steps else None,
        finished=finished,
        done_hours=done,
        remaining_hours=path.total_hours,
        percent=percent,
        weeks_left=path.weeks,
    )


def complete_step(
    session: Session, profile: Profile, skill_id: int, curriculum: Curriculum
) -> CompletedStep:
    """Record the step as finished and raise the skill on the profile to the step's level."""
    path = paths.path_for(profile, curriculum)
    step = next((step for step in path.steps if step.skill_id == skill_id), None)
    if step is None:
        raise StepNotOpenError
    if step.blocked_by:
        raise StepLockedError(step)

    skill = _listed_skill(profile, skill_id)
    completed = CompletedStep(
        profile=profile,
        skill_id=skill_id,
        listed_before=skill.level if skill else None,
        from_level=step.from_level,
        to_level=step.to_level,
        hours=step.hours,
    )
    if skill is None:
        skill = ProfileSkill(profile=profile, skill_id=skill_id, level=step.to_level)
    else:
        skill.level = step.to_level
    session.add_all([completed, skill])
    try:
        session.commit()
    except IntegrityError:
        # Another request finished the same step first.
        session.rollback()
        raise StepNotOpenError from None
    session.refresh(profile)
    return completed


def undo_step(session: Session, profile: Profile, skill_id: int) -> None:
    """Take back the newest finished step and restore the level it started from.

    Steps come back in reverse order only. Taking one from the middle would leave later
    steps standing on a level that is gone.
    """
    if all(row.skill_id != skill_id for row in profile.completed_steps):
        raise StepNotFinishedError
    last = _newest_step(profile)
    skill = _listed_skill(profile, skill_id)
    if last is None or last.skill_id != skill_id or last.skill_edited or skill is None:
        raise UndoBlockedError

    if last.listed_before is None:
        session.delete(skill)
    else:
        skill.level = last.listed_before
        session.add(skill)
    session.delete(last)
    session.commit()
    session.refresh(profile)


def _newest_step(profile: Profile) -> CompletedStep | None:
    return max(profile.completed_steps, key=lambda row: row.id or 0, default=None)


def _listed_skill(profile: Profile, skill_id: int) -> ProfileSkill | None:
    return next((row for row in profile.skills if row.skill_id == skill_id), None)
