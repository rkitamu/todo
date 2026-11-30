import sys
sys.dont_write_bytecode = True

import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import routine_lib as lib

D = date.fromisoformat
TODAY = D("2026-11-30")  # 月曜


def st(when, last="-", start="-", today=TODAY, rid="r1"):
    return lib.evaluate({"id": rid, "name": "x", "when": when, "start": start, "last": last}, today)


class Schedule(unittest.TestCase):
    def test_daily(self):
        self.assertTrue(lib.is_scheduled("毎日", TODAY))

    def test_weekdays(self):
        week = [D("2026-11-30") + timedelta(days=i) for i in range(7)]
        self.assertEqual([lib.is_scheduled("月,木", d) for d in week],
                         [True, False, False, True, False, False, False])
        self.assertTrue(lib.is_scheduled("月、 木", D("2026-12-03")))
        self.assertTrue(lib.is_scheduled("日", D("2026-12-06")))

    def test_month_end(self):
        for day, want in [("2026-11-30", True), ("2026-11-29", False), ("2026-12-30", False),
                          ("2026-12-31", True), ("2026-02-28", True), ("2028-02-28", False),
                          ("2028-02-29", True)]:
            self.assertEqual(lib.is_scheduled("毎月31日", D(day)), want, day)
        self.assertTrue(lib.is_scheduled("毎月30日", D("2026-02-28")))
        self.assertTrue(lib.is_scheduled("毎月25日", D("2026-02-25")))
        self.assertFalse(lib.is_scheduled("毎月25日", D("2026-02-28")))

    def test_invalid_when(self):
        for when in ("", "-", "毎週", "月,", "月木", "毎月0日", "毎月32日", "毎月日", "mon"):
            with self.assertRaises(lib.RoutineError, msg=when):
                lib.is_scheduled(when, TODAY)

    def test_next_crosses_year(self):
        self.assertEqual(lib.next_scheduled("毎月31日", D("2026-12-31")), D("2027-01-31"))
        self.assertEqual(lib.next_scheduled("毎月31日", D("2027-01-31")), D("2027-02-28"))
        self.assertEqual(lib.next_scheduled("金", D("2026-12-26")), D("2027-01-01"))
        self.assertEqual(lib.next_scheduled("毎日", D("2026-12-31")), D("2027-01-01"))


class Evaluate(unittest.TestCase):
    def check(self, state, group, overdue, done=False):
        self.assertEqual((state.group, state.overdue_days, state.done_today), (group, overdue, done), state)

    def test_done_today(self):
        self.check(st("毎日", "2026-11-30"), "today", 0, True)

    def test_due_today(self):
        self.check(st("毎日", "2026-11-29"), "today", 0)
        self.check(st("月,木", "2026-11-26"), "today", 0)

    def test_overdue_counts_from_first_missed_day(self):
        self.check(st("毎日", "2026-11-27"), "today", 2)
        self.check(st("火", "2026-11-16"), "overdue", 13)
        self.check(st("金", "2026-11-26"), "overdue", 3)

    def test_done_today_clears_overdue(self):
        self.check(st("金", "2026-11-30"), "other", 0, True)

    def test_early_done_does_not_count(self):
        self.check(st("月", "2026-11-29"), "today", 0)

    def test_not_due(self):
        s = st("火", "2026-11-24")
        self.check(s, "other", 0)
        self.assertEqual(s.next_date, D("2026-12-01"))

    def test_without_last_counts_from_start(self):
        self.check(st("毎日", start="2026-11-30"), "today", 0)
        self.check(st("毎日", start="2026-11-28"), "today", 2)
        self.check(st("火", start="2026-11-24"), "overdue", 6)
        self.check(st("火", start="2026-11-25"), "other", 0)

    def test_without_last_and_start_never_overdue(self):
        self.check(st("毎日"), "today", 0)
        self.check(st("金"), "other", 0)

    def test_before_start(self):
        s = st("毎日", start="2026-12-05")
        self.check(s, "other", 0)
        self.assertEqual(s.next_date, D("2026-12-05"))

    def test_start_after_last(self):
        self.check(st("毎日", "2026-10-01", start="2026-11-29"), "today", 1)

    def test_month_end(self):
        self.check(st("毎月31日", "2026-10-31"), "today", 0)
        self.check(st("毎月31日", "2026-10-31", today=D("2026-12-01")), "overdue", 1)
        self.check(st("毎月31日", "2026-11-30", today=D("2026-12-30")), "other", 0)

    def test_year_crossing(self):
        self.check(st("毎月31日", "2026-11-30", today=D("2027-01-02")), "overdue", 2)
        self.check(st("毎日", "2026-12-30", today=D("2027-01-01")), "today", 1)
        self.check(st("毎日", start="2027-01-01", today=D("2027-01-02")), "today", 1)

    def test_midnight_resets_done(self):
        self.check(st("毎日", "2026-11-30", today=D("2026-12-01")), "today", 0)

    def test_errors(self):
        for kw in ({"when": "たまに"}, {"when": "毎日", "last": "11/30"}, {"when": "毎日", "last": "2026-12-01"},
                   {"when": "毎日", "start": "2026-02-30"}, {"when": "毎日", "rid": "1"},
                   {"when": "木", "start": "9999-12-31"}):
            self.assertEqual(st(**kw).group, "error", kw)


MD = """# Routine

| id | name | when | start | last |
|----|------|------|-------|------|
| r1 | 水やり | 毎日 | 2026-11-01 | - |
| r10 | 窓拭き | 日 | - | 2026-11-29 |
"""


class TmpData(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.data)
        self.md = self.data / "routine.md"
        self.md.write_text(MD, encoding="utf-8")
        self.dir = self.data / "routines" / "r1-water"
        self.log = self.dir / "log"

    def template(self):
        self.dir.mkdir(parents=True)
        (self.dir / "template.md").write_text("# T\n", encoding="utf-8")

    def snapshot(self):
        return {str(p): p.read_bytes() for p in self.data.rglob("*") if p.is_file()}

    def done(self, rid="r1", today=TODAY):
        return lib.mark_done(self.data, rid, today)

    def fill(self, n):
        """昨日から n 日前までの記録を作る。"""
        self.log.mkdir(parents=True)
        for i in range(1, n + 1):
            (self.log / f"{TODAY - timedelta(days=i)}.md").write_text(str(i))


class Done(TmpData):
    def test_changes_only_last(self):
        self.assertIsNone(self.done())
        self.assertEqual(self.md.read_text(encoding="utf-8"), MD.replace("2026-11-01 | - |", "2026-11-01 | 2026-11-30 |"))
        self.assertFalse((self.data / "routines").exists())

    def test_r1_and_r10_are_distinct(self):
        self.template()
        self.assertIsNone(self.done("r10"))
        self.assertEqual(self.md.read_text(encoding="utf-8"), MD.replace("2026-11-29", "2026-11-30"))

    def test_keeps_newlines_and_mode(self):
        self.md.write_bytes(MD.replace("\n", "\r\n").encode())
        self.md.chmod(0o640)
        self.done()
        self.assertEqual(self.md.read_bytes().count(b"\r\n"), MD.count("\n"))
        self.assertEqual(self.md.stat().st_mode & 0o777, 0o640)

    def test_empty_last_cell(self):
        self.md.write_text(MD.replace("| - |\n| r10", "||\n| r10"), encoding="utf-8")
        self.done()
        self.assertIn("2026-11-01 | 2026-11-30 |", self.md.read_text(encoding="utf-8"))

    def test_creates_log_from_template(self):
        self.template()
        self.assertEqual(self.done(), self.log / "2026-11-30.md")
        self.assertEqual((self.log / "2026-11-30.md").read_text(), "# T\n")

    def test_idempotent(self):
        self.template()
        self.done().write_text("書いた記録", encoding="utf-8")
        before = self.snapshot()
        self.done()
        self.assertEqual(self.snapshot(), before)

    def test_unknown_id_changes_nothing(self):
        self.template()
        self.fill(40)
        before = self.snapshot()
        for rid in ("r2", "1", "", "*", "r1-water", "../r1", "id", "----"):
            with self.assertRaises(lib.RoutineError, msg=rid):
                self.done(rid)
        self.assertEqual(self.snapshot(), before)

    def test_ambiguous_changes_nothing(self):
        self.template()
        (self.data / "routines" / "r1-other").mkdir()
        before = self.snapshot()
        with self.assertRaises(lib.RoutineError):
            self.done()
        self.assertEqual(self.snapshot(), before)
        self.md.write_text(MD + "| r1 | dup | 毎日 | - | - |\n", encoding="utf-8")
        with self.assertRaises(lib.RoutineError):
            self.done()

    def test_missing_last_cell_changes_nothing(self):
        self.md.write_text(MD.replace(" 2026-11-01 | - |", " 2026-11-01 |"), encoding="utf-8")
        self.template()
        before = self.snapshot()
        with self.assertRaises(lib.RoutineError):
            self.done()
        self.assertEqual(self.snapshot(), before)

    def test_missing_file(self):
        self.md.unlink()
        with self.assertRaises(lib.RoutineError):
            self.done()

    def test_keeps_30(self):
        for existing, want in ((28, 29), (29, 30), (30, 30), (35, 30)):
            with self.subTest(existing=existing):
                shutil.rmtree(self.dir, ignore_errors=True)
                self.template()
                self.fill(existing)
                self.done()
                names = sorted(p.stem for p in self.log.iterdir())
                self.assertEqual(names, sorted(str(TODAY - timedelta(days=i)) for i in range(want)))

    def test_prunes_only_dated_md(self):
        self.template()
        self.fill(30)
        keep = ["memo.md", "2000-01-01.txt", "2000-01-01-a.md", "2000-99-99.md", "x2000-01-01.md", "20000101.md"]
        for n in keep:
            (self.log / n).write_text("keep")
        (self.log / "2000-01-02.md").mkdir()
        (self.dir / "2000-01-01.md").write_text("keep")
        self.done()
        for n in keep + ["2000-01-02.md"]:
            self.assertTrue((self.log / n).exists(), n)
        self.assertTrue((self.dir / "2000-01-01.md").exists())
        self.assertFalse((self.log / str(TODAY - timedelta(days=30))).with_suffix(".md").exists())

    def test_without_template_logs_are_untouched(self):
        self.fill(40)
        self.assertIsNone(self.done())
        self.assertEqual(len(list(self.log.iterdir())), 40)


class Commands(TmpData):
    def run_(self, *args):
        return subprocess.run([str(a) for a in args], capture_output=True, text=True)

    def test_routine_done(self):
        r = self.run_(REPO / "scripts/routine-done", "r1", self.data)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"| {date.today()} |", self.md.read_text(encoding="utf-8"))
        before = self.snapshot()
        r = self.run_(REPO / "scripts/routine-done", "r99", self.data)
        self.assertEqual(r.returncode, 1)
        self.assertIn("r99", r.stderr)
        self.assertEqual(self.run_(REPO / "scripts/routine-done").returncode, 2)
        self.assertEqual(self.snapshot(), before)

    def test_notes_list_order(self):
        for d in ("r10-window", "r2-trash", "r1-water", "note", "rx-1"):
            (self.data / "routines" / d / "log").mkdir(parents=True)
        for f in ("r10-window/template.md", "r2-trash/log/2026-01-01.md", "r1-water/template.md",
                  "r1-water/log/2025-12-31.md", "r1-water/log/2026-01-01.md", "r1-water/log/memo.md",
                  "rx-1/template.md"):
            (self.data / "routines" / f).write_text("# T\n")
        r = self.run_(REPO / "scripts/routine-notes", "--list", self.data / "routines")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([l.split("\t")[0] for l in r.stdout.splitlines()],
                         ["r1-water/template.md", "r1-water/log/2026-01-01.md", "r1-water/log/2025-12-31.md",
                          "r2-trash/log/2026-01-01.md", "r10-window/template.md"])

    def test_notes_list_empty(self):
        for setup in (lambda: None, lambda: (self.data / "routines").mkdir()):
            setup()
            r = self.run_(REPO / "scripts/routine-notes", "--list", self.data / "routines")
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


@unittest.skipUnless(shutil.which("uv"), "uv が無い")
class View(TmpData):
    def view(self, path):
        r = subprocess.run([str(REPO / "scripts/routine-view"), str(path), "--once"],
                           capture_output=True, text=True, env={**os.environ, "COLUMNS": "120"})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_missing_file_shows_guide(self):
        self.assertIn("がまだありません", self.view(self.data / "none.md").replace("\n", ""))

    def test_template_is_empty(self):
        self.assertIn("今日 0/0 済", self.view(REPO / "data.template/routine.md"))

    def test_groups_and_order(self):
        t = date.today()
        ago = lambda n: t - timedelta(days=n)
        yesterday = lib.WEEKDAYS[ago(1).weekday()]
        tomorrow = lib.WEEKDAYS[ago(-1).weekday()]
        rows = [f"| r1 | later [b] | {tomorrow} | - | {t} |", f"| r2 | late | {yesterday} | - | {ago(4)} |",
                f"| r3 | now | 毎日 | - | {ago(3)} |", "| r4 | broken | たまに | - | - |",
                f"| r5 | dup | 毎日 | - | - |", f"| r5 | dup | 毎日 | - | - |"]
        self.md.write_text("\n".join(MD.splitlines()[:4] + rows) + "\n", encoding="utf-8")
        out = self.view(self.md)
        marks = ["今日の分  (1)", "now", "今日 (2日超過)", "■ 超過  (1)", "late", "(1日超過)",
                 "それ以外  (1)", "later [b]", "書式エラー  (3)", "broken"]
        pos = [out.index(m) for m in marks[:2]]
        for m in marks[2:]:
            pos.append(out.index(m, pos[-1] if m != "今日 (2日超過)" else 0))
        self.assertEqual(pos, sorted(pos), out)
        self.assertIn("id が重複しています", out)


if __name__ == "__main__":
    unittest.main()
