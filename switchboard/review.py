"""Weekly review: one short list combining `audit`, `hygiene` and `gaps`, each item with exactly one action.

Read-only: it changes no settings, runs nothing, never reads session transcripts, stores no prompts and makes no
network calls. The only things written are a date in `review.json` (the last review, or the first session start
before any review) and, when the optional session-start reminder is shown, an empty per-day marker in `state/`.
"""
from __future__ import annotations

import json
import os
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
               "action": f"Remove or move the {'folder' if s.get('kind', 'skill') == 'skill' else 'file'} {s.get('path')}"}
              for s in h.get("skills") or []]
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
    # groups the upstream reports already left out still count, so `omitted` covers every one
    for key, extra in (("turn_off", sum((h.get("omitted") or {}).get(k, 0) for k in ("plugins", "skills"))),
                       ("find_skill", gap_report.get("omitted") or 0)):
        if isinstance(extra, int) and extra > 0:
            out[key]["omitted"] = out[key].get("omitted", 0) + extra
    note = hygiene_note(h)
    if note:
        out["turn_off"]["note"] = note
    return out


# --- optional weekly reminder -----------------------------------------------------------------------------------

def _state_file():
    return paths.home() / "review.json"


def _last_run():
    try:
        s = json.loads(_state_file().read_text())
        return date.fromisoformat(s["last_run"]) if isinstance(s, dict) and isinstance(s.get("last_run"), str) else None
    except (OSError, ValueError, KeyError):
        return None


def _save_last_run(day: str) -> None:
    paths.write_private(_state_file(), json.dumps({"last_run": day}))


def reminder_on() -> bool:
    try:
        return json.loads((paths.home() / "settings.json").read_text()).get("review_reminder", True) is not False
    except (OSError, ValueError, AttributeError):
        return True


def mark_run(today: str | None = None) -> None:
    """Remember the date of this review (a date only), also while the reminder is off, so turning it back on
    counts from the real last review."""
    _save_last_run(today or date.today().isoformat())


def _claim_today(today: str) -> bool:
    """Atomically claim today's reminder, so concurrent session starts show it once. The marker sits in `state/`,
    which is cleared after a day."""
    marker = paths.home() / "state" / f"review-reminded-{today}.json"
    marker.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.close(os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600))
    except FileExistsError:
        return False
    return True


def due(today: str | None = None) -> bool:
    """True at most once a day, when the last review is 7+ days old. The first session start only starts the
    clock, so a new install is not nagged. Off with {"review_reminder": false}."""
    if not reminder_on():
        return False
    today = today or date.today().isoformat()
    last = _last_run()
    if last is None:
        _save_last_run(today)
        return False
    if (date.fromisoformat(today) - last) < timedelta(days=REMIND_DAYS):
        return False
    return _claim_today(today)
