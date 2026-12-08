# Agent guide

skillpath turns a developer's current skills and a goal into a personal learning path.
It is a hackathon entry built in Python, a stack outside the author's home stack, so
idiomatic Python matters more here than clever code.

## Stack

- Python 3.14, managed with `uv`.
- FastAPI for the JSON API and the server-rendered pages.
- SQLModel on SQLite for storage.
- Jinja templates with htmx for the UI. No JavaScript build step.

## Layout

- `src/skillpath/models.py`: tables and request/response models.
- `src/skillpath/db.py`: SQLite engine setup.
- `src/skillpath/skills.py`: read-only skill graph loaded from `skills.json`.
- `src/skillpath/curriculum.py`: prerequisites, similar skills, effort weights, aliases
  and role templates, loaded from `data/curriculum.json`.
- `src/skillpath/profiles.py`, `goals.py`, `paths.py`, `progress.py`: the logic. Routers stay
  thin.
- `src/skillpath/llm.py`: the only place that calls the model. Every failure leaves it as one
  `LLMError` with a reason.
- `src/skillpath/planning.py`, `briefs.py`: the two agent features. Each one catches `LLMError`
  and returns a rule-based result instead.
- `src/skillpath/schedule.py`, `exports.py`: the path week by week, and that plan as Markdown
  or a calendar file.
- `src/skillpath/api.py`: JSON API under `/api`.
- `src/skillpath/web.py`: HTML pages and htmx partials.
- `src/skillpath/cli.py`: read-only command line client, `uv run skillpath --help`.
- `tests/`: pytest, run against a temporary SQLite file.

## Commands

```
uv run fastapi dev        # run locally
uv run pytest             # tests
uv run ruff format .      # format
uv run ruff check .       # lint
uv run mypy               # types, strict
```

All four checks must pass before a change is shown for review.

## Conventions

- Type hints everywhere. mypy runs in strict mode.
- Validation lives in the Pydantic and SQLModel models, not in handlers.
- The API and the pages share the same logic functions. Do not duplicate rules in routers.
- `skills.json` is the source of truth for skills. `parent_id` is a category link, not a
  prerequisite. Learning order lives in `data/curriculum.json`.
- The learning path is computed from current data on every request. Do not store it.
- Short comments only, and only when the code cannot say it.

## Rules

- Never store a secret. API keys come from environment variables and never reach the
  repo, the logs or the database.
- Every LLM call needs a working path for when the call fails.
- Use public libraries only. Do not bring in code from outside this repository.
- Log each real decision in `.worklog/README.md` in the same commit as the first code
  that carries it out, and end every such commit message with `Decision: Dn`.
- Never squash, rebase or force-push.
- A human approves every commit and every push.
