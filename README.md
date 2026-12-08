# skillpath

skillpath turns a developer's current skills and a goal into a personal learning path.
You say what you know and where you want to go. It lists the gaps, orders them into
steps, tracks what you finish, and uses a language model to adjust the plan from plain
words.

Built for the Proxify hackathon challenge "Go beyond your stack".

## Stack

- Python 3.14, managed with [uv](https://docs.astral.sh/uv/)
- FastAPI for the JSON API and the server-rendered pages
- SQLModel on SQLite
- Jinja templates with htmx, no JavaScript build step
- OpenAI API for the agent features (optional, see below)

## Run it locally

You need `uv`. It installs Python 3.14 by itself if it is missing.

```
uv sync
uv run fastapi dev
```

Then open <http://127.0.0.1:8000>. The API docs are at <http://127.0.0.1:8000/docs>.

The data lives in `skillpath.db` in the folder you start from. Delete the file to start
fresh.

## What it does

| Capability | Where to see it |
|---|---|
| Skill profile | Create a profile with experience, a goal (role, project or stack) and your skills with levels. |
| Gap analysis | The goal skills are suggested from the skill graph. Each one shows as missing, below target or met. Add or remove any of them. |
| Learning path | The gaps become ordered steps with prerequisites first, hours per step and weeks to go. What you already know shortens a step. |
| Progress check | Mark a step done and the next one opens. Undo takes back the newest step. After every edit the page says what was added, removed, reopened or resized. |
| Agent feature | Describe a change in plain words and get proposed edits to tick and apply. Ask for a brief on any step: what carries over from what you know, traps, and a first exercise. |

The learning path is never stored. It is computed from the profile on every request, so
the path, the gaps and the progress figures cannot disagree.

## Extensions

| Extension | Where to see it |
|---|---|
| Weekly plan | "Week by week" under the learning path splits the steps by your hours per week. |
| Export | The weekly plan downloads as Markdown or as a calendar file, one all-day event per week. |
| Closest roles | The eight role templates, ranked by what your skills leave to learn for each. |
| Command line | The same results in the terminal, from the same functions. |

```
uv run skillpath profiles     # list the profiles
uv run skillpath path 1       # steps left for profile 1
uv run skillpath weeks 1      # the weekly plan as Markdown
uv run skillpath roles 1      # the role templates, closest first
```

## The agent features and what happens when a call fails

Set a key in your shell to switch the model on:

```
export OPENAI_API_KEY=...
uv run fastapi dev
```

The key is read from the environment only. It is never written to the database, the
logs or the repository.

Without a key the app still works. Every model call has a rule-based result behind it,
and the page says which one you got:

- Plan edits fall back to the skills the matcher finds in your text.
- Step briefs fall back to curriculum data.

Nothing the model returns is saved unchecked. Proposed edits that name unknown skills,
repeat each other or change nothing are dropped, and the rest wait for your tick.

To see a failure on purpose, make every call fail in a chosen way:

```
SKILLPATH_LLM_FAULT=timeout uv run fastapi dev
```

Accepted values: `not_configured`, `timeout`, `rate_limited`, `unreachable`, `rejected`,
`refused`, `incomplete`, `invalid`.

## Settings

All settings are environment variables.

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | not set | Key for the agent features. |
| `SKILLPATH_LLM_MODEL` | `gpt-6-luna` | Model used for both agent features. |
| `SKILLPATH_LLM_TIMEOUT` | `20` | Seconds before a call counts as failed. |
| `SKILLPATH_LLM_FAULT` | not set | Forces every call to fail, see above. |
| `SKILLPATH_DATABASE_URL` | `sqlite:///skillpath.db` | Where the data is stored. |

## Development

```
uv run pytest             # tests
uv run ruff format .      # format
uv run ruff check .       # lint
uv run mypy               # types, strict
```

The tests run against a temporary SQLite file and never reach the real API.

## Repository guide

- `src/skillpath/`: the service. Logic lives in `profiles.py`, `goals.py`, `paths.py`,
  `progress.py`, `planning.py` and `briefs.py`. The routers in `api.py` and `web.py`
  stay thin and share that logic.
- `src/skillpath/llm.py`: the only place that calls the model.
- `src/skillpath/schedule.py`, `exports.py`, `cli.py`: the weekly plan, its Markdown and
  calendar forms, and the command line client.
- `src/skillpath/data/curriculum.json`: prerequisites, similar skills and effort weights.
- `skills.json`: the skill graph from the hackathon starter kit.
- `tests/`: pytest suite.
- `.worklog/README.md`: the decision log.
- `AGENTS.md`: the instructions the coding agent works under.
- `STACK_TIERS.md`: the stack tiers table from the starter kit.
