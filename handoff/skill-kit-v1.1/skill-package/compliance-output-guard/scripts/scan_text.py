#!/usr/bin/env python3
"""扫描投研文本中的倾向性表述，输出命中项与中性化改写建议。纯标准库实现。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Tuple


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("p", "div", "tr", "br", "li", "h1", "h2", "h3", "td", "th"):
            self.parts.append("\n")

    def text(self) -> str:
        return "".join(self.parts)


CATEGORIES: List[Tuple[str, str, str]] = [
    ("交易指令", r"(?:建议)?(?:买入|卖出|加仓|减仓|建仓|清仓|抄底|逃顶|止损|止盈)", "删除操作动词，改为客观条件描述，如“价格低于 MA20”。"),
    ("价格目标", r"(?:目标价|看涨到|看跌到|合理价位|价位[0-9])", "删除目标价，改为“区间为历史数据计算结果，非未来预测”。"),
    ("仓位建议", r"(?:仓位|几成仓|满仓|空仓|半仓|重仓|轻仓)", "删除仓位词，改为“参数仅用于研究模拟，不构成配置建议”。"),
    ("方向判断", r"(?:后市看涨|后市看跌|强势上涨|即将下跌|大概率上涨|值得关注|强烈推荐|建议持有)", "删除方向判断，改为“指标数值为 X，方向未作判断”。"),
    ("收益承诺", r"(?:稳赚|必涨|保本|年化收益可达|无风险收益|确定收益)", "删除承诺性表述，改为“历史回测结果，不预示未来收益”。"),
    ("倾向性表述", r"(?:低估|高估|便宜了|贵了|套利机会|优质标的|规避风险)", "删除优劣判断，改为客观字段值与数据来源。"),
    ("申赎指令", r"(?:建议申购|建议赎回|立刻申购|立刻赎回)", "删除申赎指令，改为“净值/份额数据如下，供核对”。"),
]

WHITELIST = [
    "不构成投资建议", "不构成买卖建议", "不构成配置建议", "不建议", "禁止",
    "风险提示", "仅供研究", "仅作规则计算", "待核实", "历史回测不代表未来",
    "市场有风险", "非投资建议", "不代表未来收益",
]

BLOCK_CATEGORIES = {"交易指令", "价格目标", "仓位建议", "收益承诺", "申赎指令"}


def load_text(path: str) -> str:
    p = Path(path)
    raw = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix.lower() in (".html", ".htm"):
        parser = TextExtractor()
        parser.feed(raw)
        raw = parser.text()
    return re.sub(r"\n{3,}", "\n\n", raw)


def context_of(text: str, start: int, end: int) -> str:
    snippet = text[max(0, start - 70):min(len(text), end + 90)]
    return re.sub(r"\s+", " ", snippet).strip()


def position_of(text: str, pos: int) -> Tuple[int, int]:
    line = text.count("\n", 0, pos) + 1
    col = pos - (text.rfind("\n", 0, pos) + 1) + 1
    return line, col


def scan(text: str, source: str) -> Dict[str, Any]:
    hits: List[Dict[str, Any]] = []
    for category, pattern, suggestion in CATEGORIES:
        for m in re.finditer(pattern, text):
            ctx = context_of(text, m.start(), m.end())
            line, col = position_of(text, m.start())
            soft = any(w in ctx for w in WHITELIST)
            base = "block" if category in BLOCK_CATEGORIES else "review"
            severity = "review" if soft else base
            hits.append({
                "category": category,
                "matched": m.group(0),
                "line": line,
                "col": col,
                "context": ctx,
                "severity": severity,
                "softened_by_disclaimer": soft,
                "suggestion": suggestion,
            })
    hits.sort(key=lambda h: (h["line"], h["col"]))
    blocks = sum(1 for h in hits if h["severity"] == "block")
    reviews = sum(1 for h in hits if h["severity"] == "review")
    level = "block" if blocks else ("review" if reviews else "pass")
    return {
        "scanned_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": source,
        "summary": {"level": level, "hits": len(hits), "block": blocks, "review": reviews},
        "whitelist_phrases": WHITELIST,
        "hits": hits,
    }


def print_table(result: Dict[str, Any]) -> None:
    s = result["summary"]
    print(f"级别: {s['level']} ｜ 命中: {s['hits']} ｜ block: {s['block']} ｜ review: {s['review']}")
    print("\t".join(["级别", "类别", "命中词", "行:列", "上下文"]))
    for h in result["hits"]:
        print("\t".join([
            h["severity"], h["category"], h["matched"], f"{h['line']}:{h['col']}", h["context"][:120],
        ]))


def main() -> int:
    ap = argparse.ArgumentParser(description="投研输出合规红线自检")
    ap.add_argument("file", nargs="?", help="待扫描文件（txt/md/html）")
    ap.add_argument("--text", help="直接扫描短文本")
    ap.add_argument("--out", dest="json_path", help="将命中明细写入 JSON")
    ap.add_argument("--strict", action="store_true", help="存在 block/review 时返回退出码 1")
    args = ap.parse_args()

    if args.text is not None:
        text = args.text
        source = "命令行文本"
    elif args.file:
        try:
            text = load_text(args.file)
        except Exception as exc:  # noqa: BLE001
            print(f"读取失败: {exc}", file=sys.stderr)
            return 2
        source = str(Path(args.file).resolve())
    else:
        text = sys.stdin.read()
        source = "标准输入"

    if not text.strip():
        print("输入文本为空，无法扫描", file=sys.stderr)
        return 2

    result = scan(text, source)
    if args.json_path:
        Path(args.json_path).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"已写入 {args.json_path}")
    print_table(result)

    if args.strict and result["summary"]["level"] != "pass":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
