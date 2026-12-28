#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试下载功能（不使用代理）
"""
import os
import sys
import time
sys.path.append('.')

from batch_download_all import download_stock_tencent, STOCK_DIR
import requests

# 临时修改代理设置，不使用代理
def fetch_tx_kline_no_proxy(tx_code, s, e, tries=3):
    """腾讯单段K线，不使用代理"""
    params = {'param': f'{tx_code},day,{s},{e},700,qfq'}
    for attempt in range(tries):
        # 轮换域名：主域名失败后自动用备用
        url = 'https://ifzq.gtimg.cn/appstock/app/fqkline/get'  # 直接使用主域名
        try:
            r = requests.get(url, params=params, timeout=20, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'Referer': 'https://gu.qq.com'})
            r.raise_for_status()
            j = r.json()
            dat = j.get('data', {})
            if isinstance(dat, dict):
                node = dat.get(tx_code, {})
                k = node.get('qfqday') or node.get('day') or []
                if k:
                    return k
            return []
        except Exception as e:
            print(f"请求异常 (尝试 {attempt+1}/{tries}): {e}")
            if attempt < tries - 1:
                time.sleep(0.8 * (attempt + 1))
    return None

def test_download_605507():
    """测试605507下载"""
    print("=== 测试605507下载 ===")
    
    code = '605507'
    tx_code = 'sh605507'
    
    # 检查输出文件
    out_file = os.path.join(STOCK_DIR, f'{code}_daily.csv')
    print(f"输出文件: {out_file}")
    print(f"文件存在: {os.path.exists(out_file)}")
    
    if os.path.exists(out_file):
        print("文件已存在，删除后重新下载")
        os.remove(out_file)
    
    print("开始下载...")
    start_time = time.time()
    
    # 手动实现下载逻辑
    allrows = {}
    ok = True
    
    # 使用新的分段配置
    from batch_download_all import TX_SEGMENTS
    print(f"使用分段配置: {len(TX_SEGMENTS)} 个分段")
    
    for i, (s, e) in enumerate(TX_SEGMENTS):
        print(f"  下载分段 {i+1}/{len(TX_SEGMENTS)}: {s} ~ {e}")
        k = fetch_tx_kline_no_proxy(tx_code, s, e)
        if k is None:
            print(f"  分段 {i+1} 下载失败")
            ok = False
            break
        for row in k:
            if len(row) >= 6:
                allrows[row[0]] = row
        print(f"  分段 {i+1} 完成，获得 {len(k)} 行数据")
    
    if not allrows:
        print("下载失败：没有获取到任何数据")
        return False
    
    print(f"总共获得 {len(allrows)} 行数据")
    
    # 处理数据
    rows = []
    prev_close = None
    for d in sorted(allrows.keys()):
        item = allrows[d]
        o, c, h, l, v = float(item[1]), float(item[2]), float(item[3]), float(item[4]), float(item[5])
        pct = round((c - prev_close) / prev_close * 100, 4) if prev_close else 0.0
        rows.append({'date': d, 'code': code, 'open': o, 'high': h, 'low': l, 'close': c,
                     'preclose': prev_close if prev_close else '', 'volume': v,
                     'pctChg': pct, 'adjustflag': 'qfq'})
        prev_close = c

    # 保存数据
    import pandas as pd
    df = pd.DataFrame(rows)
    df.to_csv(out_file, index=False, encoding='utf-8-sig')
    
    elapsed = time.time() - start_time
    print(f"下载完成: {len(df)} 行数据，耗时 {elapsed:.1f}秒")
    
    # 验证数据
    if len(df) > 0:
        print(f"起始日期: {df.iloc[0]['date']}")
        print(f"结束日期: {df.iloc[-1]['date']}")
        print("✅ 下载成功")
        return True
    else:
        print("❌ 下载失败：没有数据")
        return False

if __name__ == '__main__':
    success = test_download_605507()
    if success:
        print("\n🎉 下载测试成功！")
        print("现在可以使用以下命令进行正式下载：")
        print("python batch_download_all.py --type stock --shard 0/4")
        print("python batch_download_all.py --type stock --shard 1/4")
        print("python batch_download_all.py --type stock --shard 2/4")
        print("python batch_download_all.py --type stock --shard 3/4")
    else:
        print("\n❌ 下载测试失败！")