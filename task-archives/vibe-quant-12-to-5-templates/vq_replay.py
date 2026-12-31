#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把平台披露的调仓记录（成交日期 + 目标标的/权重）转成 VQ 执行器的 schedule，用于「记录重放」对账。"""
import csv
from pathlib import Path

ROOT = Path(__file__).parent


def _read(fn):
    with open(ROOT / fn, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _d(s):
    return s.strip()[:10]


def two_leg(fn, date_key, buy_key, sell_key=None):
    """买卖双腿记录：目标 = {买入代码: 1.0}；无买入腿则空仓"""
    rows = _read(fn)
    rows.sort(key=lambda r: _d(r[date_key]))
    out = []
    for r in rows:
        d = _d(r[date_key])
        b = (r.get(buy_key) or "").strip()
        w = {b: 1.0} if b else {}
        out.append((d, w))
    return out


def rebalance_events():
    rows = _read("rebalance_events_transcribed.csv")
    out = []
    for r in rows:
        d = _d(r["日期"])
        b = (r.get("买入代码") or "").strip()
        out.append((d, {b: 1.0} if b else {}))
    return out


def legs_single(fn, date_key="date", code_key="code", act_key="action", buy="BUY"):
    rows = _read(fn)
    rows.sort(key=lambda r: (_d(r[date_key]), r[code_key]))
    state, out, by_date = {}, [], {}
    for r in rows:
        by_date.setdefault(_d(r[date_key]), []).append(r)
    for d in sorted(by_date):
        for r in by_date[d]:
            c = r[code_key].strip()
            if r[act_key].strip().upper() == buy:
                state[c] = 1.0
            else:
                state.pop(c, None)
        out.append((d, dict(state)))
    return out


def legs_weight(fn, from_key, to_key):
    rows = _read(fn)
    rows.sort(key=lambda r: (_d(r["date"]), r["code"]))
    by_date = {}
    for r in rows:
        by_date.setdefault(_d(r["date"]), []).append(r)
    state, out = {}, []
    started = False
    for d in sorted(by_date):
        for r in by_date[d]:
            v = float(r[to_key]) / 100.0
            if v <= 0:
                state.pop(r["code"].strip(), None)
            else:
                state[r["code"].strip()] = v
        total = sum(state.values())
        if total > 0.5:
            started = True
        if started:
            out.append((d, dict(state)))
    return out


def nasdaq30():
    rows = _read("nasdaq30_timing_legs.csv")
    out = []
    for r in rows:
        d = _d(r["日期"])
        side = r["方向"].strip()
        out.append((d, {"513100": 1.0} if "买" in side else {}))
    out.sort(key=lambda t: t[0])
    return out


def detail_events():
    """行业轮动：调仓明细分段表（77 段，买卖价与数据不复权开盘价 154/154 完全一致）"""
    rows = _read("行业轮动高收益_调仓明细.csv")
    out = []
    for r in rows:
        out.append((_d(r["buy"]), {r["code"].strip(): 1.0}))
    last = rows[-1]
    if last["cash"].strip().lower() == "true":
        out.append((_d(last["sell"]), {}))  # 期末条件之外，卖完后空仓
    return out


def build(name):
    """返回 [(exec_date, weights)]"""
    if name == "rebalance_events_transcribed.csv":
        return rebalance_events()
    if name == "行业轮动高收益_调仓明细.csv":
        return detail_events()
    if name == "timing_events_transcribed.csv":
        return two_leg(name, "日期", "买入代码")
    if name == "nasdaq30_timing_legs.csv":
        return nasdaq30()
    if name == "global_rotation_events.csv":
        return two_leg(name, "日期", "买入代码")
    if name == "strategy5_series1_events.csv":
        return two_leg(name, "日期", "买入代码")
    if name == "strategy5_series2_events.csv":
        return two_leg(name, "日期", "买入代码")
    if name == "strategy6_events.csv":
        return two_leg(name, "date", "buy_code")
    if name == "strategy7_legs.csv":
        return legs_single(name)
    if name == "strategy8_legs.csv":
        return legs_weight(name, "from_wt", "to_wt")
    if name == "strategy9_legs.csv":
        return legs_weight(name, "w_before", "w_after")
    if name == "strategy10_events.csv":
        return two_leg(name, "date", "buy_code")
    raise KeyError(name)
