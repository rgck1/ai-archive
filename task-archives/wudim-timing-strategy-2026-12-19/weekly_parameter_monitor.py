"""
五维择时策略周度监控工具
实现每周参数评估和策略分析
"""

import pandas as pd
import numpy as np
import json
import os
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

class WeeklyParameterMonitor:
    """周度参数监控类"""
    
    def __init__(self, data_dir='.'):
        self.data_dir = data_dir
        
    def load_weekly_data(self):
        """加载周度数据"""
        analysis_file = os.path.join(self.data_dir, 'analysis_result.json')
        if os.path.exists(analysis_file):
            with open(analysis_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return None
    
    def analyze_weekly_performance(self):
        """分析周度表现"""
        analysis_result = self.load_weekly_data()
        if not analysis_result:
            return None
        
        # 提取关键指标
        metrics = {
            'sharpe_ratio': analysis_result.get('in_sample', {}).get('sharpe_ratio', 0),
            'annual_return': analysis_result.get('in_sample', {}).get('annual_return', 0),
            'max_drawdown': analysis_result.get('in_sample', {}).get('max_drawdown', 0),
            'win_rate': analysis_result.get('in_sample', {}).get('win_rate', 0),
            'trades': analysis_result.get('in_sample', {}).get('trades', 0)
        }
        
        # 计算周度表现
        week_performance = {
            'week': datetime.now().strftime('%Y-W%U'),
            'performance_metrics': metrics,
            'trend_analysis': self.analyze_trend(analysis_result),
            'parameter_status': self.evaluate_parameter_status(analysis_result),
            'recommendations': self.generate_weekly_recommendations(metrics)
        }
        
        return week_performance
    
    def analyze_trend(self, analysis_result):
        """分析趋势"""
        trends = {}
        
        # 检查样本内外表现
        is_performance = analysis_result.get('in_sample', {})
        oos_performance = analysis_result.get('out_of_sample', {})
        
        trends['sample_vs_oos'] = {
            'in_sample_sharpe': is_performance.get('sharpe_ratio', 0),
            'oos_sharpe': oos_performance.get('sharpe_ratio', 0),
            'gap': is_performance.get('sharpe_ratio', 0) - oos_performance.get('sharpe_ratio', 0)
        }
        
        # 检查PBO风险
        pbo_data = analysis_result.get('pbo', {})
        trends['pbo_risk'] = {
            'pbo_strict': pbo_data.get('pbo_strict', 0),
            'pbo_rank': pbo_data.get('pbo_rank', 0),
            'risk_level': self.assess_pbo_risk(pbo_data)
        }
        
        return trends
    
    def assess_pbo_risk(self, pbo_data):
        """评估PBO风险"""
        pbo_strict = pbo_data.get('pbo_strict', 0)
        pbo_rank = pbo_data.get('pbo_rank', 0)
        
        if pbo_strict < 0.2 and pbo_rank < 0.3:
            return 'low'
        elif pbo_strict < 0.3 and pbo_rank < 0.4:
            return 'medium'
        else:
            return 'high'
    
    def evaluate_parameter_status(self, analysis_result):
        """评估参数状态"""
        params = analysis_result.get('params', {})
        window = params.get('window', 20)
        k = params.get('k', 2.0)
        
        # 评估参数合理性
        evaluation = {
            'window': window,
            'k': k,
            'optimization_status': self.check_parameter_optimization(params),
            'stability_score': self.calculate_stability_score(analysis_result)
        }
        
        return evaluation
    
    def check_parameter_optimization(self, params):
        """检查参数优化状态"""
        window = params.get('window', 20)
        k = params.get('k', 2.0)
        
        # 基于经验判断参数是否优化
        if 12 <= window <= 18 and 2.3 <= k <= 2.7:
            return 'optimized'
        elif 10 <= window <= 25 and 1.5 <= k <= 3.0:
            return 'acceptable'
        else:
            return 'needs_review'
    
    def calculate_stability_score(self, analysis_result):
        """计算稳定性分数"""
        # 基于PBO和样本内外表现计算稳定性分数
        pbo_data = analysis_result.get('pbo', {})
        is_performance = analysis_result.get('in_sample', {})
        oos_performance = analysis_result.get('out_of_sample', {})
        
        pbo_score = max(0, 1 - pbo_data.get('pbo_strict', 0))
        performance_score = min(1, abs(is_performance.get('sharpe_ratio', 0) - oos_performance.get('sharpe_ratio', 0)) / 0.5)
        
        return (pbo_score + performance_score) / 2
    
    def generate_weekly_recommendations(self, metrics):
        """生成周度建议"""
        recommendations = []
        
        # 基于夏普比率的建议
        if metrics['sharpe_ratio'] < 0.3:
            recommendations.append("立即检查策略运行状态，考虑参数优化")
        elif metrics['sharpe_ratio'] < 0.5:
            recommendations.append("密切关注策略表现，准备参数调整")
        else:
            recommendations.append("策略表现良好，继续保持当前参数")
        
        # 基于胜率的建议
        if metrics['win_rate'] < 0.4:
            recommendations.append("胜率较低，建议检查信号逻辑")
        elif metrics['win_rate'] < 0.5:
            recommendations.append("胜率一般，建议优化信号阈值")
        else:
            recommendations.append("胜率良好，信号逻辑有效")
        
        # 基于交易频率的建议
        if metrics['trades'] < 10:
            recommendations.append("交易频率较低，建议调整参数提高交易机会")
        elif metrics['trades'] > 30:
            recommendations.append("交易频率较高，建议调整参数减少噪音交易")
        
        return recommendations
    
    def generate_weekly_report(self):
        """生成周度报告"""
        week_performance = self.analyze_weekly_performance()
        if not week_performance:
            return None
        
        report = {
            'report_type': 'weekly_parameter_monitor',
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'week': week_performance['week'],
            'summary': {
                'overall_status': self.get_overall_status(week_performance),
                'key_findings': self.get_key_findings(week_performance),
                'action_items': week_performance['recommendations']
            },
            'detailed_analysis': {
                'performance_metrics': week_performance['performance_metrics'],
                'trend_analysis': week_performance['trend_analysis'],
                'parameter_status': week_performance['parameter_status']
            },
            'next_week_plan': self.generate_next_week_plan(week_performance)
        }
        
        # 保存报告
        report_file = os.path.join(self.data_dir, 'weekly_monitoring_report.json')
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        return report
    
    def get_overall_status(self, week_performance):
        """获取整体状态"""
        metrics = week_performance['performance_metrics']
        param_status = week_performance['parameter_status']
        
        if metrics['sharpe_ratio'] >= 0.7 and metrics['win_rate'] >= 0.5:
            return 'excellent'
        elif metrics['sharpe_ratio'] >= 0.5 and metrics['win_rate'] >= 0.4:
            return 'good'
        elif metrics['sharpe_ratio'] >= 0.3 and metrics['win_rate'] >= 0.3:
            return 'acceptable'
        else:
            return 'needs_attention'
    
    def get_key_findings(self, week_performance):
        """获取关键发现"""
        findings = []
        
        # 检查样本内外表现
        trends = week_performance['trend_analysis']
        sample_gap = trends['sample_vs_oos']['gap']
        
        if sample_gap > 0.3:
            findings.append("样本内外表现差距较大，存在过拟合风险")
        elif sample_gap < -0.1:
            findings.append("样本外表现优于样本内，策略稳健")
        else:
            findings.append("样本内外表现一致，策略稳定")
        
        # 检查PBO风险
        pbo_risk = trends['pbo_risk']['risk_level']
        if pbo_risk == 'high':
            findings.append("PBO风险较高，需要关注参数优化")
        elif pbo_risk == 'medium':
            findings.append("PBO风险中等，建议密切监控")
        else:
            findings.append("PBO风险较低，参数稳健")
        
        # 检查参数状态
        param_status = week_performance['parameter_status']
        if param_status['optimization_status'] == 'optimized':
            findings.append("参数已优化，配置合理")
        elif param_status['optimization_status'] == 'acceptable':
            findings.append("参数配置可接受，建议微调")
        else:
            findings.append("参数需要重新优化")
        
        return findings
    
    def generate_next_week_plan(self, week_performance):
        """生成下周计划"""
        plan = {
            'monitoring_focus': [],
            'parameter_actions': [],
            'risk_management': []
        }
        
        # 确定监控重点
        metrics = week_performance['performance_metrics']
        if metrics['sharpe_ratio'] < 0.5:
            plan['monitoring_focus'].append("夏普比率监控")
        if metrics['win_rate'] < 0.4:
            plan['monitoring_focus'].append("胜率分析")
        if metrics['max_drawdown'] < -0.25:
            plan['monitoring_focus'].append("回撤控制")
        
        # 确定参数行动
        param_status = week_performance['parameter_status']
        if param_status['optimization_status'] == 'needs_review':
            plan['parameter_actions'].append("重新评估参数优化")
        if param_status['stability_score'] < 0.5:
            plan['parameter_actions'].append("提高参数稳定性")
        
        # 确定风险管理行动
        trends = week_performance['trend_analysis']
        if trends['pbo_risk']['risk_level'] == 'high':
            plan['risk_management'].append("加强风险控制")
        if abs(trends['sample_vs_oos']['gap']) > 0.3:
            plan['risk_management'].append("调整风险控制参数")
        
        return plan
    
    def run_weekly_monitoring(self):
        """运行周度监控"""
        print("=== 周度参数监控 ===")
        
        report = self.generate_weekly_report()
        if report:
            print(f"周度监控报告已保存至: weekly_monitoring_report.json")
            return report
        else:
            print("无法生成周度监控报告")
            return None

def main():
    """主函数"""
    monitor = WeeklyParameterMonitor()
    report = monitor.run_weekly_monitoring()
    
    if report:
        print("\n=== 周度监控摘要 ===")
        print(f"整体状态: {report['summary']['overall_status']}")
        print(f"关键发现数量: {len(report['summary']['key_findings'])}")
        print(f"行动项目数量: {len(report['summary']['action_items'])}")
        
        print("\n=== 关键发现 ===")
        for finding in report['summary']['key_findings']:
            print(f"- {finding}")
        
        print("\n=== 行动建议 ===")
        for action in report['summary']['action_items']:
            print(f"- {action}")

if __name__ == "__main__":
    main()