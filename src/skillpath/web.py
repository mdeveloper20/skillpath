from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from skillpath import goals, paths, profiles
from skillpath.curriculum import Curriculum
from skillpath.deps import CurriculumDep, ProfileDep, SessionDep
from skillpath.models import (
    GoalKind,
    GoalSkillEntry,
    Level,
    Profile,
    ProfileCreate,
    ProfileUpdate,
    SkillEntry,
)
from skillpath.skills import Skill, SkillGraph

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)


class SkillForm(SkillEntry):
    skill_id: int


class GoalSkillForm(GoalSkillEntry):
    skill_id: int


def _profile_context(profile: Profile, curriculum: Curriculum) -> dict[str, Any]:
    graph = curriculum.graph
    return {
        "profile": profiles.read_profile(profile, graph),
        "goal_skills": goals.read_goal_skills(profile, curriculum),
        "path": paths.path_for(profile, curriculum),
        "categories": [
            (category, list(graph.descendants(category.id))) for category in graph.categories()
        ],
        "levels": list(Level),
        "goal_kinds": list(GoalKind),
    }


def _plan(request: Request, profile: Profile, curriculum: Curriculum) -> HTMLResponse:
    """Skills, gaps and path depend on each other, so they are always re-rendered together."""
    return templates.TemplateResponse(request, "_plan.html", _profile_context(profile, curriculum))


def _skill_or_422(graph: SkillGraph, skill_id: int) -> Skill:
    skill = graph.get(skill_id)
    if skill is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown skill")
    return skill


@router.get("/")
def profile_list(request: Request, session: SessionDep) -> HTMLResponse:
    context = {"profiles": profiles.list_profiles(session), "goal_kinds": list(GoalKind)}
    return templates.TemplateResponse(request, "index.html", context)


@router.post("/profiles")
def profile_create(
    request: Request,
    data: Annotated[ProfileCreate, Form()],
    session: SessionDep,
    curriculum: CurriculumDep,
) -> RedirectResponse:
    profile = profiles.create_profile(session, data, curriculum)
    return RedirectResponse(
        request.url_for("profile_page", profile_id=profile.id), status.HTTP_303_SEE_OTHER
    )


@router.get("/profiles/{profile_id}")
def profile_page(request: Request, profile: ProfileDep, curriculum: CurriculumDep) -> HTMLResponse:
    context = _profile_context(profile, curriculum)
    return templates.TemplateResponse(request, "profile.html", context)


@router.post("/profiles/{profile_id}")
def profile_update(
    request: Request,
    data: Annotated[ProfileCreate, Form()],
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> RedirectResponse:
    # The form posts every field, and an emptied one arrives as its default.
    changes = ProfileUpdate.model_validate(data.model_dump())
    profiles.update_profile(session, profile, changes, curriculum)
    return RedirectResponse(
        request.url_for("profile_page", profile_id=profile.id), status.HTTP_303_SEE_OTHER
    )


@router.post("/profiles/{profile_id}/skills")
def skill_set(
    request: Request,
    form: Annotated[SkillForm, Form()],
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    skill = _skill_or_422(curriculum.graph, form.skill_id)
    profiles.set_skill(session, profile, skill, form)
    return _plan(request, profile, curriculum)


@router.delete("/profiles/{profile_id}/skills/{skill_id}")
def skill_remove(
    request: Request,
    skill_id: int,
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    profiles.remove_skill(session, profile, skill_id)
    return _plan(request, profile, curriculum)


@router.post("/profiles/{profile_id}/goal-skills")
def goal_skill_set(
    request: Request,
    form: Annotated[GoalSkillForm, Form()],
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    skill = _skill_or_422(curriculum.graph, form.skill_id)
    goals.set_goal_skill(session, profile, skill, form)
    return _plan(request, profile, curriculum)


@router.post("/profiles/{profile_id}/goal-skills/suggest")
def goal_skill_suggest(
    request: Request, profile: ProfileDep, session: SessionDep, curriculum: CurriculumDep
) -> HTMLResponse:
    goals.refresh_suggestions(session, profile, curriculum)
    return _plan(request, profile, curriculum)


@router.delete("/profiles/{profile_id}/goal-skills/{skill_id}")
def goal_skill_remove(
    request: Request,
    skill_id: int,
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    goals.remove_goal_skill(session, profile, skill_id)
    return _plan(request, profile, curriculum)
