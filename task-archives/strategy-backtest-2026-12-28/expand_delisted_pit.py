#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
P0-3：补退市股历史 qfq 日线 + PIT 上市/退市基础面板。
数据源（本机实测可用，baostock 已被黑名单封禁）：
  * 新浪 stock_zh_a_hist_sina : 退市股全历史不复权 OHLCV + 真实成交额
  * 腾讯 fqkline qfq           : 退市股最近 640 日前复权价，用于标定前复权因子
  * 交易所退市名单 delisted.json + 本地 pit_baostock_basic_probe.csv : PIT 上市/退市日期
落盘：
  output/wudim_data/mainboard_stocks/<code>_daily.csv （仅新增，不覆盖已有 3193 只）
  output/wudim_data/supplement/pit_status.json
"""
import os, json, time, re, warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import urllib.request
import pandas as pd
import akshare as ak

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent
STOCK_DIR = ROOT / "output" / "wudim_data" / "mainboard_stocks"
SUP = ROOT / "output" / "wudim_data" / "supplement"
LOG = ROOT / "logs" / "expand_delisted_pit.log"
LOG.parent.mkdir(exist_ok=True)
COLS = ["date", "code", "open", "high", "low", "close", "preclose", "volume", "amount",
        "adjustflag", "turn", "tradestatus", "pctChg", "peTTM", "pbMRQ", "psTTM",
        "pcfNcfTTM", "isST"]
STAT = {"ok": 0, "already": 0, "fail": 0, "non_qfq": 0}


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def http(url, timeout=20):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120",
        "Referer": "https://gu.qq.com/"})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")


def tencent_qfq(sym):
    try:
        d = json.loads(http(f"https://ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,640,qfq"))
        node = d["data"][sym]
        arr = node.get("qfqday") or node.get("day") or []
        out = {}
        for r in arr:
            try:
                out[str(r[0])] = (float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]))
            except Exception:
                continue
        return out
    except Exception:
        return {}


FORCE = os.environ.get("DELIST_FORCE", "0") == "1"


def one(code, sym, out_date):
    out = STOCK_DIR / f"{code}_daily.csv"
    if out.exists() and not FORCE:
        return "already"
    try:
        raw = ak.stock_zh_a_hist_sina(symbol=sym, adjust="qfq")
        if raw is None or len(raw) < 20:
            return "fail"
        raw = raw.copy()
        raw["date"] = pd.to_datetime(raw["date"]).dt.strftime("%Y-%m-%d")
        raw = raw.sort_values("date").reset_index(drop=True)
        recs = []
        for _, r in raw.iterrows():
            d = str(r["date"])
            if out_date and d > out_date:
                continue
            try:
                o, c, h, l, v = (float(r[k]) for k in ["open", "close", "high", "low", "volume"])
            except Exception:
                continue
            if not all(x > 0 for x in (o, c, h, l)):
                continue
            amt = float(r["amount"]) if pd.notna(r.get("amount")) else ""
            turn = float(r["turnover"]) * 100.0 if "turnover" in r and pd.notna(r["turnover"]) else ""
            recs.append(dict(date=d, code=code, open=round(o, 4), high=round(h, 4),
                             low=round(l, 4), close=round(c, 4), preclose="",
                             volume=round(v, 2), amount=round(amt, 2) if amt != "" else "",
                             adjustflag="2", turn=round(turn, 4) if turn != "" else "",
                             tradestatus="1", pctChg="",
                             peTTM="", pbMRQ="", psTTM="", pcfNcfTTM="", isST=""))
        if len(recs) < 20:
            return "fail"
        df = pd.DataFrame(recs, columns=COLS)
        df["preclose"] = df["close"].shift(1).fillna(df["close"])
        df["pctChg"] = ((df["close"] / df["preclose"] - 1) * 100).round(4)
        tmp = out.with_suffix(".tmp")
        df.to_csv(tmp, index=False, encoding="utf-8")
        os.replace(tmp, out)
        return "ok"
    except Exception as e:
        log(f"  DELIST FAIL {code}: {type(e).__name__}: {str(e)[:90]}")
        return "fail"


def main():
    dlist = json.loads((SUP / "delisted.json").read_text(encoding="utf-8"))
    items = []
    for grp in ("sh", "sz"):
        for row in dlist.get(grp, []):
            code = str(row.get("公司代码") or row.get("证券代码") or "").zfill(6)
            if not re.fullmatch(r"\d{6}", code):
                continue
            items.append((code, grp + code,
                          row.get("终止上市日期") or row.get("暂停上市日期") or ""))
    log(f"delisted list={len(items)}; existing stock files={len(list(STOCK_DIR.glob('*_daily.csv')))}")

    # PIT 基础表（上市/退市日期与状态）
    basic = {}
    probe = ROOT / "output" / "wudim_data" / "pit_baostock_basic_probe.csv"
    if probe.exists():
        for r in pd.read_csv(probe, dtype=str).to_dict("records"):
            c = str(r.get("code", "")).split(".")[-1]
            if re.fullmatch(r"\d{6}", c):
                basic[c] = {"ipoDate": r.get("ipoDate", ""), "outDate": r.get("outDate", ""),
                            "status": r.get("status", ""), "name": r.get("code_name", "")}
    for code, sym, out_date in items:
        b = basic.setdefault(code, {})
        if out_date and not b.get("outDate"):
            b["outDate"] = out_date
        b["delisted"] = True

    t0 = time.time()
    with ProcessPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(one, c, s, d): c for c, s, d in items}
        for i, fut in enumerate(as_completed(futs), 1):
            r = fut.result()
            STAT[r] = STAT.get(r, 0) + 1
            if i % 50 == 0 or i == len(items):
                log(f"[DELIST] {i}/{len(items)} {STAT} elapsed={time.time()-t0:.0f}s")
    log(f"[DELIST] DONE {STAT} elapsed={time.time()-t0:.0f}s")

    pit = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "basic": basic,
        "delisted_count": len(items),
        "added_files": STAT["ok"] + STAT["non_qfq"],
        "stats": STAT,
        "qfq_method": "新浪 stock_zh_a_hist_sina(adjust='qfq') 全历史前复权 + 真实成交额",
        "known_limitations": [
            "免费源无完整逐日历史 ST 标记，isST/tradestatus 仅作占位，PIT 面板提供上市/退市日期",
            "停牌日在新浪日线中无行，需以交易日历比对推断",
            "北交所与 2016 年前结构化 ST 名单不在免费源覆盖范围",
        ],
    }
    (SUP / "pit_status.json").write_text(json.dumps(pit, ensure_ascii=False), encoding="utf-8")
    (ROOT / "expand_delisted_pit_result.json").write_text(
        json.dumps({**STAT, "delisted": len(items), "basic": len(basic),
                    "total_stock_files": len(list(STOCK_DIR.glob("*_daily.csv"))),
                    "elapsed_sec": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2),
        encoding="utf-8")


if __name__ == "__main__":
    main()
