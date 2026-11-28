---
description: A short weekly list of what to fix, combining audit, hygiene and gaps, one action per item
---
Call the switchboard `review` tool. It returns three sections, each with at most 3 `items` (most important first)
and `omitted` when more were left out. Show them in this order, under these headings, one line per item ending
with its `action`:

- **Re-profile**: each item of `reprofile`: the task type (category, targets, focus) and how many times the top
  pick was passed over (`overrides`). Action: the `/switchboard:profile …` command.
- **Turn off**: each item of `turn_off`: the plugin or skill `id`, its kind and ≈`tokens` saved. Action: as given.
  For a plugin, add that turning it off also removes its MCP servers (`mcp_servers`, if any) and hooks, so check
  it is not kept for those (a memory or context tool, safety hooks) before turning it off. If the
  section has a `note` instead of items, say it in one line (usage logging is off, or still collecting days).
- **Find a skill**: each item of `find_skill`: the task type and how many times it came up (`count`). Action: the
  search command, which the user may choose to run in a skill directory.

If a section is empty (and has no `note`), say "nothing to do" for it in one line. If `omitted` is present, say
how many more there are and name the full command (`/switchboard:audit`, `/switchboard:hygiene`,
`/switchboard:gaps`).

Do not run any of the actions yourself, do not turn anything off, and do not search or install anything: this
is a read-only summary, and acting on it is the user's call.
