from collections.abc import Iterable, Iterator
from datetime import date, datetime, timedelta

from skillpath.models import Level, Profile
from skillpath.paths import LearningPath
from skillpath.schedule import Week

_ICS_LINE_OCTETS = 75


def as_markdown(profile: Profile, path: LearningPath, weeks: Iterable[Week]) -> str:
    """The path and its weekly plan as a Markdown document."""
    lines = [f"# Learning path: {profile.goal_title}", ""]
    if not path.steps:
        return "\n".join([*lines, "No steps left. Every goal skill is at its target level.", ""])

    lines += [
        f"{profile.name}: {len(path.steps)} steps, {path.total_hours} hours. "
        f"About {path.weeks} weeks at {profile.weekly_hours:g} hours a week.",
        "",
        "## Steps",
        "",
    ]
    lines += [
        f"{step.position}. {step.name}: {_label(step.from_level)} to {step.to_level.label}, "
        f"{step.hours} h"
        for step in path.steps
    ]
    lines += ["", "## Week by week", ""]
    for week in weeks:
        lines += [f"### Week {week.number} ({week.hours:g} h)", ""]
        lines += [f"- {step.name}, {step.hours:g} h" for step in week.steps]
        lines.append("")
    return "\n".join(lines)


def as_calendar(profile: Profile, weeks: Iterable[Week], *, first_day: date, now: datetime) -> str:
    """One all-day event per week, in iCalendar format (RFC 5545)."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//skillpath//learning path//EN"]
    for week in weeks:
        start = first_day + timedelta(weeks=week.number - 1)
        names = ", ".join(step.name for step in week.steps)
        detail = "\n".join(f"{step.name}: {step.hours:g} h" for step in week.steps)
        lines += [
            "BEGIN:VEVENT",
            f"UID:profile-{profile.id}-week-{week.number}@skillpath",
            f"DTSTAMP:{now:%Y%m%dT%H%M%SZ}",
            f"DTSTART;VALUE=DATE:{start:%Y%m%d}",
            f"DTEND;VALUE=DATE:{start + timedelta(weeks=1):%Y%m%d}",
            f"SUMMARY:{_ics_text(f'Week {week.number}: {names}')}",
            f"DESCRIPTION:{_ics_text(detail)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(f"{part}\r\n" for line in lines for part in _folded(line))


def _label(level: Level | None) -> str:
    return level.label if level else "Not started"


def _ics_text(text: str) -> str:
    for char in "\\;,":
        text = text.replace(char, f"\\{char}")
    return text.replace("\n", "\\n")


def _folded(line: str) -> Iterator[str]:
    """Split a long line the way the format asks: 75 octets, then a space to continue."""
    part, size = "", 0
    for char in line:
        width = len(char.encode())
        if size + width > _ICS_LINE_OCTETS:
            yield part
            part, size = " ", 1
        part += char
        size += width
    yield part
