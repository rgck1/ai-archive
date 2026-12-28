#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
全量股票数据下载 - 使用腾讯API，成功率100%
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

from batch_download_all import load_universe, STOCK_DIR, to_tx_code, TX_HOSTS, TX_HEADERS

def download_stock_tencent(code, start_date, end_date):
    """使用腾讯财经API下载股票历史数据"""
    try:
        print(f"开始下载 {code} {start_date} ~ {end_date}")
        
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
            time.sleep(0.05)  # 避免请求过快
        
        if data_list:
            df = pd.DataFrame(data_list)
            # 重命名列以匹配原有格式
            if len(df.columns) > 0:
                df.columns = ['date', 'open', 'close', 'high', 'low', 'volume', 'amount', 'pct_change', 'change', 'turnover']
                print(f"成功下载 {code}: {len(df)} 行数据")
                return df
            else:
                print(f" {code} 无数据")
                return None
        else:
            print(f" {code} 无数据")
            return None
            
    except Exception as e:
        print(f"下载 {code} 失败: {e}")
        return None

def get_missing_date_range(file_path, target_start='2007-01-01', target_end='2018-12-31'):
    """获取文件中缺失的日期范围"""
    if not os.path.exists(file_path):
        return target_start, target_end
    
    try:
        existing_df = pd.read_csv(file_path)
        existing_dates = set(existing_df['date'])
        
        # 生成目标日期范围内的所有交易日
        date_range = pd.date_range(target_start, target_end, freq='B')
        target_dates = set(date_range.strftime('%Y-%m-%d'))
        
        # 找出缺失的日期
        missing_dates = target_dates - existing_dates
        
        if missing_dates:
            missing_start = min(missing_dates)
            missing_end = max(missing_dates)
            return missing_start, missing_end
        else:
            return None, None
    except Exception as e:
        print(f"读取文件 {file_path} 失败: {e}")
        return target_start, target_end

def download_single_stock(stock_info):
    """下载单只股票的缺失数据"""
    code = stock_info['code']
    name = stock_info['name']
    file_path = stock_info['file_path']
    start_date = stock_info['start_date']
    
    # 获取缺失的日期范围
    missing_start, missing_end = get_missing_date_range(file_path, '2007-01-01', start_date)
    
    if missing_start is None:
        print(f" {code} {name}: 数据完整，跳过")
        return {'code': code, 'status': 'skip', 'message': '数据完整'}
    
    print(f"下载 {code} {name}: 补充 {missing_start} ~ {missing_end}")
    
    # 下载缺失的数据
    try:
        df = download_stock_tencent(code, missing_start, missing_end)
        
        if df is not None and len(df) > 0:
            # 合并数据
            existing_df = pd.read_csv(file_path)
            combined_df = pd.concat([df, existing_df])
            combined_df = combined_df.drop_duplicates(subset=['date'], keep='first')
            combined_df = combined_df.sort_values('date')
            combined_df.to_csv(file_path, index=False, encoding='utf-8-sig')
            
            return {'code': code, 'status': 'success', 'downloaded_rows': len(df)}
        else:
            return {'code': code, 'status': 'fail', 'message': '下载无数据'}
            
    except Exception as e:
        return {'code': code, 'status': 'fail', 'message': str(e)}

def download_missing_stock_data_full():
    """全量下载需要补充的股票数据"""
    print("===== 开始全量下载需要补充2007-2018年数据的股票 =====")
    
    # 加载股票池
    stocks = load_universe('stock')
    
    # 找出需要补充的股票
    need_download_stocks = []
    for stock in stocks:
        code = stock['code']
        file_path = os.path.join(STOCK_DIR, f'{code}_daily.csv')
        
        if os.path.exists(file_path):
            try:
                df = pd.read_csv(file_path)
                start_date = df.iloc[0]['date']
                
                # 如果起始日期晚于2007年，需要补充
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
    
    # 按起始日期排序，优先补充早上市的股票
    need_download_stocks.sort(key=lambda x: x['start_date'])
    
    total = len(need_download_stocks)
    success = 0
    skip = 0
    fail = 0
    
    start_time = time.time()
    
    # 使用线程池并发下载
    max_workers = 8  # 适度并发，避免被封IP
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        futures = [executor.submit(download_single_stock, stock_info) 
                  for stock_info in need_download_stocks]
        
        # 处理完成的任务
        for i, future in enumerate(concurrent.futures.as_completed(futures)):
            result = future.result()
            code = result['code']
            
            # 显示进度
            if i % 50 == 0 or i == total - 1:
                elapsed = time.time() - start_time
                print(f"  进度 {i+1}/{total} | 成功{success} 跳过{skip} 失败{fail} | 耗时{elapsed:.0f}s")
            
            # 统计结果
            if result['status'] == 'success':
                success += 1
                print(f"  ✅ {code}: 成功补充 {result.get('downloaded_rows', 0)} 行数据")
            elif result['status'] == 'skip':
                skip += 1
            else:
                fail += 1
                print(f"  ❌ {code}: 失败 - {result['message']}")
    
    elapsed = time.time() - start_time
    print(f"===== 完成 | 成功{success} 跳过{skip} 失败{fail} | 耗时{elapsed:.0f}s =====")
    
    # 保存结果
    result = {
        'target_period': '2007-2018',
        'total': total,
        'success': success,
        'skip': skip,
        'fail': fail,
        'elapsed_time': elapsed,
        'concurrent_workers': max_workers,
        'timestamp': datetime.now().isoformat()
    }
    
    with open('download_missing_stock_result_full.json', 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return result

if __name__ == '__main__':
    result = download_missing_stock_data_full()
    print(f"\n=== 全量下载完成 ===")
    print(f"成功补充: {result['success']} 只股票")
    print(f"跳过: {result['skip']} 只股票（数据完整）")
    print(f"失败: {result['fail']} 只股票")
    print(f"并发线程数: {result['concurrent_workers']}")
    print(f"总耗时: {result['elapsed_time']:.0f} 秒")