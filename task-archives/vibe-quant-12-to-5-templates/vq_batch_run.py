#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次批量重跑：12 个策略 → 5 个模板 → VQ 执行口径；并做「平台 vs 模板 vs 记录重放」三方对账。"""
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

import vq_core
import vq_replay
import vq_templates as T

OUT = Path(__file__).parent


def prev_session(cal, d):
    prev = [x for x in cal if x < d]
    return prev[-1] if prev else None


def next_session(cal, d):
    nxt = [x for x in cal if x >= d]
    return nxt[0] if nxt else None


def run_template(spec):
    eng = T.SpecEngine(spec)
    sch = eng.build()
    codes = set(spec["pool"]) | {T.BENCH}
    for _, _, w in sch:
        codes |= set(w)
    res = vq_core.run_schedule(sorted(codes), sch, start=spec["start"], end=spec["end"])
    return res, sch, sorted(codes)


def run_replay(spec, record_file):
    targets = vq_replay.build(record_file)
    codes = set(spec["pool"])
    for _, w in targets:
        codes |= set(w)
    cal = vq_core.calendar(sorted(codes))
    sch = []
    for ex, w in targets:
        d = date.fromisoformat(ex)
        ex_d = next_session(cal, d)
        if ex_d is None:
            continue
        sig = prev_session(cal, ex_d)
        if sig is None:
            continue
        sch.append((sig, ex_d, w))
    start = str(min(s for s, _, _ in sch))
    end = str(max(e for _, e, _ in sch))
    res = vq_core.run_schedule(sorted(codes), sch, start=start, end=end)
    return res, sch, start, end


def rhythm(res):
    """(调仓次数/年, 平均持有交易日) —— FIFO 口径"""
    s = res["summary"]
    d0 = date.fromisoformat(s["start"])
    d1 = date.fromisoformat(s["end"])
    yrs = max((d1 - d0).days / 365.25, 1e-9)
    sw = s["rebalances"] / yrs
    lots, total_shares, total_days = {}, 0.0, 0.0
    for t in res["trades"]:
        code = t["code"]
        if t["side"] == "buy":
            lots.setdefault(code, []).append([t["date"], t["shares"]])
        else:
            remain = t["shares"]
            while remain > 0 and lots.get(code):
                lot = lots[code][0]
                take = min(remain, lot[1])
                total_shares += take
                total_days += take * (t["date"] - lot[0]).days
                lot[1] -= take
                remain -= take
                if lot[1] <= 0:
                    lots[code].pop(0)
    return sw, (total_days / total_shares if total_shares else 0.0)


IDEAL = dict(commission=0.0, min_fee=0.0, slippage=0.0, band=None, lot_step=1, volume_cap=False)


def apply_calibration(spec, calib):
    sp = __import__("copy").deepcopy(spec)
    over = calib.get(spec["id"], {}).get("override", {})
    for k, v in over.items():
        if k == "freq":
            sp["freq"] = v
        else:
            sp["params"][k] = v
    return sp, over


def main():
    calib = json.loads((OUT / "vq_calibrated.json").read_text(encoding="utf-8")) if (OUT / "vq_calibrated.json").exists() else {}
    tpl_rows, rec_rows, unf_rows, trade_rows = [], [], [], []
    navs, rnavs = {}, {}
    params_dump = []

    for spec0 in T.SPECS:
        spec, over = apply_calibration(spec0, calib)
        res, sch, codes = run_template(spec)
        s = res["summary"]
        sw, hold = rhythm(res)
        res_id = vq_core.run_schedule(codes, sch, start=spec["start"], end=spec["end"], **IDEAL)
        s_id = res_id["summary"]
        row = {"策略ID": spec["id"], "策略": spec["name"], "作者": spec["author"], "模板": spec["template"],
               "模板说明": T.TEMPLATES[spec["template"]], "区间": f"{s['start']}~{s['end']}",
               "模板年化": s["annual_return"], "模板累计": s["total_return"], "模板最大回撤": s["max_drawdown"],
               "模板夏普": s["sharpe"], "模板波动": s["volatility"], "年化换手": s["annual_turnover"],
               "平均现金占比": s["average_cash"], "平均持仓只数": s["average_holdings"],
               "模板年化_理想化": s_id["annual_return"], "模板最大回撤_理想化": s_id["max_drawdown"],
               "口径损耗pp": (s_id["annual_return"] - s["annual_return"]) * 100,
               "调仓次数": s["rebalances"], "调仓次数每年": sw, "平均持有交易日": hold,
               "成交笔数": s["trade_count"], "未成交笔数": len(res["unfilled"]),
               "费用": s["fees"], "信号次数": len(sch),
               "校准参数": json.dumps(over, ensure_ascii=False),
               "目标调仓次数每年": calib.get(spec["id"], {}).get("target_sw")}
        # 平台披露
        pf = spec["platform"]
        row.update({"平台年化": pf["annual"], "平台最大回撤": pf["mdd"], "平台夏普": pf["sharpe"],
                    "平台累计": pf["total"], "平台区间": pf["window"], "平台来源": pf["src"]})
        row["年化差(模板-平台)"] = (s["annual_return"] - pf["annual"]) if pf["annual"] is not None else None
        row["回撤差(模板-平台)"] = (s["max_drawdown"] - pf["mdd"]) if pf["mdd"] is not None else None
        tpl_rows.append(row)
        navs[spec["id"] + "_" + spec["name"]] = pd.Series({r["date"]: r["nav"] for r in res["curve"]})

        for u in res["unfilled"]:
            unf_rows.append({"策略ID": spec["id"], "策略": spec["name"], "date": str(u["date"]), "code": u["code"],
                             "side": u["side"], "reason": u["reason"], "message": u["message"],
                             "requested": u["requested_shares"], "filled": u["filled_shares"]})
        for t in res["trades"]:
            trade_rows.append({"策略ID": spec["id"], "策略": spec["name"], "date": str(t["date"]),
                               "signal_date": str(t["signal_date"]), "code": t["code"], "side": t["side"],
                               "shares": t["shares"], "price": t["price"], "amount": t["amount"], "fee": t["fee"]})

        # 记录重放
        rec = {"策略ID": spec["id"], "策略": spec["name"]}
        if spec.get("replay"):
            names = [spec["replay"]]
            if spec["id"] == "S05":
                names.append("strategy5_series2_events.csv")
            reps = {}
            for nm in names:
                rres, rsch, rstart, rend = run_replay(spec, nm)
                rs = rres["summary"]
                rres_id = vq_core.run_schedule(sorted(set(spec["pool"]) | {c for _, ws in vq_replay.build(nm) for c in ws}),
                                               rsch, start=rstart, end=rend, **IDEAL)
                reps[nm] = (rs, rres_id["summary"])
                key = f"{spec['id']}_{nm.split('_')[1] if 'series' in nm else 'replay'}"
                rnavs[key] = pd.Series({r["date"]: r["nav"] for r in rres["curve"]})
                print(f"  replay {spec['id']} {nm}: {rstart}~{rend} cum={rs['total_return']*100:.1f}% "
                      f"ann={rs['annual_return']*100:.1f}% mdd={rs['max_drawdown']*100:.1f}% trades={rs['trade_count']} "
                      f"unfilled={len(rres['unfilled'])}", flush=True)
                for u in rres["unfilled"]:
                    unf_rows.append({"策略ID": spec["id"], "策略": spec["name"] + "(重放)", "date": str(u["date"]),
                                     "code": u["code"], "side": u["side"], "reason": u["reason"],
                                     "message": u["message"], "requested": u["requested_shares"],
                                     "filled": u["filled_shares"]})
            main, main_id = reps[names[0]]
            rec.update({"重放累计": main["total_return"], "重放年化": main["annual_return"],
                        "重放累计_理想化": main_id["total_return"], "重放年化_理想化": main_id["annual_return"],
                        "重放口径损耗pp": (main_id["annual_return"] - main["annual_return"]) * 100,
                        "重放最大回撤": main["max_drawdown"], "重放夏普": main["sharpe"],
                        "重放区间": f"{main['start']}~{main['end']}", "重放成交笔数": main["trade_count"],
                        "重放未成交": len([u for u in unf_rows if u["策略ID"] == spec["id"] and "重放" in u["策略"]]),
                        "重放笔数": len(names)})
            if len(names) > 1:
                s2, s2_id = reps[names[1]]
                rec.update({"序列2累计": s2["total_return"], "序列2年化": s2["annual_return"],
                            "序列2累计_理想化": s2_id["total_return"], "序列2年化_理想化": s2_id["annual_return"],
                            "序列2最大回撤": s2["max_drawdown"], "序列2区间": f"{s2['start']}~{s2['end']}"})
        rec_rows.append(rec)
        params_dump.append({"id": spec["id"], "name": spec["name"], "template": spec["template"],
                            "template_desc": T.TEMPLATES[spec["template"]],
                            "start": spec["start"], "end": spec["end"], "freq": spec["freq"],
                            "pool": spec["pool"], "params": spec["params"]})
        print(f"{spec['id']} {spec['name'][:14]:14s} {spec['template']} ann={s['annual_return']*100:7.1f}% "
              f"mdd={s['max_drawdown']*100:6.1f}% sh={s['sharpe'] if s['sharpe'] is None else round(s['sharpe'],2)} "
              f"turn={s['annual_turnover']:.1f} unf={len(res['unfilled'])} pf_ann={pf['annual']*100:.1f}%",
              flush=True)

    tpl = pd.DataFrame(tpl_rows)
    tpl.to_csv(OUT / "VQ对账_模板重跑指标.csv", index=False, encoding="utf-8-sig")
    rec = pd.DataFrame(rec_rows)
    rec.to_csv(OUT / "VQ对账_记录重放.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(unf_rows).to_csv(OUT / "VQ对账_未成交明细.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(trade_rows).to_csv(OUT / "VQ对账_交易明细.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(navs).to_csv(OUT / "VQ对账_模板净值.csv", index_label="date", encoding="utf-8-sig")
    pd.DataFrame(rnavs).to_csv(OUT / "VQ对账_重放净值.csv", index_label="date", encoding="utf-8-sig")
    with open(OUT / "VQ对账_参数配置.json", "w", encoding="utf-8") as f:
        json.dump({"templates": T.TEMPLATES, "strategies": params_dump}, f, ensure_ascii=False, indent=1)
    print("done")


if __name__ == "__main__":
    main()
