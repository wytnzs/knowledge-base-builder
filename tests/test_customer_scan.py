#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""客户库反查微信验收：匹配、对话分析、群发识别、同意检查。"""
from __future__ import annotations
import json, os, shutil, subprocess, sys, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SKILL = Path(__file__).resolve().parents[1]
SCAN = SKILL / "scripts" / "wechat_customer_scan.py"

CONTACTS = """UserName,Alias,Remark,NickName
wxid_zhang,,,张三
wxid_li,,,李四
wxid_wang,,,王五
"""
CHATS = {
    "wxid_zhang": [
        {"time": "2026-11-01T10:00:00+08:00", "isSelf": False, "content": "我想给孩子买重疾，预算一年五千"},
        {"time": "2026-11-01T10:01:00+08:00", "isSelf": True, "content": "好的，我发方案"},
        {"time": "2026-11-01T10:02:00+08:00", "isSelf": False, "content": "谢谢"},
    ],
    "wxid_wang": [
        {"time": "2026-11-01T09:00:00+08:00", "isSelf": True, "content": "群发助手：线下课来啦，仅限8人"},
        {"time": "2026-11-01T09:01:00+08:00", "isSelf": True, "content": "群发助手：速来扫码报名"},
    ],
}


class FakeApi(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/v1/contact":
            body = CONTACTS
        elif parsed.path == "/api/v1/chatlog":
            talker = parse_qs(parsed.query).get("talker", [""])[0]
            body = json.dumps(CHATS.get(talker, []), ensure_ascii=False)
        else:
            self.send_response(404); self.end_headers(); return
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        return


def run(*args):
    env = dict(os.environ); env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(SCAN), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env)


class TestCustomerScan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeApi)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="custscan-"))
        self.vault = self.tmp / "vault"
        (self.vault / "01-客户档案").mkdir(parents=True)
        (self.vault / "01-客户档案" / "张三.md").write_text(
            "---\ntitle: 张三\ntype: customer_profile\ndisplay_name: 张三\naliases: [\"微信：wxid_zhang\"]\n"
            "next_followup_date: 2026-11-05\n---\n\n# 张三\n", encoding="utf-8")
        (self.vault / "01-客户档案" / "李四.md").write_text(
            "---\ntitle: 李四\ntype: customer_profile\ndisplay_name: 李四\n---\n\n# 李四\n", encoding="utf-8")
        (self.vault / "01-客户档案" / "王五.md").write_text(
            "---\ntitle: 王五\ntype: customer_profile\ndisplay_name: 王五\n---\n\n# 王五\n", encoding="utf-8")
        self.consent = self.tmp / "私人来源清单.md"
        self.consent.write_text("# 私人来源清单\n\n微信：已同意。\n", encoding="utf-8")
        self.out = self.tmp / "out"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def args(self):
        return ["--vault", str(self.vault), "--api-url", f"http://127.0.0.1:{self.port}",
                "--consent", str(self.consent), "--out", str(self.out), "--date", "2026-11-01"]

    def test_scan_matches_and_classifies(self):
        r = run(*self.args(), "--apply", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        payload = json.loads(r.stdout)
        self.assertEqual(payload["customers"], 3)
        self.assertEqual(payload["matched"], 3)
        self.assertEqual(payload["consulting"], 1)
        report = (self.out / "客户微信活动.md").read_text(encoding="utf-8")
        self.assertIn("张三", report)
        self.assertIn("客户咨询", report)
        self.assertIn("重疾", report)
        self.assertIn("群发/推广", report)

    def test_wechat_cli_backend(self):
        fake = self.tmp / "fake_cli.py"
        fake.write_text("""import json
print(json.dumps([
  {"time": "2026-11-01T10:00:00+08:00", "isSelf": False, "content": "我想给孩子买重疾"},
  {"time": "2026-11-01T10:01:00+08:00", "isSelf": True, "content": "好"},
], ensure_ascii=False))
""", encoding="utf-8")
        r = run(*self.args(), "--backend", "wechat-cli", "--cli", str(fake), "--apply", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        payload = json.loads(r.stdout)
        self.assertEqual(payload["backend"], "wechat-cli")
        self.assertEqual(payload["matched"], 3)
        self.assertEqual(payload["consulting"], 3)

    def test_missing_consent_refuses(self):
        r = run("--vault", str(self.vault), "--api-url", f"http://127.0.0.1:{self.port}",
                "--out", str(self.out), "--date", "2026-11-01")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--consent", r.stderr)


if __name__ == "__main__":
    unittest.main()
