#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""固模式验收：按《工作习惯转Skill》把一个重复习惯做成可触发、可验收的 skill。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REFERENCE = SKILL / "references" / "工作习惯转Skill.md"

SAMPLE_SKILL = """---
name: weekly-feedback
description: 把每周客户/合作方反馈整理成问题簇和下周跟进清单。触发：整理本周反馈、客户反馈汇总、下周该跟进谁。不用于：写文章、做报价、写代码。
---

# 每周反馈整理

## 定位
把一周的零散反馈压成问题簇，再变成下周能执行的跟进清单。上游接客户库/会议记录，下游接跟进。

## 启动检查
| 用户意图 | 动作 |
|---|---|
| 整理本周反馈 | 读 references/feedback-format.md，收集原始反馈 |
| 下周跟进谁 | 读问题簇，按优先级出清单 |

## 流程
1. 收集：把本周反馈按来源列出来，原话照存。
2. 去重：同一件事只留一条，标来源次数。
3. 合并：把同一类问题合并成问题簇。
4. 排序：按频次 × 影响排优先级。
5. 出清单：每个问题簇对应一个下周动作和负责人。

## 输出
- `问题簇.md`
- `跟进清单.md`

## 边界
- 不替客户做决定；
- 不把单条反馈当普遍结论；
- 涉及承诺、价格、合同必须人工确认。

## 失败时
- 没有反馈：如实说“本周没有新反馈”，不编；
- 来源不明：标“来源待确认”，不合并。

## 可复用资源
- `references/feedback-format.md`
- `scripts/cluster.py`
"""

CLUSTER = r'''#!/usr/bin/env python3
import json, sys
from collections import Counter
from pathlib import Path

src = Path(sys.argv[1])
items = json.loads(src.read_text(encoding="utf-8"))
counts = Counter(item["problem"] for item in items)
clusters = "\n".join(f"- {name}（{count} 次）" for name, count in counts.most_common())
follow = "\n".join(f"- {name}：下周跟进一次" for name, _ in counts.most_common())
Path("问题簇.md").write_text("# 问题簇\n\n" + clusters + "\n", encoding="utf-8")
Path("跟进清单.md").write_text("# 跟进清单\n\n" + follow + "\n", encoding="utf-8")
print("ok")
'''

TRIGGERS = ("反馈", "整理", "跟进")


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    block = text.split("---", 2)[1]
    data = {}
    for line in block.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip()
    return data


class TestSkillify(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="skillify-"))
        self.skill_dir = self.tmp / ".claude" / "skills" / "weekly-feedback"
        (self.skill_dir / "references").mkdir(parents=True)
        (self.skill_dir / "scripts").mkdir()
        (self.skill_dir / "SKILL.md").write_text(SAMPLE_SKILL, encoding="utf-8")
        (self.skill_dir / "references" / "feedback-format.md").write_text("# 反馈格式\n", encoding="utf-8")
        (self.skill_dir / "scripts" / "cluster.py").write_text(CLUSTER, encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_reference_has_four_criteria_and_template(self) -> None:
        text = REFERENCE.read_text(encoding="utf-8")
        for word in ("重复", "稳定", "可触发", "可验收", "SKILL.md", "不该做成 skill"):
            self.assertIn(word, text, word)

    def test_sample_skill_structure(self) -> None:
        text = (self.skill_dir / "SKILL.md").read_text(encoding="utf-8")
        fm = parse_frontmatter(text)
        self.assertRegex(fm.get("name", ""), r"^[a-z0-9-]+$")
        self.assertIn("触发", fm.get("description", ""))
        self.assertIn("不用于", fm.get("description", ""))
        for section in ("## 定位", "## 启动检查", "## 流程", "## 输出", "## 边界", "## 失败时"):
            self.assertIn(section, text, section)
        self.assertTrue(any((self.skill_dir / d).exists() for d in ("references", "scripts", "templates")))

    def test_trigger_cases(self) -> None:
        desc = parse_frontmatter((self.skill_dir / "SKILL.md").read_text(encoding="utf-8")).get("description", "")
        positives = ["整理本周客户反馈", "把客户反馈汇总一下", "下周该跟进谁"]
        negatives = ["帮我写一篇文章", "做个产品报价", "明天天气怎么样"]
        for case in positives:
            self.assertTrue(any(word in case for word in TRIGGERS) and any(word in desc for word in TRIGGERS), case)
        for case in negatives:
            self.assertFalse(any(word in case for word in TRIGGERS) and any(word in desc for word in TRIGGERS), case)

    def test_run_once_produces_output(self) -> None:
        data = [
            {"problem": "开场没人说话"},
            {"problem": "开场没人说话"},
            {"problem": "反馈太笼统"},
        ]
        src = self.tmp / "feedback.json"
        src.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        r = run([sys.executable, "scripts/cluster.py", str(src)], cwd=self.skill_dir)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.skill_dir / "问题簇.md").exists())
        self.assertTrue((self.skill_dir / "跟进清单.md").exists())
        text = (self.skill_dir / "问题簇.md").read_text(encoding="utf-8")
        self.assertIn("开场没人说话（2 次）", text)


if __name__ == "__main__":
    unittest.main()
