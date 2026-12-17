#!/usr/bin/env python3
"""从公告/财报文本中抽取候选财务字段，保留原文证据。纯标准库实现。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("p", "div", "tr", "br", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    def text(self) -> str:
        return "".join(self.parts)


def load_text(path: str) -> str:
    p = Path(path)
    raw = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix.lower() in (".html", ".htm"):
        parser = TextExtractor()
        parser.feed(raw)
        raw = parser.text()
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
    return "\n".join(line for line in lines if line)


NUM = r"[-+]?[0-9][0-9,]*(?:\.[0-9]+)?"
FIELDS: List[Tuple[str, str]] = [
    ("营业收入", rf"营业收入[^0-9\-]{{0,40}}({NUM})\s*(亿元|万元|元)?"),
    ("归母净利润", rf"(?:归属于上市公司股东的净利润|归母净利润)[^0-9\-]{{0,40}}({NUM})\s*(亿元|万元|元)?"),
    ("扣非净利润", rf"(?:扣除非经常性损益后(?:的)?净利润|扣非净利润)[^0-9\-]{{0,40}}({NUM})\s*(亿元|万元|元)?"),
    ("毛利率", rf"毛利率[^0-9\-]{{0,30}}({NUM})\s*%"),
    ("问询函要点", r"(?:问询函|关注函|监管函)[^。；\n]{0,200}"),
]


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def context_of(text: str, start: int, end: int) -> str:
    snippet = text[max(0, start - 70):min(len(text), end + 110)]
    return re.sub(r"\s+", " ", snippet).strip()


def extract(text: str, source: str) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    missing: List[str] = []
    for field, pattern in FIELDS:
        matches = list(re.finditer(pattern, text))
        if not matches:
            missing.append(field)
            items.append({
                "field": field,
                "value": None,
                "unit": None,
                "context": None,
                "line": None,
                "status": "未找到-待核实",
                "source": source,
            })
            continue
        for m in matches[:3]:
            value = m.group(1).strip() if m.lastindex else m.group(0).strip()
            unit = "%" if field == "毛利率" else (m.group(2) if m.lastindex and m.lastindex >= 2 else None)
            items.append({
                "field": field,
                "value": value,
                "unit": unit or ("原文未标明" if field != "毛利率" else "%"),
                "context": context_of(text, m.start(), m.end()),
                "line": line_of(text, m.start()),
                "status": "候选-待核实",
                "source": source,
            })
    return {
        "source_file": source,
        "extracted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "items": items,
        "missing": missing,
    }


def print_table(result: Dict[str, Any]) -> None:
    print("\t".join(["字段", "候选值", "单位", "行号", "状态", "原文片段"]))
    for item in result["items"]:
        print("\t".join([
            item["field"],
            item["value"] or "-",
            item["unit"] or "-",
            str(item["line"] or "-"),
            item["status"],
            (item["context"] or "-")[:120],
        ]))


def main() -> int:
    ap = argparse.ArgumentParser(description="公告/财报要点抽取")
    ap.add_argument("file", help="txt/md/html 原文文件")
    ap.add_argument("--json", dest="json_path", help="将候选结果写入 JSON")
    args = ap.parse_args()

    try:
        text = load_text(args.file)
    except Exception as exc:  # noqa: BLE001
        print(f"读取失败: {exc}", file=sys.stderr)
        return 1
    if not text.strip():
        print("文件为空或无可提取文本", file=sys.stderr)
        return 1

    result = extract(text, str(Path(args.file).resolve()))
    if args.json_path:
        Path(args.json_path).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"已写入 {args.json_path}")
    print_table(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
