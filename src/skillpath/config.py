from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SKILLPATH_")

    database_url: str = "sqlite:///skillpath.db"
    skills_file: Path = REPO_ROOT / "skills.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
