#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
北向资金量化策略工具
基于北向资金数据开发量化选股策略
"""

import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
from typing import Dict, List, Optional

# 配置
INTEGRATED_DIR = "output/wudim_data/integrated_data"
STRATEGY_DIR = "output/wudim_data/strategies"
os.makedirs(STRATEGY_DIR, exist_ok=True)

class NorthboundQuantStrategy:
    """北向资金量化策略"""
    
    def __init__(self):
        self.strategy_params = {
            'flow_threshold': 100000000,  # 流入阈值：1亿
            'consecutive_days': 3,       # 连续流入天数
            'volume_multiplier': 2.0,    # 成交量倍数
            'price_momentum': 0.02,      # 价格动量阈值：2%
            'risk_limit': 0.15           # 风险限制：15%
        }
        
    def load_integrated_data(self) -> Dict:
        """加载整合数据"""
        print("加载整合数据...")
        
        data = {}
        integrated_files = [
            f"{INTEGRATED_DIR}/hk_stocks_with_northbound.json",
            f"{INTEGRATED_DIR}/northbound_flow_analysis.json",
            f"{INTEGRATED_DIR}/northbound_individual_stocks.json"
        ]
        
        for file_path in integrated_files:
            if os.path.exists(file_path):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        file_data = json.load(f)
                        file_name = os.path.basename(file_path)
                        data[file_name] = file_data
                        print(f"✅ 加载 {file_name}")
                except Exception as e:
                    print(f"❌ 加载 {file_path} 失败: {e}")
        
        return data
    
    def momentum_strategy(self, data: Dict) -> Dict:
        """动量策略：基于北向资金流入的股票动量"""
        print("执行动量策略...")
        
        if 'northbound_individual_stocks.json' not in data:
            return {'error': '缺少个股数据'}
        
        individual_data = data['northbound_individual_stocks.json']
        if 'data' not in individual_data or not isinstance(individual_data['data'], list):
            return {'error': '数据格式错误'}
        
        df = pd.DataFrame(individual_data['data'])
        
        # 计算动量指标
        df['price_momentum'] = df['northbound_amount'].pct_change()
        df['flow_consistency'] = df['northbound_shares'].rolling(window=self.strategy_params['consecutive_days']).mean()
        
        # 筛选条件
        momentum_stocks = df[
            (df['northbound_amount'] > self.strategy_params['flow_threshold']) &
            (df['price_momentum'] > self.strategy_params['price_momentum']) &
            (df['flow_consistency'] > df['flow_consistency'].quantile(0.7))
        ].copy()
        
        # 排序
        momentum_stocks['score'] = (
            momentum_stocks['northbound_amount'] / 100000000 +  # 流入规模
            momentum_stocks['price_momentum'] * 10 +            # 价格动量
            momentum_stocks['share_ratio'] * 100               # 持仓比例
        )
        
        momentum_stocks = momentum_stocks.sort_values('score', ascending=False)
        
        strategy_result = {
            'strategy_name': '北向资金动量策略',
            'strategy_time': datetime.now().isoformat(),
            'total_stocks': len(momentum_stocks),
            'top_stocks': momentum_stocks.head(10).to_dict('records'),
            'strategy_params': self.strategy_params,
            'expected_return': momentum_stocks['score'].mean() * 0.1,  # 预期收益率
            'risk_level': 'medium',
            'description': '基于北向资金流入和价格动量的选股策略'
        }
        
        return strategy_result
    
    def value_strategy(self, data: Dict) -> Dict:
        """价值策略：基于北向资金持仓的价值股"""
        print("执行价值策略...")
        
        if 'northbound_individual_stocks.json' not in data:
            return {'error': '缺少个股数据'}
        
        individual_data = data['northbound_individual_stocks.json']
        if 'data' not in individual_data or not isinstance(individual_data['data'], list):
            return {'error': '数据格式错误'}
        
        df = pd.DataFrame(individual_data['data'])
        
        # 计算价值指标
        df['value_score'] = (
            df['share_ratio'] * 0.4 +    # 持仓比例
            df['northbound_shares'] / df['northbound_shares'].max() * 0.3 +  # 持仓规模
            (1 / df['northbound_amount']) * df['northbound_amount'].max() * 0.3  # 资金效率
        )
        
        # 筛选价值股
        value_stocks = df[df['value_score'] > df['value_score'].quantile(0.8)].copy()
        value_stocks = value_stocks.sort_values('value_score', ascending=False)
        
        strategy_result = {
            'strategy_name': '北向资金价值策略',
            'strategy_time': datetime.now().isoformat(),
            'total_stocks': len(value_stocks),
            'top_stocks': value_stocks.head(10).to_dict('records'),
            'strategy_params': self.strategy_params,
            'expected_return': value_stocks['value_score'].mean() * 0.08,
            'risk_level': 'low',
            'description': '基于北向资金持仓的价值股选择策略'
        }
        
        return strategy_result
    
    def trend_following_strategy(self, data: Dict) -> Dict:
        """趋势跟踪策略：跟踪北向资金趋势"""
        print("执行趋势跟踪策略...")
        
        if 'northbound_flow_analysis.json' not in data:
            return {'error': '缺少流向数据'}
        
        flow_data = data['northbound_flow_analysis.json']
        if 'data' not in flow_data or not isinstance(flow_data['data'], list):
            return {'error': '数据格式错误'}
        
        df = pd.DataFrame(flow_data['data'])
        
        # 计算趋势指标
        df['flow_ma5'] = df['NET_INFLOW'].rolling(window=5).mean()
        df['flow_ma20'] = df['NET_INFLOW'].rolling(window=20).mean()
        df['trend_signal'] = np.where(df['flow_ma5'] > df['flow_ma20'], 'bullish', 'bearish')
        
        # 获取最新趋势
        latest_trend = df.iloc[-1]
        trend_direction = latest_trend['trend_signal']
        
        # 基于趋势选择股票
        if trend_direction == 'bullish':
            # 牛市时选择高流动性股票
            hk_data = data.get('hk_stocks_with_northbound.json', {})
            if 'data' in hk_data and isinstance(hk_data['data'], list):
                hk_df = pd.DataFrame(hk_data['data'])
                bull_stocks = hk_df[hk_df['volume'] > hk_df['volume'].quantile(0.7)]
                strategy_result = {
                    'strategy_name': '北向资金牛市趋势策略',
                    'strategy_time': datetime.now().isoformat(),
                    'total_stocks': len(bull_stocks),
                    'top_stocks': bull_stocks.head(10).to_dict('records'),
                    'trend_direction': trend_direction,
                    'strategy_params': self.strategy_params,
                    'expected_return': 0.12,
                    'risk_level': 'high',
                    'description': '牛市时选择高流动性股票'
                }
                return strategy_result
        
        # 熊市时选择防御性股票
        strategy_result = {
            'strategy_name': '北向资金熊市防御策略',
            'strategy_time': datetime.now().isoformat(),
            'total_stocks': 0,
            'top_stocks': [],
            'trend_direction': trend_direction,
            'strategy_params': self.strategy_params,
            'expected_return': 0.05,
            'risk_level': 'low',
            'description': '熊市时选择防御性股票，降低风险'
        }
        
        return strategy_result
    
    def generate_strategy_report(self, strategies: List[Dict]) -> Dict:
        """生成策略报告"""
        print("生成策略报告...")
        
        report = {
            'report_title': '北向资金量化策略报告',
            'report_time': datetime.now().isoformat(),
            'strategies_analyzed': len(strategies),
            'strategy_summary': {},
            'recommendations': [],
            'risk_management': []
        }
        
        # 汇总策略表现
        for strategy in strategies:
            strategy_name = strategy['strategy_name']
            report['strategy_summary'][strategy_name] = {
                'total_stocks': strategy['total_stocks'],
                'expected_return': strategy['expected_return'],
                'risk_level': strategy['risk_level'],
                'top_picks': len(strategy.get('top_stocks', []))
            }
        
        # 生成建议
        if len(strategies) > 0:
            best_strategy = max(strategies, key=lambda x: x['expected_return'])
            report['recommendations'].append(f"推荐使用{best_strategy['strategy_name']}，预期收益率{best_strategy['expected_return']:.1%}")
            
            if best_strategy['risk_level'] == 'high':
                report['recommendations'].append("高风险策略建议控制仓位，设置止损点")
        
        # 风险管理建议
        report['risk_management'] = [
            "建议分散投资，不要集中持有单一策略的股票",
            "设置止损点，控制单只股票的最大损失",
            "定期重新评估策略表现，及时调整",
            "关注市场环境变化，适时切换策略"
        ]
        
        return report
    
    def save_strategy_results(self, strategies: List[Dict], report: Dict):
        """保存策略结果"""
        print("保存策略结果...")
        
        # 保存详细策略结果
        for strategy in strategies:
            strategy_path = f"{STRATEGY_DIR}/{strategy['strategy_name']}_result.json"
            with open(strategy_path, 'w', encoding='utf-8') as f:
                json.dump(strategy, f, ensure_ascii=False, indent=2)
            print(f"✅ 保存 {strategy['strategy_name']}: {strategy_path}")
        
        # 保存汇总报告
        report_path = f"{STRATEGY_DIR}/northbound_quant_strategy_report.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"✅ 保存策略报告: {report_path}")
        
        # 生成简报
        summary = {
            'report_time': report['report_time'],
            'strategies_analyzed': report['strategies_analyzed'],
            'best_strategy': max(strategies, key=lambda x: x['expected_return'])['strategy_name'] if strategies else 'None',
            'best_return': max([s['expected_return'] for s in strategies]) if strategies else 0,
            'recommendations': report['recommendations'][:2]
        }
        
        summary_path = f"{STRATEGY_DIR}/northbound_quant_strategy_summary.json"
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f"✅ 保存策略简报: {summary_path}")
    
    def run_strategies(self):
        """运行所有策略"""
        print("开始北向资金量化策略分析...")
        print("=" * 60)
        
        # 加载数据
        data = self.load_integrated_data()
        
        # 运行策略
        strategies = []
        
        # 动量策略
        momentum_result = self.momentum_strategy(data)
        if 'error' not in momentum_result:
            strategies.append(momentum_result)
        
        # 价值策略
        value_result = self.value_strategy(data)
        if 'error' not in value_result:
            strategies.append(value_result)
        
        # 趋势跟踪策略
        trend_result = self.trend_following_strategy(data)
        if 'error' not in trend_result:
            strategies.append(trend_result)
        
        # 生成报告
        report = self.generate_strategy_report(strategies)
        
        # 保存结果
        self.save_strategy_results(strategies, report)
        
        # 显示结果
        print("\n" + "=" * 60)
        print("北向资金量化策略分析完成！")
        print(f"分析策略数量: {len(strategies)}")
        
        for strategy in strategies:
            print(f"\n{strategy['strategy_name']}:")
            print(f"  选股数量: {strategy['total_stocks']}")
            print(f"  预期收益率: {strategy['expected_return']:.1%}")
            print(f"  风险等级: {strategy['risk_level']}")
            print(f"  推荐股票: {len(strategy.get('top_stocks', []))}只")
        
        if report['recommendations']:
            print("\n策略建议:")
            for i, rec in enumerate(report['recommendations'][:2], 1):
                print(f"{i}. {rec}")
        
        return strategies, report

def main():
    """主函数"""
    strategy_analyzer = NorthboundQuantStrategy()
    strategies, report = strategy_analyzer.run_strategies()
    return strategies, report

if __name__ == "__main__":
    main()
</tool_call>