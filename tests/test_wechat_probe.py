#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""probe 能认出本机已有的 chatlog 栈。"""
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
PROBE = SKILL / "scripts" / "wechat_probe.py"


class TestWechatProbe(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="wxprobe-"))
        self.stack = self.tmp / "stack"
        (self.stack / "config").mkdir(parents=True)
        (self.stack / "config" / "wechat.json").write_text(
            json.dumps({"data_dir": "D:/x/wxid_probe123_abcd", "version": 4}, ensure_ascii=False),
            encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_probe_detects_local_stack(self) -> None:
        env = dict(os.environ)
        env["WECHAT_CHATLOG_HOME"] = str(self.stack)
        env["PYTHONIOENCODING"] = "utf-8"
        r = subprocess.run([sys.executable, str(PROBE), "--format", "json"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        payload = json.loads(r.stdout)
        self.assertTrue(payload["adapters"]["chatlog-stack"]["installed"])
        accounts = [s["account"] for s in payload["adapters"]["chatlog-stack"]["stacks"]]
        self.assertIn("wxid_probe123", accounts)
        self.assertEqual(payload["recommendation"]["chat"], "chatlog-stack")


if __name__ == "__main__":
    unittest.main()
