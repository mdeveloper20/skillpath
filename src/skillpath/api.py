from fastapi import APIRouter, HTTPException, status

from skillpath import goals, paths, profiles
from skillpath.deps import CurriculumDep, GraphDep, ProfileDep, SessionDep, SkillDep
from skillpath.goals import GoalSkillRead
from skillpath.models import GoalSkillEntry, ProfileCreate, ProfileRead, ProfileUpdate, SkillEntry
from skillpath.paths import LearningPath
from skillpath.skills import Skill

router = APIRouter()


@router.get("/skills", tags=["skills"])
def list_skills(graph: GraphDep, q: str | None = None) -> list[Skill]:
    return graph.search(q) if q else list(graph)


@router.get("/profiles", tags=["profiles"])
def list_profiles(session: SessionDep, graph: GraphDep) -> list[ProfileRead]:
    return [profiles.read_profile(profile, graph) for profile in profiles.list_profiles(session)]


@router.post("/profiles", status_code=status.HTTP_201_CREATED, tags=["profiles"])
def create_profile(
    data: ProfileCreate, session: SessionDep, curriculum: CurriculumDep
) -> ProfileRead:
    profile = profiles.create_profile(session, data, curriculum)
    return profiles.read_profile(profile, curriculum.graph)


@router.get("/profiles/{profile_id}", tags=["profiles"])
def get_profile(profile: ProfileDep, graph: GraphDep) -> ProfileRead:
    return profiles.read_profile(profile, graph)


@router.patch("/profiles/{profile_id}", tags=["profiles"])
def update_profile(
    data: ProfileUpdate, profile: ProfileDep, session: SessionDep, curriculum: CurriculumDep
) -> ProfileRead:
    profiles.update_profile(session, profile, data, curriculum)
    return profiles.read_profile(profile, curriculum.graph)


@router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["profiles"])
def delete_profile(profile: ProfileDep, session: SessionDep) -> None:
    profiles.delete_profile(session, profile)


@router.put("/profiles/{profile_id}/skills/{skill_id}", tags=["profiles"])
def set_skill(
    entry: SkillEntry, profile: ProfileDep, skill: SkillDep, session: SessionDep, graph: GraphDep
) -> ProfileRead:
    profiles.set_skill(session, profile, skill, entry)
    return profiles.read_profile(profile, graph)


@router.delete(
    "/profiles/{profile_id}/skills/{skill_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["profiles"],
)
def remove_skill(skill_id: int, profile: ProfileDep, session: SessionDep) -> None:
    if not profiles.remove_skill(session, profile, skill_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill is not on this profile")


@router.get("/profiles/{profile_id}/goal-skills", tags=["gap analysis"])
def list_goal_skills(profile: ProfileDep, curriculum: CurriculumDep) -> list[GoalSkillRead]:
    return goals.read_goal_skills(profile, curriculum)


@router.post("/profiles/{profile_id}/goal-skills/suggest", tags=["gap analysis"])
def suggest_goal_skills(
    profile: ProfileDep, session: SessionDep, curriculum: CurriculumDep
) -> list[GoalSkillRead]:
    goals.refresh_suggestions(session, profile, curriculum)
    return goals.read_goal_skills(profile, curriculum)


@router.put("/profiles/{profile_id}/goal-skills/{skill_id}", tags=["gap analysis"])
def set_goal_skill(
    entry: GoalSkillEntry,
    profile: ProfileDep,
    skill: SkillDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> list[GoalSkillRead]:
    goals.set_goal_skill(session, profile, skill, entry)
    return goals.read_goal_skills(profile, curriculum)


@router.delete(
    "/profiles/{profile_id}/goal-skills/{skill_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["gap analysis"],
)
def remove_goal_skill(skill_id: int, profile: ProfileDep, session: SessionDep) -> None:
    if not goals.remove_goal_skill(session, profile, skill_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill is not part of this goal")


@router.get("/profiles/{profile_id}/path", tags=["learning path"])
def get_path(profile: ProfileDep, curriculum: CurriculumDep) -> LearningPath:
    return paths.path_for(profile, curriculum)
