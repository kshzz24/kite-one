---
description: Give me a graded hint for a problem I'm stuck on, without solving it for me.
argument-hint: <level 1-4> <what I'm stuck on>
disable-model-invocation: true
---

I'm stuck. Arguments: $ARGUMENTS

The first argument is the hint level (default 1 if missing). The rest describes the problem. Read the relevant code and the matching phase in `project.md` first.

Give **only** the requested level:

| Level | What to give |
|---|---|
| 1 | One guiding question that points at the right area. No answer. |
| 2 | Name the concept, pattern or bug class, and the section of `Python_Django_AI_Learning.md` or `project.md` to read. |
| 3 | The approach in plain language or language-neutral pseudocode (steps, data flow, edge cases). No Python. |
| 4 | The smallest illustrative snippet (≤ 10 lines) on a **toy example that is not my code**, plus what to adapt. |

After the hint, ask me one question to check that I understood it. Don't edit any files.
