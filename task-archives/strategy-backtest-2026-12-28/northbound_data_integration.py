#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
北向资金数据整合工具
将北向资金数据整合到现有股票数据体系中
"""

import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import glob
from typing import Dict, List, Optional

# 配置
OUTPUT_DIR = "output/wudim_data"
INTEGRATED_DIR = f"{OUTPUT_DIR}/integrated_data"
NORTHBOUND_DIR = f"{OUTPUT_DIR}/p2_data"
os.makedirs(INTEGRATED_DIR, exist_ok=True)

class NorthboundDataIntegrator:
    """北向数据整合器"""
    
    def __init__(self):
        self.northbound_data = {}
        self.stock_data = {}
        self.integrated_data = {}
        
    def load_northbound_data(self) -> Dict:
        """加载北向资金数据"""
        print("加载北向资金数据...")
        
        northbound_files = [
            f"{NORTHBOUND_DIR}/northbound_sina_hk_full.json",
            f"{NORTHBOUND_DIR}/northbound_eastmoney_flow.json", 
            f"{NORTHBOUND_DIR}/northbound_tencent_detail.json",
            f"{NORTHBOUND_DIR}/northbound_individual_stocks.json"
        ]
        
        for file_path in northbound_files:
            if os.path.exists(file_path):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        file_name = os.path.basename(file_path)
                        self.northbound_data[file_name] = data
                        print(f"✅ 加载 {file_name}")
                except Exception as e:
                    print(f"❌ 加载 {file_path} 失败: {e}")
        
        return self.northbound_data
    
    def load_stock_data(self) -> Dict:
        """加载股票日线数据"""
        print("加载股票日线数据...")
        
        # 查找股票数据文件
        stock_data_dir = f"{OUTPUT_DIR}/wudim_data"
        stock_files = []
        
        # 查找所有股票CSV文件
        for root, dirs, files in os.walk(stock_data_dir):
            for file in files:
                if file.endswith('.csv') and 'stock' in file.lower():
                    stock_files.append(os.path.join(root, file))
        
        print(f"找到 {len(stock_files)} 个股票数据文件")
        
        # 加载部分代表性股票数据
        sample_files = stock_files[:10]  # 取前10个文件作为示例
        
        for file_path in sample_files:
            try:
                df = pd.read_csv(file_path)
                file_name = os.path.basename(file_path)
                self.stock_data[file_name] = df
                print(f"✅ 加载 {file_name}: {len(df)} 行数据")
            except Exception as e:
                print(f"❌ 加载 {file_path} 失败: {e}")
        
        return self.stock_data
    
    def integrate_with_stock_data(self) -> Dict:
        """将北向资金数据与股票数据整合"""
        print("整合北向资金数据与股票数据...")
        
        integrated_data = {}
        
        # 1. 整合港股数据与北向资金
        if 'northbound_sina_hk_full.json' in self.northbound_data:
            hk_data = self.northbound_data['northbound_sina_hk_full.json']
            if 'data' in hk_data and isinstance(hk_data['data'], list):
                # 创建港股数据DataFrame
                hk_df = pd.DataFrame(hk_data['data'])
                
                # 添加北向资金相关标记
                hk_df['northbound_flag'] = 1  # 标记为港股（可能受北向资金影响）
                hk_df['data_type'] = 'hk_stock'
                
                integrated_data['hk_stocks_with_northbound'] = {
                    'source': 'sina_hk',
                    'total_count': len(hk_df),
                    'data': hk_df.to_dict('records'),
                    'timestamp': datetime.now().isoformat(),
                    'note': '港股数据，可能受北向资金影响'
                }
                
                print(f"✅ 整合港股数据: {len(hk_df)} 只")
        
        # 2. 整合北向资金流向数据
        if 'northbound_eastmoney_flow.json' in self.northbound_data:
            flow_data = self.northbound_data['northbound_eastmoney_flow.json']
            if 'data' in flow_data and isinstance(flow_data['data'], list):
                flow_df = pd.DataFrame(flow_data['data'])
                
                # 添加资金流向分析
                flow_df['net_flow'] = flow_df.get('NET_INFLOW', 0)  # 净流入
                flow_df['flow_direction'] = np.where(flow_df['net_flow'] > 0, 'inflow', 'outflow')
                
                integrated_data['northbound_flow_analysis'] = {
                    'source': 'eastmoney',
                    'total_count': len(flow_df),
                    'data': flow_df.to_dict('records'),
                    'timestamp': datetime.now().isoformat(),
                    'note': '北向资金流向分析数据'
                }
                
                print(f"✅ 整合北向资金流向: {len(flow_df)} 条")
        
        # 3. 整合个股北向资金数据
        if 'northbound_individual_stocks.json' in self.northbound_data:
            individual_data = self.northbound_data['northbound_individual_stocks.json']
            if 'data' in individual_data and isinstance(individual_data['data'], list):
                individual_list = []
                
                for stock_data in individual_data['data']:
                    if 'northbound_data' in stock_data and isinstance(stock_data['northbound_data'], list):
                        # 为每只股票的北向资金数据添加股票信息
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
        
        self.integrated_data = integrated_data
        return integrated_data
    
    def generate_analysis_report(self) -> Dict:
        """生成整合分析报告"""
        print("生成整合分析报告...")
        
        report = {
            'report_title': '北向资金数据整合分析报告',
            'report_time': datetime.now().isoformat(),
            'integration_summary': {
                'total_northbound_sources': len(self.northbound_data),
                'total_stock_sources': len(self.stock_data),
                'integrated_datasets': len(self.integrated_data)
            },
            'data_analysis': {},
            'investment_insights': {},
            'recommendations': []
        }
        
        # 分析整合后的数据
        for dataset_name, dataset in self.integrated_data.items():
            if 'data' in dataset and isinstance(dataset['data'], list):
                data_count = len(dataset['data'])
                report['data_analysis'][dataset_name] = {
                    'record_count': data_count,
                    'data_type': dataset.get('source', 'unknown'),
                    'note': dataset.get('note', '无')
                }
                
                # 生成投资洞察
                if 'hk_stocks_with_northbound' in dataset_name:
                    report['investment_insights']['hk_stocks'] = {
                        'insight': '港股数据可用于分析北向资金对港股市场的影响',
                        'sample_stocks': data_count,
                        'analysis_type': 'market_impact'
                    }
                elif 'northbound_flow_analysis' in dataset_name:
                    report['investment_insights']['flow_analysis'] = {
                        'insight': '北向资金流向数据可用于判断外资趋势和市场情绪',
                        'sample_records': data_count,
                        'analysis_type': 'trend_analysis'
                    }
                elif 'individual_northbound' in dataset_name:
                    report['investment_insights']['individual_stocks'] = {
                        'insight': '个股北向资金数据可用于跟踪外资偏好和主力动向',
                        'sample_stocks': len(set([d.get('stock_symbol', '') for d in dataset['data']])),
                        'analysis_type': 'preference_analysis'
                    }
        
        # 生成建议
        report['recommendations'] = [
            '将北向资金数据整合到现有的股票数据分析流程中',
            '开发北向资金监控仪表板，实时显示资金流向',
            '建立北向资金异常波动预警机制',
            '结合北向资金数据开发量化选股策略',
            '定期分析北向资金持仓变化，发现投资机会'
        ]
        
        return report
    
    def save_integrated_data(self):
        """保存整合后的数据"""
        print("保存整合数据...")
        
        # 保存整合数据
        for dataset_name, dataset in self.integrated_data.items():
            file_path = f"{INTEGRATED_DIR}/{dataset_name}.json"
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(dataset, f, ensure_ascii=False, indent=2)
            print(f"✅ 保存 {dataset_name}: {file_path}")
        
        # 保存分析报告
        report = self.generate_analysis_report()
        report_path = f"{INTEGRATED_DIR}/northbound_integration_report.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 保存分析报告: {report_path}")
        
        return report

def main():
    """主函数"""
    print("开始北向资金数据整合...")
    print("=" * 60)
    
    # 创建整合器
    integrator = NorthboundDataIntegrator()
    
    # 加载数据
    integrator.load_northbound_data()
    integrator.load_stock_data()
    
    # 整合数据
    integrated_data = integrator.integrate_with_stock_data()
    
    # 保存整合数据
    report = integrator.save_integrated_data()
    
    print("\n" + "=" * 60)
    print("北向资金数据整合完成！")
    print(f"整合数据集数量: {len(integrated_data)}")
    print(f"总记录数: {sum(len(d['data']) if 'data' in d else 0 for d in integrated_data.values())}")
    print(f"分析报告: {report['report_time']}")

if __name__ == "__main__":
    main()
</tool_call>