import time, glob, os
import pandas as pd, akshare as ak
fails=[]
for f in sorted(glob.glob('vq_data/*.csv')):
    c=os.path.basename(f)[:-4]
    sym=('sh' if c[0]=='5' else 'sz')+c
    ok=False
    for k in range(3):
        try:
            h=ak.stock_zh_a_hist_tx(symbol=sym,start_date='20050101',end_date='20261231',adjust='hfq')
            if h is None or len(h)<50: raise RuntimeError('empty')
            h['date']=pd.to_datetime(h['date']).dt.strftime('%Y-%m-%d')
            m=h[['date','close']].rename(columns={'close':'hfq'})
            d=pd.read_csv(f).drop(columns=['adj_close']).merge(m,on='date',how='left')
            miss=int(d.hfq.isna().sum())
            d['adj_close']=d['hfq'].fillna(d['close'])
            d=d.drop(columns=['hfq'])
            d.to_csv(f,index=False,encoding='utf-8-sig')
            ch=(d.adj_close/d.close).pct_change().abs()
            print(c,len(d),'miss',miss,'jumps>5%',int((ch>0.05).sum()),'last_ratio',round(d.adj_close.iloc[-1]/d.close.iloc[-1],3),flush=True)
            ok=True; break
        except Exception as e:
            time.sleep(2.0*(k+1))
    if not ok:
        fails.append(c); print(c,'FAIL',flush=True)
    time.sleep(0.2)
print('FAILS',fails)
