import argparse
import sys
from collections.abc import Sequence

from sqlmodel import Session

from skillpath import exports, paths, profiles, schedule
from skillpath.config import Settings, get_settings
from skillpath.curriculum import Curriculum
from skillpath.db import create_db_engine
from skillpath.deps import SQLITE_MAX_INT
from skillpath.models import Profile
from skillpath.paths import LearningPath
from skillpath.skills import SkillGraph

PROFILE_COMMANDS = {
    "path": "show the steps left for a profile",
    "weeks": "print the path week by week, as Markdown",
    "roles": "rank the role templates by what is left to learn",
}


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    """Read what the pages show, from the terminal. Runs on the same functions."""
    parser = argparse.ArgumentParser(prog="skillpath", description=main.__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("profiles", help="list the profiles")
    for name, text in PROFILE_COMMANDS.items():
        commands.add_parser(name, help=text).add_argument("profile_id", type=_profile_id)
    args = parser.parse_args(argv)

    settings = settings or get_settings()
    graph = SkillGraph.from_file(settings.skills_file)
    curriculum = Curriculum.from_file(graph, settings.curriculum_file)
    engine = create_db_engine(settings.database_url)
    try:
        with Session(engine) as session:
            if args.command == "profiles":
                _print_profiles(session)
                return 0

            profile = session.get(Profile, args.profile_id)
            if profile is None:
                print(f"No profile with id {args.profile_id}.", file=sys.stderr)
                return 1
            path = paths.path_for(profile, curriculum)
            match args.command:
                case "path":
                    _print_path(profile, path)
                case "weeks":
                    weeks = schedule.weekly_plan(path, profile.weekly_hours)
                    print(exports.as_markdown(profile, path, weeks), end="")
                case "roles":
                    for fit in paths.closest_roles(profile, curriculum):
                        print(f"{fit.hours:>5} h  {fit.steps:>2} steps  {fit.name}")
    finally:
        engine.dispose()
    return 0


def _profile_id(text: str) -> int:
    value = int(text)
    if not 1 <= value <= SQLITE_MAX_INT:
        raise argparse.ArgumentTypeError(f"not a profile id: {text}")
    return value


def _print_profiles(session: Session) -> None:
    for profile in profiles.list_profiles(session):
        goal = f"{profile.goal_kind.value}: {profile.goal_title}"
        print(f"{profile.id:>4}  {profile.name}  ({goal})")


def _print_path(profile: Profile, path: LearningPath) -> None:
    if not path.steps:
        print("No steps left. Every goal skill is at its target level.")
        return
    print(
        f"{profile.goal_title}: {len(path.steps)} steps, {path.total_hours} h, "
        f"about {path.weeks} weeks at {profile.weekly_hours:g} h a week"
    )
    width = max(len(step.name) for step in path.steps)
    for step in path.steps:
        start = step.from_level.label if step.from_level else "Not started"
        lock = f"  (after {', '.join(step.blocked_by)})" if step.blocked_by else ""
        print(
            f"{step.position:>3}. {step.name:<{width}}  {step.hours:>3} h  "
            f"{start} to {step.to_level.label}{lock}"
        )
