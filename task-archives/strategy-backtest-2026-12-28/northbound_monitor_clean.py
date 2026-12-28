#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
北向资金监控工具 - 清洁版
实时监控北向资金流向和异常波动
"""

import json
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict
import os

# 配置
INTEGRATED_DIR = "output/wudim_data/integrated_data"
MONITOR_DIR = "output/wudim_data/monitor"
os.makedirs(MONITOR_DIR, exist_ok=True)

class NorthboundMonitor:
    """北向资金监控器"""
    
    def __init__(self):
        self.thresholds = {
            'flow_alert': 500000000,  # 流动预警阈值：5亿
            'volatility_alert': 0.3,  # 波动率预警：30%
            'volume_alert': 1000000000  # 成交量预警：10亿
        }
        
    def load_integrated_data(self) -> Dict:
        """加载整合后的北向资金数据"""
        print("加载整合数据...")
        
        integrated_files = [
            f"{INTEGRATED_DIR}/hk_stocks_with_northbound.json",
            f"{INTEGRATED_DIR}/northbound_flow_analysis.json"
        ]
        
        data = {}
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
    
    def analyze_flow_trend(self, flow_data: Dict) -> Dict:
        """分析北向资金流向趋势"""
        print("分析北向资金流向趋势...")
        
        if 'data' not in flow_data or not isinstance(flow_data['data'], list):
            return {'error': '数据格式错误'}
        
        flow_df = pd.DataFrame(flow_data['data'])
        
        # 计算趋势指标
        trend_analysis = {
            'total_net_inflow': flow_df['NET_INFLOW'].sum(),
            'average_daily_flow': flow_df['NET_INFLOW'].mean(),
            'max_single_day': flow_df['NET_INFLOW'].max(),
            'min_single_day': flow_df['NET_INFLOW'].min(),
            'positive_days': len(flow_df[flow_df['NET_INFLOW'] > 0]),
            'negative_days': len(flow_df[flow_df['NET_INFLOW'] < 0]),
            'volatility': flow_df['NET_INFLOW'].std(),
            'trend_direction': 'positive' if flow_df['NET_INFLOW'].iloc[-1] > 0 else 'negative',
            'timestamp': datetime.now().isoformat()
        }
        
        # 添加预警信息
        alerts = []
        if abs(trend_analysis['total_net_inflow']) > self.thresholds['flow_alert']:
            alerts.append({
                'type': 'large_flow',
                'message': f'总净流入{float(trend_analysis["total_net_inflow"])/100000000:.1f}亿，超过预警阈值',
                'severity': 'high' if abs(trend_analysis['total_net_inflow']) > self.thresholds['flow_alert'] * 2 else 'medium'
            })
        
        if trend_analysis['volatility'] > self.thresholds['volatility_alert']:
            alerts.append({
                'type': 'high_volatility',
                'message': f'资金波动率{float(trend_analysis["volatility"])/100000000:.1f}亿，超过预警阈值',
                'severity': 'medium'
            })
        
        trend_analysis['alerts'] = alerts
        
        # 确保所有数值都是JSON可序列化的
        for key in trend_analysis:
            if isinstance(trend_analysis[key], np.integer):
                trend_analysis[key] = int(trend_analysis[key])
            elif isinstance(trend_analysis[key], np.floating):
                trend_analysis[key] = float(trend_analysis[key])
        
        return trend_analysis
    
    def analyze_stock_impact(self, hk_data: Dict) -> Dict:
        """分析港股对北向资金的影响"""
        print("分析港股对北向资金的影响...")
        
        if 'data' not in hk_data or not isinstance(hk_data['data'], list):
            return {'error': '数据格式错误'}
        
        hk_df = pd.DataFrame(hk_data['data'])
        
        # 分析港股表现
        impact_analysis = {
            'total_stocks': len(hk_df),
            'price_up_stocks': len(hk_df[hk_df['change'] > 0]),
            'price_down_stocks': len(hk_df[hk_df['change'] < 0]),
            'average_change': hk_df['change'].mean(),
            'average_volume': hk_df['volume'].mean(),
            'high_volume_stocks': len(hk_df[hk_df['volume'] > self.thresholds['volume_alert']]),
            'timestamp': datetime.now().isoformat()
        }
        
        # 添加预警信息
        alerts = []
        if impact_analysis['high_volume_stocks'] > 0:
            alerts.append({
                'type': 'high_volume',
                'message': f'{int(impact_analysis["high_volume_stocks"])}只港股成交量超过预警阈值',
                'severity': 'medium'
            })
        
        if impact_analysis['average_change'] > 5:
            alerts.append({
                'type': 'large_price_change',
                'message': f'港股平均涨幅{float(impact_analysis["average_change"]):.2f}%，涨幅较大',
                'severity': 'medium'
            })
        
        impact_analysis['alerts'] = alerts
        
        # 确保所有数值都是JSON可序列化的
        for key in impact_analysis:
            if isinstance(impact_analysis[key], np.integer):
                impact_analysis[key] = int(impact_analysis[key])
            elif isinstance(impact_analysis[key], np.floating):
                impact_analysis[key] = float(impact_analysis[key])
        
        return impact_analysis
    
    def generate_monitor_report(self, flow_trend: Dict, stock_impact: Dict) -> Dict:
        """生成监控报告"""
        print("生成监控报告...")
        
        report = {
            'report_title': '北向资金监控报告',
            'report_time': datetime.now().isoformat(),
            'monitoring_period': '最近30天',
            'summary': {
                'total_alerts': len(flow_trend.get('alerts', [])) + len(stock_impact.get('alerts', [])),
                'high_severity_alerts': len([a for a in flow_trend.get('alerts', []) + stock_impact.get('alerts', []) if a.get('severity') == 'high']),
                'medium_severity_alerts': len([a for a in flow_trend.get('alerts', []) + stock_impact.get('alerts', []) if a.get('severity') == 'medium'])
            },
            'flow_analysis': flow_trend,
            'stock_impact': stock_impact,
            'recommendations': []
        }
        
        # 生成建议
        if flow_trend.get('trend_direction') == 'positive':
            report['recommendations'].append('北向资金持续流入，建议关注相关投资机会')
        elif flow_trend.get('trend_direction') == 'negative':
            report['recommendations'].append('北向资金流出，建议谨慎观望，关注资金流向变化')
        
        if len(flow_trend.get('alerts', [])) > 0:
            report['recommendations'].append('存在资金流动异常，建议密切关注市场动向')
        
        if len(stock_impact.get('alerts', [])) > 0:
            report['recommendations'].append('港股市场活跃度较高，建议关注相关标的')
        
        return report
    
    def save_monitor_report(self, report: Dict):
        """保存监控报告"""
        print("保存监控报告...")
        
        # 保存详细报告
        detailed_report_path = f"{MONITOR_DIR}/northbound_monitor_detailed_report.json"
        with open(detailed_report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        # 生成简报
        summary = {
            'report_time': report['report_time'],
            'total_alerts': report['summary']['total_alerts'],
            'high_severity_alerts': report['summary']['high_severity_alerts'],
            'medium_severity_alerts': report['summary']['medium_severity_alerts'],
            'trend_direction': report['flow_analysis'].get('trend_direction', 'unknown'),
            'key_recommendations': report['recommendations'][:3]
        }
        
        summary_report_path = f"{MONITOR_DIR}/northbound_monitor_summary.json"
        with open(summary_report_path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 保存详细报告: {detailed_report_path}")
        print(f"✅ 保存简报: {summary_report_path}")
    
    def run_monitor(self):
        """运行监控"""
        print("开始北向资金监控...")
        print("=" * 60)
        
        # 加载数据
        data = self.load_integrated_data()
        
        # 分析流向趋势
        flow_trend = self.analyze_flow_trend(data.get('northbound_flow_analysis.json', {}))
        
        # 分析港股影响
        stock_impact = self.analyze_stock_impact(data.get('hk_stocks_with_northbound.json', {}))
        
        # 生成报告
        report = self.generate_monitor_report(flow_trend, stock_impact)
        
        # 保存报告
        self.save_monitor_report(report)
        
        # 显示结果
        print("\n" + "=" * 60)
        print("北向资金监控完成！")
        print(f"监控时间: {report['report_time']}")
        print(f"总预警数: {report['summary']['total_alerts']}")
        print(f"高风险预警: {report['summary']['high_severity_alerts']}")
        print(f"中风险预警: {report['summary']['medium_severity_alerts']}")
        
        if report['recommendations']:
            print("\n关键建议:")
            for i, rec in enumerate(report['recommendations'][:3], 1):
                print(f"{i}. {rec}")
        
        return report

def main():
    """主函数"""
    monitor = NorthboundMonitor()
    report = monitor.run_monitor()
    return report

if __name__ == "__main__":
    main()
