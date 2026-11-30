#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模块安装验收：skills 模式、checklists 模式、卸载、体检。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL))
from tests.test_zero_to_kb import build_kb  # noqa: E402

INSTALL = SKILL / "scripts" / "install_modules.py"
CHECK = SKILL / "scripts" / "check_kb.py"
ALL_MODULES = [m["name"] for m in json.loads((SKILL / "modules" / "manifest.json").read_text(encoding="utf-8"))["modules"]]


def run(script: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(script), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)


def modules(root: Path) -> list[str]:
    data = json.loads((root / ".kb-base.json").read_text(encoding="utf-8"))
    return [m.get("name") if isinstance(m, dict) else m for m in data.get("modules", [])]


class TestModules(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="modules-"))
        self.root = self.tmp / "kb"
        self.root.mkdir()
        build_kb(self.root)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_skills_install_and_uninstall(self) -> None:
        r = run(INSTALL, "--target", str(self.root), "--modules", ",".join(ALL_MODULES),
                "--agent", "claude-code", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        names = modules(self.root)
        self.assertEqual(sorted(names), sorted(ALL_MODULES))
        for name in names:
            self.assertTrue((self.root / ".claude" / "skills" / name / "SKILL.md").exists(), name)

        data = json.loads((self.root / ".kb-base.json").read_text(encoding="utf-8"))
        self.assertEqual(data["version"], "2.6.0")
        self.assertEqual(data["agent"]["primary"], "claude-code")

        check = run(CHECK, "--root", str(self.root), "--profile", "use")
        self.assertNotIn("[MISS]", check.stdout, check.stdout)

        target = names[0]
        r = run(INSTALL, "--target", str(self.root), "--uninstall", "--modules", target)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.root / ".claude" / "skills" / target).exists())
        self.assertNotIn(target, modules(self.root))
        check = run(CHECK, "--root", str(self.root), "--profile", "base")
        self.assertNotIn("[MISS]", check.stdout, check.stdout)

    def test_checklists_install(self) -> None:
        r = run(INSTALL, "--target", str(self.root), "--modules", ",".join(ALL_MODULES),
                "--agent", "workbuddy", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        names = modules(self.root)
        self.assertEqual(sorted(names), sorted(ALL_MODULES))
        for name in names:
            self.assertTrue((self.root / "操作模块" / f"{name}.md").exists(), name)

        data = json.loads((self.root / ".kb-base.json").read_text(encoding="utf-8"))
        self.assertEqual(data["agent"]["primary"], "workbuddy")
        self.assertEqual(data["agent"]["modules_mode"], "checklists")

        check = run(CHECK, "--root", str(self.root), "--profile", "use")
        self.assertNotIn("[MISS]", check.stdout, check.stdout)


if __name__ == "__main__":
    unittest.main()
