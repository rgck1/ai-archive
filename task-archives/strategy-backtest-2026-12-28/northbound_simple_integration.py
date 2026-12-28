#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
北向资金数据整合工具 - 简化版
将北向资金数据整合到现有股票数据体系中
"""

import json
import pandas as pd
import numpy as np
from datetime import datetime
import os

# 配置
OUTPUT_DIR = "output/wudim_data"
INTEGRATED_DIR = f"{OUTPUT_DIR}/integrated_data"
NORTHBOUND_DIR = f"{OUTPUT_DIR}/p2_data"
os.makedirs(INTEGRATED_DIR, exist_ok=True)

def integrate_northbound_data():
    """整合北向资金数据"""
    print("开始北向资金数据整合...")
    print("=" * 60)
    
    # 1. 加载北向资金数据
    print("1. 加载北向资金数据...")
    northbound_files = [
        f"{NORTHBOUND_DIR}/northbound_sina_hk_full.json",
        f"{NORTHBOUND_DIR}/northbound_eastmoney_flow.json", 
        f"{NORTHBOUND_DIR}/northbound_tencent_detail.json",
        f"{NORTHBOUND_DIR}/northbound_individual_stocks.json"
    ]
    
    loaded_data = {}
    for file_path in northbound_files:
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    file_name = os.path.basename(file_path)
                    loaded_data[file_name] = data
                    print(f"✅ 加载 {file_name}")
            except Exception as e:
                print(f"❌ 加载 {file_path} 失败: {e}")
    
    # 2. 整合数据
    print("\n2. 整合数据...")
    integrated_data = {}
    
    # 整合港股数据
    if 'northbound_sina_hk_full.json' in loaded_data:
        hk_data = loaded_data['northbound_sina_hk_full.json']
        if 'data' in hk_data and isinstance(hk_data['data'], list):
            hk_df = pd.DataFrame(hk_data['data'])
            hk_df['northbound_flag'] = 1
            hk_df['data_type'] = 'hk_stock'
            
            integrated_data['hk_stocks_with_northbound'] = {
                'source': 'sina_hk',
                'total_count': len(hk_df),
                'data': hk_df.to_dict('records'),
                'timestamp': datetime.now().isoformat(),
                'note': '港股数据，可能受北向资金影响'
            }
            print(f"✅ 整合港股数据: {len(hk_df)} 只")
    
    # 整合北向资金流向数据
    if 'northbound_eastmoney_flow.json' in loaded_data:
        flow_data = loaded_data['northbound_eastmoney_flow.json']
        if 'data' in flow_data and isinstance(flow_data['data'], list):
            flow_df = pd.DataFrame(flow_data['data'])
            flow_df['net_flow'] = flow_df.get('NET_INFLOW', 0)
            flow_df['flow_direction'] = np.where(flow_df['net_flow'] > 0, 'inflow', 'outflow')
            
            integrated_data['northbound_flow_analysis'] = {
                'source': 'eastmoney',
                'total_count': len(flow_df),
                'data': flow_df.to_dict('records'),
                'timestamp': datetime.now().isoformat(),
                'note': '北向资金流向分析数据'
            }
            print(f"✅ 整合北向资金流向: {len(flow_df)} 条")
    
    # 整合个股北向资金数据
    if 'northbound_individual_stocks.json' in loaded_data:
        individual_data = loaded_data['northbound_individual_stocks.json']
        if 'data' in individual_data and isinstance(individual_data['data'], list):
            individual_list = []
            
            for stock_data in individual_data['data']:
                if 'northbound_data' in stock_data and isinstance(stock_data['northbound_data'], list):
                    for nb_data in stock_data['northbound_data']:
                        nb_data['stock_symbol'] = stock_data['symbol']
                        nb_data['stock_name'] = stock_data['name']
                        individual_list.append(nb_data)
            
            if individual_list:
                individual_df = pd.DataFrame(individual_list)
                
                integrated_data['individual_northbound'] = {
                    'source': 'individual_stocks',
                    'total_count': len(individual_df),
                    'data': individual_df.to_dict('records'),
                    'timestamp': datetime.now().isoformat(),
                    'note': '个股北向资金详细数据'
                }
                print(f"✅ 整合个股北向资金: {len(individual_df)} 条")
    
    # 3. 保存整合数据
    print("\n3. 保存整合数据...")
    for dataset_name, dataset in integrated_data.items():
        file_path = f"{INTEGRATED_DIR}/{dataset_name}.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(dataset, f, ensure_ascii=False, indent=2)
        print(f"✅ 保存 {dataset_name}: {file_path}")
    
    # 4. 生成分析报告
    print("\n4. 生成分析报告...")
    report = {
        'report_title': '北向资金数据整合分析报告',
        'report_time': datetime.now().isoformat(),
        'integration_summary': {
            'total_northbound_sources': len(loaded_data),
            'integrated_datasets': len(integrated_data),
            'total_records': sum(len(d['data']) if 'data' in d else 0 for d in integrated_data.values())
        },
        'data_analysis': {},
        'investment_insights': {},
        'recommendations': [
            '将北向资金数据整合到现有的股票数据分析流程中',
            '开发北向资金监控仪表板，实时显示资金流向',
            '建立北向资金异常波动预警机制',
            '结合北向资金数据开发量化选股策略',
            '定期分析北向资金持仓变化，发现投资机会'
        ]
    }
    
    # 分析整合后的数据
    for dataset_name, dataset in integrated_data.items():
        if 'data' in dataset and isinstance(dataset['data'], list):
            data_count = len(dataset['data'])
            report['data_analysis'][dataset_name] = {
                'record_count': data_count,
                'data_type': dataset.get('source', 'unknown'),
                'note': dataset.get('note', '无')
            }
    
    # 保存分析报告
    report_path = f"{INTEGRATED_DIR}/northbound_integration_report.json"
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 保存分析报告: {report_path}")
    
    # 5. 显示完成信息
    print("\n" + "=" * 60)
    print("北向资金数据整合完成！")
    print(f"整合数据集数量: {len(integrated_data)}")
    print(f"总记录数: {sum(len(d['data']) if 'data' in d else 0 for d in integrated_data.values())}")
    print(f"分析报告: {report['report_time']}")
    
    return report

if __name__ == "__main__":
    integrate_northbound_data()
</tool_call>