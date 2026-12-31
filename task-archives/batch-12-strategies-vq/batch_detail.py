# -*- coding: utf-8 -*-
"""解析策略详情页 OCR → _oil2/details.json"""
import json, glob, re
from pathlib import Path

OUT = Path("_oil2")


def rows(items, tol=34):
    items = sorted(items, key=lambda z: (z["ymid"], z["x"]))
    res = []
    for it in items:
        if res and abs(it["ymid"] - res[-1]["y"]) <= tol:
            res[-1]["items"].append(it)
            res[-1]["y"] = sum(x["ymid"] for x in res[-1]["items"]) / len(res[-1]["items"])
        else:
            res.append({"y": it["ymid"], "items": [it]})
    for r in res:
        r["items"].sort(key=lambda z: z["x"])
        r["txt"] = [it["txt"].strip() for it in r["items"]]
    return res


def clean(s):
    return re.sub(r"[个↓↑\s]", "", s)


details = {}
for fp in sorted(glob.glob("_oil2/ocr_d*.json")):
    tag = Path(fp).stem.replace("ocr_", "")
    rr = rows(json.load(open(fp, encoding="utf-8")))
    flat = [" ".join(r["txt"]) for r in rr]
    d = dict(tag=tag)

    def after_label(lbl, idx=0):
        for r in rr:
            if r["txt"] and r["txt"][0] == lbl:
                vals = [t for t in r["txt"][1:] if t]
                if vals:
                    return vals[idx]
        return None

    d["name"] = after_label("策略名称")
    d["author"] = after_label("策略作者")
    d["model"] = after_label("策略模型")
    d["pub"] = after_label("发布日期")
    for lab, key in [("年化收益", "ann"), ("最大回撤", "mdd"), ("夏普比率", "sharpe")]:
        for r in rr:
            if r["txt"] and r["txt"][0] == lab:
                d[key] = r["txt"][1:]
    # 区间
    m = re.search(r"(20\d\d-\d\d-\d\d)\s*至\s*(20\d\d-\d\d-\d\d)", " ".join(flat))
    d["period"] = list(m.groups()) if m else None
    # 产品数量/调仓频率/资金容量
    txt = " ".join(flat)
    for key, pat in [("nprod", r"(\d+)只"), ("freq", r"(\d+)次/年"), ("cap", r"(<[^ ]+|>\d+[亿万])")]:
        m = re.search(pat, txt)
        d[key] = m.group(1) if m else None
    # 产品列表（收益风险分解段）：名称行 + 下一行代码
    prods = []
    try:
        i0 = next(i for i, r in enumerate(rr) if "收益风险分解" in " ".join(r["txt"]))
    except StopIteration:
        i0 = 0
    for i in range(i0, len(rr)):
        r = rr[i]
        if len(r["txt"]) >= 2 and re.search(r"[\u4e00-\u9fa5]", r["txt"][0]):
            for t in r["txt"][1:]:
                if re.match(r"^\d{6}$", t):
                    prods.append({"code": t, "name": r["txt"][0]})
    d["products"] = prods
    details[tag] = d
    print(tag, d["name"], d["author"], d["model"], d["pub"], d.get("ann"), d.get("mdd"), d.get("sharpe"),
          d["period"], d["nprod"], d["freq"], d["cap"], "prods", [(p["code"], p["name"]) for p in prods])

json.dump(details, open(OUT / "details.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
