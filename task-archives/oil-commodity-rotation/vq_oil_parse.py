#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 OCR 原始结果 (_oil_ocr.json) 解析为调仓记录表 → 原油商品轮动_调仓记录.csv"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
NAME2CODE = {
    "南方原油LOF": "501018", "国泰商品LOF": "160216", "石油基金LOF": "160416",
    "华宝油气LOF": "162411", "原油LOF易方达": "161129", "银华日利ETF": "511880",
}
DATE = re.compile(r"^20\d{2}-\d{2}-\d{2}$")
CODE = re.compile(r"^\d{6}$")


def dedupe(items):
    seen, out = set(), []
    for it in items:
        key = (it["txt"].strip(), round(it["ymid"] / 25))
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def bands(items):
    items = sorted(items, key=lambda z: (z["ymid"], z["x"]))
    res = []
    for it in items:
        if res and abs(it["ymid"] - res[-1]["y"]) <= 26:
            res[-1]["items"].append(it)
            res[-1]["y"] = sum(x["ymid"] for x in res[-1]["items"]) / len(res[-1]["items"])
        else:
            res.append({"y": it["ymid"], "items": [it]})
    return res


def parse_weights(text):
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]
    if len(nums) < 2:
        return None, None
    wf, wt = nums[0], nums[1]
    if wt > 100.001:  # OCR 把 49.48 识别成 249.48（前一位粘进来）
        s = str(wt)
        if len(s) > 1 and float(s[1:]) <= 100.001:
            wt = float(s[1:])
    return wf, wt


def parse_price(text):
    m = re.findall(r"\d+\.\d+", text)
    return float(m[0]) if m else None


raw = json.loads((ROOT / "_oil_ocr.json").read_text(encoding="utf-8"))
rows = []
for tag in ["r2", "r3", "r1"]:
    cur_date, rec = None, None
    for b in bands(dedupe(raw[tag])):
        left = " ".join(x["txt"].strip() for x in b["items"] if x["x"] < 460).strip()
        rt = [x["txt"].strip() for x in b["items"] if x["x"] >= 440]
        rtxt = "".join(rt)
        if DATE.match(left):
            if rec:
                rows.append(rec); rec = None
            cur_date = left
            continue
        if CODE.match(left) or left in ("",):
            if rec is not None and CODE.match(left):
                rec["code"] = left
                rec["price"] = parse_price(rtxt.replace("成交价：", "").replace("成交价:", ""))
                rows.append(rec); rec = None
            continue
        if "->" in rtxt or "=>" in rtxt:
            if rec:
                rows.append(rec)
            wf, wt = parse_weights(rtxt)
            name = left.split()[0]
            rec = dict(img=tag, date=cur_date, name=name, code=NAME2CODE.get(name),
                       wf=wf, wt=wt, raw=rtxt, y=round(b["y"]))
            continue

df = pd.DataFrame(rows)
# 代码缺失用名称映射兜底
df["code"] = df["code"].fillna(df["name"].map(NAME2CODE))
df["name"] = df["code"].map({v: k for k, v in NAME2CODE.items()}).fillna(df["name"])
df["date"] = pd.to_datetime(df["date"])
df = df.sort_values(["date", "code"]).reset_index(drop=True)

# 价格校验：与当日/次日开盘价对比
err = []
for i, r in df.iterrows():
    f = ROOT / "vq_data" / f"{r.code}.csv"
    if not f.exists():
        err.append((r.date.date(), r.code, r.price, "NO_DATA")); continue
    d = pd.read_csv(f, parse_dates=["date"])
    win = d[(d.date >= r.date) & (d.date <= r.date + pd.Timedelta(days=6))]
    if len(win) == 0:
        err.append((r.date.date(), r.code, r.price, "NO_BAR")); continue
    lo, hi = float(win.low.min()), float(win.high.max())
    if r.price is None or not (lo * 0.90 <= r.price <= hi * 1.10):
        err.append((r.date.date(), r.code, r.price, f"OUT_OF_RANGE[{lo:.3f},{hi:.3f}]"))

df.to_csv(ROOT / "原油商品轮动_调仓记录.csv", index=False, encoding="utf-8-sig")
print("rows", len(df), "dates", df.date.nunique(), df.date.min().date(), df.date.max().date())
print("na:", df.isna().sum().to_dict())
print("price_errors", len(err))
for e in err:
    print("  ", e)
