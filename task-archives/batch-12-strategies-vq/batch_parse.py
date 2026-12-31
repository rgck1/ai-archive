# -*- coding: utf-8 -*-
"""把 _oil2/ocr_h*.json 解析成统一调仓记录表 _oil2/records_all.csv（通用版）"""
import json, re, glob
from pathlib import Path
import pandas as pd

OUT = Path("_oil2")
DATE = re.compile(r"^20\d{2}-\d{2}-\d{2}$")
CODE = re.compile(r"^\d{6}$")
ARROW = re.compile(r"->|=>|→|~>|-\s*>")
PCT = re.compile(r"\d+(?:\.\d+)?\s*%")


def dedupe(items):
    seen, out = set(), []
    for it in items:
        key = (it["txt"].strip(), round(it["ymid"] / 25))
        if key in seen: continue
        seen.add(key); out.append(it)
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
    for b in res:
        b["items"].sort(key=lambda z: z["x"])
    return res


def parse_weights(text):
    toks = re.findall(r"[^%]*%", text)
    if toks:
        text = " ".join(toks)
    t = text.replace("%", " ")
    m = ARROW.search(t)
    if m:
        left, right = t[:m.start()], t[m.end():]
        ln = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", left) if 0 <= float(x) <= 100.001]
        rn = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", right) if 0 <= float(x) <= 100.001]
        if ln and rn:
            return ln[-1], rn[-1]
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)]
    if len(nums) < 2: return None, None
    wf, wt = nums[0], nums[1]
    for _ in range(2):
        if wt > 100.001:
            s = str(wt)
            if len(s) > 1 and float(s[1:]) <= 100.001: wt = float(s[1:])
        if wf > 100.001:
            s = str(wf)
            if len(s) > 1 and float(s[1:]) <= 100.001: wf = float(s[1:])
    return wf, wt


def parse_price(text):
    t = text.replace("成交价：", " ").replace("成交价:", " ").replace("成交价", " ")
    m = re.findall(r"\d+\.\d+", t)
    return float(m[0]) if m else None


rows = []
for fp in sorted(glob.glob("_oil2/ocr_h*.json")):
    tag = Path(fp).stem.replace("ocr_", "")
    items = json.load(open(fp, encoding="utf-8"))
    cur_date = None
    rec = None
    dates_seen = []
    for b in bands(dedupe(items)):
        left = " ".join(x["txt"].strip() for x in b["items"] if x["x"] < 600).strip()
        rr = [x for x in b["items"] if x["x"] >= 600]
        right_all = "".join(x["txt"].strip() for x in sorted(rr, key=lambda z: z["x"]))
        rkeep = [x for x in rr if ("%" in x["txt"] or "->" in x["txt"])]
        right = "".join(x["txt"].strip() for x in sorted(rkeep, key=lambda z: z["x"])) if rkeep else right_all
        lt = left.split()
        # 日期行（可能一行两个日期）
        dtoks = [t for t in lt if DATE.match(t)]
        if dtoks:
            if len(dtoks) >= 2:
                a = dtoks[0]; b = dtoks[1]
                gap = abs((pd.Timestamp(b) - pd.Timestamp(a)).days)
                cur_date = b if gap <= 7 else a
            else:
                cur_date = dtoks[0]
            dates_seen.append(cur_date)
            continue
        # 代码+价格行
        if lt and CODE.match(lt[0]):
            if rec is not None:
                rec["code"] = lt[0]
                rec["price"] = parse_price(right_all if right_all else " ".join(lt[1:]))
                rows.append(rec); rec = None
            continue
        # 权重续行（只有右列百分比/箭头）
        if (ARROW.search(right) or PCT.search(right)) and not re.search(r"[\u4e00-\u9fa5]", left) and rec is not None:
            rec["raw"] += right
            if rec.get("wf") is None:
                wf, wt = parse_weights(rec["raw"])
                rec["wf"], rec["wt"] = wf, wt
            continue
        # 名称行
        if re.search(r"[\u4e00-\u9fa5A-Za-z]", left) and (ARROW.search(right) or PCT.search(right)):
            if rec is not None: rows.append(rec)
            name = re.sub(r"\s+", "", left)
            wf, wt = parse_weights(right)
            rec = dict(img=tag, date=cur_date, name=name, code=None, wf=wf, wt=wt,
                       raw=right, y=round(b["y"]), price=None)
            continue

df = pd.DataFrame(rows)
df["date"] = pd.to_datetime(df["date"], errors="coerce")
df = df.dropna(subset=["date", "wf", "wt"])
df = df.sort_values(["date", "img"]).reset_index(drop=True)
df.to_csv(OUT / "records_all.csv", index=False, encoding="utf-8-sig")
print("rows", len(df))
print(df.groupby("img").agg(n=("date", "size"), dates=("date", "nunique"), dmin=("date", "min"), dmax=("date", "max")))
print("na code", df.code.isna().sum(), "na price", df.price.isna().sum())
print(df[df.code.isna()].name.value_counts().head(20))
