# -*- coding: utf-8 -*-
"""
补充「估值/市值/财务/跨品种」数据集 —— 覆盖原本不可复现策略的数据缺口

来源（均已实测可用）：
  * stock_value_em  : 单只股票完整历史估值序列（2018 起至今，0.3s/只）
                       含 总市值 / 流通市值 / 总股本 / PE(TTM) / PE(静) / 市净率 / PEG值 / 市销率
                       → 解决「小市值」「低价小市值」「PB-ROE」「PEG」四条策略的数据缺口
  * stock_financial_analysis_indicator (新浪) : 季度财务指标（ROE/净利增速/毛利��/每股净资产）
                       → 解决「PB-ROE」「PEG」所需的历史 ROE 与增长率
  * bond_cb_realtime_sina : 可转债实时快照（319 只，含成交价/结算价）
  * 腾讯 fqkline : 可转债日线、港股日线
  * 交易所接口 : 退市股名单、融券标的与融券余量快照
  * 腾讯 hkfqkline : AH 溢价所需港股价格

落盘：output/wudim_data/supplement/
"""
import os
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
SUP = os.path.join(ROOT, "output", "wudim_data", "supplement")
LOG = os.path.join(ROOT, "logs", "supplement_download.log")
os.makedirs(SUP, exist_ok=True)
os.makedirs(os.path.join(SUP, "cb_daily"), exist_ok=True)
os.makedirs(os.path.join(SUP, "valuation_daily"), exist_ok=True)
os.makedirs(os.path.join(SUP, "hk_daily"), exist_ok=True)


def log(m):
    line = f"[{time.strftime('%H:%M:%S')}] {m}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def http(url, referer="https://gu.qq.com/", timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120",
        "Referer": referer})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")


# --------------------------------------------------------------------------- #
# 1. 历史估值序列（总市值/PE/PB/PEG）—— 全市场主板
# --------------------------------------------------------------------------- #
def fetch_value_series(code):
    import akshare as ak
    try:
        df = ak.stock_value_em(symbol=code)
        if df is None or len(df) == 0:
            return None
        df = df.copy()
        df["数据日期"] = df["数据日期"].astype(str)
        cols = [c for c in ["数据日期", "当日收盘价", "总市值", "流通市值", "总股本",
                            "PE(TTM)", "PE(静)", "市净率", "PEG值", "市现率", "市销率"]
                if c in df.columns]
        df = df[cols].sort_values("数据日期")
        return df.to_dict(orient="records")
    except Exception as e:
        log(f"  value {code} ERR {type(e).__name__}: {e}")
        return None


# --------------------------------------------------------------------------- #
# 2. 季度财务指标（ROE 等）
# --------------------------------------------------------------------------- #
def fetch_financial(code):
    import akshare as ak
    try:
        df = ak.stock_financial_analysis_indicator(symbol=code, start_year="2021")
        if df is None or len(df) == 0:
            return None
        df = df.copy()
        want = ["日期", "净资产收益率(%)", "加权净资产收益率(%)", "净利润增长率(%)",
                "主营业务收入增长率(%)", "净资产增长率(%)", "销售毛利率(%)",
                "每股净资产_调整前(元)", "摊薄每股收益(元)", "市盈率(TTM)", "市净率"]
        want = [c for c in want if c in df.columns]
        df["日期"] = df["日期"].astype(str)
        df = df.sort_values("日期")
        return df[want].to_dict(orient="records")
    except Exception as e:
        log(f"  fin {code} ERR {type(e).__name__}: {e}")
        return None


# --------------------------------------------------------------------------- #
# 3. 可转债
# --------------------------------------------------------------------------- #
def fetch_cb_snapshot():
    import akshare as ak
    try:
        df = ak.bond_cb_realtime_sina()
        keep = [c for c in ["symbol", "name", "trade", "changepercent", "open", "high",
                            "low", "volume", "amount", "code", "settlement"] if c in df.columns]
        df = df[keep]
        df = df[df["trade"] > 0]
        return df.to_dict(orient="records")
    except Exception as e:
        log(f"  cb snap ERR {type(e).__name__}: {e}")
        return []


def fetch_cb_daily(code):
    sym = ("sh" if code[0] in "13" else "sz") + code
    url = f"https://ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,320,qfq"
    try:
        d = json.loads(http(url))
        node = d["data"][sym]
        arr = node.get("qfqday") or node.get("day")
        if not arr:
            return []
        return [{"date": r[0], "open": r[1], "close": r[2], "high": r[3],
                 "low": r[4], "volume": r[5]} for r in arr]
    except Exception as e:
        log(f"  cb daily {code} ERR {type(e).__name__}: {e}")
        return []


# --------------------------------------------------------------------------- #
# 4. 港股日线（AH 溢价）
# --------------------------------------------------------------------------- #
HK = {
    "00700": "腾讯控股", "00939": "建设银行", "00941": "中国移动", "01299": "友邦保险",
    "02318": "中国平安", "02628": "中国人寿", "00386": "中国石油化工", "00883": "中国海洋石油",
    "01088": "中国神华", "01398": "工商银行", "01810": "小米集团", "02020": "安踏体育",
    "02331": "李宁", "09618": "京东集团", "09988": "阿里巴巴", "03690": "美团",
    "00981": "中芯国际", "01211": "比亚迪股份", "02382": "舜宇光学科技", "00267": "中信股份",
    "02269": "药明生物", "06862": "海底捞", "06060": "众安在线", "06690": "海尔智家",
    "01024": "快手", "09961": "携程", "02171": "科济药业", "06098": " country's",
}


def fetch_hk(code):
    sym = "hk" + code
    url = f"https://ifzq.gtimg.cn/appstock/app/hkfqkline/get?param={sym},day,,,640,qfq"
    try:
        d = json.loads(http(url))
        node = d["data"][sym]
        arr = node.get("qfqday") or node.get("day")
        if not arr:
            return []
        return [{"date": r[0], "open": r[1], "close": r[2], "high": r[3],
                 "low": r[4], "volume": r[5]} for r in arr]
    except Exception as e:
        log(f"  hk {code} ERR {type(e).__name__}: {e}")
        return []


# --------------------------------------------------------------------------- #
def main():
    t_start = time.time()

    # 标的池：主板全部代码（用于估值/财务），优先用本地日线已存在的代码
    with open(os.path.join(ROOT, "minute_universe.json"), encoding="utf-8") as f:
        pool = json.load(f)
    stocks = pool["stocks"]

    # ---------- 1. 历史估值序列（全市场主力池 600 只，覆盖 2018 至今） ----------
    log(f"[value] start {len(stocks)} codes")
    vdir = os.path.join(SUP, "valuation_daily")
    done = 0
    def job(c):
        p = os.path.join(vdir, f"{c}.json")
        if os.path.exists(p) and os.path.getsize(p) > 2000:
            return 1
        rows = fetch_value_series(c)
        if rows:
            json.dump(rows, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            return 1
        return 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for r in ex.map(job, stocks):
            done += r
            if done % 60 == 0:
                log(f"[value] saved={done}/{len(stocks)}")
    log(f"[value] done")

    # ---------- 2. 季度财务 ----------
    log(f"[financial] start")
    fpath = os.path.join(SUP, "financial_sina.json")
    fin = json.load(open(fpath, encoding="utf-8")) if os.path.exists(fpath) else {}
    n = 0
    def jobf(c):
        if c in fin and fin[c]:
            return 0
        r = fetch_financial(c)
        if r:
            fin[c] = r
        return 1
    with ThreadPoolExecutor(max_workers=6) as ex:
        for r in ex.map(jobf, stocks[:120]):
            n += r
            if n % 30 == 0:
                log(f"[financial] {n}")
                json.dump(fin, open(fpath, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(fin, open(fpath, "w", encoding="utf-8"), ensure_ascii=False)
    log(f"[financial] done codes={len(fin)}")

    # ---------- 3. 可转债 ----------
    log("[cb] snapshot")
    snap = fetch_cb_snapshot()
    json.dump(snap, open(os.path.join(SUP, "cb_snapshot.json"), "w", encoding="utf-8"),
              ensure_ascii=False)
    log(f"[cb] snapshot rows={len(snap)}")
    cb_codes = sorted({str(r["code"]).zfill(6) for r in snap})
    cd = os.path.join(SUP, "cb_daily")
    def jobc(c):
        p = os.path.join(cd, f"{c}.json")
        if os.path.exists(p) and os.path.getsize(p) > 100:
            return 0
        rows = fetch_cb_daily(c)
        if rows:
            json.dump(rows, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            return 1
        return 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        k = sum(ex.map(jobc, cb_codes))
    log(f"[cb] daily saved={k}")

    # ---------- 4. 港股 ----------
    log(f"[hk] start {len(HK)}")
    hdd = os.path.join(SUP, "hk_daily")
    def jobh(c):
        p = os.path.join(hdd, f"{c}.json")
        if os.path.exists(p) and os.path.getsize(p) > 200:
            return 0
        rows = fetch_hk(c)
        if rows:
            json.dump({"name": HK[c], "rows": rows}, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            return 1
        return 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        k = sum(ex.map(jobh, list(HK.keys())))
    log(f"[hk] done saved={k}")

    # ---------- 5. 退市名单 + 两融融券快照 ----------
    log("[delist]")
    import akshare as ak
    dl = {}
    try:
        dl["sh"] = ak.stock_info_sh_delist(symbol="全部").astype(str).to_dict(orient="records")
    except Exception as e:
        log(f"  delist sh ERR {e}")
    try:
        dl["sz"] = ak.stock_info_sz_delist(symbol="终止上市公司").astype(str).to_dict(orient="records")
    except Exception as e:
        log(f"  delist sz ERR {e}")
    json.dump(dl, open(os.path.join(SUP, "delisted.json"), "w", encoding="utf-8"), ensure_ascii=False)
    log(f"[delist] sh={len(dl.get('sh', []))} sz={len(dl.get('sz', []))}")

    log("[margin] 融券标的与余量快照")
    mg = {}
    import datetime as dt
    d = dt.date(2026, 9, 24)
    days = []
    while len(days) < 12:
        if d.weekday() < 5:
            days.append(d.strftime("%Y%m%d"))
        d += dt.timedelta(days=1)
    for ds in days:
        try:
            df = ak.stock_margin_detail_sse(date=ds)
            if df is not None and len(df) > 0:
                mg[ds] = df.astype(str).to_dict(orient="records")
        except Exception as e:
            log(f"  margin {ds} ERR {type(e).__name__}")
    json.dump(mg, open(os.path.join(SUP, "margin_sse.json"), "w", encoding="utf-8"), ensure_ascii=False)
    log(f"[margin] days={len(mg)}")
    log(f"[supplement] ALL DONE in {time.time()-t_start:.0f}s")


if __name__ == "__main__":
    main()
