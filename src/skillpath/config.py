from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from skillpath.llm import FailureReason

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SKILLPATH_")

    database_url: str = "sqlite:///skillpath.db"
    skills_file: Path = REPO_ROOT / "skills.json"
    curriculum_file: Path = PACKAGE_DIR / "data" / "curriculum.json"

    # Read from the environment only. Without a key the app runs on its rules alone.
    openai_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENAI_API_KEY", "SKILLPATH_OPENAI_API_KEY")
    )
    llm_model: str = "gpt-6-luna"
    llm_timeout: float = Field(default=20, gt=0)
    # Makes every LLM call fail in the given way, to show and test the fallbacks.
    llm_fault: FailureReason | None = None

    @field_validator("openai_api_key", mode="before")
    @classmethod
    def _blank_key_is_no_key(cls, value: object) -> object:
        # `OPENAI_API_KEY=` in a shell or a compose file would otherwise stop the app at startup.
        return None if isinstance(value, str) and not value.strip() else value


@lru_cache
def get_settings() -> Settings:
    return Settings()
