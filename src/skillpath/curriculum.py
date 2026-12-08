import re
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Self

from pydantic import BaseModel

from skillpath.models import Level
from skillpath.skills import Skill, SkillGraph


class RoleData(BaseModel):
    name: str
    keywords: list[str]
    skills: dict[str, Level]


class CurriculumData(BaseModel):
    """Shape of the curriculum file. Skills are referred to by name."""

    prerequisites: dict[str, list[str]]
    similar: list[list[str]]
    weights: dict[str, float] = {}
    aliases: dict[str, str] = {}
    roles: list[RoleData] = []


@dataclass(frozen=True, slots=True)
class Role:
    name: str
    pattern: re.Pattern[str]
    targets: dict[int, Level]

    def matches(self, text: str) -> bool:
        return self.pattern.search(text) is not None


class Curriculum:
    """What the taxonomy does not say: learning order, similar skills, effort, aliases, roles."""

    def __init__(self, graph: SkillGraph, data: CurriculumData) -> None:
        self.graph = graph
        self._prerequisites = {
            graph.named(name).id: frozenset(graph.named(pre).id for pre in prerequisites)
            for name, prerequisites in data.prerequisites.items()
        }
        try:
            TopologicalSorter(self._prerequisites).prepare()
        except CycleError as error:
            raise ValueError(f"prerequisites form a cycle: {error.args[1]}") from error

        self._similar: dict[int, frozenset[int]] = {}
        for names in data.similar:
            group = frozenset(graph.named(name).id for name in names)
            for skill_id in group:
                self._similar[skill_id] = self._similar.get(skill_id, frozenset()) | group

        self._weights = {graph.named(name).id: weight for name, weight in data.weights.items()}

        self._terms = {skill.name.casefold(): skill for skill in graph}
        for alias, name in data.aliases.items():
            if alias.casefold() in self._terms:
                raise ValueError(f"alias {alias!r} is already a skill name or alias")
            self._terms[alias.casefold()] = graph.named(name)
        # Longest terms first, so "REST API" wins over "API".
        terms = sorted(self._terms, key=len, reverse=True)
        self._mention = re.compile(
            r"(?<![\w#+.])(?:" + "|".join(map(re.escape, terms)) + r")(?![\w#+])", re.IGNORECASE
        )

        self.roles = [
            Role(
                name=role.name,
                pattern=re.compile(
                    r"\b(?:" + "|".join(map(re.escape, role.keywords)) + r")\b", re.IGNORECASE
                ),
                targets={graph.named(name).id: level for name, level in role.skills.items()},
            )
            for role in data.roles
        ]

    @classmethod
    def from_file(cls, graph: SkillGraph, path: Path) -> Self:
        return cls(graph, CurriculumData.model_validate_json(path.read_bytes()))

    def mentioned(self, text: str) -> list[Skill]:
        """Skills named in free text by name or alias, in order of first appearance."""
        found = {
            self._terms[match.group().casefold()]: None for match in self._mention.finditer(text)
        }
        return list(found)

    def find(self, term: str) -> Skill | None:
        """The skill with this exact name or alias."""
        return self._terms.get(term.strip().casefold())

    def prerequisites(self, skill_id: int) -> frozenset[int]:
        return self._prerequisites.get(skill_id, frozenset())

    def foundations(self, skill_id: int) -> set[int]:
        """Every skill that sits below this one, through any chain of prerequisites."""
        found: set[int] = set()
        pending = [skill_id]
        while pending:
            for prerequisite in self.prerequisites(pending.pop()) - found:
                found.add(prerequisite)
                pending.append(prerequisite)
        return found

    def similar(self, skill_id: int) -> frozenset[int]:
        return self._similar.get(skill_id, frozenset()) - {skill_id}

    def weight(self, skill_id: int) -> float:
        return self._weights.get(skill_id, 1.0)
