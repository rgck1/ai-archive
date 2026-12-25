#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
情绪状态机（第六维：市场情绪状态）
=====================================================================
来源：抖音博主「互相学习岂不快哉」野人观点日报（12-07~12-10）五态打分体系
      + 阿姆仕宽广度日报（R/TRIN/Vr）状态判定规则

设计原则（与工作台现有风控一致）：
1. 阈值全部集中在 DEFAULT_CONFIG，且每个阈值带 source 标注：
   - "博主明确口径"：从图中直接读出的数值（已在笔记中核实）
   - "常见做法补齐(待审计)"：博主未公开、按 A 股情绪周期通用做法补的默认值
2. 补齐的阈值是"可用默认值"，不是"已验证最优"——必须过 CSCV/PBO + 样本外
   审计后才能作为实盘信号；在此之前只作为风险侧门控/观察。
3. 缺数锁判定：关键字段缺失时该态不参与"确认"，避免半截数据误判。
4. 状态切换最小持续期：同向信号连续 N 日才切换（默认 2 日），防止单日脉冲。

五态：冰点 / 退潮 / 分歧 / 修复 / 过热
每态打分 = 命中条件数 / 该态条件总数（如 修复 3/4）
最终状态 = 取命中率最高且 >= 确认线 的态；若多态并列，按风控优先序裁决。
"""

import json
import os
from datetime import datetime

# =====================================================================
# 阈值配置（集中管理，便于审计/替换）
# =====================================================================
DEFAULT_CONFIG = {
    # ---------- 五态条件阈值 ----------
    # 每态: 条件列表 [(名称, 比较方式, 阈值, 方向, 来源)]
    # 方向: "high"=指标越高越命中; "low"=越低越命中; "range"=落在区间命中
    "states": {
        "冰点": {
            "confirm_hits": 2, "total": 4, "source": "确认线2/4=常见做法补齐(待审计)",
            "conditions": [
                {"name": "跌停家数", "key": "limit_down", "op": ">=", "value": 20, "source": "博主明确口径"},
                {"name": "上涨占比", "key": "up_ratio", "op": "<", "value": 15, "source": "博主明确口径(12-09/12-07)"},
                {"name": "上证跌幅", "key": "sh_pct", "op": "<=", "value": -3.0, "source": "博主明确口径(12-07)"},
                {"name": "创业板跌幅", "key": "cyb_pct", "op": "<=", "value": -3.0, "source": "博主明确口径(12-07)"},
            ],
            "risk_level": "high", "position_cap": 0.3,  # 冰点态仓位上限
        },
        "退潮": {
            "confirm_hits": 2, "total": 5, "source": "确认线2/5=常见做法补齐(待审计)",
            "conditions": [
                {"name": "额比Vr", "key": "vr", "op": "<", "value": 0.85, "source": "博主明确口径(12-09)"},
                {"name": "上证在MA20下方", "key": "sh_below_ma20", "op": "==", "value": True, "source": "博主明确口径(创业板口径)"},
                {"name": "创业板在MA20下方", "key": "cyb_below_ma20", "op": "==", "value": True, "source": "博主明确口径(创业板口径)"},
                {"name": "上涨占比", "key": "up_ratio", "op": "<", "value": 30, "source": "常见做法补齐(待审计)"},
                {"name": "炸板率", "key": "broken_rate", "op": ">", "value": 30, "source": "常见做法补齐(待审计)"},
            ],
            "risk_level": "high", "position_cap": 0.4,
        },
        "分歧": {
            "confirm_hits": 2, "total": 4, "source": "确认线2/4=常见做法补齐(待审计)",
            "conditions": [
                {"name": "涨停家数区间", "key": "limit_up", "op": "range", "low": 40, "high": 80, "source": "博主明确口径(12-09: 40~80)"},
                {"name": "上涨占比区间", "key": "up_ratio", "op": "range", "low": 40, "high": 60, "source": "常见做法补齐(待审计)"},
                {"name": "炸板率区间", "key": "broken_rate", "op": "range", "low": 20, "high": 35, "source": "常见做法补齐(待审计)"},
                {"name": "1进2晋级率区间", "key": "promo_1to2", "op": "range", "low": 15, "high": 25, "source": "常见做法补齐(待审计)"},
            ],
            "risk_level": "medium", "position_cap": 0.7,
        },
        "修复": {
            "confirm_hits": 3, "total": 4, "source": "确认线3/4=博主明确口径(12-08: 修复3/4才唯一可持有)",
            "conditions": [
                {"name": "涨停家数", "key": "limit_up", "op": ">=", "value": 80, "source": "博主明确口径"},
                {"name": "跌停家数", "key": "limit_down", "op": "<=", "value": 10, "source": "博主明确口径"},
                {"name": "上证收复MA20", "key": "sh_below_ma20", "op": "==", "value": False, "source": "博主明确口径"},
                {"name": "放量(额比Vr)", "key": "vr", "op": ">", "value": 1.0, "source": "博主明确口径(12-10: 额比1.021)"},
            ],
            "risk_level": "low", "position_cap": 1.0,
        },
        "过热": {
            "confirm_hits": 2, "total": 4, "source": "确认线2/4=常见做法补齐(待审计)",
            "conditions": [
                {"name": "上涨占比", "key": "up_ratio", "op": ">", "value": 80, "source": "博主明确口径(12-08: 93%>80%)"},
                {"name": "涨停家数", "key": "limit_up", "op": ">=", "value": 100, "source": "常见做法补齐(待审计)"},
                {"name": "额比Vr", "key": "vr", "op": ">", "value": 1.3, "source": "常见做法补齐(待审计)"},
                {"name": "炸板率", "key": "broken_rate", "op": ">", "value": 30, "source": "常见做法补齐(待审计)"},
            ],
            "risk_level": "medium", "position_cap": 0.6,  # 过热态锁定利润
        },
    },

    # ---------- 状态切换与确认规则 ----------
    "switch": {
        "min_consecutive_days": 2,       # 同向信号连续 N 日才切换
        "source_min_days": "博主明确口径(08/16/19: 切换需≥2日)",
        "risk_override": True,           # 风控态(冰点/退潮)可1日立即降级
        "source_risk_override": "常见做法补齐(待审计): 风控优先，宁可错杀",
        "no_state_hold_days": 3,         # 无任何态确认时，最多持有原态N日后转防守
        "source_no_state_hold": "常见做法补齐(待审计)",
    },

    # ---------- 辅助状态判定（原文提及但无量化定义） ----------
    "auxiliary": {
        "panic_day": {  # 恐慌日：OR 关系，任一命中即可
            "desc": "跌停>=20 OR 上涨占比<15% OR 上证/创业板跌幅<=-3%",
            "conditions": [
                {"key": "limit_down", "op": ">=", "value": 20},
                {"key": "up_ratio", "op": "<", "value": 15},
                {"key": "sh_pct", "op": "<=", "value": -3.0},
                {"key": "cyb_pct", "op": "<=", "value": -3.0},
            ],
            "source": "常见做法补齐(待审计): 原文只说'恐慌日已现'未给阈值",
        },
        "volume_confirm_day": {  # 放量确认日：额比>1.2 且 成交额>20日均
            "vr_min": 1.2,
            "amount_above_ma20": True,
            "source": "常见做法补齐(待审计): 原文只说'放量确认日未现'未给阈值",
        },
        "r_streak": {  # 连升3日：R>1.5 连续3日
            "r_threshold": 1.5,
            "days": 3,
            "source": "常见做法补齐(待审计): 原文'R>1.5 需连升3日'未定义连升",
        },
    },

    # ---------- 缺数锁判定 ----------
    "missing_lock": {
        "min_required_fields": ["limit_up", "limit_down", "up_ratio", "vr",
                                "sh_below_ma20", "cyb_below_ma20"],
        "max_missing": 2,  # 关键字段缺失>=2个则锁判定
        "source": "常见做法补齐(待审计): 原文'maxboard/炸板率缺数锁死3条判定'",
    },
}

# 风控优先序（多态并列时裁决）：冰点 > 退潮 > 过热 > 分歧 > 修复
RISK_PRIORITY = ["冰点", "退潮", "过热", "分歧", "修复"]
NO_STATE = "无明确状态"


def _compare(value, op, target, low=None, high=None):
    """安全比较：缺数返回 None（不参与判定）"""
    if value is None:
        return None
    try:
        if op == ">=":
            return float(value) >= float(target)
        if op == "<=":
            return float(value) <= float(target)
        if op == ">":
            return float(value) > float(target)
        if op == "<":
            return float(value) < float(target)
        if op == "==":
            return bool(value) == bool(target)
        if op == "range":
            return float(low) <= float(value) <= float(high)
    except (TypeError, ValueError):
        return None
    return None


class EmotionStateMachine:
    """情绪状态机：五态打分 + 最小持续期切换 + 仓位门控"""

    def __init__(self, config=None, config_path=None):
        self.config = config or DEFAULT_CONFIG
        if config_path and os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                self.config = json.load(f)
        self.current_state = NO_STATE
        self.state_history = []
        self._pending_state = None
        self._pending_days = 0
        self._no_state_days = 0
        self._r_history = []

    # ---------------- 单日打分 ----------------
    def score_day(self, snap):
        """
        对单日快照打分
        Args: snap (dict) 需含: limit_up, limit_down, up_ratio, vr, sh_pct,
              cyb_pct, sh_below_ma20, cyb_below_ma20, broken_rate, promo_1to2,
              amount_ma20(可选,放量确认用), r(可选)
        Returns: dict {state: {hits, total, ratio, detail, locked}}
        """
        # 缺数锁判定
        ml = self.config["missing_lock"]
        missing = [k for k in ml["min_required_fields"] if snap.get(k) is None]
        locked = len(missing) >= ml["max_missing"]

        results = {}
        for state, cfg in self.config["states"].items():
            hits, detail = 0, []
            for c in cfg["conditions"]:
                key = c["key"]
                val = snap.get(key)
                ok = _compare(val, c["op"], c.get("value"),
                              c.get("low"), c.get("high"))
                detail.append({
                    "cond": c["name"], "value": val, "op": c["op"],
                    "target": c.get("value", f"[{c.get('low')},{c.get('high')}]"),
                    "hit": ok, "source": c["source"],
                })
                if ok is True:
                    hits += 1
            results[state] = {
                "hits": hits,
                "total": cfg["total"],
                "ratio": round(hits / cfg["total"], 3),
                "confirm_hits": cfg["confirm_hits"],
                "confirmed": (not locked) and hits >= cfg["confirm_hits"],
                "locked": locked,
                "detail": detail,
            }
        return results, {"locked": locked, "missing": missing}

    # ---------------- 辅助判定 ----------------
    def check_auxiliary(self, snap):
        """恐慌日 / 放量确认日 / 连升3日"""
        aux = self.config["auxiliary"]
        out = {}

        # 恐慌日（OR）
        pc = aux["panic_day"]
        panic_hits = []
        for c in pc["conditions"]:
            ok = _compare(snap.get(c["key"]), c["op"], c["value"])
            if ok is True:
                panic_hits.append(c["key"])
        out["panic_day"] = {"hit": len(panic_hits) > 0, "triggers": panic_hits}

        # 放量确认日（AND）
        vc = aux["volume_confirm_day"]
        vr_ok = _compare(snap.get("vr"), ">", vc["vr_min"])
        amt_ok = (snap.get("amount_above_ma20") is True) if vc["amount_above_ma20"] else True
        out["volume_confirm_day"] = {"hit": bool(vr_ok and amt_ok),
                                     "vr": snap.get("vr"), "vr_min": vc["vr_min"],
                                     "amount_above_ma20": snap.get("amount_above_ma20")}

        # 连升3日（R>threshold 连续 days 日）
        rs = aux["r_streak"]
        r = snap.get("r")
        self._r_history.append(r)
        self._r_history = self._r_history[-rs["days"]:]
        streak = 0
        for v in reversed(self._r_history):
            if v is not None and float(v) > rs["r_threshold"]:
                streak += 1
            else:
                break
        out["r_streak"] = {"hit": streak >= rs["days"], "streak": streak,
                           "needed": rs["days"], "r_threshold": rs["r_threshold"],
                           "r": r}

        return out

    # ---------------- 状态裁决 ----------------
    def _resolve_state(self, scores):
        """取命中率最高且确认的态；并列按风控优先序"""
        confirmed = [(s, d["ratio"]) for s, d in scores.items() if d["confirmed"]]
        if not confirmed:
            return NO_STATE
        max_ratio = max(r for _, r in confirmed)
        tied = [s for s, r in confirmed if abs(r - max_ratio) < 1e-9]
        if len(tied) == 1:
            return tied[0]
        for s in RISK_PRIORITY:
            if s in tied:
                return s
        return tied[0]

    # ---------------- 单日推进（含最小持续期） ----------------
    def update(self, snap):
        """
        输入当日快照，返回状态决策（含是否切换、仓位上限）
        """
        date = snap.get("date") or datetime.now().strftime("%Y-%m-%d")
        scores, meta = self.score_day(snap)
        aux = self.check_auxiliary(snap)
        resolved = self._resolve_state(scores)

        sw = self.config["switch"]
        switched = False
        reason = ""

        if resolved == NO_STATE:
            self._no_state_days += 1
            if self._no_state_days >= sw["no_state_hold_days"] and self.current_state != NO_STATE:
                self.current_state = NO_STATE
                switched = True
                reason = f"连续{self._no_state_days}日无明确状态→转防守"
            else:
                reason = f"无明确状态，暂持原态({self.current_state})"
            self._pending_state, self._pending_days = None, 0
        elif resolved == self.current_state:
            self._pending_state, self._pending_days = None, 0
            self._no_state_days = 0
            reason = "状态延续"
        else:
            # 新状态出现，判断是否需要立即切换
            new_cfg = self.config["states"].get(resolved, {})
            is_risk = new_cfg.get("risk_level") == "high"
            if is_risk and sw["risk_override"]:
                # 风控态立即降级
                self.current_state = resolved
                switched = True
                reason = "风控态1日立即降级"
                self._pending_state, self._pending_days = None, 0
            else:
                # 非风控态需连续 N 日确认
                if self._pending_state == resolved:
                    self._pending_days += 1
                else:
                    self._pending_state, self._pending_days = resolved, 1
                if self._pending_days >= sw["min_consecutive_days"]:
                    self.current_state = resolved
                    switched = True
                    reason = f"同向连续{self._pending_days}日→切换确认"
                    self._pending_state, self._pending_days = None, 0
                else:
                    reason = f"候选态{resolved}({self._pending_days}/{sw['min_consecutive_days']}日)，暂不切换"
            self._no_state_days = 0

        # 仓位上限：取当前态的 position_cap；风控态叠加辅助信号收紧
        cap_cfg = self.config["states"].get(self.current_state, {})
        cap = cap_cfg.get("position_cap", 1.0)
        if aux["panic_day"]["hit"]:
            cap = min(cap, 0.3)
        if not aux["volume_confirm_day"]["hit"] and self.current_state == "修复":
            cap = min(cap, 0.7)  # 修复未放量不加仓（博主明确口径）

        decision = {
            "date": date,
            "state": self.current_state,
            "resolved": resolved,
            "switched": switched,
            "reason": reason,
            "position_cap": round(cap, 2),
            "scores": {s: {"hits": d["hits"], "total": d["total"],
                           "ratio": d["ratio"], "confirmed": d["confirmed"]}
                       for s, d in scores.items()},
            "auxiliary": aux,
            "meta": meta,
        }
        self.state_history.append(decision)
        return decision

    def get_position_gate(self):
        """供 risk_management.py 调用的仓位门控接口"""
        return {
            "state": self.current_state,
            "position_cap": self.config["states"].get(self.current_state, {}).get("position_cap", 1.0),
            "history_len": len(self.state_history),
        }

    def save_config(self, path="emotion_state_config.json"):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)


# =====================================================================
# 自测：用博主 4 个真实案例验证阈值补齐后的判定
# =====================================================================
def _self_test():
    print("=" * 70)
    print("情绪状态机自测（博主真实案例）")
    print("=" * 70)

    # 案例来自 analysis_notes.md 的实测数据
    cases = [
        {
            "date": "2026-12-08", "tag": "15号: 修复3/4(唯一可持有态)",
            "limit_up": 111, "limit_down": 10, "up_ratio": 93, "vr": 0.951,
            "sh_pct": 1.08, "cyb_pct": -1.16,
            "sh_below_ma20": False, "cyb_below_ma20": True,
            "broken_rate": 25, "promo_1to2": 26, "r": 16.776,
            "amount_above_ma20": False,
        },
        {
            "date": "2026-12-09", "tag": "11号: 冰点1/4/退潮0/5(无明确态)",
            "limit_up": 55, "limit_down": 12, "up_ratio": 18, "vr": 0.867,
            "sh_pct": -0.12, "cyb_pct": -1.94,
            "sh_below_ma20": False, "cyb_below_ma20": True,
            "broken_rate": 21, "promo_1to2": 14, "r": 0.229,
            "amount_above_ma20": False,
        },
        {
            "date": "2026-12-10", "tag": "07号: 修复2/4(最高态但不确认)",
            "limit_up": 62, "limit_down": 6, "up_ratio": 83, "vr": 1.021,
            "sh_pct": 0.49, "cyb_pct": -0.09,
            "sh_below_ma20": False, "cyb_below_ma20": True,
            "broken_rate": 28, "promo_1to2": 24, "r": 5.941,
            "amount_above_ma20": True,
        },
        {
            "date": "2026-12-07", "tag": "19号: 冰点1/4/退潮1/5(无明确态)",
            "limit_up": 53, "limit_down": 49, "up_ratio": 27, "vr": 0.965,
            "sh_pct": -0.50, "cyb_pct": -2.25,
            "sh_below_ma20": True, "cyb_below_ma20": True,
            "broken_rate": 30, "promo_1to2": 12, "r": 0.229,
            "amount_above_ma20": False,
        },
        # 连续2日模拟：验证最小持续期切换
        {
            "date": "2026-12-11", "tag": "模拟: 强修复第1日(候选)",
            "limit_up": 95, "limit_down": 5, "up_ratio": 70, "vr": 1.25,
            "sh_pct": 1.2, "cyb_pct": 1.5,
            "sh_below_ma20": False, "cyb_below_ma20": False,
            "broken_rate": 18, "promo_1to2": 30, "r": 3.5,
            "amount_above_ma20": True,
        },
        {
            "date": "2026-12-12", "tag": "模拟: 强修复第2日(应切换)",
            "limit_up": 110, "limit_down": 4, "up_ratio": 75, "vr": 1.30,
            "sh_pct": 1.5, "cyb_pct": 1.8,
            "sh_below_ma20": False, "cyb_below_ma20": False,
            "broken_rate": 16, "promo_1to2": 32, "r": 4.0,
            "amount_above_ma20": True,
        },
    ]

    # Part A: 单日打分核对（每个案例独立实例，避免跨日状态干扰）
    print("\n【Part A】单日打分核对（对照博主标注）")
    print("-" * 70)
    for c in cases[:4]:
        sm = EmotionStateMachine()
        scores, meta = sm.score_day(c)
        aux = sm.check_auxiliary(c)
        s = " ".join(f"{k}{v['hits']}/{v['total']}" for k, v in scores.items())
        print(f"{c['date']} {c['tag']}")
        print(f"  打分: {s}")
        print(f"  辅助: 恐慌日={aux['panic_day']['hit']} 放量确认={aux['volume_confirm_day']['hit']}")

    # Part B: 连续切换逻辑（用一个实例按时间正序推进）
    print("\n【Part B】状态切换最小持续期验证（时间正序）")
    print("-" * 70)
    seq = [
        {"date": "2026-12-07", "tag": "退潮态(风控1日降级)",
         "limit_up": 53, "limit_down": 49, "up_ratio": 27, "vr": 0.965,
         "sh_pct": -0.50, "cyb_pct": -2.25, "sh_below_ma20": True, "cyb_below_ma20": True,
         "broken_rate": 30, "promo_1to2": 12, "r": 0.229, "amount_above_ma20": False},
        {"date": "2026-12-11", "tag": "强修复第1日(应维持候选)",
         "limit_up": 95, "limit_down": 5, "up_ratio": 70, "vr": 1.25,
         "sh_pct": 1.2, "cyb_pct": 1.5, "sh_below_ma20": False, "cyb_below_ma20": False,
         "broken_rate": 18, "promo_1to2": 30, "r": 3.5, "amount_above_ma20": True},
        {"date": "2026-12-12", "tag": "强修复第2日(应切换)",
         "limit_up": 110, "limit_down": 4, "up_ratio": 75, "vr": 1.30,
         "sh_pct": 1.5, "cyb_pct": 1.8, "sh_below_ma20": False, "cyb_below_ma20": False,
         "broken_rate": 16, "promo_1to2": 32, "r": 4.0, "amount_above_ma20": True},
    ]
    sm = EmotionStateMachine()
    for c in seq:
        d = sm.update(c)
        print(f"{c['date']} {c['tag']}: resolved={d['resolved']} state={d['state']} "
              f"切换={d['switched']} 仓位={d['position_cap']} | {d['reason']}")

    print("\n" + "=" * 70)
    print("自测完成。配置已保存到 emotion_state_config.json")
    sm.save_config(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "emotion_state_config.json"))


if __name__ == "__main__":
    _self_test()
