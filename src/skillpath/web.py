from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Json

from skillpath import briefs, goals, paths, planning, profiles, progress, schedule
from skillpath.curriculum import Curriculum
from skillpath.deps import CurriculumDep, LLMDep, ProfileDep, SessionDep
from skillpath.models import (
    GoalEdit,
    GoalKind,
    GoalSkillEntry,
    Level,
    PlanRequest,
    Profile,
    ProfileCreate,
    ProfileUpdate,
    SkillEntry,
)
from skillpath.progress import Snapshot
from skillpath.skills import Skill, SkillGraph

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
# Whole numbers are stored as floats and would show as "6.0".
templates.env.filters["plain"] = "{:g}".format

router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)


class SkillForm(SkillEntry):
    skill_id: int


class GoalSkillForm(GoalSkillEntry):
    skill_id: int


class ProposalForm(BaseModel):
    # Each ticked box carries one edit as JSON.
    edits: list[Json[GoalEdit]] = []


def _profile_context(profile: Profile, curriculum: Curriculum) -> dict[str, Any]:
    graph = curriculum.graph
    path = paths.path_for(profile, curriculum)
    return {
        "profile": profiles.read_profile(profile, graph),
        "goal_skills": goals.read_goal_skills(profile, curriculum),
        "path": path,
        "weeks": schedule.weekly_plan(path, profile.weekly_hours),
        "progress": progress.read_progress(profile, path, curriculum),
        "roles": paths.closest_roles(profile, curriculum),
        "categories": [
            (category, list(graph.descendants(category.id))) for category in graph.categories()
        ],
        "levels": list(Level),
        "goal_kinds": list(GoalKind),
    }


def _plan(
    request: Request,
    profile: Profile,
    curriculum: Curriculum,
    before: Snapshot,
    *,
    refresh_name: bool = False,
) -> HTMLResponse:
    """Skills, gaps and path depend on each other, so they are always re-rendered together."""
    context = _profile_context(profile, curriculum)
    context["change"] = progress.change_since(before, profile, curriculum)
    context["refresh_name"] = refresh_name
    return templates.TemplateResponse(request, "_plan.html", context)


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
) -> Response:
    before = progress.snapshot(profile, curriculum)
    # The form posts every field, and an emptied one arrives as its default.
    changes = ProfileUpdate.model_validate(data.model_dump())
    profiles.update_profile(session, profile, changes, curriculum)
    if "HX-Request" in request.headers:
        return _plan(request, profile, curriculum, before, refresh_name=True)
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
    before = progress.snapshot(profile, curriculum)
    skill = _skill_or_422(curriculum.graph, form.skill_id)
    profiles.set_skill(session, profile, skill, form)
    return _plan(request, profile, curriculum, before)


@router.delete("/profiles/{profile_id}/skills/{skill_id}")
def skill_remove(
    request: Request,
    skill_id: int,
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    before = progress.snapshot(profile, curriculum)
    profiles.remove_skill(session, profile, skill_id)
    return _plan(request, profile, curriculum, before)


@router.post("/profiles/{profile_id}/goal-skills")
def goal_skill_set(
    request: Request,
    form: Annotated[GoalSkillForm, Form()],
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    before = progress.snapshot(profile, curriculum)
    skill = _skill_or_422(curriculum.graph, form.skill_id)
    goals.set_goal_skill(session, profile, skill, form)
    return _plan(request, profile, curriculum, before)


@router.post("/profiles/{profile_id}/goal-skills/suggest")
def goal_skill_suggest(
    request: Request, profile: ProfileDep, session: SessionDep, curriculum: CurriculumDep
) -> HTMLResponse:
    before = progress.snapshot(profile, curriculum)
    goals.refresh_suggestions(session, profile, curriculum)
    return _plan(request, profile, curriculum, before)


@router.post("/profiles/{profile_id}/goal-skills/propose")
def goal_edits_propose(
    request: Request,
    form: Annotated[PlanRequest, Form()],
    profile: ProfileDep,
    curriculum: CurriculumDep,
    llm: LLMDep,
) -> HTMLResponse:
    context = {
        "profile": profile,
        "proposal": planning.propose(profile, form.text, curriculum, llm),
        "request_text": form.text,
    }
    return templates.TemplateResponse(request, "_proposal.html", context)


@router.post("/profiles/{profile_id}/goal-skills/apply")
def goal_edits_apply(
    request: Request,
    form: Annotated[ProposalForm, Form()],
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    before = progress.snapshot(profile, curriculum)
    try:
        goals.apply_edits(session, profile, form.edits, curriculum.graph)
    except LookupError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    return _plan(request, profile, curriculum, before)


@router.delete("/profiles/{profile_id}/goal-skills/{skill_id}")
def goal_skill_remove(
    request: Request,
    skill_id: int,
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    before = progress.snapshot(profile, curriculum)
    goals.remove_goal_skill(session, profile, skill_id)
    return _plan(request, profile, curriculum, before)


@router.post("/profiles/{profile_id}/path/steps/{skill_id}/done")
def step_complete(
    request: Request,
    skill_id: int,
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    before = progress.snapshot(profile, curriculum)
    try:
        progress.complete_step(session, profile, skill_id, curriculum)
    except progress.StepNotOpenError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill is not a step on the path") from None
    except progress.StepLockedError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    return _plan(request, profile, curriculum, before)


@router.delete("/profiles/{profile_id}/path/steps/{skill_id}/done")
def step_undo(
    request: Request,
    skill_id: int,
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
) -> HTMLResponse:
    before = progress.snapshot(profile, curriculum)
    try:
        progress.undo_step(session, profile, skill_id)
    except progress.StepNotFinishedError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Step is not finished") from None
    except progress.UndoBlockedError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only the newest finished step can be taken back"
        ) from None
    return _plan(request, profile, curriculum, before)


@router.post("/profiles/{profile_id}/path/steps/{skill_id}/brief")
def step_brief(
    request: Request,
    skill_id: int,
    profile: ProfileDep,
    session: SessionDep,
    curriculum: CurriculumDep,
    llm: LLMDep,
) -> HTMLResponse:
    try:
        brief = briefs.brief_for(session, profile, skill_id, curriculum, llm)
    except progress.StepNotOpenError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill is not a step on the path") from None
    return templates.TemplateResponse(request, "_brief.html", {"brief": brief})
