# 回测配置 Schema

## 最小配置（单标的 / 单策略）

```json
{
  "codes": ["sh.600519"],
  "start": "2019-01-01",
  "end": "2026-12-04",
  "adjust": "qfq",
  "capital": 1000000,
  "cost": {
    "commission_rate": 0.00025,
    "slippage_rate": 0.0005,
    "stamp_duty": 0.001
  },
  "rule": {
    "buy": "close > ma20 and ma20 > ma60",
    "sell": "close < ma20",
    "stop_loss": 0.08,
    "max_hold_bars": 60,
    "sizing": "fixed",
    "position_pct": 0.95
  },
  "execution": {
    "signal": "close",
    "fill": "next_open",
    "lot": 100,
    "t_plus_1": true,
    "limit_and_halt": true
  }
}
```

## 批量模式追加字段

```json
{
  "universe": "mainboard",
  "account_mode": "per_stock_independent",
  "parallel": 4,
  "rate_limit_backoff": true,
  "fallback_source": "sina_raw",
  "drop_qfq_outliers": true
}
```

## 关键约束

- `adjust` 必须与文件名后缀一致；批量模式遇 raw 标的单独分组。
- `sizing` 支持 `fixed`（固定比例）与 `atr_risk`（风险预算）；凯利/金字塔因需状态记忆或未来估计，暂不纳入。
- 输出：`trades.csv`（逐笔，可 gzip 归档）、`equity.csv`（资金曲线）、`metrics.json`（绩效）、报告 HTML。
