# -*- coding: utf-8 -*-
"""投资工作台 · 多平台公开组合接入模块（零第三方依赖，Python 3.8+）

设计原则（沿用工作台既有红线）：
  1. 不编造数据：任何指标缺失即留空并标注，绝不用 0 / 旧值 / now() 冒充。
  2. 来源与时点同行：每条组合携带 source / source_label / authenticity / data_asof / response_at / source_url。
  3. 雪球组合为只读合并：原引擎与 56 个 ZH 组合完全不动，只在展示层追加外部组合。
  4. 分级降级：可自动采集的自动采；无公开接口的走结构化导入，不假装能自动同步。

平台接入现状（2026-12-28 实测）：
  - ttjj_advisor  天天基金「投顾组合」：持牌投顾、真实公开数据，零鉴权公开接口自动采集（已实测）
  - ttjj_personal 天天基金「个人实盘组合」：App 内公开，官方已停公开组合搜索与旧 H5 接口（实测 302 到首页），
                  只能按用户提供的组合快照 JSON 导入，标注「本人授权导入」
  - etfzhb        ETF组合宝「量化策略 / 模拟组合」：无网页版、无公开 API，按用户提供的策略快照 JSON 导入，
                  标注「模拟策略，非真实实盘」
  - xueqiu        雪球组合：沿用工作台现有 ZH 组合池，只读合并

用法：
  python multi_platform_portfolios.py --fetch                 # 采集并写 external_portfolios.json
  python multi_platform_portfolios.py --serve --port 8792     # 本地只读服务（含看板与 /api/portfolios）
  python multi_platform_portfolios.py --import-json my.json   # 校验并导入外部组合快照

接口契约（天天基金投顾组合，逆向自公开 H5，2026-12-28 实测可用）：
  POST https://uni-fundts.1234567.com.cn/combine/investAdviserInfo/getTGQuoteByFavor
       tgCodeWithDateStr=<TGCODE>_<YYYY-MM-DD>  -> 业绩/净值日期/回撤/夏普
  POST https://uni-fundts.1234567.com.cn/combine/investAdviserInfo/getAdjustWarehouse
       tgCode=<TGCODE>&tag=0&useNewFundType=true -> 最新一次调仓的基金级持仓
       tgCode=<TGCODE>&tag=1&useNewFundType=true -> 历次调仓历史
  GET  https://dataapi.1234567.com.cn/dataapi/IAAGGR/FundIATGInfoAggr
       FIELDS=...&TGCODE=<TGCODE>               -> 策略理念/风险等级/成立日
  通用表单参数：product=EFund&mobileKey=123&version=6.5.9&plat=Android
  风控：模块级节流 >= 2s；失败指数退避 2/4/8s；单组合失败不影响其他组合。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT_PATH = os.path.join(HERE, "external_portfolios.json")
DASHBOARD_PATH = os.path.join(HERE, "多平台组合看板.html")
IMPORT_PATH = os.path.join(HERE, "imported_portfolios.json")

UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0.0.0 Mobile Safari/537.36")

FUNDTS_HOST = "https://uni-fundts.1234567.com.cn"
DATAAPI_HOST = "https://dataapi.1234567.com.cn"
COMMON_FORM = {"product": "EFund", "mobileKey": "123", "version": "6.5.9", "plat": "Android"}

# 默认跟踪的天天基金投顾组合（tgCode 来自公开分享链接，非编造）
DEFAULT_TG_CODES = ["XCOVSEX", "JY48YPE", "UFPW1GJ"]

# 操作类型映射（源自公开接口 operationInt）
OP_MAP = {1: "建仓", 2: "加仓", 3: "减仓", 4: "新增", 5: "持平"}

_last_request_ts = 0.0
_throttle_lock = threading.Lock()


def now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _throttle(seconds: float = 2.0) -> None:
    """相邻任意请求间隔 >= seconds，防止触发风控。"""
    global _last_request_ts
    with _throttle_lock:
        wait = seconds - (time.time() - _last_request_ts)
        if wait > 0:
            time.sleep(wait)
        _last_request_ts = time.time()


def _http(url: str, form: dict | None = None, method: str = "GET",
          timeout: int = 20, retries: int = 3) -> dict:
    """带节流与指数退避的 JSON 请求；失败返回 {'_error': ...}，不抛异常。"""
    data = None
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    last_err = ""
    for attempt in range(retries):
        _throttle(2.0)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return json.loads(raw)
        except Exception as e:  # noqa: BLE001 - 单接口失败不应中断整体
            last_err = "%s: %s" % (type(e).__name__, str(e)[:160])
            if attempt < retries - 1:
                time.sleep(2 ** (attempt + 1))
    return {"_error": last_err}


def _num(v):
    """把接口返回的数字字符串转成 float；缺失/非数字一律 None。"""
    if v is None or v == "":
        return None
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return None


def _form(**extra):
    d = dict(COMMON_FORM)
    d.update(extra)
    return d


def fetch_ttjj_advisor(tg_code: str) -> dict:
    """采集单个天天基金投顾组合：概览 + 业绩 + 当前持仓 + 历史调仓次数。"""
    code = (tg_code or "").strip().upper()
    base = {
        "source": "ttjj_advisor",
        "source_label": "天天基金·投顾组合",
        "code": code,
        "name": "",
        "manager": "",
        "kind": "持牌投顾策略",
        "authenticity": "持牌机构投顾组合（公开业绩与持仓，非个人实盘）",
        "nav": None,
        "nav_date": "",
        "rets": {},
        "max_drawdown": None,
        "sharpe": None,
        "run_days": None,
        "holdings": [],
        "holdings_asof": "",
        "adjust_count": None,
        "nav_points": [],
        "nav_points_available": False,
        "strategy_desc": "",
        "risk_level": None,
        "source_url": "https://fund.eastmoney.com/tg/",
        "data_asof": "",
        "response_at": now_str(),
        "stale": False,
        "stale_reason": "",
        "errors": [],
    }
    if not code:
        base["stale"] = True
        base["stale_reason"] = "缺少 tgCode"
        return base

    # 1) 业绩面（含净值日期、各区间收益、回撤、夏普）
    perf_url = FUNDTS_HOST + "/combine/investAdviserInfo/getTGQuoteByFavor"
    perf = _http(perf_url, _form(tgCodeWithDateStr="%s_%s" % (code, dt.date.today().isoformat())),
                 method="POST")
    if perf.get("_error"):
        base["errors"].append("业绩接口: " + perf["_error"])
    else:
        row = ((perf.get("Data") or [None])[0]) or {}
        base["name"] = row.get("TGNAME") or base["name"]
        base["manager"] = row.get("LOGO_NAME") or ""
        base["nav_date"] = row.get("JZRQ") or row.get("SYRQ") or ""
        base["data_asof"] = base["nav_date"]
        base["run_days"] = row.get("RUN_DATE")
        base["rets"] = {
            "1d": _num(row.get("SYL_D")),
            "1w": _num(row.get("SYL_Z")),
            "1m": _num(row.get("SYL_Y")),
            "3m": _num(row.get("SYL_3Y")),
            "6m": _num(row.get("SYL_6Y")),
            "ytd": _num(row.get("SYL_JN")),
            "1y": _num(row.get("SYL_1N")),
            "2y": _num(row.get("SYL_2N")),
            "3y": _num(row.get("SYL_3N")),
            "all": _num(row.get("SYL_LN")),
        }
        base["nav"] = base["rets"]["all"]  # 无单位净值序列，统一以「成立以来收益率(%)」作可比主指标
        base["max_drawdown"] = _num(row.get("MAXRETRA_LN"))
        base["sharpe"] = _num(row.get("SHARPE_LN"))

    # 2) 概览面（策略理念、风险等级）
    aggr_url = (DATAAPI_HOST + "/dataapi/IAAGGR/FundIATGInfoAggr?" +
                urllib.parse.urlencode({
                    "FIELDS": "TGNAME,RISKLEVEL,STGCONCEPT,ESTABDATE,STATUS",
                    "TGCODE": code,
                }))
    aggr = _http(aggr_url)
    if aggr.get("_error"):
        base["errors"].append("概览接口: " + aggr["_error"])
    else:
        arow = ((aggr.get("data") or [None])[0]) or {}
        base["name"] = base["name"] or arow.get("TGNAME") or code
        base["risk_level"] = arow.get("RISKLEVEL")
        base["strategy_desc"] = (arow.get("STGCONCEPT") or "").strip().strip('"')

    # 3) 当前持仓面（最近一次调仓后的基金级占比）
    hold_url = FUNDTS_HOST + "/combine/investAdviserInfo/getAdjustWarehouse"
    hold = _http(hold_url, _form(tgCode=code, tag=0, useNewFundType=True), method="POST")
    if hold.get("_error"):
        base["errors"].append("持仓接口: " + hold["_error"])
    else:
        latest = ((hold.get("Data") or {}).get("latestAdjust")) or {}
        base["holdings_asof"] = latest.get("dateStr") or ""
        for group in (latest.get("adjustList") or []):
            for f in (group.get("fundList") or []):
                ratio = _num(f.get("afterRatio"))
                if not f.get("fundCode") or ratio is None:
                    continue
                base["holdings"].append({
                    "code": str(f.get("fundCode")),
                    "name": f.get("fundName") or "",
                    "ratio": ratio,
                    "op": OP_MAP.get(f.get("operationInt"), ""),
                    "type": f.get("newFundTypeName") or "",
                })
        base["holdings"].sort(key=lambda x: -x["ratio"])

    # 4) 历史调仓次数（仅计数，不拉全量，控制请求次数）
    hist = _http(hold_url, _form(tgCode=code, tag=1, useNewFundType=True), method="POST")
    if hist.get("_error"):
        base["errors"].append("调仓历史接口: " + hist["_error"])
    else:
        base["adjust_count"] = len((hist.get("Data") or {}).get("adjustHistory") or [])

    # 新鲜度判定：数据日期与今天差距 > 5 个自然日视为 stale
    if base["data_asof"]:
        try:
            d = dt.date.fromisoformat(base["data_asof"])
            if (dt.date.today() - d).days > 5:
                base["stale"] = True
                base["stale_reason"] = "净值日期距今超过 5 天，可能已停更或接口滞后"
        except ValueError:
            pass
    elif not base["holdings"] and not base["rets"]:
        base["stale"] = True
        base["stale_reason"] = "四个公开数据面均无返回"

    base["name"] = base["name"] or code
    return base


def fetch_all(codes: list[str] | None = None) -> dict:
    codes = codes or DEFAULT_TG_CODES
    items = []
    for c in codes:
        try:
            items.append(fetch_ttjj_advisor(c))
        except Exception as e:  # noqa: BLE001
            items.append({
                "source": "ttjj_advisor", "source_label": "天天基金·投顾组合",
                "code": c, "name": c, "kind": "持牌投顾策略",
                "authenticity": "持牌机构投顾组合", "data_asof": "",
                "response_at": now_str(), "stale": True,
                "stale_reason": "采集异常: %s" % str(e)[:160],
                "holdings": [], "rets": {}, "nav_points": [], "errors": [str(e)[:160]],
            })
    return {
        "schema_version": 1,
        "generated_at": now_str(),
        "source_notes": [
            "天天基金投顾组合：uni-fundts.1234567.com.cn / dataapi.1234567.com.cn 公开接口自动采集，零鉴权；",
            "仅提供区间收益率与最新调仓持仓，不提供逐日净值序列，故 nav_points 留空、不绘制虚构曲线。",
            "天天基金个人实盘、ETF组合宝策略：无公开接口，需通过 --import-json 导入用户提供的真实快照。",
        ],
        "auto": items,
        "imported": load_imported(),
    }


def load_imported() -> list[dict]:
    if not os.path.isfile(IMPORT_PATH):
        return []
    try:
        with open(IMPORT_PATH, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, list) else []
    except Exception:
        return []


def _validate_import_item(item: dict) -> dict:
    """校验并规范化外部导入的组合快照；缺字段留空并打标，绝不补默认值。"""
    src = str(item.get("source") or "").strip()
    if src not in ("etfzhb", "ttjj_personal"):
        raise ValueError("source 必须是 etfzhb 或 ttjj_personal")
    label = ("ETF组合宝·量化策略/模拟组合" if src == "etfzhb"
             else "天天基金·个人实盘组合")
    authenticity = ("模拟策略，非真实实盘账户" if src == "etfzhb"
                    else "用户授权导入的个人公开实盘快照")
    asof = str(item.get("data_asof") or "").strip()
    if not asof:
        raise ValueError("data_asof 必填（数据实际日期 YYYY-MM-DD），禁止用打开时间冒充")
    holds = []
    for h in (item.get("holdings") or []):
        try:
            ratio = float(h.get("ratio"))
        except (TypeError, ValueError):
            continue
        holds.append({
            "code": str(h.get("code") or "").strip(),
            "name": str(h.get("name") or "").strip(),
            "ratio": round(ratio, 4),
            "op": str(h.get("op") or ""),
            "type": str(h.get("type") or ""),
        })
    pts = []
    for p in (item.get("nav_points") or []):
        try:
            pts.append({"date": str(p["date"]), "value": float(p["value"])})
        except (KeyError, TypeError, ValueError):
            continue
    return {
        "source": src,
        "source_label": label,
        "code": str(item.get("code") or "").strip(),
        "name": str(item.get("name") or "").strip() or "未命名组合",
        "manager": str(item.get("manager") or ""),
        "kind": "模拟策略" if src == "etfzhb" else "个人实盘",
        "authenticity": authenticity,
        "nav": _num(item.get("nav")),
        "nav_date": asof,
        "rets": {k: _num(v) for k, v in (item.get("rets") or {}).items() if _num(v) is not None},
        "max_drawdown": _num(item.get("max_drawdown")),
        "sharpe": _num(item.get("sharpe")),
        "run_days": item.get("run_days"),
        "holdings": holds,
        "holdings_asof": str(item.get("holdings_asof") or asof),
        "adjust_count": item.get("adjust_count"),
        "nav_points": pts,
        "nav_points_available": bool(pts),
        "strategy_desc": str(item.get("strategy_desc") or ""),
        "risk_level": item.get("risk_level"),
        "source_url": str(item.get("source_url") or ""),
        "data_asof": asof,
        "response_at": now_str(),
        "stale": False,
        "stale_reason": "",
        "errors": [],
    }


def import_json(path: str) -> int:
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get("portfolios") or [raw]
    else:
        raise ValueError("导入文件必须是 JSON 对象或数组")
    cur = load_imported()
    by_key = {(x["source"], x["code"]): x for x in cur if x.get("code")}
    for it in items:
        norm = _validate_import_item(it)
        by_key[(norm["source"], norm["code"])] = norm
    out = list(by_key.values())
    with open(IMPORT_PATH, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    return len(out)


def merge_with_xueqiu(xueqiu_portfolios: list[dict], external_snapshot: dict) -> list[dict]:
    """与工作台现有雪球组合合并展示；雪球组合字段原样保留，仅追加 source 标记。"""
    out = []
    for p in (xueqiu_portfolios or []):
        q = dict(p)
        q.setdefault("source", "xueqiu")
        q.setdefault("source_label", "雪球组合")
        q.setdefault("authenticity", "雪球模拟组合（视图表，非券商实盘）")
        out.append(q)
    for p in ((external_snapshot or {}).get("imported") or []) + ((external_snapshot or {}).get("auto") or []):
        out.append(dict(p))
    return out


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/api/portfolios", "/api/external-portfolios"):
            try:
                with open(SNAPSHOT_PATH, "r", encoding="utf-8") as fh:
                    body = fh.read().encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            except FileNotFoundError:
                self._send(503, b'{"ok":false,"error":"snapshot missing"}',
                           "application/json; charset=utf-8")
            return
        if path in ("/", "/index.html"):
            try:
                with open(DASHBOARD_PATH, "rb") as fh:
                    body = fh.read()
                self._send(200, body, "text/html; charset=utf-8")
            except FileNotFoundError:
                self._send(404, b"dashboard not found", "text/plain; charset=utf-8")
            return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def log_message(self, fmt, *args):
        sys.stderr.write("[multi-platform] " + (fmt % args) + "\n")


def main():
    ap = argparse.ArgumentParser(description="投资工作台多平台组合接入")
    ap.add_argument("--fetch", action="store_true", help="采集天天基金投顾组合并写快照")
    ap.add_argument("--codes", default="", help="自定义 tgCode，逗号分隔")
    ap.add_argument("--import-json", default="", help="导入 ETF组合宝/天天基金个人实盘快照 JSON")
    ap.add_argument("--serve", action="store_true", help="启动本地只读服务")
    ap.add_argument("--port", type=int, default=8792)
    args = ap.parse_args()

    if args.import_json:
        n = import_json(args.import_json)
        print("已导入/更新 %d 条外部组合 -> %s" % (n, IMPORT_PATH))
    if args.fetch or args.import_json:
        codes = [c.strip() for c in args.codes.split(",") if c.strip()] or None
        snap = fetch_all(codes)
        with open(SNAPSHOT_PATH, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, ensure_ascii=False, indent=2)
        ok = sum(1 for x in snap["auto"] if x["data_asof"] and not x["stale"])
        print("采集完成：%d/%d 个投顾组合有效，导入组合 %d 条 -> %s"
              % (ok, len(snap["auto"]), len(snap["imported"]), SNAPSHOT_PATH))
        for x in snap["auto"]:
            print("  %s %s | 净值日期 %s | 成立以来 %s%% | 持仓 %d 只 | stale=%s"
                  % (x["code"], x["name"], x["data_asof"] or "缺失",
                     x["rets"].get("all"), len(x["holdings"]), x["stale"]))
    if args.serve:
        srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
        print("只读服务已启动：http://127.0.0.1:%d/api/portfolios" % args.port)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()


if __name__ == "__main__":
    main()
