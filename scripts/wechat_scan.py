#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微信扫库（按需 / 定时）：只建索引和客户候选，不搬运聊天原文。

用法：
    python scripts/wechat_scan.py --stack personal --consent "私人来源清单.md"
    python scripts/wechat_scan.py --stack personal --consent "..." --apply
    python scripts/wechat_scan.py --stack ico --since 2026-11-01 --apply --json

先决条件：
1. 本机已有一套 chatlog 栈（WeChatChatlogStack / ICOStack / WECHAT_CHATLOG_HOME）；
2. 栈的 API 已启动（start-stack.ps1）；
3. 私人来源清单里有本人同意记录。

输出只写索引、计数和候选，不写聊天原文；原文留在微信/私人来源。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

STACK_CANDIDATES = {
    "personal": [
        os.environ.get("WECHAT_CHATLOG_HOME", ""),
        r"D:\Claude\_infra\_tools\WeChatChatlogStack",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "WeChatChatlogStack"),
    ],
    "ico": [
        r"D:\Claude\_infra\_tools\WeChatChatlogICOStack",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "WeChatChatlogICOStack"),
    ],
}
KEYWORDS = {
    "claim": ["理赔", "拒赔", "赔付", "病历", "伤", "鉴定", "保单", "保额", "核保"],
    "customer": ["买", "保", "咨询", "预算", "孩子", "父母", "医疗", "重疾", "养老"],
    "partner": ["同业", "渠道", "佣金", "代理", "团队", "招募", "合作"],
    "sales": ["报价", "方案", "产品", "链接", "对比", "价格"],
}
SESSION_RE = re.compile(r"^(.+?)\(([^)]+)\)\s+(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
PEER_NAME_WORDS = ("保险", "理赔", "核保", "规划", "代理", "经纪", "咨询", "工作室", "事务所",
                   "团队", "招募", "渠道", "保单托管", "理赔咨询")


def find_stack(name_or_path: str) -> Path:
    if os.path.isdir(name_or_path):
        return Path(name_or_path)
    for candidate in STACK_CANDIDATES.get(name_or_path, []):
        if candidate and os.path.isdir(candidate):
            return Path(candidate)
    raise SystemExit(f"找不到微信栈：{name_or_path}。用 --stack <路径> 指定，或先跑 start-stack.ps1")


def read_config(home: Path) -> dict[str, str]:
    path = home / "config" / "wechat.json"
    if not path.is_file():
        raise SystemExit(f"栈里没有 config/wechat.json：{home}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"config/wechat.json 读不了：{exc}")
    data_dir = data.get("data_dir", "")
    name = Path(data_dir).name if data_dir else ""
    parts = name.split("_")
    account = "_".join(parts[:2]) if parts and parts[0] == "wxid" and len(parts) >= 2 else (parts[0] if parts else "")
    data["account"] = account
    return data


def fetch(url: str, timeout: int = 10) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": "application/json, text/plain"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_text(base: str, path: str) -> str:
    try:
        return fetch(base.rstrip("/") + path).decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SystemExit(f"微信栈 API 不可用：{base}（{exc}）。先运行 start-stack.ps1，再扫。")


def parse_contacts(text: str) -> list[dict[str, str]]:
    rows = list(csv.DictReader(io.StringIO(text)))
    out = []
    for row in rows:
        uid = (row.get("UserName") or "").strip()
        name = (row.get("Remark") or row.get("NickName") or "").strip()
        if not uid or "@chatroom" in uid or uid.startswith(("@", "gh_")) or "brandservice" in uid:
            continue
        out.append({"username": uid, "name": name or uid})
    return out


def parse_sessions(text: str) -> dict[str, dict[str, str]]:
    out = {}
    for line in text.splitlines():
        m = SESSION_RE.match(line)
        if not m:
            continue
        name, uid, ts = m.group(1), m.group(2), m.group(3)
        if "@chatroom" in uid or uid.startswith(("@", "gh_")):
            continue
        preview = line[m.end():].strip()[:60]
        out[uid] = {"name": name, "last_time": ts, "preview": preview}
    return out


def score_text(text: str) -> dict[str, int]:
    lowered = text or ""
    return {key: sum(1 for word in words if word in lowered) for key, words in KEYWORDS.items()}


def classify(score: dict[str, int], count: int, name: str = "") -> str:
    customer = score["claim"] * 2 + score["customer"]
    partner = score["partner"] * 2 + score["sales"]
    # 名字里带保险/理赔/咨询的多是同行，不因名字里的“理赔”当客户
    if any(word in name for word in PEER_NAME_WORDS):
        return "同行/渠道"
    if customer >= 2 and customer >= partner:
        return "客户候选"
    if partner >= 2:
        return "同行/渠道"
    if count >= 50:
        return "待确认"
    return "普通联系人"


def read_consent(path: str | None) -> None:
    if not path:
        raise SystemExit("缺少 --consent：先写私人来源清单.md，记下本人同意扫微信。")
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"同意记录不存在：{p}")
    text = p.read_text(encoding="utf-8", errors="ignore")
    if "微信" not in text or "同意" not in text:
        raise SystemExit("同意记录里没有『微信』和『同意』，拒绝扫库。")


def load_state(out: Path) -> dict[str, str]:
    path = out / "state.json"
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stack", default="personal", help="personal / ico / 栈目录")
    parser.add_argument("--api-url", default="http://127.0.0.1:5031", help="增强 API 地址")
    parser.add_argument("--out", default="私人来源/微信扫描", help="扫描输出目录")
    parser.add_argument("--since", help="只看这个时间之后的会话；缺省读上次 state")
    parser.add_argument("--expect-account", help="必须匹配的账号 wxid；不匹配就停")
    parser.add_argument("--consent", help="私人来源清单.md 路径")
    parser.add_argument("--apply", action="store_true", help="落盘；默认只预览")
    parser.add_argument("--json", action="store_true", help="stdout 输出纯 JSON")
    args = parser.parse_args()

    home = find_stack(args.stack)
    config = read_config(home)
    account = config.get("account", "")
    if args.expect_account and account and args.expect_account != account:
        raise SystemExit(f"账号不匹配：栈是 {account}，要求 {args.expect_account}。拒绝扫错库。")

    read_consent(args.consent)
    out = Path(args.out).expanduser().resolve()
    state = load_state(out)
    since = args.since or state.get("last_scan") or (date.today() - timedelta(days=30)).isoformat()

    contacts_text = fetch_text(args.api_url, "/api/v1/contact?limit=5000")
    sessions_text = fetch_text(args.api_url, "/api/v1/session?limit=500")
    contacts = parse_contacts(contacts_text)
    sessions = parse_sessions(sessions_text)

    rows = []
    for contact in contacts:
        session = sessions.get(contact["username"], {})
        last = session.get("last_time", "")
        if since and last and last[:10] < since[:10]:
            continue
        score = score_text(contact["name"] + " " + session.get("preview", ""))
        rows.append({
            "username": contact["username"],
            "name": contact["name"],
            "last_time": last,
            "preview": session.get("preview", ""),
            "score": score,
            "type": classify(score, 0, contact["name"]),
        })
    rows.sort(key=lambda r: (r["score"]["claim"] * 2 + r["score"]["customer"], r["last_time"]), reverse=True)
    candidates = [r for r in rows if r["type"] == "客户候选"]

    now = datetime.now().isoformat(timespec="seconds")
    payload = {
        "stack": str(home),
        "account": account,
        "since": since,
        "scanned_at": now,
        "contacts": len(contacts),
        "rows": len(rows),
        "candidates": len(candidates),
        "out": str(out),
        "applied": bool(args.apply),
    }
    if args.apply:
        out.mkdir(parents=True, exist_ok=True)
        (out / "索引.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        lines = [
            "# 微信客户候选索引",
            "",
            f"- 账号：{account}",
            f"- 扫描时间：{now}",
            f"- 私聊联系人：{len(contacts)}；本次纳入：{len(rows)}；客户候选：{len(candidates)}",
            "",
            "> 只索引，不搬原文；客户事实需回聊天里确认。",
            "",
            "| # | 名称 | 类型 | 理赔 | 客户 | 合作 | 最近时间 |",
            "|---|---|---|---:|---:|---:|---|",
        ]
        for i, row in enumerate(candidates[:80], 1):
            lines.append(
                f"| {i} | {row['name'][:24]} | {row['type']} | {row['score']['claim']} | "
                f"{row['score']['customer']} | {row['score']['partner']} | {row['last_time'][:10]} |"
            )
        (out / "客户候选.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        state.update({
            "last_scan": now,
            "last_since": since,
            "account": account,
            "stack": str(home),
            "contacts": str(len(contacts)),
        })
        (out / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("# 微信扫库" + ("（已落盘）" if args.apply else "（预览，未落盘）"))
        print(f"- 栈：{home}")
        print(f"- 账号：{account}")
        print(f"- 从：{since}")
        print(f"- 私聊联系人：{len(contacts)}；本次纳入：{len(rows)}；客户候选：{len(candidates)}")
        if candidates:
            print("- 客户候选前 10：")
            for row in candidates[:10]:
                print(f"  - {row['name'][:20]}（理赔 {row['score']['claim']}，客户 {row['score']['customer']}）")
        if not args.apply:
            print("执行需加 --apply。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
