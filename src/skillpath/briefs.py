from pydantic import BaseModel, Field
from sqlmodel import Session

from skillpath import paths
from skillpath.curriculum import Curriculum
from skillpath.goals import effective_levels, known_levels
from skillpath.llm import LLM, LLMError, Source
from skillpath.models import Level, Profile, StoredBrief
from skillpath.paths import Step
from skillpath.progress import StepNotOpenError
from skillpath.skills import Skill

INSTRUCTIONS = """\
You brief a software developer who is about to learn one skill, by building on a skill they
already know well (the anchor). Be concrete and conservative: state only widely known facts
about both technologies, and say less when you are not sure.

- carries_over: two or three things from the anchor that work the same way in the new skill.
- traps: exactly three habits from the anchor that mislead in the new skill. Name the habit,
  then what to do instead. With no anchor, give three common first mistakes.
- first_exercise: one exercise that fits in about 20 minutes and suits the target level.

One or two sentences per item. No greetings, no markdown.
"""

_EXERCISES = {
    Level.BEGINNER: "Find the smallest {name} example you can and work through it end to end.",
    Level.INTERMEDIATE: "Rebuild one small thing you have built before, this time with {name}.",
    Level.ADVANCED: "Pick a part of {name} you have only used by copying, and build it yourself.",
    Level.EXPERT: "Read how one feature of {name} you rely on is implemented, and write it up.",
}


class Brief(BaseModel):
    """What the model is asked to return, and what is stored."""

    carries_over: list[str] = Field(max_length=5)
    traps: list[str] = Field(max_length=5)
    first_exercise: str


class BriefRead(Brief):
    skill_id: int
    name: str
    anchor: str | None
    source: Source
    fallback_reason: str | None = None


def brief_for(
    session: Session, profile: Profile, skill_id: int, curriculum: Curriculum, llm: LLM
) -> BriefRead:
    """What carries over to an open step, what will mislead, and where to start."""
    path = paths.path_for(profile, curriculum)
    step = next((step for step in path.steps if step.skill_id == skill_id), None)
    if step is None:
        raise StepNotOpenError
    known = known_levels(profile)
    levels = effective_levels(known, curriculum)
    anchor = _anchor(skill_id, known, levels, curriculum)
    anchor_id = anchor.id if anchor else None

    stored = next((row for row in profile.briefs if row.skill_id == skill_id), None)
    if stored and (stored.anchor_id, stored.to_level) == (anchor_id, step.to_level):
        return _read(Brief.model_validate_json(stored.content), step, anchor, Source.AGENT)

    try:
        brief = llm.ask(
            Brief, instructions=INSTRUCTIONS, prompt=_prompt(profile, step, anchor, levels)
        )
    except LLMError as error:
        # The rules can only build on a similar skill, so no other anchor is named.
        related = anchor if anchor and anchor.id in curriculum.similar(skill_id) else None
        fallback = _from_rules(step, related, levels, curriculum)
        return _read(fallback, step, related, Source.RULES, error.reason.message)

    if stored is None:
        stored = StoredBrief(profile=profile, skill_id=skill_id, to_level=step.to_level, content="")
    stored.anchor_id, stored.to_level = anchor_id, step.to_level
    stored.content = brief.model_dump_json()
    session.add(stored)
    session.commit()
    session.refresh(profile)
    return _read(brief, step, anchor, Source.AGENT)


def _anchor(
    skill_id: int, known: dict[int, Level], levels: dict[int, Level], curriculum: Curriculum
) -> Skill | None:
    """The skill to build on: the strongest similar one, else the strongest one listed."""
    graph = curriculum.graph
    similar = [sid for sid in curriculum.similar(skill_id) if sid in levels]
    candidates = similar or [sid for sid in known if sid != skill_id and sid in graph]
    if not candidates:
        return None
    return graph[max(candidates, key=lambda sid: (levels[sid], graph[sid].name))]


def _from_rules(
    step: Step, anchor: Skill | None, levels: dict[int, Level], curriculum: Curriculum
) -> Brief:
    """What the curriculum data alone can say. It knows relations, not traps."""
    graph = curriculum.graph
    carries_over = []
    if anchor:
        carries_over.append(
            f"You know {anchor.name} at {levels[anchor.id].label.lower()} level. {step.name} "
            "solves the same kind of problem, so the core ideas carry over."
        )
    built_on = sorted(
        graph[sid].name for sid in curriculum.prerequisites(step.skill_id) if sid in levels
    )
    if built_on:
        carries_over.append(f"It builds on {', '.join(built_on)}, which you already have.")
    if not carries_over:
        carries_over.append(
            "Nothing on your profile is closely related, so plan for the full time."
        )
    return Brief(
        carries_over=carries_over,
        traps=[],
        first_exercise=_EXERCISES[step.to_level].format(name=step.name),
    )


def _read(
    brief: Brief, step: Step, anchor: Skill | None, source: Source, why: str | None = None
) -> BriefRead:
    return BriefRead(
        **brief.model_dump(),
        skill_id=step.skill_id,
        name=step.name,
        anchor=anchor.name if anchor else None,
        source=source,
        fallback_reason=why,
    )


def _prompt(profile: Profile, step: Step, anchor: Skill | None, levels: dict[int, Level]) -> str:
    start = step.from_level.label if step.from_level else "not started"
    lines = [
        f"Skill to learn: {step.name}",
        f"From {start} to {step.to_level.label}",
        f"Learning goal: {profile.goal_title}",
    ]
    if anchor:
        lines.append(f"Anchor: {anchor.name}, known at {levels[anchor.id].label} level")
    else:
        lines.append("Anchor: none, the developer listed no other skill")
    return "\n".join(lines)
