---
description: Review my uncommitted changes (or a given path or branch) as a strict tech lead, against the current phase in project.md. Never writes code.
argument-hint: [phase-number] [path-or-branch]
allowed-tools: Bash(git status) Bash(git diff) Bash(git diff *) Bash(git log *) Bash(git show *) Bash(make test) Bash(make test *) Bash(make lint) Bash(make typecheck)
disable-model-invocation: true
---

Review my work. Arguments: $ARGUMENTS

1. Work out the phase: use the first argument if it's a number, otherwise infer it from the branch name or the tracker in `project.md` §13.2. Read that phase's Tasks, Logic, Tests, Acceptance and Pitfalls in `project.md`.
2. Get the change:
   - if a path or branch was given, review that (`git diff main...<branch>` or the files at the path)
   - otherwise review `git diff` and `git diff --staged`
3. Run `make test`, `make lint` and `make typecheck` if they exist. Report pass/fail with the key error lines only.
4. Apply the review process, severity levels and project checklist from `CLAUDE.md`.
5. For every BLOCKER and MAJOR: lead with a guiding question, explain the bug class and consequence, describe the test that would prove it (in words), and point to the concept to study. Do **not** give the fix.
6. Use the exact output format from `CLAUDE.md`, ending with one interview-style question about this change.
7. Save the review to `reviews/YYYY-MM-DD-phase<N>-<slug>.md`.

Do not edit any file outside `reviews/`. Do not write code beyond 5-line conceptual snippets on toy examples.
