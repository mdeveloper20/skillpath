import math

import pytest

from skillpath.curriculum import Curriculum, CurriculumData, RoleData
from skillpath.models import GoalKind, Level, Profile, ProfileSkill
from skillpath.paths import LearningPath, StepReason, build_path, closest_roles
from skillpath.skills import Skill, SkillGraph

JS, PYTHON, FASTAPI, REST, EXPRESS, GIT = 1, 2, 3, 4, 5, 6


@pytest.fixture
def curriculum() -> Curriculum:
    graph = SkillGraph(
        [
            Skill(id=JS, name="JavaScript"),
            Skill(id=PYTHON, name="Python"),
            Skill(id=FASTAPI, name="FastAPI", parent_id=PYTHON),
            Skill(id=REST, name="REST API"),
            Skill(id=EXPRESS, name="Express.js", parent_id=JS),
            Skill(id=GIT, name="Git"),
        ]
    )
    data = CurriculumData(
        prerequisites={"FastAPI": ["Python", "REST API"], "Express.js": ["JavaScript"]},
        similar=[["JavaScript", "Python"], ["Express.js", "FastAPI"]],
        weights={"Python": 1.5, "Git": 0.5},
        roles=[
            RoleData(name="Python developer", keywords=["python"], skills={"FastAPI": 2}),
            RoleData(name="Node developer", keywords=["node"], skills={"Express.js": 2}),
        ],
    )
    return Curriculum(graph, data)


def names(path: LearningPath) -> list[str]:
    return [step.name for step in path.steps]


def test_prerequisites_come_first(curriculum: Curriculum) -> None:
    path = build_path(
        {}, {FASTAPI: Level.INTERMEDIATE, PYTHON: Level.INTERMEDIATE}, curriculum, weekly_hours=5
    )

    assert names(path).index("Python") < names(path).index("FastAPI")
    assert [step.position for step in path.steps] == [1, 2, 3]


def test_untouched_prerequisite_is_added_as_a_beginner_step(curriculum: Curriculum) -> None:
    path = build_path({}, {FASTAPI: Level.INTERMEDIATE}, curriculum, weekly_hours=5)

    python = next(step for step in path.steps if step.name == "Python")
    assert python.reason is StepReason.PREREQUISITE
    assert python.to_level is Level.BEGINNER
    assert python.needed_for == ["FastAPI"]


def test_known_prerequisite_is_not_repeated(curriculum: Curriculum) -> None:
    known = {PYTHON: Level.BEGINNER, REST: Level.ADVANCED}

    path = build_path(known, {FASTAPI: Level.INTERMEDIATE}, curriculum, weekly_hours=5)

    assert names(path) == ["FastAPI"]


def test_prerequisite_is_covered_by_a_skill_built_on_it(curriculum: Curriculum) -> None:
    known = {EXPRESS: Level.INTERMEDIATE, PYTHON: Level.BEGINNER, REST: Level.BEGINNER}
    targets = {FASTAPI: Level.INTERMEDIATE, EXPRESS: Level.ADVANCED}

    path = build_path(known, targets, curriculum, weekly_hours=5)

    assert "JavaScript" not in names(path)


def test_unlisted_foundation_counts_at_the_level_of_what_is_built_on_it(
    curriculum: Curriculum,
) -> None:
    path = build_path(
        {EXPRESS: Level.ADVANCED}, {JS: Level.INTERMEDIATE}, curriculum, weekly_hours=5
    )

    assert path.steps == []


def test_listed_level_wins_over_an_inferred_one(curriculum: Curriculum) -> None:
    known = {EXPRESS: Level.ADVANCED, JS: Level.BEGINNER}

    path = build_path(known, {JS: Level.INTERMEDIATE}, curriculum, weekly_hours=5)

    (step,) = path.steps
    assert (step.name, step.from_level, step.to_level) == (
        "JavaScript",
        Level.BEGINNER,
        Level.INTERMEDIATE,
    )


def test_inferred_skill_can_shorten_a_step(curriculum: Curriculum) -> None:
    path = build_path(
        {EXPRESS: Level.ADVANCED}, {PYTHON: Level.BEGINNER}, curriculum, weekly_hours=5
    )

    assert path.steps[0].shortened_by == "JavaScript"


def test_met_targets_leave_no_steps(curriculum: Curriculum) -> None:
    path = build_path({GIT: Level.ADVANCED}, {GIT: Level.INTERMEDIATE}, curriculum, weekly_hours=5)

    assert path.steps == []
    assert (path.total_hours, path.weeks) == (0, 0)


def test_step_starts_from_the_current_level(curriculum: Curriculum) -> None:
    path = build_path({REST: Level.BEGINNER}, {REST: Level.ADVANCED}, curriculum, weekly_hours=5)

    (step,) = path.steps
    assert (step.from_level, step.to_level) == (Level.BEGINNER, Level.ADVANCED)
    assert step.hours == 30 + 60


def test_weight_scales_the_estimate(curriculum: Curriculum) -> None:
    path = build_path({}, {PYTHON: Level.BEGINNER, GIT: Level.BEGINNER}, curriculum, weekly_hours=5)

    assert {step.name: step.hours for step in path.steps} == {"Git": 8, "Python": 22}


def test_similar_skill_shortens_the_step(curriculum: Curriculum) -> None:
    targets = {PYTHON: Level.INTERMEDIATE}

    cold = build_path({}, targets, curriculum, weekly_hours=5).steps[0]
    warm = build_path({JS: Level.ADVANCED}, targets, curriculum, weekly_hours=5).steps[0]

    assert cold.shortened_by is None
    assert warm.shortened_by == "JavaScript"
    assert (cold.hours, warm.hours) == (68, 47)


def test_beginner_level_in_a_similar_skill_does_not_shorten(curriculum: Curriculum) -> None:
    path = build_path(
        {JS: Level.BEGINNER}, {PYTHON: Level.INTERMEDIATE}, curriculum, weekly_hours=5
    )

    assert path.steps[0].shortened_by is None


def test_weeks_follow_the_weekly_hours(curriculum: Curriculum) -> None:
    targets = {REST: Level.INTERMEDIATE}

    assert build_path({}, targets, curriculum, weekly_hours=5).weeks == 9
    assert build_path({}, targets, curriculum, weekly_hours=45).weeks == 1


def test_locked_step_names_what_it_waits_for(curriculum: Curriculum) -> None:
    path = build_path({}, {FASTAPI: Level.INTERMEDIATE}, curriculum, weekly_hours=5)

    blocked = {step.name: step.blocked_by for step in path.steps}
    assert blocked == {"Python": [], "REST API": [], "FastAPI": ["Python", "REST API"]}


def test_step_waits_for_a_goal_further_down_its_chain() -> None:
    graph = SkillGraph(
        [
            Skill(id=1, name="JavaScript"),
            Skill(id=2, name="React.js", parent_id=1),
            Skill(id=3, name="Next.js", parent_id=2),
        ]
    )
    data = CurriculumData(
        prerequisites={"React.js": ["JavaScript"], "Next.js": ["React.js"]}, similar=[]
    )
    known = {2: Level.BEGINNER}

    # React.js is known, so nothing links the two goals directly.
    path = build_path(
        known, {3: Level.BEGINNER, 1: Level.ADVANCED}, Curriculum(graph, data), weekly_hours=5
    )

    assert names(path) == ["JavaScript", "Next.js"]
    assert path.steps[1].blocked_by == ["JavaScript"]


def test_roles_are_ranked_by_what_is_left_to_learn(curriculum: Curriculum) -> None:
    profile = Profile(name="Ada", goal_kind=GoalKind.ROLE, goal_title="Any", weekly_hours=10)
    profile.skills = [ProfileSkill(skill_id=EXPRESS, level=Level.INTERMEDIATE)]

    node, python = closest_roles(profile, curriculum)

    assert (node.name, node.steps, node.hours, node.weeks) == ("Node developer", 0, 0, 0)
    # FastAPI, and the two foundations it needs that are not known yet.
    assert (python.name, python.steps) == ("Python developer", 3)
    assert python.weeks == math.ceil(python.hours / 10)
