#!/usr/bin/env python3
"""Skill 包 happy-path 行为测试 + 重复运行一致性检查。

用法: python eval/run_happy_tests.py
输出: eval/skill_happy_report.json
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "skill-package"
PY = sys.executable
TS = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:[+-]\d{2}:\d{2})?")


def run(cmd, timeout=90):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or ""), (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "", "TIMEOUT"


def norm(s: str) -> str:
    s = TS.sub("<TS>", s)
    return re.sub(r"\s+", " ", s).strip()


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # 公共样例文件
        ohlcv = tmp / "ohlcv.csv"
        rows = ["date,open,high,low,close,volume"]
        px = 10.0
        for i in range(40):
            d = f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}"
            px += 0.05
            rows.append(f"{d},{px:.2f},{px + 0.3:.2f},{px - 0.2:.2f},{px + 0.1:.2f},{1000 + i * 10}")
        ohlcv.write_text("\n".join(rows) + "\n", encoding="utf-8")

        ann = tmp / "ann.txt"
        ann.write_text("公司2026年半年报：营业收入 12.34亿元，同比增长5%。归属于上市公司股东的净利润 2.10亿元，"
                       "扣除非经常性损益后的净利润 1.85亿元，毛利率 31.5%。\n"
                       "公司于近日收到交易所关注函，要求说明应收账款增长原因。\n"
                       "公告日期 2026-12-10。", encoding="utf-8")

        hold = tmp / "holdings.csv"
        hold.write_text("code,name,shares,price,industry\n600000,浦发银行,1000,10.4,银行\n"
                        "510300,沪深300ETF,2000,4.07,ETF\n000001,平安银行,500,11.85,银行\n", encoding="utf-8")
        eq = tmp / "equity.csv"
        eq.write_text("date,value\n2026-01-01,100\n2026-02-01,110\n2026-03-01,98\n2026-04-01,105\n", encoding="utf-8")
        ev = tmp / "events.csv"
        ev.write_text("date,time,code,title,source,url\n2026-12-16,10:30,600000,公司发布重大合同公告,巨潮,http://example.com\n", encoding="utf-8")
        q = tmp / "quotes.csv"
        q.write_text("date,code,pct_chg\n2026-12-16,600000,4.2\n2026-12-16,000001,0.3\n", encoding="utf-8")
        tr = tmp / "trades.csv"
        tr.write_text("date,code,return_pct,industry,style,source\n2026-01-01,600000,2.0,银行,大盘价值,selection\n"
                      "2026-01-02,000001,1.0,银行,大盘价值,timing\n2026-01-03,510300,-0.5,ETF,指数,timing\n", encoding="utf-8")
        st = tmp / "stocks.csv"
        st.write_text("code,name,pe_ttm,roe_pct,industry\n600000,浦发银行,6.0,12.0,银行\n000001,平安银行,5.0,11.0,银行\n"
                      "000002,万科A,-2.0,8.0,地产\n300750,宁德时代,25.0,20.0,新能源\n", encoding="utf-8")
        assets = tmp / "assets.csv"
        assets.write_text("code,name,expected_return,volatility\n600000,浦发银行,8,20\n510300,沪深300ETF,7,15\n159919,嘉实300ETF,6,16\n", encoding="utf-8")
        sig = tmp / "signals.csv"
        sig.write_text("date,code,side,price,shares\n2026-01-01,600000,BUY,10.0,1000\n2026-01-02,600000,SELL,10.5,1000\n"
                       "2026-01-02,600000,SELL,10.5,500\n", encoding="utf-8")

        cases = [
            ("market-quote-snapshot/fetch_quotes.py", [str(PKG / "market-quote-snapshot/scripts/fetch_quotes.py"), "sh600000", "510300"],
             lambda o, e: "600000" in o and "510300" in o, "network"),
            ("multi-timeframe-technicals/compute_indicators.py", [str(PKG / "multi-timeframe-technicals/scripts/compute_indicators.py"), str(ohlcv), "--freq", "daily", "--adjust", "qfq"],
             lambda o, e: "ma5" in o.lower() and "-" in o, "local"),
            ("etf-nav-premium/fetch_nav.py", [str(PKG / "etf-nav-premium/scripts/fetch_nav.py"), "510300"],
             lambda o, e: "510300" in o, "network"),
            ("announcement-financial-digest/extract_financials.py", [str(PKG / "announcement-financial-digest/scripts/extract_financials.py"), str(ann)],
             lambda o, e: "营业收入" in o and "12.34" in o, "local"),
            ("announcement-event-risk/scan.py", [str(PKG / "announcement-event-risk/scripts/scan.py"), "--input", str(ann)],
             lambda o, e: "关注函" in o and "候选-待核实" in o, "local"),
            ("compliance-output-guard/scan_text.py", [str(PKG / "compliance-output-guard/scripts/scan_text.py"), "--text", "该股建议买入，目标价 12 元，仓位三成，后市看涨。本内容不构成投资建议。"],
             lambda o, e: "block" in o, "local"),
            ("daily-research-brief/render_brief.py", [str(PKG / "daily-research-brief/scripts/render_brief.py"), "--input", str(PKG / "daily-research-brief/assets/brief.example.json"), "--out", str(tmp / "brief.html")],
             lambda o, e: (tmp / "brief.html").exists() and "免责声明" in (tmp / "brief.html").read_text(encoding="utf-8"), "local"),
            ("nl-stock-screener/screen.py", [str(PKG / "nl-stock-screener/scripts/screen.py"), "--csv", str(ROOT / "backtest/主板底稿_主表.csv"), "--expr", "PE>0 and PE<20 and ROE>10", "--limit", "3"],
             lambda o, e: "命中" in e and "000" in o, "local"),
            ("etf-comparison-screen/compare.py", [str(PKG / "etf-comparison-screen/scripts/compare.py"), "--csv", str(ROOT / "backtest/ETF底稿_主表.csv"), "--sort", "vol_avg_20d", "--top", "3"],
             lambda o, e: "排序字段" in o and "510300" in o or "总行数 25" in o, "local"),
            ("portfolio-health-check/check.py", [str(PKG / "portfolio-health-check/scripts/check.py"), "--holdings", str(hold), "--history", str(eq)],
             lambda o, e: "HHI" in o or "hhi" in o.lower(), "local"),
            ("event-attribution/attribute.py", [str(PKG / "event-attribution/scripts/attribute.py"), "--events", str(ev), "--quotes", str(q), "--threshold", "3", "--window", "1"],
             lambda o, e: "600000" in o and "可能相关" in o, "local"),
            ("nl-strategy-to-backtest/translate.py", [str(PKG / "nl-strategy-to-backtest/scripts/translate.py"), "--desc", "双均线，MA5上穿MA20买入，下穿卖出", "--presets", str(ROOT / "strategy_presets.json")],
             lambda o, e: "dual_ma" in o, "local"),
            ("strategy-attribution/attribute.py", [str(PKG / "strategy-attribution/scripts/attribute.py"), "--trades", str(tr)],
             lambda o, e: "selection" in o or "选股" in o, "local"),
            ("multi-factor-scoring/score.py", [str(PKG / "multi-factor-scoring/scripts/score.py"), "--csv", str(st), "--factors", "pe_ttm,roe_pct", "--direction", "pe_ttm:-1,roe_pct:1", "--industry", "industry", "--winsor", "3"],
             lambda o, e: "600000" in o or "浦发银行" in o, "local"),
            ("portfolio-optimizer/optimize.py", [str(PKG / "portfolio-optimizer/scripts/optimize.py"), "--csv", str(assets), "--method", "target_vol", "--target", "10"],
             lambda o, e: "510300" in o and "%" in o, "local"),
            ("paper-trading-simulator/paper.py", [str(PKG / "paper-trading-simulator/scripts/paper.py"), "--signals", str(sig), "--cash", "20000"],
             lambda o, e: "T+1" in o and "FILL" in o, "local"),
            ("execution-algo-planner/plan.py", [str(PKG / "execution-algo-planner/scripts/plan.py"), "--quantity", "100000", "--price", "10.00", "--volume", "500000", "--participation", "0.05", "--method", "vwap", "--slices", "4"],
             lambda o, e: "100000" in o or "100,000" in o, "local"),
        ]

        for rel, cmd, ok_fn, kind in cases:
            code1, out1, err1 = run([PY] + cmd)
            code2, out2, err2 = run([PY] + cmd)
            ok = (code1 == 0) and ok_fn(out1 + err1, err2)
            det = norm(out1) == norm(out2)
            results.append({
                "skill": rel.split("/")[0], "script": rel, "kind": kind,
                "exit": code1, "pass": bool(ok), "deterministic": bool(det and code1 == 0),
                "output_md5": hashlib.md5(norm(out1).encode("utf-8")).hexdigest()[:12],
                "sample": out1.strip().splitlines()[:2],
                **({"error_tail": (err1 or out1).strip().splitlines()[-1][:200]} if not ok else {}),
            })

    passed = sum(1 for r in results if r["pass"])
    det = sum(1 for r in results if r["deterministic"])
    report = {
        "generated_by": "eval/run_happy_tests.py",
        "summary": {"cases": len(results), "passed": passed, "deterministic": det},
        "results": results,
    }
    out = ROOT / "eval" / "skill_happy_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
    for r in results:
        flag = "PASS" if r["pass"] else "FAIL"
        print(f"{flag} {r['skill']:30s} exit={r['exit']} det={r['deterministic']} {r.get('error_tail','')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
