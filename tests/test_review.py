import json
import os
import tempfile
import unittest
from pathlib import Path

from switchboard import review

KNOWN = {"a:x", "b:y", "c:z"}
EMPTY_HYGIENE = {"collecting": False, "window_days": 30, "plugins": [], "mostly_unused": [], "skills": [],
                 "tokens_now": 0, "tokens_after": 0}


def audit_group(**kw):
    return dict({"category": "debugging", "targets": ["files"], "focus": ["correctness"], "overrides": 3,
                 "chosen": ["b:y"], "passed_over": ["a:x"]}, **kw)


def gap(n, **kw):
    return dict({"category": "testing", "targets": ["ui"], "focus": ["accessibility"], "count": n,
                 "last_seen": "2026-11-26", "search": "testing ui accessibility"}, **kw)


class SectionsTest(unittest.TestCase):
    def test_empty_states(self):
        self.assertEqual(review.build([], EMPTY_HYGIENE, {"days": 30, "groups": []}, KNOWN),
                         {"reprofile": {"items": []}, "turn_off": {"items": []}, "find_skill": {"items": []}})

    def test_reprofile_names_passed_over_and_chosen_ids(self):
        (item,) = review.reprofile([audit_group()], KNOWN)
        self.assertEqual(item, {"category": "debugging", "targets": ["files"], "focus": ["correctness"],
                                "overrides": 3, "action": "/switchboard:profile a:x b:y"})

    def test_reprofile_drops_free_text_and_unknown_ids(self):
        groups = [audit_group(category="my secret project"),                     # not a category
                  audit_group(chosen=["gone:skill"], passed_over=["Bob's notes"]),  # no installed id left
                  audit_group(targets=["files", "the Acme repo"], chosen=["c:z", "rm -rf /"])]
        (item,) = review.reprofile(groups, KNOWN)
        self.assertEqual(item["targets"], ["files"])
        self.assertEqual(item["action"], "/switchboard:profile a:x c:z")
        self.assertNotIn("Acme", json.dumps(item))

    def test_turn_off_biggest_saving_first_with_one_action(self):
        h = dict(EMPTY_HYGIENE, plugins=[{"plugin_key": "ecc@ecc", "skills": 4, "tokens": 900, "mcp_servers": ["m"]}],
                 skills=[{"id": "user:old", "kind": "skill", "path": "/home/u/.claude/skills/old", "tokens": 1200}])
        items = review.turn_off(h)
        self.assertEqual([i["id"] for i in items], ["user:old", "ecc@ecc"])
        self.assertEqual(items[0]["action"], "Remove or move the folder /home/u/.claude/skills/old")
        self.assertEqual(items[1]["action"], "Turn off ecc@ecc with /plugin")
        self.assertEqual(items[1]["mcp_servers"], ["m"])

    def test_turn_off_says_file_for_commands_and_agents(self):
        h = dict(EMPTY_HYGIENE, skills=[{"id": "user:cmd", "kind": "command", "path": "/c/cmd.md", "tokens": 9},
                                        {"id": "user:ag", "kind": "agent", "path": "/a/ag.md", "tokens": 8},
                                        {"id": "user:sk", "kind": "skill", "path": "/s/sk", "tokens": 7}])
        self.assertEqual([i["action"] for i in review.turn_off(h)],
                         ["Remove or move the file /c/cmd.md", "Remove or move the file /a/ag.md",
                          "Remove or move the folder /s/sk"])

    def test_omitted_includes_what_upstream_reports_left_out(self):
        h = dict(EMPTY_HYGIENE, skills=[{"id": "user:s", "path": "/s", "tokens": 1}], omitted={"skills": 4, "plugins": 1})
        out = review.build([], h, {"groups": [gap(5), gap(3)], "omitted": 6}, KNOWN)
        self.assertEqual(out["turn_off"]["omitted"], 5)
        self.assertEqual(out["find_skill"]["omitted"], 6)
        out = review.build([], h, {"groups": [gap(n) for n in (8, 6, 4, 2)], "omitted": 6}, KNOWN)
        self.assertEqual(out["find_skill"]["omitted"], 7)

    def test_turn_off_notes_when_hygiene_cannot_judge(self):
        out = review.build([], {"recording": False}, {"groups": []}, KNOWN)
        self.assertEqual(out["turn_off"], {"items": [], "note": "usage logging is off"})
        out = review.build([], {"collecting": True, "days_logged": 4, "window_days": 30}, {"groups": []}, KNOWN)
        self.assertEqual(out["turn_off"]["note"], "collecting 4/30 days")

    def test_find_skill_action_is_the_search(self):
        (item,) = review.find_skill({"groups": [gap(4)]})
        self.assertEqual(item["action"], "npx skills find testing ui accessibility")
        self.assertEqual(item["count"], 4)

    def test_each_section_capped_at_three_most_important_first(self):
        audits = [audit_group(overrides=n) for n in (9, 7, 5, 3, 2)]
        h = dict(EMPTY_HYGIENE, skills=[{"id": f"user:s{n}", "path": f"/s{n}", "tokens": n} for n in (10, 50, 30, 20)])
        out = review.build(audits, h, {"groups": [gap(n) for n in (8, 6, 4, 2)]}, KNOWN)
        self.assertEqual([i["overrides"] for i in out["reprofile"]["items"]], [9, 7, 5])
        self.assertEqual(out["reprofile"]["omitted"], 2)
        self.assertEqual([i["id"] for i in out["turn_off"]["items"]], ["user:s50", "user:s30", "user:s20"])
        self.assertEqual(out["turn_off"]["omitted"], 1)
        self.assertEqual([i["count"] for i in out["find_skill"]["items"]], [8, 6, 4])
        self.assertEqual(out["find_skill"]["omitted"], 1)
        for section in out.values():
            for item in section["items"]:
                self.assertIsInstance(item["action"], str)


class ReminderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SWITCHBOARD_HOME"] = self.tmp.name
        self.home = Path(self.tmp.name)
        self.state = self.home / "review.json"

    def tearDown(self):
        os.environ.pop("SWITCHBOARD_HOME", None)
        self.tmp.cleanup()

    def test_first_start_starts_the_clock(self):
        self.assertFalse(review.due("2026-11-28"))
        self.assertEqual(json.loads(self.state.read_text()), {"last_run": "2026-11-28"})
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)

    def test_due_after_seven_days_once_a_day(self):
        review.mark_run("2026-11-20")
        self.assertFalse(review.due("2026-11-26"))
        self.assertTrue(review.due("2026-11-27"))
        self.assertFalse(review.due("2026-11-27"))  # already reminded today
        self.assertTrue(review.due("2026-11-28"))

    def test_running_review_resets_the_week(self):
        review.mark_run("2026-11-01")
        review.mark_run("2026-11-27")
        self.assertFalse(review.due("2026-11-28"))

    def test_reminder_off(self):
        settings = self.home / "settings.json"
        review.mark_run("2026-11-01")
        settings.write_text(json.dumps({"review_reminder": False}))
        self.assertFalse(review.due("2026-11-28"))
        review.mark_run("2026-11-27")  # runs while off are still counted
        settings.write_text(json.dumps({"review_reminder": True}))
        self.assertFalse(review.due("2026-11-28"))  # re-enabling counts from the real last review

    def test_concurrent_session_starts_remind_once(self):
        review.mark_run("2026-11-01")
        self.assertEqual([review.due("2026-11-28") for _ in range(3)], [True, False, False])
        marker = self.home / "state" / "review-reminded-2026-11-28.json"
        self.assertEqual(marker.stat().st_mode & 0o777, 0o600)

    def test_bad_state_file_restarts_the_clock(self):
        self.state.write_text("{not json")
        self.assertFalse(review.due("2026-11-28"))
        self.state.write_text(json.dumps({"last_run": "yesterday", "prompt": "free text"}))
        self.assertFalse(review.due("2026-11-28"))
        self.state.write_text(json.dumps(["not", "a", "dict"]))
        self.assertFalse(review.due("2026-11-28"))
        self.assertEqual(json.loads(self.state.read_text()), {"last_run": "2026-11-28"})


if __name__ == "__main__":
    unittest.main()
