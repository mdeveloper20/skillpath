from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from skillpath import profiles
from skillpath.deps import GraphDep, ProfileDep, SessionDep
from skillpath.models import GoalKind, Level, Profile, ProfileCreate, ProfileUpdate, SkillEntry
from skillpath.skills import SkillGraph

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")

router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)


class SkillForm(SkillEntry):
    skill_id: int


def _profile_context(profile: Profile, graph: SkillGraph) -> dict[str, Any]:
    return {
        "profile": profiles.read_profile(profile, graph),
        "categories": [
            (category, list(graph.descendants(category.id))) for category in graph.categories()
        ],
        "levels": list(Level),
        "goal_kinds": list(GoalKind),
    }


@router.get("/")
def profile_list(request: Request, session: SessionDep) -> HTMLResponse:
    context = {"profiles": profiles.list_profiles(session), "goal_kinds": list(GoalKind)}
    return templates.TemplateResponse(request, "index.html", context)


@router.post("/profiles")
def profile_create(
    request: Request, data: Annotated[ProfileCreate, Form()], session: SessionDep
) -> RedirectResponse:
    profile = profiles.create_profile(session, data)
    return RedirectResponse(
        request.url_for("profile_page", profile_id=profile.id), status.HTTP_303_SEE_OTHER
    )


@router.get("/profiles/{profile_id}")
def profile_page(request: Request, profile: ProfileDep, graph: GraphDep) -> HTMLResponse:
    return templates.TemplateResponse(request, "profile.html", _profile_context(profile, graph))


@router.post("/profiles/{profile_id}")
def profile_update(
    request: Request,
    data: Annotated[ProfileUpdate, Form()],
    profile: ProfileDep,
    session: SessionDep,
) -> RedirectResponse:
    profiles.update_profile(session, profile, data)
    return RedirectResponse(
        request.url_for("profile_page", profile_id=profile.id), status.HTTP_303_SEE_OTHER
    )


@router.post("/profiles/{profile_id}/skills")
def skill_set(
    request: Request,
    form: Annotated[SkillForm, Form()],
    profile: ProfileDep,
    session: SessionDep,
    graph: GraphDep,
) -> HTMLResponse:
    skill = graph.get(form.skill_id)
    if skill is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown skill")
    profiles.set_skill(session, profile, skill, form)
    return templates.TemplateResponse(request, "_skills.html", _profile_context(profile, graph))


@router.delete("/profiles/{profile_id}/skills/{skill_id}")
def skill_remove(
    request: Request, skill_id: int, profile: ProfileDep, session: SessionDep, graph: GraphDep
) -> HTMLResponse:
    profiles.remove_skill(session, profile, skill_id)
    return templates.TemplateResponse(request, "_skills.html", _profile_context(profile, graph))
