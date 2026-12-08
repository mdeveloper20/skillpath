from collections.abc import Sequence

from sqlmodel import Session, col, select

from skillpath import goals
from skillpath.curriculum import Curriculum
from skillpath.models import (
    Level,
    Profile,
    ProfileCreate,
    ProfileRead,
    ProfileSkill,
    ProfileSkillRead,
    ProfileUpdate,
    SkillEntry,
)
from skillpath.skills import Skill, SkillGraph


def list_profiles(session: Session) -> Sequence[Profile]:
    return session.exec(select(Profile).order_by(col(Profile.name))).all()


def create_profile(session: Session, data: ProfileCreate, curriculum: Curriculum) -> Profile:
    profile = Profile.model_validate(data)
    session.add(profile)
    session.commit()
    goals.refresh_suggestions(session, profile, curriculum)
    return profile


def update_profile(
    session: Session, profile: Profile, data: ProfileUpdate, curriculum: Curriculum
) -> Profile:
    goal_before = (profile.goal_kind, profile.goal_title, profile.goal_details)
    profile.sqlmodel_update(data.model_dump(exclude_unset=True, exclude_none=True))
    session.add(profile)
    session.commit()
    session.refresh(profile)
    if (profile.goal_kind, profile.goal_title, profile.goal_details) != goal_before:
        goals.refresh_suggestions(session, profile, curriculum)
    return profile


def delete_profile(session: Session, profile: Profile) -> None:
    session.delete(profile)
    session.commit()


def set_skill(session: Session, profile: Profile, skill: Skill, entry: SkillEntry) -> None:
    """Add the skill to the profile, or update its level and years if already there."""
    row = session.get(ProfileSkill, (profile.id, skill.id))
    if row is None:
        row = ProfileSkill(profile=profile, skill_id=skill.id, level=entry.level, years=entry.years)
    else:
        row.level, row.years = entry.level, entry.years
    session.add(row)
    _settle_steps(session, profile, skill.id, level=entry.level)
    session.commit()
    session.refresh(profile)


def remove_skill(session: Session, profile: Profile, skill_id: int) -> bool:
    # Looked up among the loaded rows: an id past SQLite's integer range cannot be bound.
    row = next((skill for skill in profile.skills if skill.skill_id == skill_id), None)
    if row is None:
        return False
    session.delete(row)
    _settle_steps(session, profile, skill_id)
    session.commit()
    session.refresh(profile)
    return True


def _settle_steps(
    session: Session, profile: Profile, skill_id: int, *, level: Level | None = None
) -> None:
    """A hand edit drops the finished steps it contradicts and puts the rest out of undo's reach."""
    for step in profile.completed_steps:
        if step.skill_id != skill_id:
            continue
        if level is None or step.to_level > level:
            session.delete(step)
        else:
            step.skill_edited = True
            session.add(step)


def read_profile(profile: Profile, graph: SkillGraph) -> ProfileRead:
    skills = [
        ProfileSkillRead(
            skill_id=row.skill_id,
            name=graph[row.skill_id].name,
            category=graph.category(row.skill_id).name,
            level=row.level,
            years=row.years,
        )
        for row in profile.skills
        # Skip entries whose skill was dropped from the graph file.
        if row.skill_id in graph
    ]
    skills.sort(key=lambda skill: (skill.category.casefold(), skill.name.casefold()))
    return ProfileRead.model_validate(profile, update={"skills": skills})
