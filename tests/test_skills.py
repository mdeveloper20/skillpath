import pytest

from skillpath.config import get_settings
from skillpath.skills import Skill, SkillGraph


@pytest.fixture
def graph() -> SkillGraph:
    return SkillGraph(
        [
            Skill(id=1, name="JavaScript"),
            Skill(id=2, name="React.js", parent_id=1),
            Skill(id=3, name="Next.js", parent_id=2),
            Skill(id=4, name="Docker"),
        ]
    )


def test_category_is_the_top_level_ancestor(graph: SkillGraph) -> None:
    assert graph.category(3).name == "JavaScript"
    assert graph.category(4).name == "Docker"


def test_descendants_cover_every_depth(graph: SkillGraph) -> None:
    assert [skill.name for skill in graph.descendants(1)] == ["React.js", "Next.js"]
    assert list(graph.descendants(4)) == []


def test_search_ignores_case(graph: SkillGraph) -> None:
    assert [skill.name for skill in graph.search("JS")] == ["Next.js", "React.js"]


def test_unknown_parent_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown parent"):
        SkillGraph([Skill(id=1, name="Orphan", parent_id=99)])


def test_bundled_graph_loads() -> None:
    graph = SkillGraph.from_file(get_settings().skills_file)

    assert len(graph) == 100
    assert "Python" in {skill.name for skill in graph.categories()}


def test_named_ignores_case_and_rejects_unknown_names(graph: SkillGraph) -> None:
    assert graph.named("react.js").id == 2
    with pytest.raises(ValueError, match="unknown skill name"):
        graph.named("Elm")
