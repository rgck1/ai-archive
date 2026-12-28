# -*- coding: utf-8 -*-
"""投资台波段页「工程与口径问题」修复的函数级回归验证。

不连线上服务、不改生产日志：把 server.py 的日志路径临时指向临时文件，
逐项验证 _cond_triple 新口径、冷却/额度留痕、建仓快照与真实池子台账。
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile

SRC = r"D:/我的工作台/投资工作台_full/src"
SERVER = os.path.join(SRC, "server.py")
HTML = os.path.join(SRC, "index.html")

sys.path.insert(0, SRC)
spec = importlib.util.spec_from_file_location("invest_server_verify", SERVER)
m = importlib.util.module_from_spec(spec)
sys.modules["invest_server_verify"] = m
spec.loader.exec_module(m)

OK = []


def check(name, got, expect):
    good = (got == expect)
    OK.append((name, good, got, expect))
    print(("PASS " if good else "FAIL ") + name + "  got=" + repr(got) + " expect=" + repr(expect))


# ---------- 1) _cond_triple 旧 6 例向后兼容 ----------
ct = m._cond_triple
cases = [
    ("stop_priority", (9.5, 10, 11, 9.8), "stop"),
    ("buy_only", (9.8, 10, 11, 9.0), "buy"),
    ("target", (11.2, 10, 11, 9.0), "target"),
    ("none", (10.4, 10, 11, 9.0), None),
    ("not_ready", (10.4, None, None, None), "not_ready"),
    ("no_price", (None, 10, 11, 9.0), None),
]
for name, args, exp in cases:
    check("compat." + name, ct(*args)[0], exp)

# ---------- 2) _cond_triple 新口径：held / action / urgency ----------
# 持仓回踩买点但 _swing_plan 未判加仓 -> 不判 buy
check("held.no_buy_on_pullback",
      ct(9.8, 10, 11, 9.0, held=True, action="持有", urgency="hold")[0], None)
# 持仓已判加仓并触及买点 -> add
check("held.add",
      ct(9.8, 10, 11, 9.0, held=True, action="加仓", urgency="now")[0], "add")
# 持仓已判减仓（即使未触止损/目标）-> trim
check("held.trim",
      ct(10.4, 10, 11, 9.0, held=True, action="减仓", urgency="now")[0], "trim")
# 持仓已判清仓（破 MA60 但价高于 stop）-> clear
check("held.clear",
      ct(9.6, 10, 11, 9.0, held=True, action="清仓", urgency="now")[0], "clear")
# 持仓止损仍生效
check("held.stop_when_hold",
      ct(8.9, 10, 11, 9.0, held=True, action="持有", urgency="hold")[0], "stop")
# 非持仓加仓动作不影响 buy
check("nonheld.buy",
      ct(9.8, 10, 11, 9.0, held=False, action="观察", urgency="wait")[0], "buy")

# ---------- 3) _swing_freq_ctrl 日志扩展 ----------
tmp = tempfile.mkdtemp(prefix="swing_verify_")
orig_log = m._SWING_LOG_PATH
m._SWING_LOG_PATH = os.path.join(tmp, "swing_signal_log.json")
try:
    # 首次调用：新信号写入 last / entry_snap / ledger
    rows1 = [
        dict(code="600001", name="甲", price=9.8, band_lo2=10.0, target=11.0,
             stop=9.0, ma20=11.0, ma60=10.5, sigma20=0.06, action="加仓",
             urgency="now", held=False),
        dict(code="600002", name="乙", price=9.7, band_lo2=10.0, target=11.0,
             stop=9.0, ma20=11.0, ma60=10.5, sigma20=0.06, action="加仓",
             urgency="now", held=False),
    ]
    used1 = m._swing_freq_ctrl(rows1, ctx={"cash": 48825, "held_n": 3})
    check("freq.first_used", used1, 2)
    check("freq.snap_created", sorted((m._load_swing_log()["entry_snap"]).keys()), ["600001", "600002"])
    check("freq.ledger_created", len(m._load_swing_log()["ledger"]), 2)
    check("freq.snap_price", m._load_swing_log()["entry_snap"]["600001"]["stop"], 9.0)
    check("freq.freq_hint_dynamic", ("可用现金 48,825 元、持仓 3 只" in rows1[0].get("freq_hint", "")), True)

    # 同日重复调用：被冷却 -> 降级观察 + suppressed 留痕 + 原快照不被覆盖
    rows2 = [
        dict(code="600001", name="甲", price=9.6, band_lo2=10.0, target=11.0,
             stop=9.0, ma20=11.0, ma60=10.5, sigma20=0.06, action="加仓",
             urgency="now", held=False),
    ]
    used2 = m._swing_freq_ctrl(rows2, ctx={"cash": 40000, "held_n": 4})
    check("freq.cooldown_no_new", used2, 2)
    check("freq.cooldown_downgraded", rows2[0]["action"], "观察")
    check("freq.cooldown_suppressed", m._load_swing_log()["suppressed"][-1]["reason"], "cooldown")
    check("freq.cooldown_snap_kept", m._load_swing_log()["entry_snap"]["600001"]["price"], 9.8)

    # 台账回填：模拟同日后续刷新（同日去重，取最新价 10.29 → +5%）
    rows3 = [dict(code="600001", name="甲", price=10.29, held=True, action="持有", urgency="hold")]
    m._swing_freq_ctrl(rows3, ctx={"cash": 40000, "held_n": 4})
    led = m._load_swing_log()["ledger"]
    e1 = [e for e in led if e["code"] == "600001"][0]
    check("freq.ledger_ret", e1["ret_pct"], 5.0)
    check("freq.ledger_obs", len(e1["obs"]), 1)
finally:
    m._SWING_LOG_PATH = orig_log

# ---------- 4) 前端合并产物口径锚点 ----------
html = open(HTML, "r", encoding="utf-8").read()
check("ui.cond_th_renamed", "条件单 触发/目标/止损" in html, True)
check("ui.old_cond_th_gone", "条件单 买/标/损" in html, False)
check("ui.old_intervene_gone", "介入区间" in html, False)
check("ui.observe_band", "观察区" in html, True)
check("ui.action_badges", all(x in html for x in ("cond-clear", "cond-trim", "cond-add",
                                                  'add: "加仓"', 'trim: "减仓"', 'clear: "清仓"')), True)
check("ui.entry_snap", "entry_snap" in html and "建仓 " in html, True)
check("ui.ledger_hint", "池子台账" in html, True)
check("srv.levels_text", "观察区 MA20-1σ ~ MA20+0.5σ（仅展示、非买点）" in open(SERVER, encoding="utf-8").read(), True)

# ---------- 5) 前后端 condTripleOf 一致性（node 直接执行片段） ----------
js = r'''
const src = require("fs").readFileSync(process.argv[1], "utf8");
const a = src.indexOf("function condTripleOf(");
const b = src.indexOf("function condCellHtml(", a);
const fn = src.slice(a, b) + "\nmodule.exports = condTripleOf;";
const mod = { exports: {} };
new Function("module", "exports", fn)(mod, mod.exports);
const f = mod.exports;
const cases = [
  [{price:9.5, band_lo2:10, target:11, stop:9.8}, null, "stop"],
  [{price:9.8, band_lo2:10, target:11, stop:9.0}, null, "buy"],
  [{price:11.2, band_lo2:10, target:11, stop:9.0}, null, "target"],
  [{price:10.4, band_lo2:10, target:11, stop:9.0}, null, null],
  [{price:10.4, band_lo2:null, target:null, stop:null}, null, null],
  [{price:null, band_lo2:10, target:11, stop:9.0}, null, null],
  [{price:9.8, band_lo2:10, target:11, stop:9.0, held:true, action:"持有", urgency:"hold"}, null, null],
  [{price:9.8, band_lo2:10, target:11, stop:9.0, held:true, action:"加仓", urgency:"now"}, null, "add"],
  [{price:10.4, band_lo2:10, target:11, stop:9.0, held:true, action:"减仓", urgency:"now"}, null, "trim"],
  [{price:9.6, band_lo2:10, target:11, stop:9.0, held:true, action:"清仓", urgency:"now"}, null, "clear"],
  [{price:8.9, band_lo2:10, target:11, stop:9.0, held:true, action:"持有", urgency:"hold"}, null, "stop"],
];
const bad = cases.filter(c => (f(c[0], c[1]).trigger) !== c[2]);
console.log(JSON.stringify({n: cases.length, bad: bad.map(x => [x[2], f(x[0], x[1]).trigger])}));
'''
r = subprocess.run(["node", "-e", js, os.path.join(SRC, "parts/30-script/10-render.html")],
                   capture_output=True, text=True, encoding="utf-8")
if r.returncode != 0:
    check("js.condTripleOf", "node error: " + r.stderr[:300], "all ok")
else:
    res = json.loads(r.stdout.strip().splitlines()[-1])
    check("js.condTripleOf", res["bad"], [])

failed = [x for x in OK if not x[1]]
print("\nTOTAL %d  FAILED %d" % (len(OK), len(failed)))
sys.exit(1 if failed else 0)
