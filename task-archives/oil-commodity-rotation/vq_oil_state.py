# -*- coding: utf-8 -*-
"""原油商品轮动：从调仓记录重建持仓/目标权重，并对比动量假设"""
import pandas as pd

RISK = ["501018", "160416", "161129", "162411", "160216"]
CASH = "511880"


def load_all():
    df = pd.read_csv("原油商品轮动_调仓记录.csv", parse_dates=["date"], dtype={"code": str})
    px = {}
    for c in RISK + [CASH]:
        d = pd.read_csv(f"vq_data/{c}.csv", parse_dates=["date"]).set_index("date")
        px[c] = d
    return df, px


def states(df):
    state, out = {}, []
    for dt, g in df.groupby("date"):
        for r in g.itertuples():
            assert r.code in RISK + [CASH], r
            state[r.code] = float(r.wt)
        out.append(dict(date=dt, legs={k: v for k, v in state.items() if v > 0.01}))
    return pd.DataFrame(out)


if __name__ == "__main__":
    df, px = load_all()
    st = states(df)
    adj = pd.DataFrame({c: px[c]["adj_close"] for c in RISK})
    rows = []
    for r in st.itertuples():
        dt = r.date
        idx = adj.index[adj.index < dt]
        if len(idx) < 260:
            continue
        d0 = idx[-1]
        risk = {k: v for k, v in r.legs.items() if k != CASH}
        n = len(risk)
        w = list(risk.values())[0] if n else 0
        row = dict(date=str(dt.date()), n=n, cash=round(r.legs.get(CASH, 0), 1),
                   w=round(w, 1), implied=int(round(100 / w)) if w else 0,
                   held=" ".join(sorted(k[-3:] for k in risk)))
        for W in [10, 20, 60, 120]:
            m = adj.loc[d0] / adj.shift(W).loc[d0] - 1
            row[f"pos{W}"] = int((m > 0).sum())
            top = m.sort_values(ascending=False).index.tolist()
            row[f"top{W}"] = "".join("1" if c in risk else "0" for c in top)
            row[f"heldm{W}"] = " ".join(f"{m[c]*100:.0f}" for c in risk)
        rows.append(row)
    o = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    print(o.head(40).to_string())
    print(o["implied"].value_counts().sort_index())
    for W in [10, 20, 60, 120]:
        same = (o["implied"] == o[f"pos{W}"]).mean()
        print(f"W{W}: implied==pos rate {same:.2f}")
    o.to_csv("_oil_state.csv", index=False, encoding="utf-8-sig")
