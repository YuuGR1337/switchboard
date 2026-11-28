---
description: Delete Switchboard's local history of which skills you picked and used, and the task types no skill fitted
---
This deletes `~/.switchboard/choices.jsonl` (which skill you picked for which kind of task) and
`~/.switchboard/usage.jsonl` with `first_seen.json` (which skills you used, for `/switchboard:hygiene`), and
`~/.switchboard/gaps.jsonl` (task types no skill fitted, for `/switchboard:gaps`). Deleting the usage log restarts the
30-day hygiene window. Profiles are kept.

First ask the user to confirm with AskUserQuestion (options: "Delete my history", "Keep it").
Only if they confirm, call the switchboard `forget` tool with `confirm: true` and report how many choice, usage and gap
entries were removed.
To stop recording instead, tell them to put `{"record_choices": false}` and/or `{"record_usage": false}` in
`~/.switchboard/settings.json`.
