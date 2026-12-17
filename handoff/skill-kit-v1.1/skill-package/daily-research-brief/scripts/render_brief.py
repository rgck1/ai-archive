#!/usr/bin/env python3
"""把结构化条目渲染为单页 HTML 投研简报。纯标准库实现。"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any, Dict, List


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def render(data: Dict[str, Any]) -> str:
    date = data.get("date") or "未标注日期"
    session = data.get("session") or "未标注时段"
    cutoff = data.get("data_cutoff") or "待核实"
    sections: List[Dict[str, Any]] = data.get("sections") or []
    notes: List[str] = data.get("notes") or []
    sources: List[str] = data.get("sources") or []

    item_count = sum(len(s.get("items") or []) for s in sections)
    section_html: List[str] = []
    for idx, section in enumerate(sections, 1):
        title = esc(section.get("title") or f"章节 {idx}")
        rows: List[str] = []
        for item in section.get("items") or []:
            rows.append(
                "<tr>"
                f"<td>{esc(item.get('label'))}</td>"
                f"<td>{esc(item.get('value'))}</td>"
                f"<td>{esc(item.get('note'))}</td>"
                f"<td>{esc(item.get('source'))}</td>"
                "</tr>"
            )
        table_body = "".join(rows) or '<tr><td colspan="4">无条目</td></tr>'
        section_html.append(
            f'<section class="card"><h2>{idx}. {title}</h2>'
            '<table><thead><tr><th>项目</th><th>数值</th><th>说明</th><th>来源</th></tr></thead>'
            f'<tbody>{table_body}</tbody></table></section>'
        )

    sections_html = "".join(section_html)
    notes_html = "".join(f"<li>{esc(n)}</li>" for n in notes) or "<li>无</li>"
    sources_html = "".join(f"<li>{esc(s)}</li>" for s in sources) or "<li>未标注</li>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>每日投研简报 · {esc(date)} · {esc(session)}</title>
<style>
:root{{--bg:#f7f8fa;--panel:#fff;--ink:#1f2733;--sub:#5b6775;--line:#e3e8ee;--accent:#1f5fa8;--soft:#eaf2fb}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;line-height:1.6}}
.wrap{{max-width:1080px;margin:0 auto;padding:26px 20px 50px}}
h1{{font-size:24px;margin:0 0 4px}}
.meta{{color:var(--sub);font-size:13px;margin-bottom:18px}}
.kpis{{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:18px}}
.kpi{{background:var(--soft);color:var(--accent);border-radius:8px;padding:8px 14px;font-size:13px}}
.kpi b{{display:block;font-size:18px;line-height:1.2}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:16px}}
.card h2{{font-size:17px;margin:0 0 10px;padding-left:10px;border-left:4px solid var(--accent)}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{background:#f2f5f9;color:#334155;white-space:nowrap}}
ul{{margin:8px 0 0;padding-left:20px}}
.disc{{background:#f0f2f5;border-radius:8px;padding:12px 16px;font-size:12.5px;color:#4b5563;margin-top:20px}}
</style>
</head>
<body>
<div class="wrap">
<h1>每日投研简报</h1>
<div class="meta">日期：{esc(date)} ｜ 时段：{esc(session)} ｜ 数据截止：{esc(cutoff)} ｜ 本页仅为客观数据汇总，不构成投资建议</div>
<div class="kpis">
<div class="kpi"><b>{esc(date)}</b>日期</div>
<div class="kpi"><b>{esc(session)}</b>时段</div>
<div class="kpi"><b>{esc(cutoff)}</b>数据截止</div>
<div class="kpi"><b>{item_count}</b>条目数</div>
</div>
{sections_html}
<section class="card"><h2>备注与待核实</h2><ul>{notes_html}</ul></section>
<section class="card"><h2>数据来源</h2><ul>{sources_html}</ul></section>
<div class="disc"><b>免责声明</b>：本简报基于公开数据与本地工具生成，仅作信息汇总，不构成投资建议、目标价或仓位建议。市场有风险，投资需谨慎。过往数据不预示未来表现。</div>
</div>
</body>
</html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="渲染每日投研简报 HTML")
    ap.add_argument("--input", required=True, help="输入 JSON 文件")
    ap.add_argument("--out", required=True, help="输出 HTML 文件")
    args = ap.parse_args()

    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("顶层必须是 JSON 对象")
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(data), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"渲染失败: {exc}", file=sys.stderr)
        return 1
    print(f"已生成 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
