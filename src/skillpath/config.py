from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SKILLPATH_")

    database_url: str = "sqlite:///skillpath.db"
    skills_file: Path = REPO_ROOT / "skills.json"
    curriculum_file: Path = PACKAGE_DIR / "data" / "curriculum.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
