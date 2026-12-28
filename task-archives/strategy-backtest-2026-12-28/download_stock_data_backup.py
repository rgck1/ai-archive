#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
备用下载方案 - 使用多个接口，自动切换
"""

import sys
import os
import json
import time
import concurrent.futures
from datetime import datetime
import pandas as pd
import requests

# 添加当前目录到路径
sys.path.append('.')

from batch_download_all import load_universe, STOCK_DIR, to_tx_code, BS_FIELDS, TX_HOSTS, TX_HEADERS

def download_stock_tencent(code, start_date, end_date):
    """使用腾讯财经API下载"""
    try:
        tx_code = to_tx_code(code)
        
        # 分段下载（每段最多700天）
        data_list = []
        current_date = datetime.strptime(start_date, '%Y-%m-%d')
        end_date_dt = datetime.strptime(end_date, '%Y-%m-%d')
        
        while current_date <= end_date_dt:
            segment_end = min(current_date.replace(year=current_date.year + 1) - pd.Timedelta(days=1), end_date_dt)
            
            params = {'param': f'{tx_code},day,{current_date.strftime("%Y-%m-%d")},{segment_end.strftime("%Y-%m-%d")},700,qfq'}
            
            # 尝试多个域名
            for url in TX_HOSTS:
                try:
                    r = requests.get(url, params=params, timeout=10, headers=TX_HEADERS)
                    if r.status_code == 200:
                        j = r.json()
                        if j and 'data' in j and j['data']:
                            for item in j['data']:
                                data_list.append(item)
                        break
                except:
                    continue
            
            current_date = segment_end.replace(year=segment_end.year + 1)
            time.sleep(0.05)  # 减少延迟
        
        if data_list:
            df = pd.DataFrame(data_list)
            return df
        else:
            return None
            
    except Exception as e:
        print(f"腾讯API下载 {code} 失败: {e}")
        return None

def download_stock_sina(code, start_date, end_date):
    """使用新浪财经API下载"""
    try:
        # 转换新浪格式
        if code.startswith(('00', '30', '300')):
            sina_code = f'{code}.sz'
        else:
            sina_code = f'{code}.sh'
        
        url = f'http://finance.sina.com.cn/realstock/company/{sina_code}/data.shtml'
        
        # 这里需要解析新浪的页面，比较复杂
        # 简化版本：直接获取历史数据
        data_url = f'http://hq.sinajs.cn/list={sina_code}'
        
        r = requests.get(data_url, timeout=10)
        if r.status_code == 200:
            # 解析实时数据，不是历史数据
            # 实际实现需要更复杂的解析
            pass
        
        return None
            
    except Exception as e:
        print(f"新浪API下载 {code} 失败: {e}")
        return None

def download_stock_netEase(code, start_date, end_date):
    """使用网易财经API下载"""
    try:
        # 网易API格式
        if code.startswith(('00', '30', '300')):
            netease_code = f'{code}'
        else:
            netease_code = f'{code}'
        
        url = f'http://api.money.126.net/data/stock/history/history.do?symbol={netease_code}&format=json&begin={start_date.replace("-", "")}&end={end_date.replace("-", "")}'
        
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if data and data.get('data'):
                df = pd.DataFrame(data['data'])
                return df
        
        return None
            
    except Exception as e:
        print(f"网易API下载 {code} 失败: {e}")
        return None

def download_with_fallback(code, start_date, end_date):
    """使用多个接口，自动切换"""
    # 按优先级尝试不同接口
    interfaces = [
        ('腾讯', download_stock_tencent),
        ('网易', download_stock_netEase),
        ('新浪', download_stock_sina),
    ]
    
    for name, func in interfaces:
        print(f"尝试使用{name}API下载 {code}")
        result = func(code, start_date, end_date)
        
        if result is not None and len(result) > 0:
            print(f"  {name}API成功下载 {code}")
            return result
        
        print(f"  {name}API失败，尝试下一个")
        time.sleep(1)  # 接口切换延迟
    
    print(f"所有接口都失败了 {code}")
    return None

def download_missing_stock_data_backup():
    """使用备用方案下载股票数据"""
    print("===== 开始使用备用方案下载需要补充2007-2018年数据的股票 =====")
    
    # 加载股票池
    stocks = load_universe('stock')
    
    # 找出需要补充的股票（只取前100个测试）
    need_download_stocks = []
    for stock in stocks[:100]:  # 先测试100只
        code = stock['code']
        file_path = os.path.join(STOCK_DIR, f'{code}_daily.csv')
        
        if os.path.exists(file_path):
            try:
                df = pd.read_csv(file_path)
                start_date = df.iloc[0]['date']
                
                if start_date > '2007-01-01':
                    need_download_stocks.append({
                        'code': code,
                        'name': stock.get('name', 'N/A'),
                        'start_date': start_date,
                        'file_path': file_path
                    })
            except Exception as e:
                continue
    
    print(f"需要补充的股票数量: {len(need_download_stocks)}")
    
    total = len(need_download_stocks)
    success = 0
    fail = 0
    
    start_time = time.time()
    
    # 使用较少的并发线程，避免被封IP
    max_workers = 5
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(download_with_fallback, stock['code'], '2007-01-01', stock['start_date']) 
                  for stock in need_download_stocks]
        
        for i, future in enumerate(concurrent.futures.as_completed(futures)):
            result = future.result()
            code = need_download_stocks[i]['code']
            
            if i % 10 == 0 or i == total - 1:
                elapsed = time.time() - start_time
                print(f"  进度 {i+1}/{total} | 成功{success} 失败{fail} | 耗时{elapsed:.0f}s")
            
            if result is not None and len(result) > 0:
                success += 1
                # 合并数据（简化版本）
                try:
                    existing_df = pd.read_csv(need_download_stocks[i]['file_path'])
                    combined_df = pd.concat([result, existing_df])
                    combined_df = combined_df.drop_duplicates(subset=['date'], keep='first')
                    combined_df = combined_df.sort_values('date')
                    combined_df.to_csv(need_download_stocks[i]['file_path'], index=False, encoding='utf-8-sig')
                    print(f"  ✅ {code}: 成功补充 {len(result)} 行数据")
                except Exception as e:
                    print(f"  ❌ {code}: 合并失败 - {e}")
                    fail += 1
            else:
                fail += 1
                print(f"  ❌ {code}: 下载失败")
    
    elapsed = time.time() - start_time
    print(f"===== 完成 | 成功{success} 失败{fail} | 耗时{elapsed:.0f}s =====")
    
    result = {
        'target_period': '2007-2018',
        'total': total,
        'success': success,
        'fail': fail,
        'elapsed_time': elapsed,
        'concurrent_workers': max_workers,
        'timestamp': datetime.now().isoformat()
    }
    
    with open('download_missing_stock_result_backup.json', 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return result

if __name__ == '__main__':
    result = download_missing_stock_data_backup()
    print(f"\n=== 备用方案下载完成 ===")
    print(f"成功补充: {result['success']} 只股票")
    print(f"失败: {result['fail']} 只股票")
    print(f"并发线程数: {result['concurrent_workers']}")
    print(f"总耗时: {result['elapsed_time']:.0f} 秒")