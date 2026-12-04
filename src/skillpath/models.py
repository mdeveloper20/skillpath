from datetime import UTC, datetime
from enum import IntEnum, StrEnum

from sqlmodel import Field, Relationship, SQLModel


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
    name: str = Field(min_length=1, max_length=80)
    years_experience: float = Field(default=0, ge=0, le=60)
    goal_kind: GoalKind
    goal_title: str = Field(min_length=1, max_length=120)
    goal_details: str = Field(default="", max_length=1000)


class Profile(ProfileBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    skills: list[ProfileSkill] = Relationship(back_populates="profile", cascade_delete=True)


class ProfileCreate(ProfileBase):
    pass


class ProfileUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    years_experience: float | None = Field(default=None, ge=0, le=60)
    goal_kind: GoalKind | None = None
    goal_title: str | None = Field(default=None, min_length=1, max_length=120)
    goal_details: str | None = Field(default=None, max_length=1000)


class SkillEntry(SQLModel):
    level: Level
    years: float = Field(default=0, ge=0, le=60)


class ProfileSkill(SkillEntry, table=True):
    profile_id: int | None = Field(
        default=None, foreign_key="profile.id", primary_key=True, ondelete="CASCADE"
    )
    skill_id: int = Field(primary_key=True)

    profile: Profile = Relationship(back_populates="skills")


class ProfileSkillRead(SkillEntry):
    skill_id: int
    name: str
    category: str


class ProfileRead(ProfileBase):
    id: int
    skills: list[ProfileSkillRead]
