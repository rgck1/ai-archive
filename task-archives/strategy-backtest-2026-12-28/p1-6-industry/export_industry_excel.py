"""导出 P1-6 同花顺全量行业分类（清洗池 2817 只 100% 覆盖 + 全量 5588 只）。"""
import csv
import json
from collections import Counter
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent
SUPP = ROOT / "output/wudim_data/supplement"
CLEAN_POOL = sorted(f.stem for f in (SUPP / "valuation_daily").glob("*.json"))
OUT_XLSX = SUPP / "P1-6_全量行业分类_2817.xlsx"
OUT_CLEAN_CSV = SUPP / "ifind_industry_clean_pool_2817.csv"


def main():
    rows = list(csv.DictReader((SUPP / "ifind_industry_full.csv").open(encoding="utf-8-sig")))
    by6 = {}
    for r in rows:
        by6.setdefault(r["code"][:6], r)

    clean = [by6[c] for c in CLEAN_POOL if c in by6]
    assert len(clean) == len(CLEAN_POOL) == 2817, "清洗池未 100% 覆盖，禁止导出"

    # 清洗池专用 CSV
    fields = ["code", "name", "industry_l1", "industry_l2", "industry_l3", "source"]
    with OUT_CLEAN_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(clean)

    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="1F4E78")

    def add_sheet(title, header, data):
        ws = wb.create_sheet(title)
        ws.append(header)
        for cell in ws[1]:
            cell.font = head_font
            cell.fill = head_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for r in data:
            ws.append(r)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(header))}{len(data)+1}"
        for col, width in enumerate([14, 16, 16, 18, 18, 14], start=1):
            ws.column_dimensions[get_column_letter(col)].width = width if col <= len(header) else 12
        return ws

    wb.remove(wb.active)
    add_sheet("清洗池2817", ["代码", "简称", "一级行业", "二级行业", "三级行业", "来源"],
              [[r[f] for f in fields] for r in clean])

    cnt = Counter(r["industry_l1"] for r in clean)
    l2_cnt = Counter((r["industry_l1"], r["industry_l2"]) for r in clean if r["industry_l2"])
    summary_rows = [[k, v, round(v / len(clean) * 100, 2)] for k, v in cnt.most_common()]
    ws_sum = add_sheet("行业汇总", ["一级行业", "清洗池股票数", "占比(%)"], summary_rows)
    ws_sum.column_dimensions["A"].width = 18
    ws_sum.column_dimensions["B"].width = 16
    ws_sum.column_dimensions["C"].width = 12

    ws_l2 = add_sheet("二级行业明细", ["一级行业", "二级行业", "清洗池股票数"],
                      [[k[0], k[1], v] for k, v in l2_cnt.most_common()])
    ws_l2.column_dimensions["A"].width = 18
    ws_l2.column_dimensions["B"].width = 22
    ws_l2.column_dimensions["C"].width = 16

    add_sheet("同花顺全量5588", ["代码", "简称", "一级行业", "二级行业", "三级行业", "来源"],
              [[r[f] for f in fields] for r in rows])

    wb.save(OUT_XLSX)

    summary_path = SUPP / "ifind_industry_summary.json"
    s = json.loads(summary_path.read_text(encoding="utf-8"))
    s["export"] = {
        "excel": str(OUT_XLSX),
        "clean_pool_csv": str(OUT_CLEAN_CSV),
        "clean_pool_rows": len(clean),
        "clean_pool_coverage": 1.0,
        "missing_codes": [],
        "last_52_breakdown": dict(Counter(r["industry_l1"] for r in clean
                                          if r["code"][:6] in {
                                              "000547", "000551", "000733", "000802", "000820",
                                              "000890", "000892", "000967", "001270", "001330",
                                              "001336", "002174", "002179", "002189", "002214",
                                              "002292", "002338", "002343", "002383", "002425",
                                              "002465", "002602", "002605", "002624", "002658",
                                              "002739", "002905", "002919", "002935", "002977",
                                              "600088", "600388", "600526", "600562", "600633",
                                              "600715", "600817", "600855", "600892", "600977",
                                              "600990", "601595", "603103", "603258", "603267",
                                              "603282", "603324", "603444", "603488", "603678",
                                              "603712", "603721"})),
    }
    summary_path.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(s["export"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
