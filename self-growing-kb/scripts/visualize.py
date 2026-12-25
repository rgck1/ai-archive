#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二大脑可视化看板生成器。

读取自建快照与规则内核，生成一个自包含 HTML 文件，无外部依赖。
数据刷新：重新抓取 ima 快照写入 data/ima-snapshot.json，再跑本脚本。

用法：
    python "D:/我的工作台/02.输出区/ai-archive/self-growing-kb/scripts/visualize.py"
"""
import os
import sys
import json
import html
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
OUT = os.path.abspath(os.path.join(BASE, "..", "..", "第二大脑可视化看板.html"))


def load_json(name, default):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def load_jsonl(name):
    path = os.path.join(DATA, name)
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def esc(s):
    return html.escape(str(s), quote=True)


def human_size(n):
    n = int(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return "%.1f %s" % (n, unit)
        n /= 1024.0
    return "%.1f PB" % n


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>第二大脑可视化看板</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--fg:#1b1f24;--mut:#5c6672;--line:#e3e6ea;--a:#2563eb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:24px;font-weight:600;margin:0 0 6px}
h2{font-size:17px;font-weight:600;margin:0 0 14px}
.sub{color:var(--mut);font-size:13px;margin-bottom:24px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:22px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.statnum{font-size:28px;font-weight:600;line-height:1.2}
.statlabel{color:var(--mut);font-size:12px;margin-top:4px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px;margin-bottom:18px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:18px}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:500;font-size:12px}
tr:last-child td{border-bottom:none}
.num{text-align:right;font-variant-numeric:tabular-nums}
.mono{font-family:Consolas,Monaco,monospace;font-size:12px}
.pill{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px}
.pill.ok{background:#e7f6ee;color:#166534}
.pill.warn{background:#fef3c7;color:#92400e}
.tag{display:inline-block;background:#eef2ff;color:#3730a3;padding:3px 9px;border-radius:10px;font-size:12px;margin:3px 5px 3px 0}
.barrow{display:flex;align-items:center;gap:10px;margin:9px 0;font-size:12px}
.barlabel{width:190px;flex:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--mut)}
.bartrack{flex:1;height:9px;background:#eef1f4;border-radius:5px;overflow:hidden}
.barfill{height:100%;background:var(--a);border-radius:5px}
.barnum{width:82px;text-align:right;font-variant-numeric:tabular-nums;flex:none}
.note{font-size:12px;color:var(--mut);margin-top:10px}
@media(max-width:760px){.grid{grid-template-columns:repeat(2,1fr)}.two{grid-template-columns:1fr}.barlabel{width:110px}}
</style>
</head>
<body>
<div class="wrap">
<h1>第二大脑可视化看板</h1>
<div class="sub">生成时间 {{GEN}} ｜ ima 快照 {{IMA}} ｜ GitHub 快照 {{GHTIME}} ｜ 真相源：ai-archive 仓库</div>

<div class="grid">
{{STATS}}
</div>

<div class="two">
<div class="card">
<h2>ima 知识库清单</h2>
<table><thead><tr><th>名称</th><th>类型</th><th class="num">条目</th><th class="num">体积</th><th>权限</th></tr></thead>
<tbody>{{IMALIST}}</tbody></table>
<div class="note">个人库可写；订阅库只读。订阅库条目数来自 ima 接口返回的元数据。</div>
</div>
<div class="card">
<h2>订阅库条目规模（前 6）</h2>
{{BARS}}
<div class="note">最大库超过 140 万条目，快照只记录元数据，不抓正文。</div>
</div>
</div>

<div class="two">
<div class="card">
<h2>GitHub 仓库结构</h2>
<table><thead><tr><th>目录</th><th class="num">文件数</th></tr></thead>
<tbody>{{DIRS}}</tbody></table>
<div class="note">{{OWNER}} / {{REPO}}，本地共 {{FILECOUNT}} 个文件。远端写入走本机凭据脚本。</div>
</div>
<div class="card">
<h2>个人库条目</h2>
<table><thead><tr><th>标题</th><th>类型</th><th>状态</th><th>日期</th></tr></thead>
<tbody>{{ITEMS}}</tbody></table>
<div class="note">当前个人库仅 2 条资料。可视化先落地结构，再逐步填充内容。</div>
</div>
</div>

<div class="card">
<h2>规则内核</h2>
<table><thead><tr><th>ID</th><th>状态</th><th class="num">置信度</th><th>内容</th><th>情境标签</th></tr></thead>
<tbody>{{RULELIST}}</tbody></table>
<div class="note">共 {{NRULES}} 条规则，{{NEVENTS}} 条事件，{{NSIGNALS}} 条信号，{{NPENDING}} 个待审批候选，{{NLOGS}} 条审批记录。候选未经 apply 不会改变规则。</div>
<div style="margin-top:12px">{{TAGS}}</div>
</div>

</div>
</body>
</html>
"""


def build():
    ima = load_json("ima-snapshot.json", {})
    gh = load_json("github-snapshot.json", {})
    rules = load_jsonl("rules.jsonl")
    events = load_jsonl("events.jsonl")
    signals = load_jsonl("signals.jsonl")
    cands = load_jsonl("candidates.jsonl")
    logs = load_jsonl("apply-log.jsonl")

    accounts = ima.get("accounts") or {}
    personal = accounts.get("personal", {}).get("kbs", [])
    joined = accounts.get("joined", {}).get("kbs", [])
    items = ima.get("personal_items", [])
    dirs = gh.get("local_dirs", [])

    status_order = ["生效", "存疑", "被取代", "已废弃"]
    status_map = {"active": "生效", "disputed": "存疑",
                  "superseded": "被取代", "deprecated": "已废弃"}
    status_count = {k: 0 for k in status_order}
    for r in rules:
        s = status_map.get(r.get("status"), r.get("status"))
        status_count[s] = status_count.get(s, 0) + 1

    tag_count = {}
    for r in rules:
        for t in (r.get("context_tags") or []):
            tag_count[t] = tag_count.get(t, 0) + 1

    stats = []
    stats.append("<div class='stat'><div class='statnum'>%d</div><div class='statlabel'>ima 知识库</div></div>"
                 % (len(personal) + len(joined)))
    stats.append("<div class='stat'><div class='statnum'>%s</div><div class='statlabel'>GitHub 文件</div></div>"
                 % esc(gh.get("local_file_count")))
    for s in status_order[:2]:
        stats.append("<div class='stat'><div class='statnum'>%d</div><div class='statlabel'>规则%s</div></div>"
                     % (status_count.get(s, 0), esc(s)))

    rowsima = []
    for k in personal:
        rowsima.append("<tr><td>%s</td><td>%s</td><td class='num'>%d</td><td class='num'>%s</td><td>可写</td></tr>" %
                       (esc(k.get("name")), esc(k.get("type")), int(k.get("items") or 0),
                        human_size(k.get("size_bytes"))))
    for k in joined:
        rowsima.append("<tr><td>%s</td><td>订阅</td><td class='num'>%d</td><td class='num'>%s</td><td>只读</td></tr>" %
                       (esc(k.get("name")), int(k.get("items") or 0),
                        human_size(k.get("size_bytes"))))

    rowsdir = ["<tr><td>%s</td><td class='num'>%d</td></tr>" %
               (esc(d.get("name")), int(d.get("files") or 0)) for d in dirs]

    rowsitems = []
    for it in items:
        rowsitems.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" %
                         (esc(it.get("title")), esc(it.get("media_type")),
                          esc(it.get("state")), esc(it.get("created"))))

    rowsrules = []
    for r in rules:
        s = status_map.get(r.get("status"), r.get("status"))
        rowsrules.append(
            "<tr><td class='mono'>%s</td><td><span class='pill %s'>%s</span></td>"
            "<td class='num'>%s</td><td>%s</td><td>%s</td></tr>" %
            (esc(r.get("id")), "ok" if s == "生效" else "warn", esc(s),
             esc(r.get("confidence")), esc(r.get("content")),
             esc("/".join(r.get("context_tags") or []))))

    maxcount = max([1] + [int(k.get("items") or 0) for k in joined])
    bars = []
    for k in sorted(joined, key=lambda x: int(x.get("items") or 0), reverse=True)[:6]:
        pct = max(2, int(int(k.get("items") or 0) * 100 / maxcount))
        bars.append("<div class='barrow'><div class='barlabel'>%s</div>"
                    "<div class='bartrack'><div class='barfill' style='width:%d%%'></div></div>"
                    "<div class='barnum'>%s</div></div>" %
                    (esc(k.get("name")), pct, format(int(k.get("items") or 0), ",")))

    tagblocks = ["<span class='tag'>%s · %d</span>" % (esc(t), n)
                 for t, n in sorted(tag_count.items(), key=lambda x: -x[1])]

    replacements = {
        "GEN": esc(datetime.now().astimezone().isoformat(timespec="seconds")),
        "IMA": esc(ima.get("captured_at") or "未知"),
        "GHTIME": esc(gh.get("captured_at") or "未知"),
        "STATS": "".join(stats),
        "IMALIST": "".join(rowsima),
        "BARS": "".join(bars),
        "DIRS": "".join(rowsdir),
        "OWNER": esc(gh.get("owner")),
        "REPO": esc(gh.get("repo")),
        "FILECOUNT": esc(gh.get("local_file_count")),
        "ITEMS": "".join(rowsitems),
        "RULELIST": "".join(rowsrules),
        "NRULES": str(len(rules)),
        "NEVENTS": str(len(events)),
        "NSIGNALS": str(len(signals)),
        "NPENDING": str(sum(1 for c in cands if c.get("status") == "pending")),
        "NLOGS": str(len(logs)),
        "TAGS": "".join(tagblocks),
    }
    doc = TEMPLATE
    for key, value in replacements.items():
        doc = doc.replace("{{" + key + "}}", value)

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)
    print("看板已生成：" + OUT)
    print("ima 库 %d 个，GitHub 文件 %s 个，规则 %d 条" %
          (len(personal) + len(joined), gh.get("local_file_count"), len(rules)))


if __name__ == "__main__":
    build()
