---
description: Check whether a phase's CORE acceptance criteria in project.md are met before I move to the next phase.
argument-hint: <phase-number>
allowed-tools: Bash(git status) Bash(git log *) Bash(make test) Bash(make test *) Bash(make lint) Bash(make typecheck)
disable-model-invocation: true
---

Run the phase gate for phase $ARGUMENTS.

1. Read that phase in `project.md`: every **(CORE)** task, the Tests list and the Acceptance criteria.
2. For each item, look for evidence in the repo (code paths, tests, ADRs in `DECISIONS.md`, entries in `RUNBOOK.md`/`COMPLIANCE.md`). Run the test suite, lint and type checks.
3. Reply with a table:

| Item | Status (PASS / FAIL / UNSURE) | Evidence (file:line, test name, ADR) | What's missing |
|---|---|---|---|

4. List any (ADV) work already started (fine, but note it).
5. Verdict: **GO** (all CORE items PASS) or **NO-GO** (list blockers in priority order).
6. Ask me 3 senior-level interview questions about this phase. I'll answer them in the chat; grade my answers strictly and say what a senior engineer would add.

Do not tick checkboxes in `project.md` (I do that). Do not edit files except saving this report to `reviews/YYYY-MM-DD-gate-phase<N>.md`.
