from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from typing import Annotated

from pydantic import AfterValidator, FiniteFloat, StringConstraints
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel


def _unix_newlines(text: str) -> str:
    return text.replace("\r\n", "\n")


Trimmed = Annotated[str, StringConstraints(strip_whitespace=True)]
# Browsers submit textareas with CRLF line ends.
Multiline = Annotated[Trimmed, AfterValidator(_unix_newlines)]


class GoalKind(StrEnum):
    ROLE = "role"
    PROJECT = "project"
    STACK = "stack"


class Level(IntEnum):
    BEGINNER = 1
    INTERMEDIATE = 2
    ADVANCED = 3
    EXPERT = 4

    @property
    def label(self) -> str:
        return self.name.capitalize()


class ProfileBase(SQLModel):
    name: Trimmed = Field(min_length=1, max_length=80)
    years_experience: FiniteFloat = Field(default=0, ge=0, le=60)
    goal_kind: GoalKind
    goal_title: Trimmed = Field(min_length=1, max_length=120)
    goal_details: Multiline = Field(default="", max_length=1000)
    weekly_hours: FiniteFloat = Field(default=5, ge=1, le=80)


class Profile(ProfileBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    skills: list[ProfileSkill] = Relationship(back_populates="profile", cascade_delete=True)
    goal_skills: list[GoalSkill] = Relationship(back_populates="profile", cascade_delete=True)
    completed_steps: list[CompletedStep] = Relationship(
        back_populates="profile", cascade_delete=True
    )
    briefs: list[StoredBrief] = Relationship(back_populates="profile", cascade_delete=True)


class ProfileCreate(ProfileBase):
    pass


class ProfileUpdate(SQLModel):
    """Partial update. A field left out or sent as null is not changed."""

    name: Trimmed | None = Field(default=None, min_length=1, max_length=80)
    years_experience: FiniteFloat | None = Field(default=None, ge=0, le=60)
    goal_kind: GoalKind | None = None
    goal_title: Trimmed | None = Field(default=None, min_length=1, max_length=120)
    goal_details: Multiline | None = Field(default=None, max_length=1000)
    weekly_hours: FiniteFloat | None = Field(default=None, ge=1, le=80)


class SkillEntry(SQLModel):
    level: Level
    years: FiniteFloat = Field(default=0, ge=0, le=60)


class ProfileSkill(SkillEntry, table=True):
    profile_id: int | None = Field(
        default=None, foreign_key="profile.id", primary_key=True, ondelete="CASCADE"
    )
    skill_id: int = Field(primary_key=True)

    profile: Profile = Relationship(back_populates="skills")


class GoalSkillSource(StrEnum):
    SUGGESTED = "suggested"
    MANUAL = "manual"


class GoalSkillEntry(SQLModel):
    target_level: Level = Level.INTERMEDIATE


class GoalEdit(SQLModel):
    """One change to the goal skills. No target level means the skill is removed."""

    skill_id: int
    target_level: Level | None


class GoalEdits(SQLModel):
    edits: list[GoalEdit] = Field(max_length=50)


class PlanRequest(SQLModel):
    text: Trimmed = Field(min_length=1, max_length=500)


class GoalSkill(GoalSkillEntry, table=True):
    """A skill the profile's goal calls for, and the level it should reach."""

    profile_id: int | None = Field(
        default=None, foreign_key="profile.id", primary_key=True, ondelete="CASCADE"
    )
    skill_id: int = Field(primary_key=True)
    source: GoalSkillSource = GoalSkillSource.MANUAL

    profile: Profile = Relationship(back_populates="goal_skills")


class CompletedStep(SQLModel, table=True):
    """A path step the developer finished. The path itself is never stored."""

    # Two requests racing to finish the same step must not both leave a row.
    __table_args__ = (UniqueConstraint("profile_id", "skill_id", "to_level"),)

    id: int | None = Field(default=None, primary_key=True)
    profile_id: int | None = Field(
        default=None, foreign_key="profile.id", index=True, ondelete="CASCADE", nullable=False
    )
    skill_id: int
    # Level the profile listed before the step. None when the start level was inferred or absent.
    listed_before: Level | None = None
    from_level: Level | None = None
    to_level: Level
    hours: int
    # Set once the skill is edited by hand. Undo could no longer restore what was there.
    skill_edited: bool = False
    completed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    profile: Profile = Relationship(back_populates="completed_steps")


class StoredBrief(SQLModel, table=True):
    """A brief the model wrote for a step, kept so it is still there when the model is not."""

    profile_id: int | None = Field(
        default=None, foreign_key="profile.id", primary_key=True, ondelete="CASCADE"
    )
    skill_id: int = Field(primary_key=True)
    # What the brief was written for. It is only reused while both still hold.
    anchor_id: int | None = None
    to_level: Level
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    profile: Profile = Relationship(back_populates="briefs")


class ProfileSkillRead(SkillEntry):
    skill_id: int
    name: str
    category: str


class ProfileRead(ProfileBase):
    id: int
    skills: list[ProfileSkillRead]
