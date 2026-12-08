import math
from collections import defaultdict
from collections.abc import Mapping
from enum import StrEnum
from graphlib import TopologicalSorter
from typing import Final

from pydantic import BaseModel

from skillpath.curriculum import Curriculum
from skillpath.goals import effective_levels, known_levels, target_levels
from skillpath.models import Level, Profile

# Hours to move up one level, for a skill of average size.
LEVEL_HOURS: Final = {
    Level.BEGINNER: 15,
    Level.INTERMEDIATE: 30,
    Level.ADVANCED: 60,
    Level.EXPERT: 120,
}
TRANSFER_DISCOUNT: Final = 0.3
TRANSFER_MIN_LEVEL: Final = Level.INTERMEDIATE


class StepReason(StrEnum):
    GOAL = "goal"
    PREREQUISITE = "prerequisite"


class Step(BaseModel):
    position: int
    skill_id: int
    name: str
    from_level: Level | None
    to_level: Level
    hours: int
    reason: StepReason
    needed_for: list[str]
    blocked_by: list[str]
    shortened_by: str | None


class LearningPath(BaseModel):
    steps: list[Step]
    total_hours: int
    weeks: int


class RoleFit(BaseModel):
    """How far the profile is from one role template."""

    name: str
    steps: int
    hours: int
    weeks: int


def path_for(profile: Profile, curriculum: Curriculum) -> LearningPath:
    return build_path(
        known_levels(profile),
        target_levels(profile, curriculum.graph),
        curriculum,
        weekly_hours=profile.weekly_hours,
    )


def closest_roles(profile: Profile, curriculum: Curriculum) -> list[RoleFit]:
    """Every role template, the one with the least left to learn first."""
    known = known_levels(profile)
    fits = []
    for role in curriculum.roles:
        path = build_path(known, role.targets, curriculum, weekly_hours=profile.weekly_hours)
        fits.append(
            RoleFit(name=role.name, steps=len(path.steps), hours=path.total_hours, weeks=path.weeks)
        )
    return sorted(fits, key=lambda fit: (fit.hours, fit.name))


def build_path(
    known: Mapping[int, Level],
    targets: Mapping[int, Level],
    curriculum: Curriculum,
    *,
    weekly_hours: float,
) -> LearningPath:
    """Order the missing skills so that every prerequisite comes before what needs it."""
    graph = curriculum.graph
    levels = effective_levels(known, curriculum)
    wanted = {
        skill_id: level for skill_id, level in targets.items() if levels.get(skill_id, 0) < level
    }
    goal_ids = set(wanted)

    # Pull in prerequisites the developer has never touched, as beginner steps.
    needed_for: defaultdict[int, set[int]] = defaultdict(set)
    pending = list(wanted)
    while pending:
        skill_id = pending.pop()
        for prerequisite in curriculum.prerequisites(skill_id):
            if prerequisite in levels:
                continue
            needed_for[prerequisite].add(skill_id)
            if prerequisite not in wanted:
                wanted[prerequisite] = Level.BEGINNER
                pending.append(prerequisite)

    hours: dict[int, int] = {}
    shortened_by: dict[int, str | None] = {}
    for skill_id, level in wanted.items():
        hours[skill_id], shortened_by[skill_id] = _estimate(skill_id, level, levels, curriculum)

    # The whole chain below a step, so a step never overtakes one it would be inferred from.
    blockers = {skill_id: curriculum.foundations(skill_id) & wanted.keys() for skill_id in wanted}
    sorter = TopologicalSorter(blockers)
    sorter.prepare()
    order: list[int] = []
    while sorter.is_active():
        # Among steps that are unlocked together, do the short ones first.
        ready = sorted(sorter.get_ready(), key=lambda sid: (hours[sid], graph[sid].name.casefold()))
        order.extend(ready)
        sorter.done(*ready)

    steps = [
        Step(
            position=position,
            skill_id=skill_id,
            name=graph[skill_id].name,
            from_level=levels.get(skill_id),
            to_level=wanted[skill_id],
            hours=hours[skill_id],
            reason=StepReason.GOAL if skill_id in goal_ids else StepReason.PREREQUISITE,
            needed_for=sorted(graph[sid].name for sid in needed_for[skill_id]),
            # A step lower in the chain only has to come first while its level is not listed.
            blocked_by=sorted(graph[sid].name for sid in blockers[skill_id] - known.keys()),
            shortened_by=shortened_by[skill_id],
        )
        for position, skill_id in enumerate(order, start=1)
    ]
    total = sum(step.hours for step in steps)
    return LearningPath(steps=steps, total_hours=total, weeks=math.ceil(total / weekly_hours))


def _estimate(
    skill_id: int, target: Level, levels: Mapping[int, Level], curriculum: Curriculum
) -> tuple[int, str | None]:
    """Hours for the step, and the similar skill that shortened it, if any."""
    start = levels.get(skill_id, 0)
    base = sum(LEVEL_HOURS[level] for level in Level if start < level <= target)
    effort = base * curriculum.weight(skill_id)

    transferable = [
        similar
        for similar in curriculum.similar(skill_id)
        if levels.get(similar, 0) >= TRANSFER_MIN_LEVEL
    ]
    if not transferable:
        return round(effort), None
    best = max(transferable, key=lambda sid: (levels[sid], curriculum.graph[sid].name))
    return round(effort * (1 - TRANSFER_DISCOUNT)), curriculum.graph[best].name
