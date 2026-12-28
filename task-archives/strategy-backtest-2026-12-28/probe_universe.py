#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""探测 Baostock 全量证券列表：主板股票 / ETF 数量与代码分布"""
import baostock as bs
from collections import Counter

def main():
    lg = bs.login()
    print("login:", lg.error_code, lg.error_msg)

    rs = bs.query_stock_basic()
    print("query error:", rs.error_code, rs.error_msg)

    rows = []
    while rs.error_code == '0' and rs.next():
        rows.append(rs.get_row_data())
    print("fields:", rs.fields)
    print("total rows:", len(rows))

    # fields: code, code_name, ipoDate, outDate, type, status
    type_counter = Counter()
    prefix_counter = Counter()
    for r in rows:
        code = r[0]
        stype = r[4]
        status = r[5]
        type_counter[(stype, status)] += 1
        prefix_counter[code[:3]] += 1

    print("\n=== type/status 分布 ===")
    for k, v in sorted(type_counter.items()):
        print(k, v)

    print("\n=== 代码前3位分布 (type=1 股票) ===")
    stock_prefix = Counter()
    for r in rows:
        if r[4] == '1' and r[5] == '1':
            stock_prefix[r[0][:3]] += 1
    for k, v in sorted(stock_prefix.items()):
        print(k, v)

    # 主板：沪市 600/601/603/605, 深市 000/001/002/003
    main_prefixes = {'600','601','603','605','000','001','002','003'}
    main_stocks = [r for r in rows if r[4]=='1' and r[5]=='1' and r[0][:3] in main_prefixes]
    print("\n=== 主板股票数量 ===", len(main_stocks))

    # ETF: type=4 或代码 51/15/56/58 开头
    etf_by_type = [r for r in rows if r[4]=='4']
    print("=== type=4 数量 ===", len(etf_by_type))
    for r in etf_by_type[:20]:
        print("  ", r[0], r[1], r[4], r[5])

    etf_by_prefix = [r for r in rows if r[0][:2] in {'51','15','56','58','52','16'} and r[5]=='1']
    print("=== ETF代码前缀匹配数量 ===", len(etf_by_prefix))
    for r in etf_by_prefix[:20]:
        print("  ", r[0], r[1], r[4], r[5])

    bs.logout()

if __name__ == '__main__':
    main()
