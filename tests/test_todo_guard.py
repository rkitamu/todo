import sys
sys.dont_write_bytecode = True

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RM = "rm README.md"


class Guard(unittest.TestCase):
    """フックに JSON を渡して判定だけを見る（コマンドは実行しない）。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "data").mkdir()

    def denied(self, tool, **tool_input):
        r = subprocess.run([sys.executable, str(REPO / ".claude/hooks/todo-guard")],
                           input=json.dumps({"tool_name": tool, "tool_input": tool_input, "cwd": str(self.root)}),
                           env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)},
                           capture_output=True, text=True, check=True)
        if not r.stdout:
            return False
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"

    def check(self, expected, commands):
        for cmd in commands:
            with self.subTest(cmd):
                self.assertEqual(self.denied("Bash", command=cmd), expected)

    def test_allow_edit(self):
        path = str(self.root / "data/active.md")
        for tool in ("Edit", "Write", "MultiEdit"):
            with self.subTest(tool):
                self.assertFalse(self.denied(tool, file_path=path))
        self.assertFalse(self.denied("NotebookEdit", notebook_path=str(self.root / "data/a.ipynb")))

    def test_allow_bash(self):
        self.check(False, (
            "git -C data commit -m x", 'cd data && git add -A && git commit -m "x #44"',
            "git -C data add -A && git -C data commit -m 'add #31'",
            "scripts/todo-next-id", "scripts/routine-done r1",
            "cat data/active.md", "cat CLAUDE.md 2>/dev/null", "grep -n x README.md | head -3",
            "git status", "git log --oneline",
            "echo x >> data/active.md", "sed -i s/a/b/ data/active.md",
            "cp README.md data/x", "rm data/x",
        ))

    def test_allow_keyword(self):
        self.check(False, (
            "for f in data/*; do cat $f; done",
            "for f in a b; do touch data/$f; done",
            "if true; then rm data/x; elif ! git status; then ls; else git -C data add -A; fi",
            "while true; do cat README.md; done",
            "{ cat data/active.md; git -C data log; } | tail -1",
        ))

    def test_allow_newline_and_comment(self):
        self.check(False, (
            "ls\n\ncat x", "ls &&\ncat x",
            "ls # don't\ncat x", "# it's\nscripts/todo-next-id", "ls # a > b\ncat x",
            "ls # a; rm x", "cat x # -> y",
            "cd data\n\ngit add -A\n# commit\ngit commit -m x",
        ))

    def test_allow_heredoc(self):
        self.check(False, (
            "cat >> data/notes/1.md <<'E'\n# it's\nrm x\nE\ngit -C data add -A",
            "git -C data commit -m \"$(cat <<'EOF'\nadd #31\n\nit's\n\nrm README.md\nEOF\n)\"",
        ))

    def test_deny_edit(self):
        for path in ("README.md", "data/../README.md", "data2/x", "/tmp/x"):
            for tool in ("Edit", "Write", "MultiEdit"):
                with self.subTest((tool, path)):
                    self.assertTrue(self.denied(tool, file_path=str(self.root / path)))
        self.assertTrue(self.denied("NotebookEdit", notebook_path=str(self.root / "a.ipynb")))

    def test_deny_bash(self):
        self.check(True, (
            RM, f"ls\n{RM}", f"ls; {RM}", f"({RM})", f"ls && {RM}", f"echo $({RM})",
            f"# c\n{RM}", f"case a in a) {RM};; esac",
            "cd data && rm ../README.md", "git commit -am x", "git push", "git add -A",
            "echo x > README.md", "ls 2>README.md", "ls | tee x", "sed -i s/a/b/ README.md",
            "cp data/a README.md", "chmod +x README.md", "dd if=a of=b", "echo 'x",
        ))

    def test_deny_after_newlines(self):
        self.check(True, (
            f"ls\n\n{RM}", f"ls\n\n\n{RM}", f"ls &&\n{RM}", f"ls ||\n{RM}", "ls |\ntee x", f"ls ;\n{RM}",
            "cd data\n\nrm ../README.md", f"ls &&\n\n{RM}", f"(ls)\n{RM}",
        ))

    def test_deny_after_comment(self):
        self.check(True, (
            f"ls # c\n{RM}", f"ls # don't\n{RM}", f"ls #\n{RM}", f"ls # c\n\n{RM}", f"ls # a\n# b\n{RM}",
            "cd data # c\nrm ../README.md",
        ))

    def test_deny_after_keyword(self):
        self.check(True, (
            f"for f in a; do {RM}; done", f"while true; do {RM}; done", f"until false; do {RM}; done",
            f"if true; then {RM}; fi", f"if false; then ls; elif {RM}; then ls; fi",
            f"if false; then ls; else {RM}; fi", f"if {RM}; then ls; fi",
            f"while {RM}; do ls; done", f"until {RM}; do ls; done", f"! {RM}", f"{{ {RM}; }}",
            f"if ! {RM}; then ls; fi", f"for f in a\ndo\n  {RM}\ndone", f"if ls; then FOO=1 {RM}; fi",
        ))


if __name__ == "__main__":
    unittest.main()
