#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""老库修复回归测试：补四个根文件，不动任何现有内容。"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
CHECK = SKILL / "scripts" / "check_kb.py"
REPAIR = SKILL / "scripts" / "repair_kb.py"


def run(script: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_legacy(root: Path) -> None:
    for name in ("00-Inbox", "01-Projects", "02-Areas", "03-Knowledge", "04-Archive", "05-Me"):
        (root / name).mkdir(parents=True)
    (root / "README.md").write_text("# 我的知识库\n\n| 区 | 放什么 |\n|---|---|\n| 00-Inbox | 新东西 |\n", encoding="utf-8")
    (root / "CLAUDE.md").write_text("# 规则\n\n## 启动顺序\n\n1. 读 README\n", encoding="utf-8")
    (root / "工作台.md").write_text("# 工作台\n\n- [ ] 一件真事\n", encoding="utf-8")
    (root / "01-Projects" / "示例项目").mkdir()
    (root / "01-Projects" / "示例项目" / "项目.md").write_text("# 示例项目\n\n正文\n", encoding="utf-8")
    (root / "03-Knowledge" / "知识卡片").mkdir()
    (root / "03-Knowledge" / "知识卡片" / "示例卡.md").write_text("# 示例卡\n\n判断\n", encoding="utf-8")
    (root / "05-Me" / "我是谁.md").write_text("# 我是谁\n\n待填\n", encoding="utf-8")


class TestRepair(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="repair-"))
        self.root = self.tmp / "legacy-kb"
        self.root.mkdir()
        build_legacy(self.root)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def before_hashes(self) -> dict[str, str]:
        return {
            str(p.relative_to(self.root)): digest(p)
            for p in self.root.rglob("*") if p.is_file()
        }

    def test_preview_does_not_write(self) -> None:
        before = self.before_hashes()
        r = run(REPAIR, "--root", str(self.root))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(before, self.before_hashes())

    def test_repair_adds_four_files_and_keeps_content(self) -> None:
        before = self.before_hashes()
        red = run(CHECK, "--root", str(self.root), "--profile", "base")
        self.assertIn("缺 4 项", red.stdout, red.stdout)

        r = run(REPAIR, "--root", str(self.root), "--apply", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        summary = json.loads(r.stdout)
        self.assertEqual(summary["added"], [".kb-base.json", "工作回路.md", "分区职责表.md", "写入规则.md"])

        after = self.before_hashes()
        added = sorted(set(after) - set(before))
        changed = sorted(k for k in before if before[k] != after.get(k))
        self.assertEqual(added, sorted([".kb-base.json", "工作回路.md", "分区职责表.md", "写入规则.md"]))
        self.assertEqual(changed, [])

        green = run(CHECK, "--root", str(self.root), "--profile", "base")
        self.assertNotIn("[MISS]", green.stdout, green.stdout)

    def test_repair_is_idempotent(self) -> None:
        run(REPAIR, "--root", str(self.root), "--apply")
        r = run(REPAIR, "--root", str(self.root), "--apply", "--json")
        summary = json.loads(r.stdout)
        self.assertEqual(summary["added"], [])


if __name__ == "__main__":
    unittest.main()
