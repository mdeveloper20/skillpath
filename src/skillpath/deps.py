from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session

from skillpath.models import Profile
from skillpath.skills import Skill, SkillGraph


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def get_graph(request: Request) -> SkillGraph:
    graph: SkillGraph = request.app.state.skills
    return graph


SessionDep = Annotated[Session, Depends(get_session)]
GraphDep = Annotated[SkillGraph, Depends(get_graph)]


def get_profile(profile_id: int, session: SessionDep) -> Profile:
    profile = session.get(Profile, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return profile


def get_skill(skill_id: int, graph: GraphDep) -> Skill:
    skill = graph.get(skill_id)
    if skill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill not found")
    return skill


ProfileDep = Annotated[Profile, Depends(get_profile)]
SkillDep = Annotated[Skill, Depends(get_skill)]
