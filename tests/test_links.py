#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双链审计验收：断链、孤立卡、缺来源、同名歧义。"""
from __future__ import annotations
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
CHECK = SKILL / "scripts" / "check_links.py"

def write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")

def run(*args):
    env = dict(os.environ); env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(CHECK), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env)

class TestLinks(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="links-"))
        self.root = self.tmp / "kb"
        write(self.root, "03-Knowledge/知识卡片/卡片A.md",
              "---\ntitle: 卡片A\ntype: knowledge_card\nsource: 项目复盘\n---\n\n[[主题甲]]\n")
        write(self.root, "03-Knowledge/主题/主题甲.md",
              "---\ntitle: 主题甲\ntype: theme_map\nrelated_cards: [\"[[卡片A]]\"]\n---\n\n[[卡片A]]\n")
        write(self.root, "03-Knowledge/知识卡片/卡片B.md",
              "---\ntitle: 卡片B\ntype: knowledge_card\n---\n\n没有来源，也没有链接。\n")
        write(self.root, "03-Knowledge/知识卡片/卡片C.md",
              "---\ntitle: 卡片C\ntype: knowledge_card\nsource: 面谈\n---\n\n[[不存在]]\n")
        write(self.root, "a/同名.md", "---\ntitle: 同名\ntype: note\n---\n")
        write(self.root, "b/同名.md", "---\ntitle: 同名\ntype: note\n---\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_report(self):
        r = run("--root", str(self.root), "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertTrue(any(x["target"] == "不存在" for x in d["broken"]))
        self.assertIn("03-Knowledge/知识卡片/卡片B.md", d["orphans"])
        self.assertIn("03-Knowledge/知识卡片/卡片B.md", d["missing_source"])
        self.assertTrue(any("同名" in k for k in d["duplicates"]))

    def test_strict_fails_on_broken(self):
        r = run("--root", str(self.root), "--strict")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("断链", r.stdout)

if __name__ == "__main__":
    unittest.main()
