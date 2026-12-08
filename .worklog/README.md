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
| LLM used in the agent feature | OpenAI API, model set by `SKILLPATH_LLM_MODEL` |
| Extensions built, if any | Weekly plan, Markdown and calendar export, closest roles, command line client (D8) |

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
- **Looking back:** it held. Every later feature was one logic function with two thin routes on top, and the same tests cover both. The price was page-only details, such as telling the user when an htmx action fails.

### D2. SQLite through SQLModel, with the skill graph kept in memory

- **When:** day 1
- **Area:** data
- **Context:** profiles, skills, levels and goals must be stored, and the entry must run locally from the README with no extra services.
- **Options considered:** JSON files on disk; SQLAlchemy models with separate Pydantic schemas; SQLModel on SQLite; PostgreSQL.
- **Choice:** SQLModel on a local SQLite file. The skill graph stays in `skills.json` and is loaded read-only at startup instead of being copied into tables.
- **Why:** SQLite needs no setup for a judge running it. SQLModel lets one class define the table and its validation, which is the documented FastAPI pattern. Keeping the graph in the file leaves one source of truth. Trade-off: no migrations, and a profile's skill ids are not foreign keys.
- **Agent's role:** the agent proposed this in its plan and I approved it. Its first version failed the strict type check on the skill upsert, and it fixed that before showing me the result.
- **Commits:** `5290350`
- **Looking back:** good enough for this size. SQLite needed two things by hand: foreign keys switched on per connection, and a guard for ids larger than it can store.

### D3. Learning order from a curated curriculum file, not from the taxonomy

- **When:** day 1
- **Area:** data
- **Context:** `parent_id` in the skill graph is a category link. It cannot say that Python comes before FastAPI, how long a skill takes, or that knowing Express.js makes FastAPI faster to learn.
- **Options considered:** treat the parent as the prerequisite; ask the LLM for the order on every request; keep prerequisites, similar skills, effort weights and role templates in a data file of our own.
- **Choice:** a `curriculum.json` checked against the skill graph at startup, with the order resolved by `graphlib.TopologicalSorter` from the standard library. A step is shortened when a similar skill is already known. A foundation the developer did not list counts at the level of the strongest listed skill built on it.
- **Why:** the path must work with no LLM at all, since a failed call is part of the scoring. Data in a file is easy to review and correct, and a bad name or a cycle fails at startup instead of in a request. Trade-off: the file covers the common skills only, and the hour figures are rough estimates.
- **Agent's role:** the agent proposed the design and wrote the file. Trying a demo profile, it found that a MySQL user was told to learn SQL first, and patched the path. I asked for a deeper check before committing. It found the gap analysis still showed SQL as missing, and moved the rule into one function used by both.
- **Commits:** `e008ffc`
- **Looking back:** the right call. The path, the gap analysis and both fallbacks run on this file with no model. It still covers the common skills only.

### D4. The learning path is computed on demand, never stored

- **When:** day 1
- **Area:** architecture
- **Context:** the path depends on the profile's skills and on the goal skills, and both can change at any time.
- **Options considered:** store path steps in tables and update them on every change; compute the path from the current skills and goal skills each time it is shown.
- **Choice:** a pure function builds the path from current data. Only skills and goal skills are stored.
- **Why:** a stored path can go stale, and every edit would need code to repair it. A computed path is always right, and the function is easy to test without a database. Trade-off: finished steps need their own record later, since a learned skill simply drops out of the path.
- **Agent's role:** the agent proposed this in its plan for the learning path and I approved it.
- **Commits:** `e008ffc`
- **Looking back:** this paid off more than planned. Progress became one extra table, and the four extensions in D8 are plain functions over the same computed path.

### D5. Finished steps are a record beside the computed path

- **When:** day 4
- **Area:** architecture
- **Context:** the progress check must tell when a step is done, what comes next, and what happens when the path changes. D4 means there are no stored steps to tick off.
- **Options considered:** store the path after all and flag steps as done; keep a done flag per goal skill; raise the skill on the profile and keep a separate row for each finished step.
- **Choice:** finishing a step raises that skill on the profile to the step's level and adds a `CompletedStep` row holding the levels, the hours and the level listed before. The path is still computed, so the step drops out and the next one opens. Each edit compares the path before and after and reports what was added, removed, reopened or resized.
- **Why:** the profile stays the one source the path is built from, so progress and gap analysis cannot disagree. The row carries what undo and the progress figures need. Trade-off: a step is self-reported, and a hand edit of a skill has to drop the finished rows it contradicts.
- **Agent's role:** the agent proposed the design. I asked it to review its own plan more deeply before coding. It found six flaws, among them that undo would turn an inferred level into a listed one and that a goal change would show no notice. It also found that the path order used direct prerequisites only, which let a step shrink silently, and fixed that with a test. Before the commit a second agent instance reviewed the diff and reproduced each finding with a script. That showed undo was unsafe out of order and after a hand edit, and that two requests could finish one step twice. Undo now takes back the newest step only, and the table has a unique constraint.
- **Commits:** `0a57a55`
- **Looking back:** the second review instance was worth its time: it found the unsafe undo and the double finish before the commit. Steps are still self-reported, which is the weak point of the progress check.

### D6. One gateway for every model call, with failure as a normal outcome

- **When:** day 5
- **Area:** agent feature
- **Context:** the agent feature is scored on how it behaves when a call fails. The SDK waits ten minutes by default, and a refusal or a cut-off answer arrives without an exception.
- **Options considered:** call the SDK where each feature needs it; a result type returned by every call; one module that owns the client and raises a single error type.
- **Choice:** `llm.py` holds the only client. `ask` takes a Pydantic model and returns it validated, or raises `LLMError` with one of eight reasons. It uses a 20 second timeout and one retry, and treats a refusal, a cut-off answer and a wrong shape as failures. A setting makes every call fail in a chosen way. With no key the app runs on its rules and says so.
- **Why:** one place to get the failure cases right, and one exception for callers to catch, which is how Python code usually handles this. The fault setting lets the tests and the demo show each failure without waiting for a real one. Trade-off: the fault setting skips the SDK, so the mapping from SDK errors is covered by tests with a fake client instead.
- **Agent's role:** the agent proposed the gateway in its research before any agent code existed. I chose this direction over a chat agent with tool calls. Before writing it, the agent installed the SDK in a scratch environment to check the real method names and error classes instead of trusting its memory.
- **Commits:** `535d6e4`
- **Looking back:** it kept both agent features small, since neither handles errors itself. The fault setting made it possible to see all eight failure cases through the real pages.

### D7. The model proposes, the rules check, the developer applies

- **When:** day 5
- **Area:** agent feature
- **Context:** a request like "I come from Node, FastAPI first, skip the data libraries" cannot be handled by keyword rules, but a model can invent skills or change a plan in ways the developer did not ask for.
- **Options considered:** a chat agent that edits the plan through tool calls; let the model rewrite the goal skills directly; let it return proposed edits that are checked and then shown for approval.
- **Choice:** the model returns edits (set a level, or remove) with a reason each. Code drops any edit that names a skill outside the graph, repeats another, or changes nothing. The page shows the rest with tick boxes, and applying saves all ticked edits in one transaction. If the call fails, the skills named in the request are proposed by the existing matcher. The same pattern gives each path step a brief: what carries over from the closest known skill, three traps, and a first exercise. A brief is stored after the first good answer and falls back to curriculum data.
- **Why:** nothing the model says reaches the database unchecked or unseen, and one request means one call, so a failure has one clean fallback. The path itself stays rule-based (D3). Trade-off: less impressive than a free chat, and a brief from the rules has no traps, since those need the model.
- **Agent's role:** the agent wrote both features and their tests against a fake client. It left the developer's name out of the prompts without being asked, and added a test fixture that removes any API key from the environment so the tests cannot reach the real API.
- **Commits:** `0df2c25`
- **Looking back:** the checks on the model's answer held up. The rule fallback was weaker than it looked: it proposed a skill the developer said they came from. That was fixed in `cd14a78`.

### D8. Extensions are more views of the computed path

- **When:** day 5
- **Area:** extensions
- **Context:** extensions only break ties, and each one has to show in a few seconds of video. One day was left.
- **Options considered:** a third model call that fills a profile from pasted CV text; a quiz that checks a step; small features that reuse the path function: a weekly plan, exports, a ranking of the role templates and a command line client.
- **Choice:** the four small ones. The weekly plan splits the path by the hours a week on the profile. The Markdown and calendar exports are two more formats of that plan. Closest roles runs the path function once per role template. The command line client prints the same results from the same functions. None of them stores anything.
- **Why:** D4 made each of these a short function over data that already exists, so they add little risk on the last day. A third model call would add one more failure path to get right with no time left. Trade-off: none of them makes the agent smarter.
- **Agent's role:** the agent listed five candidates in its research on day 1. On the last day I told it to work through the open list without stopping to ask. It built these four with tests and left out the profile from text, for the reason above.
- **Commits:** `c38e945`, `a4d2598`, `cb07a24`
- **Looking back:** they went in on the last day without touching the core, which is what D4 was for.

## Anything else

Known limits: a step is finished when the developer says so, the hour figures are rough estimates, and the curriculum file covers the common skills only. There are no accounts and no migrations, so this is a local, single-user tool.

On day 5 a disk fault on the build machine destroyed the three local commits for D5 to D7 before they were pushed. The agent rebuilt them by replaying the edits recorded in its own session log on top of the last pushed commit. It checked the result against the files that survived and against the 138 tests those commits had. That is why these three commits are a few hours younger than the work in them.

What I would build next: a check for each step that is graded by code, so progress is shown and not only claimed.

Redacted session logs for days 4 and 5 are in `.worklog/sessions/`.
