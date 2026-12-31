#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「调仓节律」校准模板参数：只用记录可观测的频率/持有期做目标，不用收益挑参数。"""
import copy
import itertools
import json
import math
from datetime import date
from pathlib import Path

import vq_templates as T
import vq_batch_run as B

OUT = Path(__file__).parent

# 目标节律：来自各策略真实调仓记录（切换次数/年、持有自然日中位→交易日）
TARGET = {
    "S01": dict(sw=15.2, hold=4 * 0.70, src="77 次切换 / 5.05 年；持有中位 4 自然日"),
    "S02": dict(sw=29.8, hold=7 * 0.70, src="67 次切换 / 2.245 年；持有中位 7 自然日"),
    "S03": dict(sw=18.2, hold=1 * 0.70, src="平台 18.2 次/年；60% 回合 1 天"),
    "S04": dict(sw=36.0, hold=4 * 0.70, src="平台 36 次/年；调仓间隔中位 4 天"),
    "S05": dict(sw=24.2, hold=4 * 0.70, src="平台 24.2 次/年；间隔中位 6/1 天"),
    "S06": dict(sw=12.0, hold=15 * 0.70, src="平台 12 次/年；间隔中位 15 天"),
    "S07": dict(sw=3.0, hold=66 * 0.70, src="平台 3 次/年；间隔中位 66 天"),
    "S08": dict(sw=16.0, hold=11 * 0.70, src="平台 16 次/年；间隔中位 11 天"),
    "S09": dict(sw=8.0, hold=35 * 0.70, src="平台 8 次/年；间隔中位 35 天"),
    "S10": dict(sw=4.0, hold=64 * 0.70, src="平台 4 次/年；间隔中位 64 天"),
}

GRIDS = {
    "S02": dict(lookback=[5, 10, 20, 30, 40], freq=["daily", "weekly"]),
    "S03": dict(rsi_slow=[6, 14], entry=[15, 20, 25, 30, 40], rsi_exit=[55, 65, 75, 85],
                max_hold=[3, 5, 10, 20]),
    "S04": dict(lookback=[3, 5, 10, 15, 20, 30, 40, 60], freq=["daily", "weekly"]),
    "S05": dict(lookback=[3, 5, 10, 20, 40, 60], freq=["daily", "weekly"]),
    "S06": dict(lookback=[5, 10, 20, 30, 40, 60], freq=["daily", "weekly"]),
    "S07": dict(lookback=[40, 60, 90, 120, 180, 250], freq=["daily", "weekly", "monthly"]),
    "S08": dict(lookback=[5, 10, 20, 30, 40, 60], freq=["daily", "weekly"]),
    "S09": dict(lookback=[10, 20, 30, 40, 60], freq=["10", "20", "monthly"]),
    "S10": dict(window=[40, 60, 90, 120], entry_z=[0.8, 1.0, 1.25], exit_z=[0.8, 1.0, 1.25],
                freq=["weekly", "daily"]),
}


rhythm = B.rhythm


def main():
    chosen = {}
    for spec in T.SPECS:
        sid = spec["id"]
        if sid not in GRIDS:
            chosen[sid] = {}
            continue
        grid = GRIDS[sid]
        keys = list(grid)
        best = None
        rows = []
        for combo in itertools.product(*[grid[k] for k in keys]):
            over = dict(zip(keys, combo))
            sp = copy.deepcopy(spec)
            params_over = {k: v for k, v in over.items() if k != "freq"}
            sp["params"].update(params_over)
            if "freq" in over:
                sp["freq"] = over["freq"]
            try:
                res, _, _ = B.run_template(sp)
                sw, hold = rhythm(res)
            except Exception as e:  # noqa
                continue
            tg = TARGET[sid]
            # 以「调仓次数/年」为主校准目标（记录可直接数出），持有期只作 1/4 权重的辅助项
            dist = abs(math.log((sw + 0.5) / (tg["sw"] + 0.5))) + 0.25 * abs(math.log((hold + 0.5) / (tg["hold"] + 0.5)))
            rows.append((dist, over, sw, hold, res["summary"]["annual_return"], res["summary"]["max_drawdown"]))
        rows.sort(key=lambda r: r[0])
        d, over, sw, hold, ann, mdd = rows[0]
        chosen[sid] = {"override": over, "reb_per_year": round(sw, 1), "avg_hold_days": round(hold, 1),
                       "target_sw": TARGET[sid]["sw"], "target_hold": round(TARGET[sid]["hold"], 1),
                       "annual": ann, "mdd": mdd, "n_candidates": len(rows)}
        print(sid, "->", over, f"sw={sw:.1f}/{TARGET[sid]['sw']} hold={hold:.1f}/{TARGET[sid]['hold']:.1f} "
                                f"ann={ann*100:.1f}% mdd={mdd*100:.1f}%", flush=True)
    with open(OUT / "vq_calibrated.json", "w", encoding="utf-8") as f:
        json.dump(chosen, f, ensure_ascii=False, indent=1)
    print("saved vq_calibrated.json")


if __name__ == "__main__":
    main()
