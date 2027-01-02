# -*- coding: utf-8 -*-
"""可成交性审计（确定性，无随机路径噪声）：基准口径下每一笔「次日开盘买」是否真的买得到（开盘即涨停），
以及被封住的交易事后是赚是亏——用来判断「剔除买不到的信号」会让规则变好还是变差。"""
import numpy as np, pandas as pd
from common import OUT
from panel import Panel

p = Panel("stock")
bb = p.block_buy.stack()            # MultiIndex (date, code) -> bool
bs = p.block_sell.stack()
te = pd.read_csv(f"{OUT}/trades_entry_ex.csv", parse_dates=["entry_date"])
te["code"] = te["code"].astype(str).str.zfill(6)
te["买不到"] = bb.reindex(pd.MultiIndex.from_arrays([te["entry_date"], te["code"]])).to_numpy(dtype=bool)
te["卖不出"] = bs.reindex(pd.MultiIndex.from_arrays([te["exit_date"], te["code"]])).to_numpy(dtype=bool)

rows = []
for code, g in te.groupby("规则"):
    nb = g["买不到"].sum()
    rows.append({"编号": code, "笔数": len(g), "买不到笔数": int(nb), "买不到占比": nb / len(g),
                 "买不到交易均笔": g.loc[g["买不到"], "ret"].mean() if nb else np.nan,
                 "其余交易均笔": g.loc[~g["买不到"], "ret"].mean(),
                 "全部交易均笔": g["ret"].mean(),
                 "剔除后均笔变化": (g.loc[~g["买不到"], "ret"].mean() - g["ret"].mean()) if nb else 0.0,
                 "卖不出笔数": int(g["卖不出"].sum())})
au = pd.DataFrame(rows)
au.to_csv(f"{OUT}/tradable_audit_entry.csv", index=False, encoding="utf-8-sig")
pd.set_option("display.width", 240); pd.set_option("display.max_rows", 100)
print(au.assign(**{"买不到占比": lambda d: (d["买不到占比"] * 100).round(2),
                   "买不到交易均笔": lambda d: (d["买不到交易均笔"] * 100).round(2),
                   "其余交易均笔": lambda d: (d["其余交易均笔"] * 100).round(2),
                   "全部交易均笔": lambda d: (d["全部交易均笔"] * 100).round(2),
                   "剔除后均笔变化": lambda d: (d["剔除后均笔变化"] * 100).round(3)}).round(2).to_string(index=False))
print("\n全样本：%d 笔中买不到 %d 笔（%.2f%%），卖不出 %d 笔（%.2f%%）" %
      (len(te), te["买不到"].sum(), te["买不到"].mean() * 100, te["卖不出"].sum(), te["卖不出"].mean() * 100))
