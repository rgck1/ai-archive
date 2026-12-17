#!/usr/bin/env python3
"""Skill 包回归测试台：对 26 个 Skill 的脚本做静态与边界输入验证。

输出 skill_eval_report.json，供交付报告与后续回归使用。
用法: python eval/run_skill_checks.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "skill-package"
PY = sys.executable
TIMEOUT = 60

# 每个脚本的最小调用模板；{inp} 会被替换为输入文件路径
CASES = {
    "announcement-event-risk/scripts/scan.py": ["--input", "{inp}"],
    "announcement-financial-digest/scripts/extract_financials.py": ["{inp}"],
    "compliance-output-guard/scripts/scan_text.py": ["{inp}"],
    "daily-research-brief/scripts/render_brief.py": ["--input", "{inp}", "--out", "{out}"],
    "etf-comparison-screen/scripts/compare.py": ["--csv", "{inp}"],
    "etf-nav-premium/scripts/fetch_nav.py": [],
    "event-attribution/scripts/attribute.py": ["--events", "{inp}", "--quotes", "{inp}"],
    "execution-algo-planner/scripts/plan.py": ["--quantity", "100000", "--price", "10", "--volume", "{inp}"],
    "market-quote-snapshot/scripts/fetch_quotes.py": [],
    "multi-factor-scoring/scripts/score.py": ["--csv", "{inp}", "--factors", "pe_ttm"],
    "multi-timeframe-technicals/scripts/compute_indicators.py": ["{inp}"],
    "nl-stock-screener/scripts/screen.py": ["--csv", "{inp}", "--expr", "PE>0"],
    "nl-strategy-to-backtest/scripts/translate.py": ["--desc", "双均线", "--presets", "{inp}"],
    "paper-trading-simulator/scripts/paper.py": ["--signals", "{inp}"],
    "portfolio-health-check/scripts/check.py": ["--holdings", "{inp}"],
    "portfolio-optimizer/scripts/optimize.py": ["--csv", "{inp}"],
    "strategy-attribution/scripts/attribute.py": ["--trades", "{inp}"],
}

# 文本类脚本：任意文本都是合法输入，不做“畸形 CSV”用例
TEXT_SCRIPTS = {
    "announcement-event-risk/scripts/scan.py",
    "announcement-financial-digest/scripts/extract_financials.py",
    "compliance-output-guard/scripts/scan_text.py",
}
NETWORK_SCRIPTS = {
    "etf-nav-premium/scripts/fetch_nav.py": "999999",
    "market-quote-snapshot/scripts/fetch_quotes.py": "999999",
}


def run(cmd, cwd=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT, cwd=cwd)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"


def check_script(rel: str, template: list, tmp: Path):
    script = PKG / rel
    res = {"script": rel, "checks": []}
    if not script.exists():
        res["checks"].append({"name": "exists", "pass": False, "detail": "script missing"})
        return res

    # 1) --help
    code, out = run([PY, str(script), "--help"])
    res["checks"].append({
        "name": "help", "pass": code == 0 and "Traceback" not in out,
        "detail": f"exit={code}",
        **({} if code == 0 else {"trace": out.strip().splitlines()[-1][:200] if out.strip() else ""}),
    })

    if not template:
        return res

    empty = tmp / "empty.csv"
    empty.write_text("", encoding="utf-8")
    bad = tmp / "bad.csv"
    bad.write_text("foo,bar\n1,2\n", encoding="utf-8")
    ok = tmp / "ok.csv"
    ok.write_text("date,code,open,high,low,close,volume,name,pe_ttm,roe_pct,industry,side,price,shares,pct_chg,title,source,value,volatility\n"
                  "2026-01-01,600000,10,10.5,9.8,10.2,1000,浦发银行,6,12,银行,BUY,10,100,1.0,公告,巨潮,100,20\n",
                  encoding="utf-8")

    scenarios = [
        ("missing_file", str(tmp / "nope_missing.csv"), False),
        ("empty_file", str(empty), False),
        ("malformed_file", str(bad), False),
    ]
    if rel in TEXT_SCRIPTS:
        scenarios = [s for s in scenarios if s[0] != "malformed_file"]
    for name, inp, _ in scenarios:
        args = [a.replace("{inp}", inp).replace("{out}", str(tmp / "o.json")) for a in template]
        code, out = run([PY, str(script)] + args)
        # 期望：非零退出，且不是未捕获 traceback
        has_tb = "Traceback (most recent call last)" in out
        res["checks"].append({
            "name": name,
            "pass": (code != 0) and not has_tb,
            "detail": f"exit={code}" + (" traceback" if has_tb else ""),
            **({"trace": out.strip().splitlines()[-1][:200]} if has_tb else {}),
        })
    return res


def main() -> int:
    report = {"generated_by": "eval/run_skill_checks.py", "scripts": [], "summary": {}}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for rel, template in CASES.items():
            report["scripts"].append(check_script(rel, template, tmp))

    total = sum(len(s["checks"]) for s in report["scripts"])
    passed = sum(1 for s in report["scripts"] for c in s["checks"] if c["pass"])
    report["summary"] = {
        "scripts": len(report["scripts"]),
        "checks_total": total,
        "checks_passed": passed,
        "failed": [
            {"script": s["script"], "check": c["name"], **{k: v for k, v in c.items() if k in ("detail", "trace")}}
            for s in report["scripts"] for c in s["checks"] if not c["pass"]
        ],
    }
    out = ROOT / "eval" / "skill_eval_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
