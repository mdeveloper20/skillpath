from collections.abc import Iterator
from typing import Annotated, Final

from fastapi import Depends, HTTPException, Path, Request, status
from sqlmodel import Session

from skillpath.curriculum import Curriculum
from skillpath.llm import LLM
from skillpath.models import Profile
from skillpath.skills import Skill, SkillGraph

SQLITE_MAX_INT: Final = 2**63 - 1


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def get_graph(request: Request) -> SkillGraph:
    graph: SkillGraph = request.app.state.skills
    return graph


def get_curriculum(request: Request) -> Curriculum:
    curriculum: Curriculum = request.app.state.curriculum
    return curriculum


def get_llm(request: Request) -> LLM:
    llm: LLM = request.app.state.llm
    return llm


SessionDep = Annotated[Session, Depends(get_session)]
GraphDep = Annotated[SkillGraph, Depends(get_graph)]
CurriculumDep = Annotated[Curriculum, Depends(get_curriculum)]
LLMDep = Annotated[LLM, Depends(get_llm)]


def get_profile(
    profile_id: Annotated[int, Path(ge=1, le=SQLITE_MAX_INT)], session: SessionDep
) -> Profile:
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
