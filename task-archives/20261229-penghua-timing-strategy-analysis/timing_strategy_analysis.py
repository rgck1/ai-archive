# -*- coding: utf-8 -*-
"""ETF组合宝「鹏华盛世创新择时」调仓历史转录与结构化统计。

口径与上一个策略分析保持一致：
- 只记录截图可直接读到的成交价；被裁切/遮挡的记为 None，不臆造。
- 16 张调仓历史截图为连续滚动截图（相邻截图有重叠），覆盖 2024-09-30 ~ 2026-12-29。
"""
import csv
import datetime as dt
import statistics as st

STOCK = "160613"   # 鹏华盛世创新LOF
BOND = "511260"    # 十年国债ETF国泰

# (日期, 卖出代码, 卖出成交价, 买入代码, 买入成交价)
EVENTS = [
    ("2024-09-30", STOCK, None,   BOND,  None),
    ("2024-10-09", BOND,  130.116, STOCK, 1.342),
    ("2024-10-10", STOCK, 1.285,  BOND,  130.197),
    ("2024-10-22", BOND,  131.013, STOCK, 1.296),
    ("2024-10-23", STOCK, 1.288,  BOND,  130.854),
    ("2024-10-28", BOND,  130.655, STOCK, 1.273),
    ("2024-10-29", STOCK, 1.280,  BOND,  130.555),
    ("2024-10-30", BOND,  130.700, STOCK, 1.276),
    ("2024-10-31", STOCK, 1.269,  BOND,  130.696),
    ("2024-11-05", BOND,  131.000, STOCK, 1.281),
    ("2024-11-29", STOCK, 1.270,  BOND,  132.260),
    ("2024-12-03", BOND,  132.677, STOCK, 1.291),
    ("2025-01-03", STOCK, 1.268,  BOND,  136.615),
    ("2025-01-17", BOND,  136.341, STOCK, 1.098),
    ("2025-01-24", STOCK, 1.093,  BOND,  136.122),
    ("2025-02-13", BOND,  136.510, STOCK, 1.122),
    ("2025-04-24", STOCK, 1.166,  BOND,  None),
    ("2025-05-12", BOND,  136.479, STOCK, 1.195),
    ("2025-05-15", STOCK, 1.210,  BOND,  136.183),
    ("2025-06-16", BOND,  136.655, STOCK, 1.206),
    ("2025-06-25", STOCK, 1.217,  BOND,  136.700),
    ("2025-07-07", BOND,  136.903, STOCK, 1.234),
    ("2025-07-14", STOCK, 1.243,  BOND,  136.578),
    ("2025-07-23", BOND,  136.302, STOCK, 1.243),
    ("2025-08-26", STOCK, 1.348,  BOND,  135.816),
    ("2025-09-01", BOND,  135.610, STOCK, 1.326),
    ("2025-09-05", STOCK, 1.343,  BOND,  136.070),
    ("2025-09-09", BOND,  135.630, STOCK, 1.309),
    ("2025-09-19", STOCK, 1.301,  BOND,  135.862),
    ("2025-09-26", BOND,  None,    STOCK, None),
    ("2025-10-20", STOCK, 1.288,  BOND,  134.908),
    ("2025-10-22", BOND,  134.737, STOCK, 1.293),
    ("2025-11-13", STOCK, 1.414,  BOND,  135.161),
    ("2025-11-20", BOND,  135.186, STOCK, 1.355),
    ("2025-11-24", STOCK, 1.340,  BOND,  135.227),
    ("2025-11-26", BOND,  135.135, STOCK, 1.349),
    ("2025-12-29", STOCK, 1.399,  BOND,  134.272),
    ("2026-01-05", BOND,  133.906, STOCK, 1.376),
    ("2026-01-19", STOCK, 1.241,  BOND,  134.325),
    ("2026-01-27", BOND,  134.622, STOCK, 1.259),
    ("2026-02-25", STOCK, 1.251,  BOND,  135.257),
    ("2026-02-26", BOND,  135.030, STOCK, 1.247),
    ("2026-03-24", STOCK, 1.214,  BOND,  134.899),
    ("2026-03-25", BOND,  134.240, STOCK, 1.198),
    ("2026-05-19", STOCK, 1.194,  BOND,  135.543),
    ("2026-05-20", BOND,  135.630, STOCK, 1.189),
    ("2026-06-15", STOCK, 1.190,  BOND,  135.630),
    ("2026-06-16", BOND,  135.699, STOCK, 1.182),
    ("2026-06-22", STOCK, 1.163,  BOND,  135.921),
    ("2026-06-23", BOND,  135.946, STOCK, 1.149),
    ("2026-06-25", STOCK, 1.137,  BOND,  134.700),
    ("2026-06-26", BOND,  134.757, STOCK, 1.121),
    ("2026-07-09", STOCK, 1.145,  BOND,  134.944),
    ("2026-07-10", BOND,  134.900, STOCK, 1.142),
    ("2026-07-13", STOCK, 1.140,  BOND,  134.912),
    ("2026-07-14", BOND,  134.880, STOCK, 1.136),
    ("2026-09-16", STOCK, 1.218,  BOND,  135.948),
    ("2026-10-09", BOND,  134.702, STOCK, 1.178),
    ("2026-10-16", STOCK, 1.213,  BOND,  None),
    ("2026-11-03", BOND,  135.523, STOCK, 1.227),
    ("2026-11-11", STOCK, 1.256,  BOND,  136.001),
    ("2026-11-17", BOND,  135.650, STOCK, 1.240),
    ("2026-11-24", STOCK, 1.250,  BOND,  135.803),
    ("2026-11-30", BOND,  135.808, STOCK, 1.234),
    ("2026-12-10", STOCK, 1.293,  BOND,  136.550),
    ("2026-12-22", BOND,  134.859, STOCK, 1.276),
    ("2026-12-29", STOCK, 1.311,  BOND,  134.745),
]


def dt_of(s):
    return dt.date.fromisoformat(s)


def main():
    print("事件数(完整切换):", len(EVENTS))
    d0, d1 = dt_of(EVENTS[0][0]), dt_of(EVENTS[-1][0])
    years = (d1 - d0).days / 365.25
    print(f"区间 {d0} ~ {d1} ({(d1-d0).days}天 / {years:.3f}年)")
    print(f"年化完整切换次数: {len(EVENTS)/years:.2f} 次/年; 单笔委托腿数: {2*len(EVENTS)/years:.2f} 笔/年")

    # 严格交替校验
    ok = True
    for i in range(1, len(EVENTS)):
        if EVENTS[i][1] != EVENTS[i-1][3]:
            print("非交替:", EVENTS[i-1][0], "->", EVENTS[i][0], EVENTS[i][1], "vs", EVENTS[i-1][3])
            ok = False
    print("是否100%严格股债交替(无同资产连续、无空仓):", ok)

    # 持有段统计（每次切换后持有到下一次切换）
    holds = []
    for i in range(len(EVENTS) - 1):
        days = (dt_of(EVENTS[i+1][0]) - dt_of(EVENTS[i][0])).days
        holds.append((EVENTS[i][0], EVENTS[i][3], days, EVENTS[i][4],
                      EVENTS[i+1][0], EVENTS[i+1][1], EVENTS[i+1][2]))
    for label, code in (("股票160613", STOCK), ("债券511260", BOND)):
        sub = [h[2] for h in holds if h[1] == code]
        print(f"{label} 持有段数={len(sub)} 中位={st.median(sub):.1f}天 均值={st.mean(sub):.2f}天 "
              f"<=4天={sum(x<=4 for x in sub)}/{len(sub)} "
              f"<=7天={sum(x<=7 for x in sub)}/{len(sub)} 最长={max(sub)}天")
    all_days = [h[2] for h in holds]
    print(f"全部持有段 中位={st.median(all_days):.1f}天 均值={st.mean(all_days):.2f}天 "
          f"<=4天={sum(x<=4 for x in all_days)}/{len(all_days)} "
          f"<=7天={sum(x<=7 for x in all_days)}/{len(all_days)}")

    # 阶段收益（按成交价，未扣费）
    both = [h for h in holds if h[3] is not None and h[6] is not None]
    wins = [h for h in both if h[6] > h[3]]
    rets = [(h[6]/h[3] - 1) * 100 for h in both]
    print(f"买卖价均可见段: {len(both)}; 胜率={len(wins)/len(both)*100:.1f}%; "
          f"均值={st.mean(rets):+.2f}%; 中位={st.median(rets):+.2f}%; "
          f"最大={max(rets):+.2f}%; 最小={min(rets):+.2f}%")
    for label, code in (("股票160613", STOCK), ("债券511260", BOND)):
        sub = [(h[6]/h[3]-1)*100 for h in both if h[1] == code]
        if sub:
            print(f"  {label}: n={len(sub)} 胜率={sum(x>0 for x in sub)/len(sub)*100:.1f}% "
                  f"均值={st.mean(sub):+.2f}% 中位={st.median(sub):+.2f}%")

    # 完整组合收益（按每次切换的成交价连乘，未扣费；只作核验，不代表平台净值）
    nav = 1.0
    for h in both:
        nav *= (h[6] / h[3])
    print(f"按可见成交价连乘的可见窗口组合收益(未扣费、缺价段跳过): {(nav-1)*100:+.2f}%")

    # 按持有天数分布
    from collections import Counter
    print("持有天数分布:", dict(sorted(Counter(all_days).items())))

    # 导出 CSV
    with open("timing_events_transcribed.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["日期", "卖出代码", "卖出名称", "卖出成交价", "买入代码", "买入名称", "买入成交价", "方向"])
        for date, sc, sp, bc, bp in EVENTS:
            name_s = "鹏华盛世创新LOF" if sc == STOCK else "十年国债ETF国泰"
            name_b = "鹏华盛世创新LOF" if bc == STOCK else "十年国债ETF国泰"
            w.writerow([date, sc, name_s, "" if sp is None else f"{sp:.3f}",
                        bc, name_b, "" if bp is None else f"{bp:.3f}",
                        "股->债" if sc == STOCK else "债->股"])
    print("已导出 timing_events_transcribed.csv")


if __name__ == "__main__":
    main()
