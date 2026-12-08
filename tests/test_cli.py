from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from skillpath.cli import main
from skillpath.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    # The same file the `client` fixture writes to.
    return Settings(database_url=f"sqlite:///{tmp_path / 'test.db'}")


def test_profiles_are_listed(
    profile: dict[str, Any], settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["profiles"], settings) == 0

    assert "Ada  (stack: Python)" in capsys.readouterr().out


def test_path_matches_the_api(
    client: TestClient,
    profile: dict[str, Any],
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = client.get(f"/api/profiles/{profile['id']}/path").json()

    assert main(["path", str(profile["id"])], settings) == 0

    lines = capsys.readouterr().out.splitlines()
    assert f"{len(path['steps'])} steps, {path['total_hours']} h" in lines[0]
    assert [line.split(". ")[1].split("  ")[0] for line in lines[1:]] == [
        step["name"] for step in path["steps"]
    ]


def test_weeks_print_the_markdown_export(
    client: TestClient,
    profile: dict[str, Any],
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["weeks", str(profile["id"])], settings) == 0

    exported = client.get(f"/api/profiles/{profile['id']}/path/weeks.md").text
    assert capsys.readouterr().out == exported


def test_roles_are_ranked(
    profile: dict[str, Any], settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["roles", str(profile["id"])], settings) == 0

    hours = [int(line.split()[0]) for line in capsys.readouterr().out.splitlines()]
    assert len(hours) == 8
    assert hours == sorted(hours)


def test_unknown_profile_is_an_error(
    client: TestClient, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["path", "12345"], settings) == 1
    assert "No profile with id 12345" in capsys.readouterr().err

    with pytest.raises(SystemExit):
        main(["path", str(2**63)], settings)
