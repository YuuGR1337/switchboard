"""Weekly review: one short list combining `audit`, `hygiene` and `gaps`, each item with exactly one action.

Read-only: it changes no settings, runs nothing, never reads session transcripts, stores no prompts and makes no
network calls. The only thing written is the date of the last review (for the optional session-start reminder).
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from switchboard import paths, profiles

MAX_ITEMS = 3  # per section, most important first
REMIND_DAYS = 7


def _vocab(values, allowed) -> list[str]:
    return sorted({v for v in (values if isinstance(values, list) else []) if isinstance(v, str) and v in allowed})


def _section(items: list) -> dict:
    out = {"items": items[:MAX_ITEMS]}
    if len(items) > MAX_ITEMS:
        out["omitted"] = len(items) - MAX_ITEMS
    return out


def reprofile(audit_groups: list, known) -> list[dict]:
    """Task types where the top pick keeps getting passed over. Only installed skill ids and fixed-vocabulary
    values survive, so a hand-edited choice log cannot put free text in the output."""
    out = []
    for g in audit_groups if isinstance(audit_groups, list) else []:
        if not isinstance(g, dict) or g.get("category") not in profiles.CATEGORIES:
            continue
        ids = [i for i in dict.fromkeys([*(g.get("passed_over") or []), *(g.get("chosen") or [])])
               if isinstance(i, str) and i in known]
        if not ids:
            continue
        out.append({"category": g["category"], "targets": _vocab(g.get("targets"), profiles.TARGETS),
                    "focus": _vocab(g.get("focus"), profiles.FOCUS), "overrides": g.get("overrides", 0),
                    "action": "/switchboard:profile " + " ".join(ids)})
    return out


def turn_off(h: dict) -> list[dict]:
    """Whole unused plugins and unused user/project skills from the hygiene report, biggest saving first."""
    items = [{"kind": "plugin", "id": p["plugin_key"], "tokens": p["tokens"], "mcp_servers": p.get("mcp_servers", []),
              "action": f"Turn off {p['plugin_key']} with /plugin"} for p in h.get("plugins") or []]
    items += [{"kind": s.get("kind", "skill"), "id": s["id"], "tokens": s["tokens"],
               "action": f"Remove or move the folder {s.get('path')}"} for s in h.get("skills") or []]
    return sorted(items, key=lambda x: -x["tokens"])


def hygiene_note(h: dict):
    if h.get("recording") is False:
        return "usage logging is off"
    if h.get("collecting"):
        return f"collecting {h['days_logged']}/{h['window_days']} days"
    return None


def find_skill(gap_report: dict) -> list[dict]:
    return [{"category": g["category"], "targets": g["targets"], "focus": g["focus"], "count": g["count"],
             "action": f"npx skills find {g['search']}"} for g in gap_report.get("groups") or []]


def build(audit_groups: list, h: dict, gap_report: dict, known) -> dict:
    out = {"reprofile": _section(reprofile(audit_groups, known)), "turn_off": _section(turn_off(h)),
           "find_skill": _section(find_skill(gap_report))}
    note = hygiene_note(h)
    if note:
        out["turn_off"]["note"] = note
    return out


# --- optional weekly reminder -----------------------------------------------------------------------------------

def _state_file():
    return paths.home() / "review.json"


def _state() -> dict:
    try:
        s = json.loads(_state_file().read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in s.items() if k in ("last_run", "last_reminded") and isinstance(v, str)} \
        if isinstance(s, dict) else {}


def _save(state: dict) -> None:
    paths.write_private(_state_file(), json.dumps(state, sort_keys=True))


def reminder_on() -> bool:
    try:
        return json.loads((paths.home() / "settings.json").read_text()).get("review_reminder", True) is not False
    except (OSError, ValueError, AttributeError):
        return True


def mark_run(today: str | None = None) -> None:
    """Remember the date of this review (a date only), so the reminder waits another week."""
    if reminder_on():
        _save(dict(_state(), last_run=today or date.today().isoformat()))


def due(today: str | None = None) -> bool:
    """True at most once a day, when the last review is 7+ days old. The first session start only starts the
    clock, so a new install is not nagged. Off with {"review_reminder": false}."""
    if not reminder_on():
        return False
    today = today or date.today().isoformat()
    s = _state()
    try:
        last = date.fromisoformat(s["last_run"])
    except (KeyError, ValueError):
        _save(dict(s, last_run=today))
        return False
    if (date.fromisoformat(today) - last) < timedelta(days=REMIND_DAYS) or s.get("last_reminded") == today:
        return False
    _save(dict(s, last_reminded=today))
    return True
