import ast
import json
import os
import tempfile
import unittest
from pathlib import Path

from switchboard import choices, gaps

PKG = Path(__file__).resolve().parent.parent / "switchboard"
TASK = {"category": "testing", "targets": ["design"], "focus": ["accessibility"], "stack": ["python"],
        "summary": "check the checkout page for my client Acme"}
# the networking and process modules of the standard library; a new one imported anywhere fails the test
NETWORK = {"socket", "socketserver", "ssl", "select", "selectors", "asyncio", "urllib", "http", "ftplib", "poplib",
           "imaplib", "smtplib", "telnetlib", "nntplib", "xmlrpc", "webbrowser", "wsgiref", "subprocess",
           "multiprocessing", "concurrent", "pty"}


class GapsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SWITCHBOARD_HOME"] = self.tmp.name
        self.home = Path(self.tmp.name)
        self.log = self.home / "gaps.jsonl"

    def tearDown(self):
        os.environ.pop("SWITCHBOARD_HOME", None)
        self.tmp.cleanup()

    def test_record_stores_features_and_date_only(self):
        self.assertTrue(gaps.record(dict(TASK, targets=["design", "the Acme checkout page"])))
        (row,) = [json.loads(l) for l in self.log.read_text().splitlines()]
        self.assertEqual(set(row), {"date", "category", "targets", "focus", "depth", "cost", "role"})  # no stack
        self.assertEqual(row["targets"], ["design"])
        self.assertNotIn("Acme", self.log.read_text())
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)

    def test_record_never_follows_a_symlink(self):
        target = self.home / "elsewhere.txt"
        target.write_text("keep\n")
        self.log.symlink_to(target)
        with self.assertRaises(OSError):
            gaps.record(TASK)
        self.assertEqual(target.read_text(), "keep\n")

    def test_choice_log_never_follows_a_symlink(self):
        target = self.home / "elsewhere.txt"
        target.write_text("keep\n")
        (self.home / "choices.jsonl").symlink_to(target)
        with self.assertRaises(OSError):
            choices.record(TASK, ["a:x"], "a:x")
        self.assertEqual(target.read_text(), "keep\n")

    def test_append_resets_an_existing_log_to_0600(self):
        self.log.write_text("")
        self.log.chmod(0o644)
        self.assertTrue(gaps.record(TASK))
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)

    def test_symlink_refused_without_o_nofollow(self):
        from unittest import mock
        from switchboard import paths
        target = self.home / "elsewhere.txt"
        target.write_text("keep\n")
        self.log.symlink_to(target)
        with mock.patch.object(paths.os, "O_NOFOLLOW", 0, create=True):
            with self.assertRaises(OSError):
                paths.append_private(self.log, "x\n")
        self.assertEqual(target.read_text(), "keep\n")

    def test_record_skips_unknown_category(self):
        self.assertFalse(gaps.record({"category": "write my essay about Bob"}))
        self.assertFalse(self.log.exists())

    def test_record_choices_false_writes_nothing(self):
        (self.home / "settings.json").write_text(json.dumps({"record_choices": False}))
        self.assertFalse(gaps.record(TASK))
        self.assertFalse(self.log.exists())
        self.assertEqual(gaps.report(), {"days": 30, "groups": []})

    def test_groups_by_task_type_most_frequent_first(self):
        g = lambda d, **kw: dict({"category": "testing", "targets": ["design"], "focus": ["accessibility"]}, date=d, **kw)
        gap_rows = [g("2026-11-20"), g("2026-11-25"), g("2026-11-26", focus=["ux"]),
                    g("2026-09-01"),  # outside the window
                    g("2026-11-26", category="not-a-category")]
        out = gaps.groups(gap_rows, [], "2026-11-28", 30)
        self.assertEqual(out["days"], 30)
        self.assertEqual([(x["focus"], x["count"], x["last_seen"]) for x in out["groups"]],
                         [(["accessibility"], 2, "2026-11-25"), (["ux"], 1, "2026-11-26")])
        self.assertEqual(out["groups"][0]["search"], "testing design accessibility")
        self.assertNotIn("omitted", out)

    def test_direct_choices_count_as_gaps(self):
        picks = [dict(category="docs", targets=["docs"], focus=[], date="2026-11-27", offered=["a:x"], chosen="direct"),
                 dict(category="docs", targets=["docs"], focus=[], date="2026-11-27", offered=["a:x"], chosen="a:x")]
        out = gaps.groups([], picks, "2026-11-28")
        self.assertEqual([(x["category"], x["targets"], x["count"]) for x in out["groups"]], [("docs", ["docs"], 1)])

    def test_report_reads_both_logs(self):
        gaps.record(TASK)
        choices.record(TASK, ["a:x"], choices.DIRECT, known={"a:x"})
        (grp,) = gaps.report()["groups"]
        self.assertEqual((grp["category"], grp["count"]), ("testing", 2))

    def test_free_text_in_log_never_reaches_output(self):
        self.log.write_text(json.dumps({"category": "testing", "targets": ["design", "secret client name"],
                                        "focus": ["ux; rm -rf ~"], "date": "2026-11-27"}) + "\nnot json\n")
        (grp,) = gaps.groups(gaps.rows(), [], "2026-11-28")["groups"]
        self.assertEqual((grp["targets"], grp["focus"], grp["search"]), (["design"], [], "testing design"))

    def test_groups_capped(self):
        from switchboard import profiles
        rows = [{"category": c, "targets": [t], "date": "2026-11-27"} for c in profiles.CATEGORIES[:3]
                for t in profiles.TARGETS[:10]]
        out = gaps.groups(rows, [], "2026-11-28")
        self.assertEqual((len(out["groups"]), out["omitted"]), (gaps.MAX_GROUPS, len(rows) - gaps.MAX_GROUPS))

    def test_forget_removes_the_file(self):
        gaps.record(TASK)
        gaps.record(TASK)
        self.assertEqual(gaps.forget(), 2)
        self.assertFalse(self.log.exists())
        self.assertEqual(gaps.forget(), 0)


class NoNetworkTest(unittest.TestCase):
    def imports(self, name, seen):
        """Top-level modules imported by switchboard/<name>.py and, recursively, the switchboard modules it uses."""
        if name in seen:
            return set()
        seen.add(name)
        found = set()
        for node in ast.walk(ast.parse((PKG / f"{name}.py").read_text())):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if isinstance(node, ast.ImportFrom) and node.module == "switchboard":
                mods = [f"switchboard.{a.name}" for a in node.names]
            for m in mods:
                if m.startswith("switchboard."):
                    found |= self.imports(m.split(".", 1)[1], seen)
                else:
                    found.add(m.split(".")[0])
        return found

    def test_gaps_route_and_review_do_not_import_network_or_subprocess(self):
        for name in ("gaps", "route", "review", "choices", "usage", "paths"):
            self.assertFalse(self.imports(name, set()) & NETWORK, name)


if __name__ == "__main__":
    unittest.main()
