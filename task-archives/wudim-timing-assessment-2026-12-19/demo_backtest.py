# -*- coding: utf-8 -*-
"""
引擎自检 demo：双均线择时（非"五维择时"原策略）
目的：验证工作台回测链路可跑通、绩效口径正确，演示风险检查方法。
口径遵循 _shared/data-contracts.md 与 a-share-backtest-engine：
  收盘确认信号 -> 次日开盘成交 -> 100股整手 -> 佣金0.025% + 滑点0.05%/边 + 卖出印花税0.1%
"""
import csv, math, json

INIT = 1_000_000.0
COMM = 0.00025   # 佣金双边
SLIP = 0.0005    # 滑点每边
STAMP = 0.001    # 卖出印花税
LOT = 100

def load(path):
    rows=[]
    with open(path,encoding='utf-8') as f:
        for r in csv.DictReader(f):
            rows.append({'date':r['date'],'open':float(r['open']),'close':float(r['close'])})
    return rows

def signal(rows, i, fast=20, slow=60):
    """只用 i 及之前的数据，收盘确认。避免未来函数。"""
    if i < slow: return 0
    ma_f = sum(x['close'] for x in rows[i-fast+1:i+1])/fast
    ma_s = sum(x['close'] for x in rows[i-slow+1:i+1])/slow
    return 1 if ma_f > ma_s else 0

def run(rows, fast=20, slow=60):
    cash=INIT; shares=0; prev_sig=0; trades=[]
    equity=[]
    for i,r in enumerate(rows):
        # 用 i-1 收盘的信号，在 i 开盘成交（无未来函数）
        sig = signal(rows, i-1, fast, slow) if i>0 else 0
        px_open = r['open']
        if sig==1 and prev_sig==0:  # 买入
            buy_px = px_open*(1+SLIP)
            qty = math.floor(cash/(buy_px*LOT))*LOT
            if qty>0:
                cost = qty*buy_px*(1+COMM)
                cash -= cost; shares += qty
                trades.append({'date':r['date'],'side':'B','px':round(buy_px,4),'qty':qty})
        elif sig==0 and prev_sig==1 and shares>0:  # 卖出
            sell_px = px_open*(1-SLIP)
            proceeds = shares*sell_px*(1-COMM-STAMP)
            cash += proceeds
            trades.append({'date':r['date'],'side':'S','px':round(sell_px,4),'qty':shares})
            shares=0
        prev_sig=sig
        equity.append({'date':r['date'],'eq':cash+shares*r['close']})

    # 绩效指标
    rets=[equity[i]['eq']/equity[i-1]['eq']-1 for i in range(1,len(equity))]
    total_ret=equity[-1]['eq']/INIT-1
    years=len(rows)/252
    ann_ret=(1+total_ret)**(1/years)-1
    peak=equity[0]['eq']; mdd=0
    for e in equity:
        peak=max(peak,e['eq']); mdd=max(mdd,(peak-e['eq'])/peak)
    mu=sum(rets)/len(rets); sd=math.sqrt(sum((x-mu)**2 for x in rets)/(len(rets)-1)) if len(rets)>1 else 1e-9
    sharpe=(mu*252-0.02)/(sd*math.sqrt(252)) if sd>0 else 0
    # 胜率：配对买卖，按卖出相对买入成本
    wins=0; paired=0; buy=None
    for t in trades:
        if t['side']=='B': buy=t['px']*(1+COMM)
        else:
            if buy: paired+=1; 
            if buy and t['px']*(1-COMM-STAMP)>buy: wins+=1
            buy=None
    winrate=wins/paired if paired else 0
    return {
        'params':{'fast':fast,'slow':slow},
        '区间':f"{rows[0]['date']}~{rows[-1]['date']}",'交易日':len(rows),
        '总收益%':round(total_ret*100,2),'年化收益%':round(ann_ret*100,2),
        '最大回撤%':round(mdd*100,2),'夏普比率':round(sharpe,3),
        '胜率%':round(winrate*100,2),'买入次数':sum(1 for t in trades if t['side']=='B'),
        '配对交易数':paired,'期末权益':round(equity[-1]['eq'],2)
    }, equity, trades

def buyhold(rows):
    e0=INIT; shares=math.floor(INIT/(rows[0]['open']*(1+SLIP)*LOT))*LOT
    cash=e0-shares*rows[0]['open']*(1+SLIP)*(1+COMM)
    eq=[{'date':r['date'],'eq':cash+shares*r['close']} for r in rows]
    total=eq[-1]['eq']/INIT-1; years=len(rows)/252
    ann=(1+total)**(1/years)-1
    peak=eq[0]['eq']; mdd=0
    for x in eq:
        peak=max(peak,x['eq']); mdd=max(mdd,(peak-x['eq'])/peak)
    return {'总收益%':round(total*100,2),'年化收益%':round(ann*100,2),'最大回撤%':round(mdd*100,2)}

if __name__=='__main__':
    rows=load('demo_510050_qfq.csv')
    # 样本内/外切分：前70%训练，后30%检验（过拟合检查）
    split=int(len(rows)*0.7)
    train,test=rows[:split],rows[split:]
    out={}
    out['双均线20/60_全样本'],eq1,tr1=run(rows)
    out['双均线20/60_样本内'],eqt,_=run(train)
    out['双均线20/60_样本外'],eqs,_=run(test)
    out['买入持有_全样本']=buyhold(rows)
    # 参数敏感性（过拟合检查）：邻近参数表现是否稳定
    sens={}
    for f,s in [(10,30),(20,60),(30,90),(25,50),(15,45)]:
        r,_,_=run(rows,f,s)
        sens[f'{f}/{s}']={'总收益%':r['总收益%'],'最大回撤%':r['最大回撤%'],'夏普':r['夏普比率']}
    out['参数敏感性']=sens
    print(json.dumps(out,ensure_ascii=False,indent=2))
    with open('demo_backtest_result.json','w',encoding='utf-8') as f:
        json.dump(out,f,ensure_ascii=False,indent=2)
