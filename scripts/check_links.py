#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双链审计：断链、孤立卡、缺来源、同名歧义。"""
import argparse, json, re, sys
from collections import defaultdict
from pathlib import Path

SKIP = {".git", ".obsidian", ".claude", "__pycache__", "99-模板与规则", "04-Archive"}
LINK = re.compile(r"\[\[([^\]]+)\]\]")
FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)
FIELD = re.compile(r"^(\w[\w-]*):\s*(.*?)\s*$", re.M)

def fm_of(text):
    m = FM.match(text)
    return {} if not m else {k: v.strip().strip('"').strip("'") for k, v in FIELD.findall(m.group(1))}

def targets(text):
    return [x.split("|", 1)[0].split("#", 1)[0].strip() for x in LINK.findall(text)]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    root = Path(a.root).expanduser().resolve()
    docs = []
    for p in root.rglob("*.md"):
        if any(x in SKIP for x in p.relative_to(root).parts):
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        f = fm_of(text)
        docs.append({"rel": p.relative_to(root).as_posix(), "stem": p.stem, "fm": f,
                     "type": f.get("type", ""), "source": f.get("source", ""),
                     "links": [t for t in targets(text) if t]})
    idx = defaultdict(set)
    for d in docs:
        keys = {d["stem"].lower(), d["rel"][:-3].lower()}
        if d["fm"].get("title"):
            keys.add(d["fm"]["title"].lower())
        for x in re.split(r"[,，、;；]", d["fm"].get("aliases", "")):
            if x.strip():
                keys.add(x.strip().strip('"').strip("'").lower())
        for k in keys:
            idx[k].add(d["rel"])
    dup = {k: sorted(v) for k, v in idx.items() if k and len(v) > 1}
    inc, out, broken = defaultdict(int), defaultdict(int), []
    for d in docs:
        for t in d["links"]:
            hit = idx.get(t.lower())
            if not hit:
                broken.append({"from": d["rel"], "target": t})
                continue
            out[d["rel"]] += 1
            for r in hit:
                inc[r] += 1
    orphans = [d["rel"] for d in docs if d["type"] == "knowledge_card"
               and out[d["rel"]] == 0 and inc[d["rel"]] == 0]
    no_src = [d["rel"] for d in docs if d["type"] == "knowledge_card" and not d["source"]]
    payload = {"root": str(root), "docs": len(docs), "broken": broken, "orphans": orphans,
               "missing_source": no_src, "duplicates": dup,
               "summary": {"broken": len(broken), "orphans": len(orphans),
                           "missing_source": len(no_src), "duplicates": len(dup)}}
    if a.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"# 双链审计：{root}")
        print(f"- 文档：{len(docs)}")
        print(f"- 断链：{len(broken)}；孤立卡：{len(orphans)}；缺来源：{len(no_src)}；同名歧义：{len(dup)}")
        for x in broken[:20]:
            print(f"- 断链 {x['from']} -> [[{x['target']}]]")
        for x in orphans[:20]:
            print(f"- 孤立卡 {x}")
        for x in no_src[:20]:
            print(f"- 缺来源 {x}")
    return 1 if a.strict and (broken or dup) else 0

if __name__ == "__main__":
    sys.exit(main())
