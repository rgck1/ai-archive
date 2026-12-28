#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ETF数据补充增强脚本
针对数据覆盖率不足的ETF类型进行重点补充，特别是跨境ETF和大盘指数ETF
"""

import os
import json
import pandas as pd
import requests
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import time

def load_etf_pool():
    """加载ETF标的池"""
    with open('output/wudim_data/universe/universe_etf.json', 'r', encoding='utf-8') as f:
        universe = json.load(f)
    return universe['etfs']

def get_etf_type_simple(code, name):
    """简化的ETF类型判断"""
    code_str = str(code)
    name_str = str(name).lower() if name else ''
    
    if code_str.startswith('51') or code_str.startswith('15') or code_str.startswith('16'):
        if '跨境' in name_str or '港股' in name_str or '美股' in name_str or '海外' in name_str:
            return '跨境ETF'
        elif '50' in code_str or '300' in code_str or '180' in code_str:
            return '大盘指数ETF'
        else:
            return '其他ETF'
    else:
        return '其他ETF'

def analyze_etf_coverage():
    """分析ETF数据覆盖情况，识别需要补充的ETF"""
    etf_dir = 'output/wudim_data/etf_universe'
    universe_file = 'output/wudim_data/universe/universe_etf.json'
    
    # 加载ETF池
    with open(universe_file, 'r', encoding='utf-8') as f:
        universe = json.load(f)
    all_etfs = universe['etfs']
    
    # 统计数据覆盖情况
    coverage_stats = {
        '跨境ETF': {'total': 0, 'with_data': 0, 'long_history': 0, 'to_enhance': []},
        '大盘指数ETF': {'total': 0, 'with_data': 0, 'long_history': 0, 'to_enhance': []},
        '其他ETF': {'total': 0, 'with_data': 0, 'long_history': 0, 'to_enhance': []}
    }
    
    for etf in all_etfs:
        code = etf['code']
        etf_type = get_etf_type_simple(code, etf.get('name', ''))
        
        if etf_type in coverage_stats:
            coverage_stats[etf_type]['total'] += 1
            
            etf_file = os.path.join(etf_dir, f"{code}.csv")
            if os.path.exists(etf_file):
                coverage_stats[etf_type]['with_data'] += 1
                
                try:
                    df = pd.read_csv(etf_file)
                    if len(df) > 0:
                        first_date = df['date'].min()
                        last_date = df['date'].max()
                        start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                        end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                        history_days = (end_dt - start_dt).days
                        
                        if history_days < 1825:  # 5年
                            coverage_stats[etf_type]['to_enhance'].append({
                                'code': code,
                                'name': etf.get('name', '未知'),
                                'current_days': history_days,
                                'first_date': first_date,
                                'last_date': last_date
                            })
                        else:
                            coverage_stats[etf_type]['long_history'] += 1
                except Exception as e:
                    print(f'Error reading {code}: {e}')
    
    return coverage_stats

def download_etf_history_batch(etf_list, start_date='2007-01-01', max_workers=3):
    """批量下载ETF历史数据"""
    results = []
    
    def download_single_etf(etf_info):
        """下载单个ETF的历史数据"""
        code = etf_info['code']
        name = etf_info['name']
        
        print(f"正在下载 {code} - {name}")
        
        try:
            # 尝试从腾讯API获取数据
            url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
            params = {
                'secid': f"sh{code}" if code.startswith('5') else f"sz{code}",
                'fields': 'f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18',
                'kline': 'day',
                'fqtype': '1',  # 前复权
                'beg': start_date.replace('-', ''),
                'end': (datetime.now() + timedelta(days=1)).strftime('%Y%m%d')
            }
            
            response = requests.get(url, params=params, timeout=30)
            if response.status_code == 200:
                data = response.json()
                if data['data'] and data['data'][f"sh{code}" if code.startswith('5') else f"sz{code}"]:
                    kline_data = data['data'][f"sh{code}" if code.startswith('5') else f"sz{code}"]['kline']
                    
                    if kline_data:
                        # 转换数据格式
                        df_data = []
                        for item in kline_data:
                            df_data.append({
                                'date': item[0],
                                'code': code,
                                'open': float(item[1]),
                                'close': float(item[2]),
                                'high': float(item[3]),
                                'low': float(item[4]),
                                'volume': float(item[5]),
                                'pctChg': float(item[6]),
                                'preclose': float(item[7]),
                                'adjustflag': float(item[8])
                            })
                        
                        df = pd.DataFrame(df_data)
                        
                        # 保存数据
                        output_dir = 'output/wudim_data/etf_universe'
                        os.makedirs(output_dir, exist_ok=True)
                        output_file = os.path.join(output_dir, f"{code}.csv")
                        df.to_csv(output_file, index=False)
                        
                        return {
                            'code': code,
                            'name': name,
                            'status': 'success',
                            'rows': len(df),
                            'first_date': df['date'].min(),
                            'last_date': df['date'].max()
                        }
            
            # 如果腾讯API失败，尝试东方财富API
            em_url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
            em_params = {
                'secid': f"1.{code}" if code.startswith('5') else f"0.{code}",
                'fields1': 'f1,f2,f3,f4,f5',
                'fields2': 'f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63',
                'klt': '101',  # 日线
                'fqt': '1',    # 前复权
                'end': '20500101',
                'beg': start_date.replace('-', ''),
                'lmt': 10000
            }
            
            em_response = requests.get(em_url, params=em_params, timeout=30)
            if em_response.status_code == 200:
                em_data = em_response.json()
                if em_data['data'] and em_data['data']['klines']:
                    kline_data = em_data['data']['klines']
                    
                    df_data = []
                    for item in kline_data:
                        parts = item.split(',')
                        if len(parts) >= 10:
                            df_data.append({
                                'date': parts[0],
                                'code': code,
                                'open': float(parts[1]),
                                'close': float(parts[2]),
                                'high': float(parts[3]),
                                'low': float(parts[4]),
                                'volume': float(parts[5]),
                                'pctChg': float(parts[6]) if parts[6] else 0.0,
                                'preclose': float(parts[7]) if parts[7] else 0.0,
                                'adjustflag': float(parts[8]) if parts[8] else 0.0
                            })
                    
                    df = pd.DataFrame(df_data)
                    
                    # 保存数据
                    output_file = os.path.join(output_dir, f"{code}.csv")
                    df.to_csv(output_file, index=False)
                    
                    return {
                        'code': code,
                        'name': name,
                        'status': 'success',
                        'rows': len(df),
                        'first_date': df['date'].min(),
                        'last_date': df['date'].max()
                    }
            
            return {
                'code': code,
                'name': name,
                'status': 'failed',
                'error': 'Both APIs failed'
            }
            
        except Exception as e:
            return {
                'code': code,
                'name': name,
                'status': 'error',
                'error': str(e)
            }
    
    # 使用多线程下载
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(download_single_etf, etf_info) for etf_info in etf_list]
        
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            time.sleep(0.5)  # 避免请求过于频繁
    
    return results

def main():
    """主函数：ETF数据补充"""
    print("=== ETF数据补充增强脚本 ===\n")
    
    # 分析当前覆盖情况
    coverage_stats = analyze_etf_coverage()
    
    print("=== 当前ETF数据覆盖情况 ===")
    for etf_type, stats in coverage_stats.items():
        print(f"{etf_type}:")
        print(f"  总数: {stats['total']}")
        print(f"  有数据: {stats['with_data']}")
        print(f"  长历史: {stats['long_history']}")
        print(f"  需要补充: {len(stats['to_enhance'])}")
        print()
    
    # 优先补充跨境ETF
    print("=== 优先补充跨境ETF ===")
    cross_border_etfs = coverage_stats['跨境ETF']['to_enhance']
    print(f"跨境ETF需要补充数量: {len(cross_border_etfs)}")
    
    if cross_border_etfs:
        # 取前20只进行测试
        test_etfs = cross_border_etfs[:20]
        print(f"测试下载前20只跨境ETF...")
        
        results = download_etf_history_batch(test_etfs, max_workers=3)
        
        # 统计结果
        success_count = len([r for r in results if r['status'] == 'success'])
        failed_count = len([r for r in results if r['status'] in ['failed', 'error']])
        
        print(f"\n跨境ETF下载结果:")
        print(f"成功: {success_count}")
        print(f"失败: {failed_count}")
        
        # 显示成功下载的ETF
        if success_count > 0:
            print(f"\n成功下载的ETF:")
            for result in results:
                if result['status'] == 'success':
                    print(f"  {result['code']} - {result['name']}: {result['rows']}行数据")
                    print(f"    时间范围: {result['first_date']} 至 {result['last_date']}")
    
    # 补充大盘指数ETF
    print("\n=== 补充大盘指数ETF ===")
    large_cap_etfs = coverage_stats['大盘指数ETF']['to_enhance']
    print(f"大盘指数ETF需要补充数量: {len(large_cap_etfs)}")
    
    if large_cap_etfs:
        # 取前10只进行测试
        test_etfs = large_cap_etfs[:10]
        print(f"测试下载前10只大盘指数ETF...")
        
        results = download_etf_history_batch(test_etfs, max_workers=3)
        
        # 统计结果
        success_count = len([r for r in results if r['status'] == 'success'])
        failed_count = len([r for r in results if r['status'] in ['failed', 'error']])
        
        print(f"\n大盘指数ETF下载结果:")
        print(f"成功: {success_count}")
        print(f"失败: {failed_count}")
        
        # 显示成功下载的ETF
        if success_count > 0:
            print(f"\n成功下载的ETF:")
            for result in results:
                if result['status'] == 'success':
                    print(f"  {result['code']} - {result['name']}: {result['rows']}行数据")
                    print(f"    时间范围: {result['first_date']} 至 {result['last_date']}")
    
    # 生成补充报告
    print("\n=== 生成补充报告 ===")
    report = {
        'analysis_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'coverage_stats': coverage_stats,
        'download_results': {
            'cross_border': {
                'target_count': len(cross_border_etfs),
                'test_count': min(20, len(cross_border_etfs)),
                'success_count': success_count if 'cross_border' in locals() else 0,
                'failed_count': failed_count if 'cross_border' in locals() else 0
            },
            'large_cap': {
                'target_count': len(large_cap_etfs),
                'test_count': min(10, len(large_cap_etfs)),
                'success_count': success_count if 'large_cap' in locals() else 0,
                'failed_count': failed_count if 'large_cap' in locals() else 0
            }
        },
        'recommendations': [
            "继续下载剩余的跨境ETF",
            "补充大盘指数ETF数据",
            "定期更新ETF数据",
            "优化数据下载策略"
        ]
    }
    
    # 保存报告
    with open('etf_data_enhancement_report.json', 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    
    print("补充报告已保存到 etf_data_enhancement_report.json")
    
    print("\n=== 下一步建议 ===")
    print("1. 继续下载剩余的跨境ETF数据")
    print("2. 补充大盘指数ETF数据")
    print("3. 运行ETF替代策略优化")
    print("4. 定期更新ETF数据")

if __name__ == '__main__':
    main()