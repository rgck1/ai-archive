#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""因子验证门槛判定器（仅标准库）。

读取一个 JSON 结果文件（字段见下），按 12 条门槛（7 硬 + 5 软）逐项判定，
输出 PASS/FAIL/UNKNOWN 与依据。不跑回测、不依赖 numpy/pandas；真正的检验脚本在
同目录 mtm_engine.py / f2_backtest.py / dsr_pbo_check.py / bh_fdr_check.py /
walk_forward.py（需 numpy/pandas，见 SKILL.md）。

用法：
  python gate_check.py <result.json> [--out report.md]

输入 JSON 示例（缺字段判 UNKNOWN，不猜测、不填 0）：
{
  "factor": "某因子",
  "daily_mtm": true,
  "pi_right": true,
  "transaction_cost_included": true,
  "no_lookahead": true,
  "placebo_pct": 0.92,
  "oos_pass": true,
  "consistency_pass": true,
  "economic_logic": true,
  "param_neighborhood_ok": true,
  "sample_size_ok": true
}
"""
import json
import sys
import argparse
from datetime import datetime

# (key, 描述, 硬/软, 判定函数)
GATES = [
    ("daily_mtm", "G1 逐日 mark-to-market 净值口径（禁用平摊）", "hard", lambda v: v is True),
    ("pi_right", "G2 财务/成交时点 PIT 正确（无前视）", "hard", lambda v: v is True),
    ("transaction_cost_included", "G3 佣金/印花税/滑点/涨跌停计入，报告净收益", "hard", lambda v: v is True),
    ("no_lookahead", "G4 数据无前视偏差", "hard", lambda v: v is True),
    ("placebo_pct", "G5 安慰剂检验 pct ≥ 0.90", "hard", lambda v: isinstance(v, (int, float)) and v >= 0.90),
    ("oos_pass", "G6 样本外/滚动验证通过", "hard", lambda v: v is True),
    ("consistency_pass", "G7 口径一致性（多口径都过才判候选）", "hard", lambda v: v is True),
    ("economic_logic", "S8 经济逻辑可解释、阈值非样本内硬挑", "soft", lambda v: v is True),
    ("param_neighborhood_ok", "S9 参数邻域多数组合仍优", "soft", lambda v: v is True),
    ("sample_size_ok", "S10 事件样本量足够（<20 需降级描述性）", "soft", lambda v: v is True),
]


def main():
    ap = argparse.ArgumentParser(description="因子验证 12 条门槛判定（零依赖）")
    ap.add_argument("result_json")
    ap.add_argument("--out", help="输出 Markdown 报告路径")
    args = ap.parse_args()
    try:
        data = json.load(open(args.result_json, encoding="utf-8"))
    except Exception as e:
        sys.exit("ERROR: 无法读取结果 JSON: %s" % e)

    hard_fail = soft_fail = unknown = 0
    rows = []
    for key, desc, kind, fn in GATES:
        if key not in data:
            verdict, detail = "UNKNOWN", "缺字段，需补数据后再判"
            unknown += 1
        else:
            v = data[key]
            ok = fn(v)
            verdict = "PASS" if ok else "FAIL"
            detail = ("= %s" % v) if not isinstance(v, bool) else ""
            if not ok:
                if kind == "hard":
                    hard_fail += 1
                else:
                    soft_fail += 1
        rows.append((kind, verdict, desc, detail))

    final = "否决" if hard_fail else ("需用户拍板" if soft_fail or unknown else "通过")
    lines = ["# 因子验证门槛判定报告", "",
             "- 因子：%s" % data.get("factor", data.get("name", "未命名")),
             "- 判定时点：%s" % datetime.now().strftime("%Y-%m-%d %H:%M"),
             "- 结论：**%s**" % final,
             "- 硬门槛不过 %d 条、软门槛不过 %d 条、未判定 %d 条" % (hard_fail, soft_fail, unknown),
             "", "| 类别 | 判定 | 门槛 | 实测 |", "|---|---|---|---|"]
    for kind, verdict, desc, detail in rows:
        lines.append("| %s | %s | %s | %s |" % (kind, verdict, desc, detail))
    lines += ["", "> 说明：硬门槛任一不过直接否决上线；软门槛不过需标注风险由用户拍板；"
              "UNKNOWN 表示数据不足，不以 0 或推测填充。",
              "> 禁止引用旧平摊口径数字（夏普 5.62、日胜率 65.6% 等）作通过依据。"]
    report = "\n".join(lines) + "\n"
    print("结论:", final, "| 硬不过/软不过/未判:", hard_fail, soft_fail, unknown)
    for kind, verdict, desc, detail in rows:
        print("  [%s] %s %s %s" % (verdict, kind, desc, detail))
    if args.out:
        open(args.out, "w", encoding="utf-8", newline="\n").write(report)
        print("报告:", args.out)


if __name__ == "__main__":
    main()
