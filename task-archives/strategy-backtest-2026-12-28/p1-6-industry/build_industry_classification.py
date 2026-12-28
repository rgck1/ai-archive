"""
从同花顺 iFinD MCP 选股结果构建 A 股全量行业分类表（P1-6）。

数据源：会话记录中 mcp__ifind-mcp__search_securities 的返回结果：
 - 结果 <=100 行：直接解析 answer markdown 表格
 - 结果 >100 行：下载 answer 中的 o.thsi.cn CSV 直链（完整行）
输出：
 - output/wudim_data/supplement/ifind_industry_full.csv
 - output/wudim_data/supplement/ifind_industry_raw/*.csv
 - output/wudim_data/p1_data/industry_classification.json（兼容旧 sample 结构）
"""
import csv
import io
import json
import re
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRANSCRIPT = Path(r"C:\Users\Administrator\.workbuddy\projects\d-新建文件夹-2026-12-18-21-58-36\22fa5bee-242b-4b9d-981d-47aeb28bf06a.jsonl")
SUPP = ROOT / "output/wudim_data/supplement"
RAW = SUPP / "ifind_industry_raw"
P1 = ROOT / "output/wudim_data/p1_data"
RAW.mkdir(parents=True, exist_ok=True)
P1.mkdir(parents=True, exist_ok=True)

# 同花顺 31 个一级行业（本轮逐一取数）
INDUSTRIES = [
    "农林牧渔", "基础化工", "钢铁", "有色金属", "电子", "家用电器", "食品饮料",
    "纺织服饰", "轻工制造", "医药生物", "公用事业", "交通运输", "房地产", "商贸零售",
    "社会服务", "综合", "建筑材料", "建筑装饰", "电力设备", "国防军工", "计算机",
    "传媒", "通信", "银行", "非银金融", "汽车", "机械设备", "煤炭", "石油石化",
    "环保", "美容护理",
]
L1_SET = set(INDUSTRIES)
DATE = "2026-12-29"

Q_PATTERNS = [
    re.compile(r"同花顺一级行业为(.+?)的全部A股股票"),
    re.compile(r"所属同花顺一级行业是(.+?)的A股"),
    re.compile(r"^(.+?)行业股票$"),
    re.compile(r"所属同花顺二级行业为(.+?)的全部A股股票"),
]
L2_TO_L1 = {
    "汽车零部件": "汽车", "汽车服务": "汽车", "汽车服务及其他": "汽车",
    "军工电子": "国防军工", "环保设备": "环保", "游戏": "传媒", "影视院线": "传媒",
}
CSV_RE = re.compile(r"http://o\.thsi\.cn/[^\s\"'\\]+\.csv")
ROW_RE = re.compile(r"^\|\s*(\d{6}\.(?:SZ|SH|BJ))\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|")
ROW2_RE = re.compile(
    r"^\|\s*(\d{6}\.(?:SZ|SH|BJ))\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|"
)
CODE_RE = re.compile(r"\d{6}\.(?:SZ|SH|BJ)")


def extract_query(obj):
    v = obj.get("arguments")
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            return None
    def find_query(x):
        if isinstance(x, dict):
            if "query" in x and isinstance(x["query"], str):
                return x["query"]
            for sub in x.values():
                r = find_query(sub)
                if r:
                    return r
        elif isinstance(x, list):
            for sub in x:
                r = find_query(sub)
                if r:
                    return r
        return None
    return find_query(v)


def match_industry(query):
    if not query:
        return None
    for p in Q_PATTERNS:
        m = p.search(query)
        if m:
            name = m.group(1).strip()
            if name in L1_SET or name in L2_TO_L1:
                return name
    return None


def download_csv(url, out_path):
    req = urllib.request.Request(url.strip(), headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            data = urllib.request.urlopen(req, timeout=30).read().decode("utf-8-sig")
            out_path.write_text(data, encoding="utf-8-sig")
            return data
        except Exception as e:
            if attempt == 2:
                print(f"  CSV DOWNLOAD FAIL {url}: {e}", flush=True)
                return None
            time.sleep(1.5)


def parse_csv_text(text):
    rows = []
    for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        code = (r.get("股票代码") or "").strip()
        name = (r.get("股票简称") or "").strip()
        l1col = (r.get("所属同花顺一级行业") or r.get("所属同花顺行业")
                 or r.get("所属同花顺二级行业") or "").strip()
        if not re.match(r"^\d{6}\.(SZ|SH|BJ)$", code) or not l1col:
            continue
        rows.append((code, name, l1col))
    return rows


def parse_answer_table(answer):
    rows = []
    for line in answer.splitlines():
        s = line.strip()
        m2 = ROW2_RE.match(s)
        if m2:
            code, name, l1, l2 = (m2.group(i).strip() for i in range(1, 5))
            if l1 in L1_SET and l2 and l2 not in L1_SET:
                rows.append((code, name, f"{l1}-{l2}"))
                continue
        m = ROW_RE.match(s)
        if m:
            code, name, ind = m.group(1), m.group(2).strip(), m.group(3).strip()
            if ind in L1_SET or ind in L2_TO_L1 or "-" in ind:
                rows.append((code, name, ind))
    return rows


def split_industry(raw):
    """支持 '银行' / '汽车零部件' / '电力设备-电池-锂电池' 三种形式"""
    parts = [p.strip() for p in str(raw).split("-")]
    if parts and parts[0] in L2_TO_L1:
        return L2_TO_L1[parts[0]], parts[0], ""
    l1 = parts[0] if parts else ""
    l2 = parts[1] if len(parts) > 1 else ""
    l3 = parts[2] if len(parts) > 2 else ""
    return l1, l2, l3


def main():
    call_query = {}
    results = []
    with TRANSCRIPT.open(encoding="utf-8") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get("type") == "function_call":
                q = extract_query(d)
                if q and ("同花顺" in q or "行业股票" in q):
                    call_query[d.get("callId")] = q
            elif d.get("type") == "function_call_result":
                tr = (d.get("providerData") or {}).get("toolResult") or {}
                content = tr.get("content")
                if not isinstance(content, str) or "selectedSecuritiesCount" not in content:
                    continue
                try:
                    payload = json.loads(content)
                except Exception:
                    continue
                data = payload.get("data") or {}
                answer = data.get("answer") or ""
                q = call_query.get(d.get("callId"))
                ind = match_industry(q)
                if not ind and q and "所属同花顺一级行业和二级行业" in q and CODE_RE.search(q):
                    ind = "__STOCK__"
                if not ind:
                    continue
                results.append((ind, int(data.get("selectedSecuritiesCount") or 0), answer, q))

    print(f"matched industry queries: {len(results)}, industries: {len(set(x[0] for x in results))}", flush=True)

    records = {}
    csv_used = []
    table_used = []
    for ind, cnt, answer, q in results:
        rows = []
        urls = CSV_RE.findall(answer)
        if urls:
            url = urls[0]
            fn = RAW / f"{ind}_{url.rsplit('/', 1)[-1]}"
            text = fn.read_text(encoding="utf-8-sig") if fn.exists() else download_csv(url, fn)
            if text:
                rows = parse_csv_text(text)
                csv_used.append((ind, len(rows), url))
        if not rows:
            rows = parse_answer_table(answer)
            table_used.append((ind, len(rows)))
        for code, name, raw_ind in rows:
            l1, l2, l3 = split_industry(raw_ind)
            if code not in records:
                records[code] = {
                    "code": code, "name": name,
                    "industry_l1": l1, "industry_l2": l2, "industry_l3": l3,
                    "source": "ifind_csv" if urls else "ifind_table",
                }
            else:
                cur = records[code]
                # 补齐更细的层级，不覆盖已有非空值
                for k, v in (("industry_l1", l1), ("industry_l2", l2), ("industry_l3", l3)):
                    if not cur[k] and v:
                        cur[k] = v
                        cur["source"] = "ifind_merged"

    # 交叉校验冲突：同一股票若出现不同一级行业，记录并保留先出现者
    conflicts = [r for r in records.values() if r["industry_l1"] not in L1_SET]
    if conflicts:
        print("  WARN non-L1 rows:", len(conflicts), conflicts[:3], flush=True)

    out_csv = SUPP / "ifind_industry_full.csv"
    fields = ["code", "name", "industry_l1", "industry_l2", "industry_l3", "source"]
    with out_csv.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for code in sorted(records):
            w.writerow(records[code])

    # 与旧 sample JSON 同构的兼容文件（sw_industry=一级, cs_industry=二级, ths_l3=三级）
    compat = {}
    for code, r in records.items():
        compat[code[:6]] = {
            "sw_industry": r["industry_l1"],
            "cs_industry": r["industry_l2"],
            "ths_l3": r["industry_l3"],
            "ths_name": r["name"],
            "date": DATE,
        }
    out_json = P1 / "industry_classification.json"
    out_json.write_text(json.dumps(compat, ensure_ascii=False, indent=1), encoding="utf-8")

    # 覆盖率校验（纯标准库，避免在大内存占用时导入 pandas/numpy）
    pool = {f.stem for f in (SUPP / "valuation_daily").glob("*.json")}  # 2817 只全市场估值池 = 清洗池
    csv_codes = {f.name.split("_")[0] for f in (ROOT / "output/wudim_data/mainboard_stocks").glob("*_daily.csv")}
    six = set(k[:6] for k in records)

    summary = {
        "date": DATE,
        "source": "同花顺 iFinD MCP search_securities（31 个一级行业逐个查询 + CSV 直链）",
        "industries_queried": sorted(set(x[0] for x in results)),
        "industry_count": len(set(r["industry_l1"] for r in records.values())),
        "csv_downloads": len(csv_used),
        "table_parses": len(table_used),
        "total_stocks": len(records),
        "with_l2": sum(1 for r in records.values() if r["industry_l2"]),
        "with_l3": sum(1 for r in records.values() if r["industry_l3"]),
        "coverage": {
            "mainboard_csv": {"total": len(csv_codes), "matched": len(csv_codes & six),
                              "rate": round(len(csv_codes & six) / max(len(csv_codes), 1), 4)},
            "clean_pool_2817": ({"total": len(pool), "matched": len(pool & six),
                                 "rate": round(len(pool & six) / max(len(pool), 1), 4)} if pool else None),
        },
        "l1_counts": dict(Counter(r["industry_l1"] for r in records.values()).most_common()),
        "files": {"csv": str(out_csv), "json": str(out_json), "raw_dir": str(RAW)},
    }
    (SUPP / "ifind_industry_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "l1_counts"}, ensure_ascii=False, indent=2), flush=True)
    print("L1 counts:", json.dumps(summary["l1_counts"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
