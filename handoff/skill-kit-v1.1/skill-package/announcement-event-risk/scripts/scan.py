#!/usr/bin/env python3
"""扫描公告文本中的风险事件关键词，输出候选清单。纯标准库实现。"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional

CATEGORIES = {
    "立案调查": ["立案调查", "被立案", "立案告知书"],
    "行政处罚": ["行政处罚", "处罚决定书", "罚款"],
    "诉讼仲裁": ["诉讼", "仲裁", "被起诉"],
    "业绩预亏": ["预亏", "业绩亏损", "净利润为负", "预计亏损"],
    "股东减持": ["减持计划", "股东减持", "拟减持"],
    "监管函件": ["问询函", "关注函", "监管函"],
    "股份冻结": ["股份冻结", "股权冻结", "司法冻结"],
    "债务违约": ["债务违约", "未能按期偿还", "逾期"],
    "退市风险": ["退市风险", "终止上市", "暂停上市"],
}


class Strip(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("p", "div", "tr", "br", "li"):
            self.parts.append("\n")

    def text(self) -> str:
        return "".join(self.parts)


def load_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".html", ".htm"):
        parser = Strip()
        parser.feed(raw)
        raw = parser.text()
    return raw


def code_from(name: str) -> str:
    m = re.search(r"(\d{6})", name)
    return m.group(1) if m else ""


def date_from(text: str, path: Path) -> str:
    m = re.search(r"(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})", text[:4000])
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return datetime.fromtimestamp(path.stat().st_mtime).date().isoformat() + "(文件时间)"


def context_of(text: str, start: int, end: int) -> str:
    return re.sub(r"\s+", " ", text[max(0, start - 60):min(len(text), end + 100)]).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description="公告风险事件关键词扫描")
    ap.add_argument("--input", required=True, help="公告文本文件或目录")
    ap.add_argument("--out", help="输出 CSV 路径")
    args = ap.parse_args()

    path = Path(args.input)
    files: List[Path] = []
    if path.is_dir():
        files = sorted(p for p in path.rglob("*") if p.suffix.lower() in (".txt", ".md", ".html", ".htm"))
    elif path.is_file():
        files = [path]
    else:
        print(f"输入不存在: {path}", file=sys.stderr)
        return 1
    if not files:
        print("目录内没有可扫描文本文件", file=sys.stderr)
        return 1

    rows: List[Dict[str, Any]] = []
    readable = 0
    for file in files:
        try:
            text = load_text(file)
        except Exception as exc:  # noqa: BLE001
            print(f"跳过无法读取文件 {file}: {exc}", file=sys.stderr)
            continue
        if not text.strip():
            print(f"跳过空文件: {file}", file=sys.stderr)
            continue
        readable += 1
        ann_date = date_from(text, file)
        code = code_from(file.stem)
        for category, words in CATEGORIES.items():
            for word in words:
                for m in re.finditer(re.escape(word), text):
                    rows.append({
                        "code": code,
                        "category": category,
                        "keyword": word,
                        "ann_date": ann_date,
                        "line": text.count("\n", 0, m.start()) + 1,
                        "context": context_of(text, m.start(), m.end()),
                        "source": str(file.resolve()),
                        "url": "待补充",
                        "status": "候选-待核实",
                    })

    if readable == 0:
        print("输入文件均无有效文本内容（空文件或读取失败）", file=sys.stderr)
        return 2

    fields = ["code", "category", "keyword", "ann_date", "line", "context", "source", "url", "status"]
    if args.out:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"已写入 {args.out}，命中 {len(rows)} 条")

    print("\t".join(fields))
    for r in rows:
        print("\t".join(str(r[f]) for f in fields))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
