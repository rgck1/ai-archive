#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自生长知识库 核心引擎。

设计原则：
1. 原始资料只追加不修改：events.jsonl / signals.jsonl 只写不改。
2. 规则内核可演进但不可自动生效：compile 只产出候选，apply 由人批准。
3. 全部状态可审计：每次审批写入 apply-log.jsonl 并回写一条决策事件。
4. 隐私红线：写入前拦截凭据、手机号、身份证、邮箱，公开仓库不留敏感信息。

用法：
    python kb.py --help
"""
import os
import sys
import re
import json
import argparse
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("KB_DATA_DIR") or os.path.join(BASE, "data")
CAND_DIR = os.environ.get("KB_CAND_DIR") or os.path.join(BASE, "candidates")
RULES_MD = os.environ.get("KB_RULES_MD") or os.path.join(os.path.dirname(BASE), "rules.md")

F_RULES = os.path.join(DATA, "rules.jsonl")
F_EVENTS = os.path.join(DATA, "events.jsonl")
F_SIGNALS = os.path.join(DATA, "signals.jsonl")
F_CANDIDATES = os.path.join(DATA, "candidates.jsonl")
F_LOG = os.path.join(DATA, "apply-log.jsonl")
F_META = os.path.join(DATA, "meta.json")

STATUS = {
    "active": "生效",
    "disputed": "存疑",
    "superseded": "被取代",
    "deprecated": "已废弃",
}
KINDS = {
    "adopt": "采纳建议",
    "modify": "修改词句",
    "delete": "删除内容",
    "repeat": "重复提问",
}
SENSITIVE = [
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "GitHub 精细令牌"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "GitHub 令牌"),
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}"), "API 密钥"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS 密钥"),
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "手机号"),
    (re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"), "身份证号"),
    (re.compile(r"[\w.\-]+@[\w.\-]+\.[A-Za-z]{2,}"), "邮箱地址"),
    (re.compile(r"(?i)(password|passwd|token|api[_-]?key)\s*[:=]\s*\S{6,}"), "凭据字段"),
]


def guard(text, label):
    """隐私红线：公开仓库写入前的敏感信息拦截。"""
    hits = [name for pat, name in SENSITIVE if pat.search(text or "")]
    if hits:
        sys.exit("拒绝写入：%s 命中敏感信息（%s）。公开仓库禁止存储凭据与个人信息。" %
                 (label, "、".join(hits)))


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ensure_data():
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(CAND_DIR, exist_ok=True)


def read_jsonl(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                print("警告：%s 第 %d 行损坏，已跳过" % (os.path.basename(path), i),
                      file=sys.stderr)
    return out


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def rewrite_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_meta():
    default = {"last_compile": None, "compiled_signals": [], "next": {"E": 1, "S": 1, "C": 1, "R": 10}}
    if not os.path.exists(F_META):
        return default
    try:
        with open(F_META, encoding="utf-8") as f:
            m = json.load(f)
        for k, v in default.items():
            m.setdefault(k, v)
        m["next"].setdefault("R", 10)
        return m
    except Exception:
        return default


def save_meta(m):
    with open(F_META, "w", encoding="utf-8", newline="\n") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)


def next_id(m, prefix):
    n = m["next"].get(prefix, 1)
    m["next"][prefix] = n + 1
    if prefix == "R":
        return "R%03d" % n
    return "%s%04d" % (prefix, n)


def find_rule(rules, rid):
    target = (rid or "").upper()
    for r in rules:
        if (r.get("id") or "").upper() == target:
            return r
    return None


def sync_docs():
    """把规则内核渲染回 rules.md 的标记区，保证人读视图与数据一致。"""
    rules = read_jsonl(F_RULES)
    active = [r for r in rules if r.get("status") == "active"]
    lines = [
        "<!-- KB:START -->",
        "> 本节由 `self-growing-kb/scripts/kb.py sync-docs` 自动生成，请勿手改。",
        "> 权威数据：`self-growing-kb/data/rules.jsonl`",
        "",
        "| ID | 状态 | 置信度 | 规则内容 | 情境标签 |",
        "|---|---|---|---|---|",
    ]
    for r in rules:
        content = str(r.get("content") or "").replace("|", "\\|").replace("\n", " ")
        tags = "/".join(r.get("context_tags") or []) or "无"
        lines.append("| %s | %s | %s | %s | %s |" % (
            r.get("id"), STATUS.get(r.get("status"), r.get("status")),
            r.get("confidence"), content, tags))
    lines += [
        "",
        "生效 %d 条，全部 %d 条。生成时间：%s" % (len(active), len(rules), now()),
        "<!-- KB:END -->",
    ]
    block = "\n".join(lines)
    if not os.path.exists(RULES_MD):
        with open(RULES_MD, "w", encoding="utf-8", newline="\n") as f:
            f.write("# rules\n\n" + block + "\n")
        return
    with open(RULES_MD, encoding="utf-8") as f:
        text = f.read()
    if "<!-- KB:START -->" in text and "<!-- KB:END -->" in text:
        pre = text.split("<!-- KB:START -->", 1)[0]
        post = text.split("<!-- KB:END -->", 1)[1]
        text = pre + block + post
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    with open(RULES_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def write_candidates_md(new_items):
    """把本轮新候选渲染成人类可读的待审批清单。"""
    if not new_items:
        return
    date = new_items[0].get("date") or datetime.now().strftime("%Y-%m-%d")
    path = os.path.join(CAND_DIR, date + ".md")
    lines = ["# 候选变更 · " + date, "",
             "> 由 `kb.py compile` 生成。审批命令见文末。未经 `apply` 批准，规则内核不会改变。", ""]
    for c in new_items:
        lines += [
            "## %s · %s" % (c["id"], c["type"]),
            "",
            "- 目标规则：%s" % (c.get("rule_id") or "新建"),
            "- 建议内容：%s" % (c.get("content") or "保持原内容，仅调整置信度"),
            "- 依据：%s" % c.get("reason"),
            "- 证据信号：%s" % (", ".join(c.get("evidence") or []) or "无"),
            "- 置信度调整：%s" % (c.get("confidence_delta") or 0),
            "",
            "审批命令（二选一）：",
            "",
            "```bash",
            "python \"D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py\" apply --candidate %s --approve --reason \"通过理由\"" % c["id"],
            "python \"D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/kb.py\" apply --candidate %s --reject --reason \"驳回理由\"" % c["id"],
            "```",
            "",
        ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("候选清单：" + path)


def cmd_init(args):
    ensure_data()
    if os.path.exists(F_RULES) and os.path.getsize(F_RULES) > 0 and not args.reset:
        sys.exit("规则内核已存在，未做改动。如需重建，加 --reset（会清空全部数据，不可恢复）。")
    if args.reset:
        for p in (F_RULES, F_EVENTS, F_SIGNALS, F_CANDIDATES, F_LOG, F_META):
            if os.path.exists(p):
                os.remove(p)
    m = load_meta()
    seed_path = os.path.join(DATA, "seed-rules.md")
    source = seed_path if os.path.exists(seed_path) else RULES_MD
    rules = []
    section = "未分类"
    if os.path.exists(source):
        with open(source, encoding="utf-8") as f:
            for line in f:
                hm = re.match(r"^##\s+(.+?)\s*$", line)
                if hm:
                    section = hm.group(1).strip()
                    continue
                mm = re.match(r"^\s*(\d+)\.\s+(.+?)\s*$", line)
                if mm:
                    rules.append((re.sub(r"\*\*", "", mm.group(2)).strip(), section))
    if not rules:
        sys.exit("未能从种子文件提取规则，初始化中止。")
    ts = now()
    eid = next_id(m, "E")
    append_jsonl(F_EVENTS, {
        "id": eid, "type": "seed",
        "content": "从种子文件导入 %d 条硬性规则" % len(rules),
        "context": "系统初始化", "evidence": source,
        "created_at": ts, "source": "import",
    })
    for i, (text, sec) in enumerate(rules, 1):
        rid = "R%03d" % i
        append_jsonl(F_RULES, {
            "id": rid, "content": text, "quote": "",
            "created_at": ts, "context_tags": [sec],
            "confidence": 100, "status": "active", "superseded_by": None,
            "source_event": eid, "updated_at": ts,
        })
    save_meta(m)
    sync_docs()
    print("初始化完成：导入 %d 条种子规则（R001 至 R%03d），事件 %s。" %
          (len(rules), len(rules), eid))


def cmd_read(args):
    rules = read_jsonl(F_RULES)
    show = rules if args.all else [r for r in rules if r.get("status") == "active"]
    if not show:
        print("（无规则）")
        return
    print("规则内核 · %s · 共 %d 条" % ("全部" if args.all else "生效", len(show)))
    for r in show:
        tags = "/".join(r.get("context_tags") or []) or "无标签"
        print("[%s] %s | %s | 置信度 %s | 标签 %s" % (
            r.get("id"), STATUS.get(r.get("status"), r.get("status")),
            r.get("content"), r.get("confidence"), tags))
        if args.verbose and r.get("quote"):
            print("    原话：" + str(r["quote"]))


def cmd_signal(args):
    guard(args.detail, "信号详情")
    ensure_data()
    m = load_meta()
    sid = next_id(m, "S")
    append_jsonl(F_SIGNALS, {
        "id": sid, "kind": args.kind, "rule_id": args.rule_id,
        "detail": args.detail,
        "source": "explicit" if args.explicit else "implicit",
        "created_at": now(),
    })
    save_meta(m)
    tail = (" → " + args.rule_id) if args.rule_id else ""
    print("已记录信号 %s（%s）%s" % (sid, KINDS[args.kind], tail))


def cmd_event(args):
    guard(args.content, "事件内容")
    guard(args.context, "情境")
    guard(args.evidence, "证据")
    ensure_data()
    m = load_meta()
    eid = next_id(m, "E")
    append_jsonl(F_EVENTS, {
        "id": eid, "type": args.type, "content": args.content,
        "context": args.context, "evidence": args.evidence,
        "created_at": now(), "source": "manual",
    })
    save_meta(m)
    print("已记录事件 %s（%s）" % (eid, args.type))


def cmd_candidate(args):
    guard(args.content, "候选内容")
    guard(args.reason, "理由")
    ensure_data()
    m = load_meta()
    cid = next_id(m, "C")
    append_jsonl(F_CANDIDATES, {
        "id": cid, "date": args.date or datetime.now().strftime("%Y-%m-%d"),
        "type": args.type, "rule_id": args.rule_id,
        "content": args.content, "reason": args.reason,
        "evidence": [x for x in (args.evidence or "").split(",") if x.strip()],
        "confidence_delta": args.delta, "status": "pending",
        "created_at": now(), "resolved_at": None, "reject_reason": None,
    })
    save_meta(m)
    print("已登记候选 %s（%s），状态 pending。" % (cid, args.type))


def cmd_compile(args):
    ensure_data()
    m = load_meta()
    signals = read_jsonl(F_SIGNALS)
    cands = read_jsonl(F_CANDIDATES)
    done = set(m.get("compiled_signals") or [])
    fresh = [s for s in signals if s.get("id") not in done]
    if not fresh:
        print("无新信号，编译跳过。")
        return

    pending_fp = set()
    for c in cands:
        if c.get("status") == "pending":
            pending_fp.add((c.get("rule_id"), c.get("type"),
                            str(c.get("content") or "")[:200]))

    by_rule = {}
    loose = []
    for s in fresh:
        rid = s.get("rule_id")
        if rid:
            by_rule.setdefault(rid, []).append(s)
        else:
            loose.append(s)

    new = []
    date = datetime.now().strftime("%Y-%m-%d")

    def emit(rule_id, typ, content, reason, ids, delta=0):
        fp = (rule_id, typ, str(content)[:200])
        if fp in pending_fp:
            return
        cid = next_id(m, "C")
        obj = {
            "id": cid, "date": date, "type": typ, "rule_id": rule_id,
            "content": content, "reason": reason, "evidence": ids,
            "confidence_delta": delta, "status": "pending",
            "created_at": now(), "resolved_at": None, "reject_reason": None,
        }
        append_jsonl(F_CANDIDATES, obj)
        new.append(obj)
        pending_fp.add(fp)

    for rid, ss in sorted(by_rule.items()):
        counts = {}
        for s in ss:
            k = s.get("kind")
            counts[k] = counts.get(k, 0) + 1
        ids = [s["id"] for s in ss]
        details = [s.get("detail", "") for s in ss
                   if s.get("kind") in ("modify", "repeat") and s.get("detail")]
        latest = details[-1] if details else ""
        if counts.get("delete", 0) >= 1:
            emit(rid, "deprecate", "", "收到 %d 次删除信号" % counts["delete"], ids)
        elif counts.get("modify", 0) >= 1:
            emit(rid, "update", latest,
                 "收到 %d 次修改信号，建议内容取自最新一条" % counts["modify"], ids)
        elif counts.get("adopt", 0) >= 2:
            emit(rid, "update", "", "收到 %d 次采纳信号，建议提升置信度" % counts["adopt"], ids, 10)

    repeats = {}
    for s in loose:
        if s.get("kind") == "repeat":
            key = (s.get("detail") or "").strip()[:120]
            if key:
                repeats.setdefault(key, []).append(s["id"])
    for key, ids in sorted(repeats.items()):
        if len(ids) >= 2:
            emit(None, "add", "针对反复出现的问题建立规则：" + key + "（请人工补全规则正文）",
                 "同一问题重复提问 %d 次" % len(ids), ids)

    m["compiled_signals"] = sorted(done | {s["id"] for s in fresh})
    m["last_compile"] = now()
    save_meta(m)
    write_candidates_md(new)
    print("编译完成：新信号 %d 条，产出候选 %d 条。" % (len(fresh), len(new)))
    for c in new:
        print("  %s [%s] %s" % (c["id"], c["type"],
                                c.get("content") or c.get("reason")))


def cmd_apply(args):
    guard(args.reason, "理由")
    ensure_data()
    m = load_meta()
    cands = read_jsonl(F_CANDIDATES)
    target = None
    for c in cands:
        if str(c.get("id", "")).upper() == args.candidate.upper():
            target = c
            break
    if not target:
        sys.exit("找不到候选 %s" % args.candidate)
    if target.get("status") != "pending":
        sys.exit("候选 %s 已处理（%s），不可重复操作。" %
                 (target["id"], target["status"]))

    rules = read_jsonl(F_RULES)
    ts = now()
    result = ""
    if args.approve:
        typ = target.get("type")
        if typ == "add":
            rid = next_id(m, "R")
            rules.append({
                "id": rid, "content": target.get("content"), "quote": "",
                "created_at": ts, "context_tags": ["编译新增"],
                "confidence": 60, "status": "active", "superseded_by": None,
                "source_event": None, "updated_at": ts,
            })
            result = "新增规则 " + rid
        elif typ in ("update", "supersede"):
            r = find_rule(rules, target.get("rule_id"))
            if not r:
                sys.exit("目标规则 %s 不存在" % target.get("rule_id"))
            if typ == "supersede":
                newrid = next_id(m, "R")
                snapshot = dict(r)
                rules.append({
                    "id": newrid, "content": target.get("content"), "quote": "",
                    "created_at": ts, "context_tags": ["取代 " + r["id"]],
                    "confidence": 70, "status": "active", "superseded_by": None,
                    "source_event": None, "updated_at": ts,
                })
                r["status"] = "superseded"
                r["superseded_by"] = newrid
                r["updated_at"] = ts
                r.setdefault("history", []).append(snapshot)
                result = "新规则 %s 取代 %s" % (newrid, r["id"])
            else:
                snapshot = dict(r)
                if target.get("content"):
                    r["content"] = target["content"]
                delta = int(target.get("confidence_delta") or 0)
                conf = max(0, min(100, int(r.get("confidence", 50)) + delta))
                if delta < 0 and conf < 60:
                    r["status"] = "disputed"
                r["confidence"] = conf
                r["updated_at"] = ts
                r.setdefault("history", []).append(snapshot)
                result = "更新 %s 置信度至 %s" % (r["id"], conf)
        elif typ == "deprecate":
            r = find_rule(rules, target.get("rule_id"))
            if not r:
                sys.exit("目标规则 %s 不存在" % target.get("rule_id"))
            snapshot = dict(r)
            r["status"] = "deprecated"
            r["updated_at"] = ts
            r.setdefault("history", []).append(snapshot)
            result = "废弃 " + r["id"]
        else:
            sys.exit("未知候选类型 %s" % typ)
        rewrite_jsonl(F_RULES, rules)
        target["status"] = "approved"
        target["resolved_at"] = ts
        target["reject_reason"] = None
        action = "approve"
    else:
        target["status"] = "rejected"
        target["resolved_at"] = ts
        target["reject_reason"] = args.reason or ""
        action = "reject"
        result = "驳回"

    rewrite_jsonl(F_CANDIDATES, cands)
    lid = next_id(m, "L")
    append_jsonl(F_LOG, {
        "id": lid, "candidate": target["id"], "action": action,
        "result": result, "reason": args.reason or "", "at": ts,
    })
    eid = next_id(m, "E")
    append_jsonl(F_EVENTS, {
        "id": eid, "type": "decision",
        "content": "审批候选 %s：%s" % (target["id"], result),
        "context": args.reason or "", "evidence": target["id"],
        "created_at": ts, "source": "manual",
    })
    save_meta(m)
    sync_docs()
    print("候选 %s 已%s：%s" % (target["id"], "通过" if args.approve else "驳回", result))


def cmd_reflect(args):
    guard(args.detail, "回流详情")
    kind = "adopt" if args.adopted else ("delete" if args.removed else "modify")
    ensure_data()
    m = load_meta()
    sid = next_id(m, "S")
    append_jsonl(F_SIGNALS, {
        "id": sid, "kind": kind, "rule_id": args.rule_id,
        "detail": args.detail, "source": "implicit", "created_at": now(),
    })
    save_meta(m)
    print("已回流信号 %s（%s）→ %s" % (sid, KINDS[kind], args.rule_id))


def cmd_challenge(args):
    """显式挑战模式。仅当用户说出「挑战我」时调用。"""
    rules = read_jsonl(F_RULES)
    if args.rule_id:
        rules = [r for r in rules
                 if str(r.get("id", "")).upper() == args.rule_id.upper()]
    if not rules:
        sys.exit("未找到规则")
    for r in rules:
        print("【%s】%s" % (r.get("id"), r.get("content")))
        print("  反证问题 1：这条规则在什么情境下会失效？")
        print("  反证问题 2：有哪条新证据与它冲突？")
        print("  反证问题 3：如果按相反方向做，会发生什么？")
        print("  证据要求：给出原话、时间、情境标签，否则规则保持生效。")
        print("")


def cmd_status(args):
    rules = read_jsonl(F_RULES)
    sig = read_jsonl(F_SIGNALS)
    ev = read_jsonl(F_EVENTS)
    cands = read_jsonl(F_CANDIDATES)
    m = load_meta()
    counts = {}
    for r in rules:
        s = STATUS.get(r.get("status"), r.get("status"))
        counts[s] = counts.get(s, 0) + 1
    print("规则内核：%d 条（%s）" % (
        len(rules), "，".join("%s %d" % (k, v) for k, v in sorted(counts.items())) or "空"))
    print("事件流：%d 条，信号流：%d 条，审批记录：%d 条" %
          (len(ev), len(sig), len(read_jsonl(F_LOG))))
    print("上次编译：%s" % (m.get("last_compile") or "从未"))
    pending = [c for c in cands if c.get("status") == "pending"]
    if pending:
        print("待审批候选 %d 条：" % len(pending))
        for c in pending:
            print("  %s [%s] %s" % (c["id"], c["type"],
                                    c.get("content") or c.get("reason")))
    else:
        print("待审批候选：0 条")


def build_parser():
    p = argparse.ArgumentParser(description="自生长知识库 核心引擎（纯 Python 标准库）")
    sub = p.add_subparsers(dest="cmd", required=True)

    x = sub.add_parser("init", help="从 rules.md 导入种子规则并初始化")
    x.add_argument("--reset", action="store_true", help="清空全部数据后重建，不可恢复")
    x.set_defaults(func=cmd_init)

    x = sub.add_parser("read", help="读取规则内核（工作前的标准动作）")
    x.add_argument("--all", action="store_true", help="包含非生效状态规则")
    x.add_argument("--verbose", action="store_true", help="显示原话")
    x.set_defaults(func=cmd_read)

    x = sub.add_parser("signal", help="记录一条信号（显式确认或隐式采集）")
    x.add_argument("--kind", required=True, choices=list(KINDS), help="信号类型")
    x.add_argument("--rule-id", default="", help="关联规则 ID，可留空")
    x.add_argument("--detail", required=True, help="信号详情")
    x.add_argument("--explicit", action="store_true", help="标记为显式确认，默认隐式")
    x.set_defaults(func=cmd_signal)

    x = sub.add_parser("event", help="记录一条决策事件（判断 + 情境 + 证据）")
    x.add_argument("--type", required=True, choices=["decision", "note", "feedback"],
                   help="事件类型")
    x.add_argument("--content", required=True, help="判断或事件内容")
    x.add_argument("--context", default="", help="当时情境")
    x.add_argument("--evidence", default="", help="证据来源")
    x.set_defaults(func=cmd_event)

    x = sub.add_parser("candidate", help="登记一条语义候选（供 AI 编译后补）")
    x.add_argument("--type", required=True,
                   choices=["add", "update", "supersede", "deprecate"])
    x.add_argument("--rule-id", default="", help="目标规则 ID，新增时留空")
    x.add_argument("--content", required=True, help="建议内容")
    x.add_argument("--reason", required=True, help="理由")
    x.add_argument("--evidence", default="", help="证据信号 ID，逗号分隔")
    x.add_argument("--delta", type=int, default=0, help="置信度调整，整数")
    x.add_argument("--date", default="", help="归属日期，默认今天")
    x.set_defaults(func=cmd_candidate)

    x = sub.add_parser("compile", help="编译新信号，产出候选变更（不自动生效）")
    x.set_defaults(func=cmd_compile)

    x = sub.add_parser("apply", help="批准或驳回候选（唯一能改变规则内核的入口）")
    x.add_argument("--candidate", required=True, help="候选 ID，例如 C0001")
    g = x.add_mutually_exclusive_group(required=True)
    g.add_argument("--approve", action="store_true", help="批准")
    g.add_argument("--reject", action="store_true", help="驳回")
    x.add_argument("--reason", required=True, help="理由，写入审批日志")
    x.set_defaults(func=cmd_apply)

    x = sub.add_parser("reflect", help="工作后回流，记录本次对规则的采纳或修改")
    x.add_argument("--rule-id", required=True, help="关联规则 ID")
    g = x.add_mutually_exclusive_group(required=True)
    g.add_argument("--adopted", action="store_true", help="本次照规则执行")
    g.add_argument("--changed", action="store_true", help="本次改了规则用法")
    g.add_argument("--removed", action="store_true", help="本次未采用该规则")
    x.add_argument("--detail", required=True, help="具体发生了什么")
    x.set_defaults(func=cmd_reflect)

    x = sub.add_parser("challenge", help="显式挑战模式，仅用户说「挑战我」时使用")
    x.add_argument("--rule-id", default="", help="只挑战指定规则，留空则全部")
    x.set_defaults(func=cmd_challenge)

    x = sub.add_parser("status", help="查看规则、信号、候选统计")
    x.set_defaults(func=cmd_status)

    x = sub.add_parser("sync-docs", help="把规则内核渲染回 rules.md")
    x.set_defaults(func=lambda a: sync_docs())

    return p


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
