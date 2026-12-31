# -*- coding: utf-8 -*-
"""清洗调仓记录：规范名称/代码，输出 _oil2/records_clean.csv"""
import re
import pandas as pd

df = pd.read_csv("_oil2/records_all.csv", parse_dates=["date"], dtype={"code": str})
cnt = df.name.value_counts()
CANON = [n for n, c in cnt.items() if c >= 2 and len(n) <= 12 and True]
print("canon count", len(CANON))
# 由干净行给每个规范名定码（众数）
clean = df[df.name.isin(CANON)].dropna(subset=["code"])
codemap = clean.groupby("name")["code"].agg(lambda s: s.mode().iloc[0]).to_dict()


def canon(raw):
    # 规范名作为子串出现时取最长
    hits = [c for c in CANON if c in raw]
    if hits:
        return max(hits, key=len)
    return None


df.loc[df.name == "豆ETF华夏", "name"] = "豆粕ETF华夏"
df.loc[df.name == "豆粮ETF华夏", "name"] = "豆粕ETF华夏"
df["cname"] = df.name.map(canon)
miss = df[df.cname.isna()]
print("unmatched rows", len(miss))
print(miss.name.value_counts().head(20))
df["ccode"] = df.cname.map(codemap)
print("missing code", df.ccode.isna().sum(), df[df.ccode.isna()].cname.unique()[:10])
df["code"] = df.ccode
df["name"] = df.cname
df = df.drop(columns=["cname", "ccode"])

# 去掉明显异常日期行（单条孤立的远早日期，多为页脚文本）
keep = []
for img, g in df.groupby("img"):
    ds = sorted(g.date.unique())
    if len(ds) > 3:
        med = pd.Series(ds).diff().dt.days.median()
        bad = set()
        for i, d in enumerate(ds):
            prev = (d - ds[i - 1]).days if i > 0 else None
            nxt = (ds[i + 1] - d).days if i < len(ds) - 1 else None
            # 孤立点：与前后都相隔很远
            edge = (prev is None and nxt is not None and nxt > 120) or (nxt is None and prev is not None and prev > 120)
            if edge:
                bad.add(d)
        if bad:
            print("drop stray dates", img, [str(b.date()) for b in bad])
            g = g[~g.date.isin(bad)]
    keep.append(g)
df = pd.concat(keep, ignore_index=True)
df = df.sort_values(["img", "date", "code"]).reset_index(drop=True)
df.to_csv("_oil2/records_clean.csv", index=False, encoding="utf-8-sig")
print(len(df), df.groupby("name").size().sort_values(ascending=False).to_string())
