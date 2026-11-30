#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""老库修复：给已经存在的知识库补齐基座根文件，不动任何现有内容。

用法：
    python repair_kb.py --root "D:/我的知识库"            # 预览
    python repair_kb.py --root "D:/我的知识库" --apply    # 落盘
    python repair_kb.py --root "D:/我的知识库" --json     # 机器可读

只补四类文件（缺哪个补哪个，已存在的不覆盖）：
    .kb-base.json
    工作回路.md
    分区职责表.md
    写入规则.md
必要时补 AGENTS.md（库里没有任何 Agent 规则文件时）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = SKILL_ROOT / "templates"

ROLE_CANDIDATES = {
    "inbox": ("00-Inbox", "00-入口", "00-收件箱", "Inbox", "inbox"),
    "projects": ("01-Projects", "01-项目", "Projects", "projects"),
    "areas": ("02-Areas", "02-领域", "Areas", "areas"),
    "knowledge": ("03-Knowledge", "03-知识", "Knowledge", "knowledge"),
    "archive": ("04-Archive", "04-归档", "Archive", "archive"),
    "me": ("05-Me", "05-我", "Me", "me"),
}
RULES_NAMES = ("AGENTS.md", "CLAUDE.md", "AI协作规则.md")
CORE_FILES = (".kb-base.json", "工作回路.md", "分区职责表.md", "写入规则.md")


def detect_role(root: Path, key: str) -> str:
    for name in ROLE_CANDIDATES[key]:
        if (root / name).is_dir():
            return name
    # 大小写不敏感再找一遍
    for entry in root.iterdir() if root.exists() else []:
        if entry.is_dir() and entry.name.lower() in {n.lower() for n in ROLE_CANDIDATES[key]}:
            return entry.name
    return ""


def detect_agent(root: Path) -> dict[str, object]:
    if (root / "CLAUDE.md").is_file():
        primary = "claude-code"
    elif (root / "AGENTS.md").is_file():
        primary = "generic"
    else:
        primary = "generic"
    rules = "AGENTS.md" if (root / "AGENTS.md").is_file() else ("CLAUDE.md" if (root / "CLAUDE.md").is_file() else "AGENTS.md")
    return {"primary": primary, "rules": rules, "adapters": ["CLAUDE.md"] if (root / "CLAUDE.md").is_file() else []}


def detect_modules(root: Path) -> list[str]:
    manifest = SKILL_ROOT / "modules" / "manifest.json"
    known: set[str] = set()
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for item in data.get("modules", []):
            name = item.get("name") or item.get("id")
            if name:
                known.add(name)
    except Exception:
        pass
    found = []
    for candidate in (root / ".claude" / "skills", root / "skills"):
        if not candidate.is_dir():
            continue
        for entry in candidate.iterdir():
            if entry.is_dir() and entry.name in known:
                found.append(entry.name)
    return sorted(set(found))


def fill(text: str, context: dict[str, str]) -> str:
    for key, value in context.items():
        text = text.replace(f"{{{{{key}}}}}", value)
    text = re.sub(r"\{\{[^}]+\}\}", "（待填）", text)
    return text


def build_base(root: Path) -> str:
    template = json.loads((TEMPLATES / "kb-base.json").read_text(encoding="utf-8"))
    today = date.today().isoformat()
    roles = {key: detect_role(root, key) for key in ROLE_CANDIDATES}
    agent = detect_agent(root)
    template["created"] = today
    template["updated"] = today
    template["roles"] = roles
    template["agent"] = {
        "primary": agent["primary"],
        "rules": agent["rules"],
        "adapters": agent["adapters"],
        "modules_mode": "skills",
        "skills_dir": ".claude/skills",
    }
    template["modules"] = detect_modules(root)
    template["loops"] = []
    template["data_root"] = "."
    return json.dumps(template, ensure_ascii=False, indent=2) + "\n"


def build_markdown(name: str, root: Path) -> str:
    roles = {key: detect_role(root, key) for key in ROLE_CANDIDATES}
    inbox = roles.get("inbox") or "00-Inbox"
    context = {
        "date": date.today().isoformat(),
        "回路名": "待填：第一条回路",
        "ME": roles.get("me") or "05-Me",
        "inbox": inbox,
        "INBOX": inbox,
        "待判": f"{inbox}/_待判",
    }
    return fill((TEMPLATES / name).read_text(encoding="utf-8"), context)


def plan_repair(root: Path) -> list[tuple[str, str]]:
    plan: list[tuple[str, str]] = []
    for name in CORE_FILES:
        if not (root / name).exists():
            plan.append((name, build_base(root) if name == ".kb-base.json" else build_markdown(name, root)))
    has_rules = any((root / name).is_file() for name in RULES_NAMES)
    if not has_rules and (TEMPLATES / "AGENTS.md").exists():
        plan.append(("AGENTS.md", build_markdown("AGENTS.md", root)))
    return plan


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"知识库不存在：{root}")

    plan = plan_repair(root)
    added = [name for name, _ in plan]
    skipped = [name for name in CORE_FILES if (root / name).exists()]
    payload = {
        "root": str(root),
        "applied": bool(args.apply),
        "added": added,
        "skipped": skipped,
        "roles": {key: detect_role(root, key) for key in ROLE_CANDIDATES},
        "agent": detect_agent(root),
    }

    if args.apply:
        for name, content in plan:
            (root / name).write_text(content, encoding="utf-8")
        payload["written"] = added

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print("# 老库修复" + ("（已落盘）" if args.apply else "（预览，未落盘）"))
    print(f"根目录：{root}")
    print()
    print("识别到的角色目录：")
    for key, value in payload["roles"].items():
        print(f"- {key}: {value or '未找到'}")
    print()
    if added:
        print("将新增：" + "、".join(added))
    else:
        print("没有要补的文件。")
    if skipped:
        print("已存在，跳过：" + "、".join(skipped))
    print()
    print("不修改任何现有文件；只补根文件。")
    if not args.apply:
        print("执行需加 --apply。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
