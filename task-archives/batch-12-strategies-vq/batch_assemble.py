# -*- coding: utf-8 -*-
"""合并记录：img→策略 映射、去重叠、价格核对（对当日开盘价）"""
import re
import pandas as pd
import numpy as np
from pathlib import Path

ROOT = Path(".")
GROUP = {
    "OIL": ["h01", "h02", "h03"],
    "B01": ["h05"], "B02": ["h07", "h08", "h09"], "B03": ["h11", "h12", "h13"],
    "B04": ["h15", "h16"], "B05": ["h19", "h20"], "B06": ["h23", "h24"],
    "B07": ["h27", "h28"], "B08": ["h31", "h32", "h33", "h34", "h35"],
    "B09": ["h56"], "B10": ["h40", "h41"], "B11": ["h44", "h45"], "B12": ["h48", "h49"],
    "B13": ["h51", "h52", "h53"], "B14": ["h55"],
}
IMG2SID = {img: sid for sid, imgs in GROUP.items() for img in imgs}

df = pd.read_csv("_oil2/records_clean.csv", parse_dates=["date"], dtype={"code": str})
import pandas as pd
df["code"] = df["code"].astype(str).str.split(".").str[0].str.zfill(6)
df["sid"] = df.img.map(IMG2SID)
df = df.dropna(subset=["sid"])
# 同策略内按日期去重（边界图重叠），保留先出现的
df["seq"] = df.img.map({im: i for s in GROUP.values() for i, im in enumerate(s)})
df = df.sort_values(["sid", "date", "code", "seq"]).drop_duplicates(["sid", "date", "code"], keep="first")
df = df.drop(columns=["seq"]).sort_values(["sid", "date", "code"]).reset_index(drop=True)


def open_map(code):
    p = ROOT / "vq_data" / f"{code}.csv"
    if not p.exists():
        return None
    d = pd.read_csv(p, parse_dates=["date"])
    return d.set_index("date")["open"].to_dict()


bad = []
for i, r in df.iterrows():
    om = Cache.get(r.code) if (Cache := globals().setdefault("_C", {})) is not None else None
    if om is None:
        om = open_map(r.code); _C[r.code] = om
    if om is None:
        bad.append((i, r.sid, str(r.date.date()), r.code, r.price, "NO_DATA")); continue
    # 当日或下一个交易日
    idx = [d for d in om if d >= r.date][:1]
    if not idx:
        bad.append((i, r.sid, str(r.date.date()), r.code, r.price, "NO_BAR")); continue
    o = om[idx[0]]
    if r.price is None or np.isnan(r.price) or not (0.9 * o <= r.price <= 1.1 * o):
        bad.append((i, r.sid, str(r.date.date()), r.code, r.price, f"open={o}"))

# 买入腿被 OCR 读成 "0.00% -> 0.00%"（多为重影粘连）→ 用原文箭头右侧第一个非零百分数恢复
fixed00 = []
_zz = df[(df.wf.fillna(-1) == 0) & (df.wt.fillna(-1) == 0)]
for i, r in _zz.iterrows():
    m = re.search(r"->\s*(\d+(?:\.\d+)?)\s*%", str(r.raw))
    if m:
        v = float(m.group(1))
        if 0 < v <= 100:
            df.at[i, "wt"] = v
            fixed00.append((r.sid, str(r.date.date()), r.name, v))
print("fixed_zero0", len(fixed00), fixed00)

# 少量 OCR 把 "100.00% -> 0.00%" 读成 "100.00% -> 100.00%"（与同日的买入腿矛盾）→ 纠正为卖出
fixed_w = []
for (sid, dt), g in df.groupby(["sid", "date"]):
    if g.wt.sum() > 100.3 or g.wf.sum() > 100.3:
        for i, r in g.iterrows():
            if r.wf == r.wt and r.wf > 0 and len(g) >= 2:
                df.at[i, "wt"] = 0.0
                fixed_w.append((sid, str(dt.date()), r.name))
print("weight_glitch_fixed", len(fixed_w), fixed_w[:12])
df["flag"] = "ok"
df["open_ref"] = np.nan
for i, sid, dt, code, price, why in bad:
    df.at[i, "flag"] = why
# 参考开盘价（含修复）
for i, r in df.iterrows():
    if r.flag == "ok":
        continue
    om = _C.get(r.code) or open_map(r.code)
    _C[r.code] = om
    if not om:
        continue
    if r.flag == "NO_BAR":
        # 数据末端缺 bar：用平台成交价视作参考，不做修复
        df.at[i, "open_ref"] = r.price
        continue
    idx = [d for d in om if d >= r.date][:1]
    if not idx:
        continue
    o = om[idx[0]]
    df.at[i, "open_ref"] = o
    p = r.price
    if p is None or np.isnan(p) or p == 1.0:
        df.at[i, "price"] = o; df.at[i, "flag"] = "fixed_to_open"
    elif 7 <= p / o <= 11:
        p2 = p / 10
        if abs(p2 / o - 1) < 0.02:
            df.at[i, "price"] = round(p2, 4); df.at[i, "flag"] = "fixed_div10"
        else:
            df.at[i, "price"] = o; df.at[i, "flag"] = "fixed_to_open"
    elif p / o > 1e4:
        df.at[i, "price"] = round(p / 1e6, 4); df.at[i, "flag"] = "fixed_div1e6"
    else:
        df.at[i, "price"] = o; df.at[i, "flag"] = "manual_open"
        print("MANUAL", r.sid, str(r.date.date()), r.code, p, "->", o)
df.to_csv("_oil2/records_assembled.csv", index=False, encoding="utf-8-sig")
print("legs", len(df), "bad", len(bad), "flags", df.flag.value_counts().to_dict())
print(pd.Series([b[5].split("=")[0] for b in bad]).value_counts().to_dict())
print(df[df.flag != "ok"][["sid", "date", "name", "code", "price", "flag"]].head(40).to_string())
print(df.groupby("sid").agg(dates=("date", "nunique"), legs=("date", "size"), d0=("date", "min"), d1=("date", "max")).to_string())
