"""Task types no installed skill covers, from `route` results with no good candidate and `direct` picks.

Stores fixed-vocabulary task features (no `stack`) and a date only: no prompt text, no free text. Read-only reporting
never runs anything or touches the network; the search phrase is for the user to run themselves if they wish.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta

from switchboard import choices, paths, profiles

DEFAULT_DAYS, MIN_DAYS, MAX_DAYS = 30, 1, 365
MAX_GROUPS = 20  # keeps the MCP result small; the rest are counted in `omitted`


def _log():
    return paths.home() / "gaps.jsonl"


def record(task: dict) -> bool:
    """Append one row of task features for a gap. Nothing is written when recording is off or the task has
    no known category. Returns whether a row was written."""
    if not choices._recording_on():
        return False
    row = choices.features(task if isinstance(task, dict) else {})
    if row["category"] is None:
        return False
    row.pop("stack")  # the only feature that is not a fixed value, and the gaps report never uses it
    row["date"] = date.today().isoformat()
    paths.append_private(_log(), json.dumps(row, sort_keys=True) + "\n")
    return True


def rows() -> list[dict]:
    try:
        text = _log().read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def _vocab(values, allowed) -> list[str]:
    """Only fixed-vocabulary strings survive, so a hand-edited log cannot put free text in the output."""
    return sorted({v for v in (values if isinstance(values, list) else []) if isinstance(v, str) and v in allowed})


def search_phrase(category: str, targets: list, focus: list) -> str:
    words = " ".join(w.replace("-", " ") for w in [category, *targets, *focus]).split()
    return " ".join(dict.fromkeys(words))  # each word once, in order


def groups(gap_rows: list, choice_rows: list, today: str, days: int = DEFAULT_DAYS) -> dict:
    """Gap rows plus `chosen: "direct"` choice rows from the last `days` days, grouped by (category, targets,
    focus), most frequent first."""
    since = (date.fromisoformat(today) - timedelta(days=days - 1)).isoformat()
    rows_in = [r for r in gap_rows if isinstance(r, dict)] + \
              [r for r in choice_rows if isinstance(r, dict) and r.get("chosen") == choices.DIRECT]
    count, last = defaultdict(int), {}
    for r in rows_in:
        d, cat = r.get("date"), r.get("category")
        if not isinstance(d, str) or not since <= d <= today or cat not in profiles.CATEGORIES:
            continue
        key = (cat, tuple(_vocab(r.get("targets"), profiles.TARGETS)), tuple(_vocab(r.get("focus"), profiles.FOCUS)))
        count[key] += 1
        last[key] = max(last.get(key, d), d)
    ordered = sorted(count, key=lambda k: (-count[k], k))
    out = [{"category": c, "targets": list(t), "focus": list(f), "count": count[(c, t, f)],
            "last_seen": last[(c, t, f)], "search": search_phrase(c, list(t), list(f))}
           for c, t, f in ordered[:MAX_GROUPS]]
    res = {"days": days, "groups": out}
    if len(ordered) > MAX_GROUPS:
        res["omitted"] = len(ordered) - MAX_GROUPS
    return res


def report(days=DEFAULT_DAYS) -> dict:
    days = max(MIN_DAYS, min(int(days or DEFAULT_DAYS), MAX_DAYS))
    return groups(rows(), choices.rows(), date.today().isoformat(), days)


def forget() -> int:
    n = len(rows())
    try:
        _log().unlink()
    except FileNotFoundError:
        pass
    return n
