from collections import defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, TypeAdapter


class Skill(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    name: str
    parent_id: int | None = None


_skill_list = TypeAdapter(list[Skill])


class SkillGraph:
    """Read-only view of the skill taxonomy. `parent_id` is a category link, not a prerequisite."""

    def __init__(self, skills: Iterable[Skill]) -> None:
        self._by_id = {skill.id: skill for skill in skills}
        children: defaultdict[int, list[Skill]] = defaultdict(list)
        for skill in self._by_id.values():
            if skill.parent_id is not None:
                if skill.parent_id not in self._by_id:
                    raise ValueError(f"skill {skill.id} has unknown parent {skill.parent_id}")
                children[skill.parent_id].append(skill)
        self._children = {
            parent_id: tuple(sorted(kids, key=_by_name)) for parent_id, kids in children.items()
        }
        self._by_name = {_by_name(skill): skill for skill in self._by_id.values()}

    @classmethod
    def from_file(cls, path: Path) -> Self:
        return cls(_skill_list.validate_json(path.read_bytes()))

    def __len__(self) -> int:
        return len(self._by_id)

    def __iter__(self) -> Iterator[Skill]:
        return iter(sorted(self._by_id.values(), key=_by_name))

    def __contains__(self, skill_id: object) -> bool:
        return skill_id in self._by_id

    def __getitem__(self, skill_id: int) -> Skill:
        return self._by_id[skill_id]

    def get(self, skill_id: int) -> Skill | None:
        return self._by_id.get(skill_id)

    def named(self, name: str) -> Skill:
        try:
            return self._by_name[name.casefold()]
        except KeyError:
            raise ValueError(f"unknown skill name: {name!r}") from None

    def children(self, skill_id: int) -> tuple[Skill, ...]:
        return self._children.get(skill_id, ())

    def descendants(self, skill_id: int) -> Iterator[Skill]:
        for child in self.children(skill_id):
            yield child
            yield from self.descendants(child.id)

    def category(self, skill_id: int) -> Skill:
        """The top-level skill this one sits under, or the skill itself."""
        skill = self._by_id[skill_id]
        while skill.parent_id is not None:
            skill = self._by_id[skill.parent_id]
        return skill

    def categories(self) -> list[Skill]:
        return [skill for skill in self if skill.parent_id is None]

    def search(self, query: str) -> list[Skill]:
        needle = query.casefold()
        return [skill for skill in self if needle in skill.name.casefold()]


def _by_name(skill: Skill) -> str:
    return skill.name.casefold()
