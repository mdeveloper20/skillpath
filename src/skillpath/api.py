from datetime import UTC, date, datetime

from fastapi import APIRouter, HTTPException, Response, status

from skillpath import briefs, exports, goals, paths, planning, profiles, progress, schedule
from skillpath.briefs import BriefRead
from skillpath.deps import CurriculumDep, GraphDep, LLMDep, ProfileDep, SessionDep, SkillDep
from skillpath.goals import GoalSkillRead
from skillpath.models import (
    GoalEdits,
    GoalSkillEntry,
    PlanRequest,
    ProfileCreate,
    ProfileRead,
    ProfileUpdate,
    SkillEntry,
)
from skillpath.paths import LearningPath, RoleFit
from skillpath.planning import Proposal
from skillpath.progress import Progress, StepOutcome
from skillpath.schedule import Week
from skillpath.skills import Skill

router = APIRouter()


class MarkdownResponse(Response):
    media_type = "text/markdown"


class CalendarResponse(Response):
    media_type = "text/calendar"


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


@router.post("/profiles/{profile_id}/goal-skills/propose", tags=["agent"])
def propose_goal_edits(
    data: PlanRequest, profile: ProfileDep, curriculum: CurriculumDep, llm: LLMDep
) -> Proposal:
    """Goal skill edits for a request in plain words. Nothing is saved until they are applied."""
    return planning.propose(profile, data.text, curriculum, llm)


@router.post("/profiles/{profile_id}/goal-skills/apply", tags=["agent"])
def apply_goal_edits(
    data: GoalEdits, profile: ProfileDep, session: SessionDep, curriculum: CurriculumDep
) -> list[GoalSkillRead]:
    try:
        goals.apply_edits(session, profile, data.edits, curriculum.graph)
    except LookupError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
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


@router.get("/profiles/{profile_id}/roles", tags=["gap analysis"])
def list_closest_roles(profile: ProfileDep, curriculum: CurriculumDep) -> list[RoleFit]:
    """The role templates, ranked by how little the profile has left to learn for each."""
    return paths.closest_roles(profile, curriculum)


@router.get("/profiles/{profile_id}/path", tags=["learning path"])
def get_path(profile: ProfileDep, curriculum: CurriculumDep) -> LearningPath:
    return paths.path_for(profile, curriculum)


@router.get("/profiles/{profile_id}/path/weeks", tags=["learning path"])
def get_weeks(profile: ProfileDep, curriculum: CurriculumDep) -> list[Week]:
    return schedule.weekly_plan(paths.path_for(profile, curriculum), profile.weekly_hours)


@router.get(
    "/profiles/{profile_id}/path/weeks.md",
    response_class=MarkdownResponse,
    tags=["learning path"],
)
def export_markdown(profile: ProfileDep, curriculum: CurriculumDep) -> MarkdownResponse:
    path = paths.path_for(profile, curriculum)
    weeks = schedule.weekly_plan(path, profile.weekly_hours)
    return MarkdownResponse(
        exports.as_markdown(profile, path, weeks),
        headers={"Content-Disposition": 'attachment; filename="learning-path.md"'},
    )


@router.get(
    "/profiles/{profile_id}/path/weeks.ics",
    response_class=CalendarResponse,
    tags=["learning path"],
)
def export_calendar(
    profile: ProfileDep, curriculum: CurriculumDep, start: date | None = None
) -> CalendarResponse:
    """One all-day event per week. Without `start` the plan begins on the coming Monday."""
    weeks = schedule.weekly_plan(paths.path_for(profile, curriculum), profile.weekly_hours)
    first_day = start or schedule.next_monday(date.today())
    return CalendarResponse(
        exports.as_calendar(profile, weeks, first_day=first_day, now=datetime.now(UTC)),
        headers={"Content-Disposition": 'attachment; filename="learning-path.ics"'},
    )


@router.get("/profiles/{profile_id}/progress", tags=["progress"])
def get_progress(profile: ProfileDep, curriculum: CurriculumDep) -> Progress:
    return progress.read_progress(profile, paths.path_for(profile, curriculum), curriculum)


@router.post(
    "/profiles/{profile_id}/path/steps/{skill_id}/done",
    status_code=status.HTTP_201_CREATED,
    tags=["progress"],
)
def complete_step(
    profile: ProfileDep, skill: SkillDep, session: SessionDep, curriculum: CurriculumDep
) -> StepOutcome:
    before = progress.snapshot(profile, curriculum)
    try:
        progress.complete_step(session, profile, skill.id, curriculum)
    except progress.StepNotOpenError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill is not a step on the path") from None
    except progress.StepLockedError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from None
    return StepOutcome(
        progress=progress.read_progress(profile, paths.path_for(profile, curriculum), curriculum),
        change=progress.change_since(before, profile, curriculum),
    )


@router.delete(
    "/profiles/{profile_id}/path/steps/{skill_id}/done",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["progress"],
)
def undo_step(profile: ProfileDep, skill: SkillDep, session: SessionDep) -> None:
    try:
        progress.undo_step(session, profile, skill.id)
    except progress.StepNotFinishedError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Step is not finished") from None
    except progress.UndoBlockedError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only the newest finished step can be taken back"
        ) from None


@router.post("/profiles/{profile_id}/path/steps/{skill_id}/brief", tags=["agent"])
def get_brief(
    profile: ProfileDep,
    skill: SkillDep,
    session: SessionDep,
    curriculum: CurriculumDep,
    llm: LLMDep,
) -> BriefRead:
    """What carries over to the step from a skill the developer knows, and what will mislead."""
    try:
        return briefs.brief_for(session, profile, skill.id, curriculum, llm)
    except progress.StepNotOpenError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Skill is not a step on the path") from None
