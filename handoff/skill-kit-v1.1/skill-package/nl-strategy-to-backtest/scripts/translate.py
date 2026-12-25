#!/usr/bin/env python3
"""把自然语言策略描述映射到受控预设，输出配置草稿与复核清单。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

KEYWORDS = [
    ("dual_ma", ["双均线", "ma5", "ma20", "均线金叉", "均线死叉", "上穿", "下穿"]),
    ("rsi_rebound", ["rsi", "超卖", "超买", "14日相对强弱"]),
    ("boll_mean_reversion", ["布林", "boll", "下轨", "均值回归"]),
    ("momentum_trend", ["动量", "60日", "均线多头", "趋势跟踪"]),
]

CHECKLIST = [
    "买卖条件是否与原话一致",
    "信号确认时点是否为收盘",
    "成交时点是否为次日开盘",
    "是否存在未来函数（如用当日最高价判断突破）",
    "仓位与止损止盈是否为用户本意",
    "复权口径与股票池是否明确",
    "成本模型是否沿用引擎固定口径",
]


def match_preset(desc: str) -> str:
    lower = desc.lower()
    for key, words in KEYWORDS:
        if any(w in lower for w in words):
            return key
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="自然语言策略转配置草稿")
    ap.add_argument("--desc", required=True, help="策略自然语言描述")
    ap.add_argument("--presets", required=True, help="strategy_presets.json 路径")
    ap.add_argument("--out", help="输出 JSON 路径")
    args = ap.parse_args()

    try:
        presets = json.loads(Path(args.presets).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"读取预设失败: {exc}", file=sys.stderr)
        return 1

    key = match_preset(args.desc)
    if key and key in presets:
        config = json.loads(json.dumps(presets[key]))
        matched = key
        warnings: List[str] = []
    else:
        config = {
            "name": "TODO_未匹配预设",
            "execution": "next_open",
            "position_size": None,
            "buy": {"logic": "AND", "conditions": [{"left": {"ind": "TODO"}, "op": "TODO", "value": None}]},
            "sell": {"logic": "OR", "conditions": [{"left": {"ind": "TODO"}, "op": "TODO", "value": None}]},
        }
        matched = ""
        warnings = ["未匹配到已有预设；不要猜测用户意图，需人工补全 TODO"]

    result: Dict[str, Any] = {
        "source_text": args.desc,
        "matched_preset": matched,
        "config_draft": config,
        "review_checklist": CHECKLIST,
        "warnings": warnings + ["研究草稿，需人工复核后方可交给回测引擎", "不构成实盘交易指令"],
    }

    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {args.out}")
    print(f"匹配预设: {matched or '未匹配'}")
    print(f"复核项: {len(CHECKLIST)} 条；警告: {len(result['warnings'])} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
