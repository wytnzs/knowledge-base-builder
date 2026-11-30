#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从零建库验收：按 builder 的模板搭一个虚构用户的第一版库，跑 base/use/v0。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
TEMPLATES = SKILL / "templates"
CHECK = SKILL / "scripts" / "check_kb.py"
TODAY = date.today().isoformat()

ROOT_FILES = [
    "README.md", "AGENTS.md", "CLAUDE.md", "分区职责表.md", "写入规则.md",
    "工作回路.md", "采用记录.md", "采用计划.md", "建库进度.md", "任务书.md",
]

ROLE_MAP = {
    "身份.md": "05-Me/我是谁.md",
    "项目.md": "01-Projects/示例项目/项目.md",
    "方向.md": "02-Areas/示例方向/方向.md",
    "记录规范.md": "02-Areas/示例方向/记录规范.md",
    "知识卡片.md": "03-Knowledge/知识卡片/开场降低说错成本.md",
    "主题页.md": "03-Knowledge/主题/课程开场.md",
}

FILL = {
    "date": TODAY,
    "ME": "05-Me",
    "INBOX": "00-Inbox",
    "PROJECTS": "01-Projects",
    "AREAS": "02-Areas",
    "KNOWLEDGE": "03-Knowledge",
    "ARCHIVE": "04-Archive",
    "DATA_ROOT": ".",
    "库的名字": "小林的知识库",
    "这个库帮谁干成什么": "帮独立培训师小林把课程、反馈和复盘放好，下次接课直接取",
    "为谁": "独立培训师小林",
    "回路名": "接课回路",
    "怎么算有用": "下次接课 30 分钟内找到上次的大纲和反馈",
    "inbox": "00-Inbox",
    "待判": "00-Inbox/_待判",
    "主题名": "课程开场",
    "主题": "课程开场",
    "核心问题": "怎么让学员在开场就敢说话",
    "这个主题要持续回答什么问题": "课程开场怎么设计，才能让学员开口",
    "方向": "培训",
}


def fill(text: str) -> str:
    for key, value in FILL.items():
        text = text.replace(f"{{{{{key}}}}}", value)
    return re.sub(r"\{\{[^}]+\}\}", "（待填）", text)


def write_template(root: Path, name: str, dest: str) -> None:
    content = fill((TEMPLATES / name).read_text(encoding="utf-8"))
    path = root / dest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_kb(root: Path) -> None:
    for name in ("00-Inbox", "01-Projects", "02-Areas", "03-Knowledge", "04-Archive", "05-Me"):
        (root / name).mkdir(parents=True, exist_ok=True)
    (root / "00-Inbox" / "_待判").mkdir(parents=True, exist_ok=True)

    for name in ROOT_FILES:
        write_template(root, name, name)
    for source, dest in ROLE_MAP.items():
        write_template(root, source, dest)

    # 采用记录至少一行
    rec = root / "采用记录.md"
    text = rec.read_text(encoding="utf-8")
    text = text.replace(
        "|  |  |  |  |  | 是 / 否 / 待看 |  |",
        "|  |  |  |  |  | 是 / 否 / 待看 |  |\n| 2026-11-29 | 接课回路 | 上次大纲、学员反馈 | 开场 v2 | 卡片加边界、项目更新 | 是 | 找反馈 |",
    )
    rec.write_text(text, encoding="utf-8")

    # 基座契约：用 repair 的 build_base 生成
    sys.path.insert(0, str(SKILL / "scripts"))
    import repair_kb  # type: ignore
    (root / ".kb-base.json").write_text(repair_kb.build_base(root), encoding="utf-8")


def run(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(CHECK), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )


class TestZeroToKb(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="zero-kb-"))
        self.root = self.tmp / "小林的知识库"
        self.root.mkdir()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_empty_is_red(self) -> None:
        r = run("--root", str(self.root), "--profile", "base")
        self.assertIn("[MISS]", r.stdout, r.stdout)

    def test_built_kb_passes_base_use_v0(self) -> None:
        build_kb(self.root)
        for profile in ("base", "use", "v0"):
            r = run("--root", str(self.root), "--profile", profile)
            self.assertNotIn("[MISS]", r.stdout, f"{profile}\n{r.stdout}")

    def test_no_leftover_placeholders(self) -> None:
        build_kb(self.root)
        for name in ("AGENTS.md", "工作回路.md", "README.md", "分区职责表.md", "写入规则.md"):
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertNotIn("{{", text, name)


if __name__ == "__main__":
    unittest.main()
