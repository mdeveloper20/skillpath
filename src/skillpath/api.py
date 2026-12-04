from fastapi import APIRouter, HTTPException, status

from skillpath import profiles
from skillpath.deps import GraphDep, ProfileDep, SessionDep, SkillDep
from skillpath.models import ProfileCreate, ProfileRead, ProfileUpdate, SkillEntry
from skillpath.skills import Skill

router = APIRouter()


@router.get("/skills", tags=["skills"])
def list_skills(graph: GraphDep, q: str | None = None) -> list[Skill]:
    return graph.search(q) if q else list(graph)


@router.get("/profiles", tags=["profiles"])
def list_profiles(session: SessionDep, graph: GraphDep) -> list[ProfileRead]:
    return [profiles.read_profile(profile, graph) for profile in profiles.list_profiles(session)]


@router.post("/profiles", status_code=status.HTTP_201_CREATED, tags=["profiles"])
def create_profile(data: ProfileCreate, session: SessionDep, graph: GraphDep) -> ProfileRead:
    return profiles.read_profile(profiles.create_profile(session, data), graph)


@router.get("/profiles/{profile_id}", tags=["profiles"])
def get_profile(profile: ProfileDep, graph: GraphDep) -> ProfileRead:
    return profiles.read_profile(profile, graph)


@router.patch("/profiles/{profile_id}", tags=["profiles"])
def update_profile(
    data: ProfileUpdate, profile: ProfileDep, session: SessionDep, graph: GraphDep
) -> ProfileRead:
    return profiles.read_profile(profiles.update_profile(session, profile, data), graph)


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
