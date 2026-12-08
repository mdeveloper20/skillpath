from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from skillpath.db import create_db_engine
from skillpath.models import CompletedStep, GoalKind, Level, Profile, ProfileSkill


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'test.db'}")
    yield engine
    engine.dispose()


def test_foreign_keys_are_enforced(engine: Engine) -> None:
    with Session(engine) as session:
        session.add(ProfileSkill(profile_id=999, skill_id=75, level=Level.BEGINNER))
        with pytest.raises(IntegrityError):
            session.commit()


def test_a_step_cannot_be_finished_twice_at_the_same_level(engine: Engine) -> None:
    with Session(engine) as session:
        profile = Profile(name="Ada", goal_kind=GoalKind.STACK, goal_title="Python")
        for _ in range(2):
            session.add(
                CompletedStep(profile=profile, skill_id=75, to_level=Level.BEGINNER, hours=15)
            )
        with pytest.raises(IntegrityError):
            session.commit()
