# Work log

Record the decisions that shaped your solution, and why you made them. Pick real choices you had to weigh, not every small step. Judges and reviewers read this alongside your code, demo and agent files.

Keep it short: a few lines per field is enough. Don't put your name or other personal details in this file.

## Linking decisions to your git history

Every decision must be traceable in your commits. Follow these three rules:

1. **Give each decision an ID**: `D1`, `D2`, `D3`, and so on, in the order you make them.
2. **Log it when you make it.** Add the entry to this file in the same commit as the first code that carries the decision out, or in an earlier commit. Don't write the log at the end.
3. **Tag every commit that carries the decision out** with a trailer on the last line of the commit message:

   ```
   Add retry wrapper for outbound HTTP calls

   Decision: D4
   ```

   A commit that carries out more than one decision gets one trailer line per decision.

Don't squash, rebase or force-push your history, because that removes the link between this log and your code.

Check your links before you submit:

```
git log --grep="Decision: D4" --oneline
git log --oneline -- .worklog/README.md
```

The first command should list the commits for that decision. The second should show this file growing over the five days, not appearing in one commit at the end.

## About your build

| | |
|---|---|
| Stack you built in | Python 3.14 (FastAPI, SQLModel, SQLite) |
| Interface (API, CLI, UI, other) | JSON API plus a thin server-rendered UI |
| Coding agent(s) and model(s) | Claude Code with Claude Fable 5.2 |
| LLM used in the agent feature | OpenAI API |
| Extensions built, if any | None yet |

## Decisions

### D1. FastAPI service with a thin server-rendered UI

- **When:** day 1
- **Area:** interface
- **Context:** any interface is accepted, but all five capabilities must run on screen in a 3-minute video, and the code is scored on how idiomatic it is in Python.
- **Options considered:** a CLI; a JSON API only; a JSON API with a separate JavaScript front end; a FastAPI service with server-rendered pages.
- **Choice:** FastAPI with a JSON API under `/api`, plus Jinja pages with htmx on top of the same logic.
- **Why:** pages show better on video than a terminal, and FastAPI with Pydantic models is a clear Python idiom to be judged on. Server-rendered pages keep the whole repo in Python. Trade-off: slower to build than a CLI, and two routers to keep in step.
- **Agent's role:** I asked the agent to recommend an interface. It proposed this over a CLI and I agreed. It wrote the scaffold, and I reviewed the diff before the commit.
- **Commits:** `5290350`
- **Looking back:** to be filled in at the end.

### D2. SQLite through SQLModel, with the skill graph kept in memory

- **When:** day 1
- **Area:** data
- **Context:** profiles, skills, levels and goals must be stored, and the entry must run locally from the README with no extra services.
- **Options considered:** JSON files on disk; SQLAlchemy models with separate Pydantic schemas; SQLModel on SQLite; PostgreSQL.
- **Choice:** SQLModel on a local SQLite file. The skill graph stays in `skills.json` and is loaded read-only at startup instead of being copied into tables.
- **Why:** SQLite needs no setup for a judge running it. SQLModel lets one class define the table and its validation, which is the documented FastAPI pattern. Keeping the graph in the file leaves one source of truth. Trade-off: no migrations, and a profile's skill ids are not foreign keys.
- **Agent's role:** the agent proposed this in its plan and I approved it. Its first version failed the strict type check on the skill upsert, and it fixed that before showing me the result.
- **Commits:** `5290350`
- **Looking back:** to be filled in at the end.

### D3. Learning order from a curated curriculum file, not from the taxonomy

- **When:** day 1
- **Area:** data
- **Context:** `parent_id` in the skill graph is a category link. It cannot say that Python comes before FastAPI, how long a skill takes, or that knowing Express.js makes FastAPI faster to learn.
- **Options considered:** treat the parent as the prerequisite; ask the LLM for the order on every request; keep prerequisites, similar skills, effort weights and role templates in a data file of our own.
- **Choice:** a `curriculum.json` checked against the skill graph at startup, with the order resolved by `graphlib.TopologicalSorter` from the standard library. A step is shortened when a similar skill is already known. A foundation the developer did not list counts at the level of the strongest listed skill built on it.
- **Why:** the path must work with no LLM at all, since a failed call is part of the scoring. Data in a file is easy to review and correct, and a bad name or a cycle fails at startup instead of in a request. Trade-off: the file covers the common skills only, and the hour figures are rough estimates.
- **Agent's role:** the agent proposed the design and wrote the file. Trying a demo profile, it found that a MySQL user was told to learn SQL first, and patched the path. I asked for a deeper check before committing. It found the gap analysis still showed SQL as missing, and moved the rule into one function used by both.
- **Commits:** pending
- **Looking back:** to be filled in at the end.

### D4. The learning path is computed on demand, never stored

- **When:** day 1
- **Area:** architecture
- **Context:** the path depends on the profile's skills and on the goal skills, and both can change at any time.
- **Options considered:** store path steps in tables and update them on every change; compute the path from the current skills and goal skills each time it is shown.
- **Choice:** a pure function builds the path from current data. Only skills and goal skills are stored.
- **Why:** a stored path can go stale, and every edit would need code to repair it. A computed path is always right, and the function is easy to test without a database. Trade-off: finished steps need their own record later, since a learned skill simply drops out of the path.
- **Agent's role:** the agent proposed this in its plan for the learning path and I approved it.
- **Commits:** pending
- **Looking back:** to be filled in at the end.

## Anything else

Optional: known limitations, shortcuts you took because of the five-day window, or what you'd build next.
