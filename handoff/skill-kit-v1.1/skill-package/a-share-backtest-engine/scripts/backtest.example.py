#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""最小可运行示例：演示统一口径的配置驱动回测骨架。
真实引擎见项目 a_share_bt/（engine.py / strategy.py / indicators.py）。
本脚本仅示意配置如何驱动撮合，不含完整撮合逻辑。"""
import json, os, sys

DEFAULT = {
    "codes": ["sh.600519"], "start": "2019-01-01", "end": "2026-12-04",
    "adjust": "qfq", "capital": 1000000,
    "cost": {"commission_rate": 0.00025, "slippage_rate": 0.0005, "stamp_duty": 0.001},
    "execution": {"signal": "close", "fill": "next_open", "lot": 100,
                  "t_plus_1": True, "limit_and_halt": True},
}

def load_config(path=None):
    cfg = dict(DEFAULT)
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg

def preflight(cfg):
    """交付前口径自检：复权一致、成本为正、区间有效。"""
    assert cfg["adjust"] in ("qfq", "raw", "hfq"), "无效复权口径"
    assert cfg["start"] < cfg["end"], "区间无效"
    assert 0 <= cfg["cost"]["commission_rate"] < 0.01, "佣金率异常"
    return True

def main():
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else None)
    preflight(cfg)
    print("[backtest-engine] 配置已校验，标的数 =", len(cfg["codes"]))
    print("[backtest-engine] 请将完整回测交由 a_share_bt 引擎执行；")
    print("[backtest-engine] 交付前对照 _shared/pitfalls.md 逐条自检。")

if __name__ == "__main__":
    main()
