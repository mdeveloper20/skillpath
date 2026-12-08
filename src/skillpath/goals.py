import re
from collections.abc import Iterable, Mapping
from enum import StrEnum

from sqlmodel import Session

from skillpath.curriculum import Curriculum
from skillpath.models import (
    GoalEdit,
    GoalKind,
    GoalSkill,
    GoalSkillEntry,
    GoalSkillSource,
    Level,
    Profile,
)
from skillpath.skills import Skill, SkillGraph

# "from Express to FastAPI" names where the developer starts, not what to learn.
_STARTING_POINT = re.compile(r"\bfrom\b.*?\bto\b", re.IGNORECASE)


class GapStatus(StrEnum):
    MET = "met"
    BELOW = "below"
    MISSING = "missing"


class GoalSkillRead(GoalSkillEntry):
    skill_id: int
    name: str
    category: str
    current_level: Level | None
    inferred_from: str | None
    source: GoalSkillSource
    status: GapStatus


def known_levels(profile: Profile) -> dict[int, Level]:
    return {row.skill_id: row.level for row in profile.skills}


def target_levels(profile: Profile, graph: SkillGraph) -> dict[int, Level]:
    return {row.skill_id: row.target_level for row in profile.goal_skills if row.skill_id in graph}


def effective_levels(known: Mapping[int, Level], curriculum: Curriculum) -> dict[int, Level]:
    """Listed skills plus what they build on.

    A foundation the developer did not list counts at the level of the strongest listed
    skill above it, so a MySQL user is not sent back to learn SQL. A listed level always wins.
    """
    levels = dict(known)
    for skill_id, level in known.items():
        for foundation in curriculum.foundations(skill_id) - known.keys():
            levels[foundation] = max(level, levels.get(foundation, level))
    return levels


def read_goal_skills(profile: Profile, curriculum: Curriculum) -> list[GoalSkillRead]:
    """Every goal skill with how the profile stands against it. Gaps are the ones not met."""
    graph = curriculum.graph
    known = known_levels(profile)
    levels = effective_levels(known, curriculum)
    rows = [
        GoalSkillRead(
            skill_id=row.skill_id,
            name=graph[row.skill_id].name,
            category=graph.category(row.skill_id).name,
            target_level=row.target_level,
            current_level=levels.get(row.skill_id),
            inferred_from=_inferred_from(row.skill_id, known, curriculum),
            source=row.source,
            status=_status(levels.get(row.skill_id), row.target_level),
        )
        for row in profile.goal_skills
        if row.skill_id in graph
    ]
    rows.sort(key=lambda row: (row.status is GapStatus.MET, row.name.casefold()))
    return rows


def suggest_targets(profile: Profile, curriculum: Curriculum) -> dict[int, Level]:
    """Rule-based guess at what the goal needs: role templates plus skills named in the goal."""
    graph = curriculum.graph
    targets: dict[int, Level] = {}

    if profile.goal_kind is GoalKind.ROLE:
        for role in curriculum.roles:
            if role.matches(profile.goal_title):
                for skill_id, level in role.targets.items():
                    targets[skill_id] = max(level, targets.get(skill_id, level))

    text = _STARTING_POINT.sub(" ", f"{profile.goal_title}\n{profile.goal_details}")
    for skill in curriculum.mentioned(text):
        targets[skill.id] = max(Level.INTERMEDIATE, targets.get(skill.id, Level.INTERMEDIATE))
        if profile.goal_kind is GoalKind.STACK:
            for child in graph.children(skill.id):
                targets.setdefault(child.id, Level.BEGINNER)

    return targets


def refresh_suggestions(session: Session, profile: Profile, curriculum: Curriculum) -> None:
    """Replace suggested goal skills with fresh ones. Skills set by hand are kept."""
    targets = suggest_targets(profile, curriculum)
    for row in list(profile.goal_skills):
        if row.source is GoalSkillSource.SUGGESTED:
            session.delete(row)
        else:
            targets.pop(row.skill_id, None)
    session.flush()
    for skill_id, level in targets.items():
        session.add(
            GoalSkill(
                profile=profile,
                skill_id=skill_id,
                target_level=level,
                source=GoalSkillSource.SUGGESTED,
            )
        )
    session.commit()
    session.refresh(profile)


def set_goal_skill(session: Session, profile: Profile, skill: Skill, entry: GoalSkillEntry) -> None:
    row = session.get(GoalSkill, (profile.id, skill.id))
    if row is None:
        row = GoalSkill(profile=profile, skill_id=skill.id)
    row.target_level = entry.target_level
    row.source = GoalSkillSource.MANUAL
    session.add(row)
    session.commit()
    session.refresh(profile)


def apply_edits(
    session: Session, profile: Profile, edits: Iterable[GoalEdit], graph: SkillGraph
) -> None:
    """Apply every edit or none of them. Raises LookupError for a skill outside the graph."""
    rows = {row.skill_id: row for row in profile.goal_skills}
    for edit in edits:
        if edit.skill_id not in graph:
            session.rollback()
            raise LookupError(f"unknown skill id: {edit.skill_id}")
        row = rows.get(edit.skill_id)
        if edit.target_level is None:
            if row is not None:
                session.delete(rows.pop(edit.skill_id))
            continue
        if row is None:
            row = rows[edit.skill_id] = GoalSkill(profile=profile, skill_id=edit.skill_id)
        row.target_level = edit.target_level
        row.source = GoalSkillSource.MANUAL
        session.add(row)
    session.commit()
    session.refresh(profile)


def remove_goal_skill(session: Session, profile: Profile, skill_id: int) -> bool:
    row = next((goal for goal in profile.goal_skills if goal.skill_id == skill_id), None)
    if row is None:
        return False
    session.delete(row)
    session.commit()
    session.refresh(profile)
    return True


def _inferred_from(skill_id: int, known: Mapping[int, Level], curriculum: Curriculum) -> str | None:
    """Name of the listed skill an unlisted foundation takes its level from."""
    if skill_id in known:
        return None
    graph = curriculum.graph
    built_on_it = [sid for sid in known if skill_id in curriculum.foundations(sid)]
    if not built_on_it:
        return None
    return graph[max(built_on_it, key=lambda sid: (known[sid], graph[sid].name))].name


def _status(current: Level | None, target: Level) -> GapStatus:
    if current is None:
        return GapStatus.MISSING
    return GapStatus.MET if current >= target else GapStatus.BELOW
