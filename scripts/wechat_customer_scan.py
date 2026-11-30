#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从客户库反查微信：只扫已有客户，按天取最近对话，输出客户微信活动。"""
from __future__ import annotations
import argparse, csv, io, json, re, shutil, subprocess, sys, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

BROADCAST = ("群发助手", "线下课", "来啦", "仅限", "速来", "扫码", "报名", "公开课", "直播")
CUST = ("买", "保", "理赔", "拒赔", "孩子", "父母", "预算", "保费", "医疗", "重疾", "养老", "方案", "咨询")
CLAIM = ("理赔", "拒赔", "病历", "伤", "鉴定", "保单", "保额", "核保")
WECHAT_RE = re.compile(r"微信[:：]\s*([A-Za-z0-9_\-]+)")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)
FIELD = re.compile(r"^(\w[\w-]*):\s*(.*?)\s*$", re.M)


def fetch_json(url: str, timeout: int = 15):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def fetch_text(url: str, timeout: int = 15) -> str:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return ""


def contacts(api: str) -> dict[str, dict[str, str]]:
    text = fetch_text(api.rstrip("/") + "/api/v1/contact?limit=5000")
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        uid = (row.get("UserName") or "").strip()
        if not uid or "@chatroom" in uid or uid.startswith(("@", "gh_")):
            continue
        out[uid] = {"username": uid, "remark": (row.get("Remark") or "").strip(),
                    "nick": (row.get("NickName") or "").strip(), "alias": (row.get("Alias") or "").strip()}
    return out


def read_customers(vault: Path) -> list[dict[str, str]]:
    out = []
    for p in sorted((vault / "01-客户档案").glob("*.md")):
        text = p.read_text(encoding="utf-8", errors="ignore")
        m = FM.match(text)
        fm = {k: v.strip().strip('"').strip("'") for k, v in FIELD.findall(m.group(1))} if m else {}
        name = fm.get("display_name") or p.stem
        aliases_raw = fm.get("aliases", "")
        wechat = (fm.get("wechat_id") or "").strip()
        wm = WECHAT_RE.search(aliases_raw) or WECHAT_RE.search(text)
        phones = PHONE_RE.findall(text)
        out.append({"file": p.name, "customer_id": fm.get("customer_id", ""), "name": name,
                    "wechat": wechat or (wm.group(1) if wm else ""), "phone": phones[0] if phones else "",
                    "next_action": fm.get("next_action", ""), "next_followup": fm.get("next_followup_date", ""),
                    "aliases": aliases_raw})
    return out


def match(cust: dict[str, str], contacts_map: dict[str, dict[str, str]]):
    if cust["wechat"] and cust["wechat"] in contacts_map:
        return contacts_map[cust["wechat"]], "微信号"
    keys = {cust["name"]}
    for part in re.split(r"[,，、;；]", cust["aliases"]):
        part = re.sub(r"^(微信|案件主体|称呼)[:：]", "", part).strip().strip('"').strip("'")
        if part:
            keys.add(part)
    hits = {}
    for c in contacts_map.values():
        hay = " ".join((c["remark"], c["nick"], c["alias"]))
        if any(k and k in hay for k in keys) or (cust["phone"] and cust["phone"] in hay):
            hits[c["username"]] = c
    if len(hits) == 1:
        return next(iter(hits.values())), "姓名/备注"
    if len(hits) > 1:
        return None, f"多个候选（{len(hits)}）"
    return None, "未匹配"


def messages(api: str, talker: str, days: list[str]) -> list[dict]:
    out = []
    for day in days:
        url = f"{api.rstrip('/')}/api/v1/chatlog?time={day}&talker={urllib.parse.quote(talker)}&format=json&limit=200"
        data = fetch_json(url)
        if isinstance(data, list):
            out.extend(data)
    return out


def resolve_backend(backend: str, api_url: str, cli: str) -> str:
    if backend != "auto":
        return backend
    if fetch_text(api_url.rstrip("/") + "/api/v1/contact?limit=1"):
        return "http"
    if shutil.which(cli) or Path(cli).exists():
        return "wechat-cli"
    raise SystemExit("找不到微信后端：HTTP API 不可用，也没装 wechat-cli。macOS 先装 wechat-cli 并 init。")


def cli_history(cli: str, key: str, days: list[str]) -> tuple[bool, list[dict]]:
    exe = [sys.executable, cli] if cli.lower().endswith(".py") else [cli]
    try:
        p = subprocess.run([*exe, "history", key, "--limit", "200"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=30)
    except Exception:
        return False, []
    if p.returncode != 0:
        return False, []
    try:
        data = json.loads(p.stdout)
    except Exception:
        return False, []
    if isinstance(data, dict):
        data = data.get("messages") or data.get("data") or []
    if not isinstance(data, list):
        return False, []
    msgs = []
    for m in data:
        if not isinstance(m, dict):
            continue
        content = m.get("content") or m.get("text") or m.get("msg") or ""
        is_self = bool(m.get("isSelf", m.get("is_self", m.get("is_self_msg", False))))
        ts = m.get("time") or m.get("create_time") or m.get("timestamp") or ""
        if isinstance(ts, (int, float)):
            try:
                ts = datetime.fromtimestamp(ts).isoformat()
            except Exception:
                ts = ""
        msgs.append({"content": str(content), "isSelf": is_self, "time": str(ts)})
    if days:
        msgs = [m for m in msgs if not m["time"] or m["time"][:10] in days]
    return True, msgs


def analyze(msgs: list[dict], cust: dict[str, str]) -> dict[str, object]:
    self_n = other_n = broadcast_n = 0
    topics, last = [], ""
    for m in msgs:
        content = (m.get("content") or "").strip()
        if not content:
            continue
        last = max(last, (m.get("time") or "")[:10])
        if any(w in content for w in BROADCAST):
            broadcast_n += 1
        if m.get("isSelf"):
            self_n += 1
        else:
            other_n += 1
            if any(w in content for w in CUST + CLAIM) and len(topics) < 2:
                snippet = content.replace("\n", " ")[:50]
                if snippet not in topics:
                    topics.append(snippet)
    total = self_n + other_n
    if total == 0:
        kind, action = "近期无对话", f"按回访日期跟进（{cust['next_followup'] or '未设'}）"
    elif broadcast_n / total > 0.5:
        kind, action = "群发/推广", "换真人沟通，别用群发"
    elif other_n == 0:
        kind, action = "待客户回复", "等回复；3 天未回再跟进"
    elif topics:
        kind, action = "客户咨询", "回访：回答最近问题"
    else:
        kind, action = "普通沟通", "按下一步动作跟进"
    return {"self": self_n, "other": other_n, "total": total, "broadcast": broadcast_n,
            "last": last, "kind": kind, "action": action, "topics": topics}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--stack", default="personal")
    ap.add_argument("--api-url", default="http://127.0.0.1:5031")
    ap.add_argument("--backend", choices=["auto", "http", "wechat-cli"], default="auto")
    ap.add_argument("--cli", default="wechat-cli", help="wechat-cli 可执行文件或 .py 包装")
    ap.add_argument("--consent", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--date")
    ap.add_argument("--max-customers", type=int, default=100)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    consent = Path(a.consent)
    if not consent.is_file():
        raise SystemExit(f"同意记录不存在：{consent}")
    text = consent.read_text(encoding="utf-8", errors="ignore")
    if "微信" not in text or "同意" not in text:
        raise SystemExit("同意记录里没有『微信』和『同意』，拒绝扫库。")

    vault = Path(a.vault).expanduser().resolve()
    customers = read_customers(vault)[: a.max_customers]
    backend = resolve_backend(a.backend, a.api_url, a.cli)
    cmap = contacts(a.api_url) if backend == "http" else {}
    if backend == "http" and not cmap:
        raise SystemExit("微信 API 不可用或没有联系人；先启动 chat-stack。")

    days = [a.date] if a.date else [(date.today() - timedelta(days=i)).isoformat() for i in range(a.days)]
    rows = []
    for cust in customers:
        if backend == "http":
            c, how = match(cust, cmap)
            if not c:
                rows.append({**cust, "match": how, "username": "", "total": 0, "self": 0, "other": 0,
                             "broadcast": 0, "kind": "未匹配", "action": "确认微信名/备注", "topics": [], "last": ""})
                continue
            username = c["username"]
            msgs = messages(a.api_url, username, days)
        else:
            username = cust["wechat"] or cust["name"]
            ok, msgs = cli_history(a.cli, username, days)
            how = "wechat-cli"
            if not ok:
                rows.append({**cust, "match": "wechat-cli 失败", "username": "", "total": 0, "self": 0, "other": 0,
                             "broadcast": 0, "kind": "未匹配", "action": "检查 wechat-cli / 微信登录", "topics": [], "last": ""})
                continue
        info = analyze(msgs, cust)
        rows.append({**cust, "match": how, "username": username, **info})

    rows.sort(key=lambda r: (r["kind"] == "客户咨询", r["total"]), reverse=True)
    payload = {"vault": str(vault), "backend": backend, "customers": len(customers),
               "matched": sum(1 for r in rows if r["username"]),
               "consulting": sum(1 for r in rows if r["kind"] == "客户咨询"), "rows": rows}
    if a.apply:
        out = Path(a.out).expanduser().resolve() if a.out else vault / "99-原始素材" / "微信扫描"
        out.mkdir(parents=True, exist_ok=True)
        lines = ["# 客户微信活动（客户库反查）", "",
                 f"- 客户：{len(customers)}；匹配微信：{payload['matched']}；有咨询：{payload['consulting']}",
                 f"- 扫描窗口：{days[-1]} ~ {days[0]}", "",
                 "| 客户 | 匹配 | 最近日期 | 消息 | 我方/对方 | 类型 | 最近话题 | 建议 |",
                 "|---|---|---|---:|---:|---|---|---|"]
        for r in rows:
            topics = "；".join(r["topics"])[:80].replace("|", "／")
            lines.append(f"| {r['name'][:16]} | {r['match']} | {r['last']} | {r['total']} | "
                         f"{r['self']}/{r['other']} | {r['kind']} | {topics} | {r['action']} |")
        (out / "客户微信活动.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (out / "客户微信活动.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        payload["out"] = str(out)

    if a.json:
        print(json.dumps({k: v for k, v in payload.items() if k != "rows"}, ensure_ascii=False, indent=2))
    else:
        print(f"客户 {len(customers)}；匹配 {payload['matched']}；有咨询 {payload['consulting']}")
        for r in rows[:15]:
            print(f"- {r['name'][:16]} | {r['kind']} | {r['last']} | {r['total']} 条")
        if not a.apply:
            print("执行需加 --apply。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
