import pytest

from skillpath.config import get_settings
from skillpath.curriculum import Curriculum, CurriculumData
from skillpath.skills import Skill, SkillGraph


@pytest.fixture
def graph() -> SkillGraph:
    return SkillGraph([Skill(id=1, name="HTML"), Skill(id=2, name="CSS")])


def test_bundled_curriculum_matches_the_bundled_graph() -> None:
    settings = get_settings()
    graph = SkillGraph.from_file(settings.skills_file)

    curriculum = Curriculum.from_file(graph, settings.curriculum_file)

    fastapi = graph.named("FastAPI").id
    assert graph.named("Python").id in curriculum.prerequisites(fastapi)
    assert graph.named("Express.js").id in curriculum.similar(fastapi)
    assert fastapi not in curriculum.similar(fastapi)
    assert curriculum.roles


def test_unknown_skill_name_is_rejected(graph: SkillGraph) -> None:
    data = CurriculumData(prerequisites={"CSS": ["Sass"]}, similar=[])

    with pytest.raises(ValueError, match="unknown skill name: 'Sass'"):
        Curriculum(graph, data)


def test_prerequisite_cycle_is_rejected(graph: SkillGraph) -> None:
    data = CurriculumData(prerequisites={"CSS": ["HTML"], "HTML": ["CSS"]}, similar=[])

    with pytest.raises(ValueError, match="cycle"):
        Curriculum(graph, data)


def test_role_keywords_match_whole_words(graph: SkillGraph) -> None:
    data = CurriculumData.model_validate(
        {
            "prerequisites": {},
            "similar": [],
            "roles": [{"name": "QA engineer", "keywords": ["qa"], "skills": {"HTML": 2}}],
        }
    )
    (role,) = Curriculum(graph, data).roles

    assert role.matches("Senior QA engineer")
    assert not role.matches("Aqua engineer")


@pytest.fixture(scope="module")
def bundled() -> Curriculum:
    settings = get_settings()
    return Curriculum.from_file(
        SkillGraph.from_file(settings.skills_file), settings.curriculum_file
    )


def names(curriculum: Curriculum, text: str) -> list[str]:
    return [skill.name for skill in curriculum.mentioned(text)]


def test_mentioned_finds_whole_names_only(bundled: Curriculum) -> None:
    text = "A REST API in C# on .NET, tested with Postman. No GitLab, just git."

    assert names(bundled, text) == ["REST API", "C#", ".NET", "Postman", "GitLab", "Git"]
    assert names(bundled, "Javascripting and APIs") == []


def test_mentioned_understands_common_short_names(bundled: Curriculum) -> None:
    text = "React front end, Node backend, Postgres, deployed on k8s"

    assert names(bundled, text) == ["React.js", "Node.js", "PostgreSQL", "Kubernetes"]


def test_alias_and_full_name_count_once(bundled: Curriculum) -> None:
    assert names(bundled, "React.js or React, Tailwind CSS") == ["React.js", "Tailwind"]


def test_alias_that_shadows_a_skill_is_rejected(graph: SkillGraph) -> None:
    data = CurriculumData(prerequisites={}, similar=[], aliases={"html": "CSS"})

    with pytest.raises(ValueError, match="already a skill name"):
        Curriculum(graph, data)
