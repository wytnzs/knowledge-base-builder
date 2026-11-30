#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一致性验收：版本、references 路由、触发评估报告。"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
VERSION = "2.5.0"


def frontmatter_version(text: str) -> str:
    block = text.split("---", 2)[1]
    m = re.search(r"^version:\s*(\S+)$", block, re.M)
    return m.group(1) if m else ""


class TestConsistency(unittest.TestCase):
    def test_versions_match(self) -> None:
        skill_version = frontmatter_version((SKILL / "SKILL.md").read_text(encoding="utf-8"))
        manifest = json.loads((SKILL / "manifest.json").read_text(encoding="utf-8"))
        template = json.loads((SKILL / "templates" / "kb-base.json").read_text(encoding="utf-8"))
        ir = json.loads((SKILL / "reports" / "skill-ir.json").read_text(encoding="utf-8"))
        release = json.loads((SKILL / "reports" / "release-check.json").read_text(encoding="utf-8"))
        self.assertEqual(skill_version, VERSION)
        self.assertEqual(manifest.get("version"), VERSION)
        self.assertEqual(template.get("version"), VERSION)
        self.assertEqual(ir.get("package", {}).get("version"), VERSION)
        self.assertEqual(release.get("version"), VERSION)

    def test_new_references_exist_and_routed(self) -> None:
        refs = ["系统总图", "数据获取", "工作习惯转Skill", "使用说明", "虚构职业走查", "微信定时扫描", "双链与知识关系"]
        skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        for name in refs:
            path = SKILL / "references" / f"{name}.md"
            self.assertTrue(path.exists(), name)
            self.assertIn(f"references/{name}.md", skill_text, name)

    def test_no_stale_version_in_core_files(self) -> None:
        for name in ("SKILL.md", "templates/kb-base.json", "references/基座契约.md"):
            text = (SKILL / name).read_text(encoding="utf-8")
            self.assertNotIn("2.1.0", text, name)
            self.assertNotIn("2.2.0", text, name)

    def test_trigger_report(self) -> None:
        report = json.loads((SKILL / "reports" / "trigger-eval.json").read_text(encoding="utf-8"))
        self.assertTrue(report.get("ok"), report.get("summary"))
        self.assertEqual(report.get("summary", {}).get("passed"), 30)
        self.assertEqual(report.get("summary", {}).get("total"), 30)


if __name__ == "__main__":
    unittest.main()
