#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微信扫库验收：只用假 API，不碰真实微信数据。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
SCAN = SKILL / "scripts" / "wechat_scan.py"

CONTACTS = """UserName,Alias,Remark,NickName
u1,,,客户甲
u2,,,同行乙
123@chatroom,,,群组
"""
SESSIONS = """客户甲(u1) 2026-11-01 10:00:00 问59岁理赔能不能买
同行乙(u2) 2026-11-01 11:00:00 佣金和团队怎么算
"""


class FakeApi(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/api/v1/contact"):
            body = CONTACTS
        elif self.path.startswith("/api/v1/session"):
            body = SESSIONS
        else:
            self.send_response(404)
            self.end_headers()
            return
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args) -> None:
        return


def run(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(SCAN), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)


class TestWechatScan(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = HTTPServer(("127.0.0.1", 0), FakeApi)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="wxscan-"))
        self.stack = self.tmp / "stack"
        (self.stack / "config").mkdir(parents=True)
        (self.stack / "config" / "wechat.json").write_text(
            json.dumps({"data_dir": "D:/x/wxid_test123_abcd", "version": 4}, ensure_ascii=False),
            encoding="utf-8")
        self.consent = self.tmp / "私人来源清单.md"
        self.consent.write_text("# 私人来源清单\n\n微信：已同意全库扫描。\n", encoding="utf-8")
        self.out = self.tmp / "out"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def base_args(self) -> list[str]:
        return ["--stack", str(self.stack), "--api-url", f"http://127.0.0.1:{self.port}",
                "--consent", str(self.consent), "--out", str(self.out)]

    def test_scan_apply_creates_index_and_candidates(self) -> None:
        r = run(*self.base_args(), "--apply", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        payload = json.loads(r.stdout)
        self.assertEqual(payload["contacts"], 2)
        self.assertEqual(payload["candidates"], 1)
        self.assertTrue((self.out / "索引.json").exists())
        self.assertTrue((self.out / "客户候选.md").exists())
        self.assertTrue((self.out / "state.json").exists())
        index = json.loads((self.out / "索引.json").read_text(encoding="utf-8"))
        self.assertEqual([row["name"] for row in index], ["客户甲", "同行乙"])
        candidates = (self.out / "客户候选.md").read_text(encoding="utf-8")
        self.assertIn("客户甲", candidates)
        self.assertNotIn("同行乙", candidates)
        state = json.loads((self.out / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["account"], "wxid_test123")

    def test_account_mismatch_refuses(self) -> None:
        r = run(*self.base_args(), "--expect-account", "wxid_other", "--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("账号不匹配", r.stderr)

    def test_missing_consent_refuses(self) -> None:
        r = run("--stack", str(self.stack), "--api-url", f"http://127.0.0.1:{self.port}",
                "--out", str(self.out), "--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--consent", r.stderr)

    def test_preview_does_not_write(self) -> None:
        r = run(*self.base_args())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.out.exists())

    def test_second_run_is_incremental(self) -> None:
        first = run(*self.base_args(), "--apply", "--json")
        self.assertEqual(first.returncode, 0, first.stderr)
        second = run(*self.base_args(), "--apply", "--json")
        self.assertEqual(second.returncode, 0, second.stderr)
        payload = json.loads(second.stdout)
        self.assertEqual(payload["rows"], 0)


if __name__ == "__main__":
    unittest.main()
