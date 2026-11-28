---
description: List task types that no installed skill covers, with a search phrase to find one
---
Call the switchboard `gaps` tool (pass `days` only if the user gave a window, 1–365; default 30).

A gap is a task where `route` found no candidate, or only weak ones, or where the user chose "No skill, do it
directly". For each group it returns, say in one line: the task type (category, targets, focus), how many times it
came up (`count`) and when it was last seen (`last_seen`). Under it, show the `search` phrase as a command the
user may choose to run in a skill directory, for example `npx skills find <search>`.

Do not run that command or any search yourself, and do not install anything: Switchboard is local only, and
finding a skill is the user's call. If `omitted` is present, say how many smaller groups were left out. If there
are no groups, say no gaps were recorded in the window.
