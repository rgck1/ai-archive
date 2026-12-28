#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据质量检查工具
用于验证下载的数据完整性、连续性和准确性
"""

import os
import pandas as pd
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
import glob

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('data_quality_check.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class DataQualityChecker:
    """数据质量检查器"""
    
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.report = {
            'check_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'data_dir': data_dir,
            'summary': {},
            'stock_files': {},
            'index_files': {},
            'issues': [],
            'recommendations': []
        }
    
    def check_file_integrity(self) -> Dict:
        """检查文件完整性"""
        logger.info("检查文件完整性...")
        
        # 检查股票文件
        stock_files = glob.glob(os.path.join(self.data_dir, "*.csv"))
        self.report['summary']['total_files'] = len(stock_files)
        
        valid_files = 0
        invalid_files = []
        
        for file_path in stock_files:
            try:
                df = pd.read_csv(file_path)
                if len(df) > 0:
                    valid_files += 1
                    # 提取文件名作为股票代码
                    stock_code = os.path.basename(file_path).replace('.csv', '')
                    self.report['stock_files'][stock_code] = {
                        'file_size': os.path.getsize(file_path),
                        'rows': len(df),
                        'columns': list(df.columns),
                        'has_duplicates': df.duplicated().any(),
                        'null_count': df.isnull().sum().to_dict()
                    }
                else:
                    invalid_files.append(file_path)
            except Exception as e:
                invalid_files.append(file_path)
                logger.error(f"文件 {file_path} 读取失败: {e}")
        
        self.report['summary']['valid_files'] = valid_files
        self.report['summary']['invalid_files'] = len(invalid_files)
        
        return self.report
    
    def check_data_continuity(self) -> Dict:
        """检查数据连续性"""
        logger.info("检查数据连续性...")
        
        for stock_code, file_info in self.report['stock_files'].items():
            file_path = os.path.join(self.data_dir, f"{stock_code}.csv")
            
            try:
                df = pd.read_csv(file_path)
                df['date'] = pd.to_datetime(df['date'])
                
                # 检查日期连续性
                df_sorted = df.sort_values('date')
                date_diff = df_sorted['date'].diff().dropna()
                
                # 检查是否有缺失的交易日
                min_date = df_sorted['date'].min()
                max_date = df_sorted['date'].max()
                expected_dates = pd.date_range(min_date, max_date, freq='D')
                actual_dates = set(df_sorted['date'].dt.date)
                missing_dates = expected_dates.difference(actual_dates)
                
                file_info.update({
                    'date_range': {
                        'start': min_date.strftime('%Y-%m-%d'),
                        'end': max_date.strftime('%Y-%m-%d'),
                        'total_days': (max_date - min_date).days + 1,
                        'actual_days': len(df_sorted),
                        'missing_days': len(missing_dates),
                        'missing_dates': missing_dates.strftime('%Y-%m-%d').tolist()[:10]  # 只显示前10个
                    },
                    'price_continuity': {
                        'has_nan': df[['open', 'high', 'low', 'close']].isnull().any().any(),
                        'price_consistency': (df['high'] >= df[['open', 'close']].all(axis=1)).all(),
                        'volume_consistency': (df['volume'] >= 0).all()
                    }
                })
                
                if len(missing_dates) > 0:
                    self.report['issues'].append({
                        'type': 'missing_dates',
                        'stock': stock_code,
                        'missing_count': len(missing_dates),
                        'severity': 'warning'
                    })
                
            except Exception as e:
                logger.error(f"检查 {stock_code} 数据连续性失败: {e}")
                self.report['issues'].append({
                    'type': 'continuity_error',
                    'stock': stock_code,
                    'error': str(e),
                    'severity': 'error'
                })
        
        return self.report
    
    def check_data_quality(self) -> Dict:
        """检查数据质量"""
        logger.info("检查数据质量...")
        
        quality_metrics = {
            'total_stocks': len(self.report['stock_files']),
            'stocks_with_issues': 0,
            'quality_scores': {},
            'issue_categories': {}
        }
        
        for stock_code, file_info in self.report['stock_files'].items():
            score = 100
            
            # 检查数据完整性
            if file_info['has_duplicates']:
                score -= 10
                if 'duplicates' not in quality_metrics['issue_categories']:
                    quality_metrics['issue_categories']['duplicates'] = 0
                quality_metrics['issue_categories']['duplicates'] += 1
            
            # 检查缺失值
            null_count = sum(file_info['null_count'].values())
            if null_count > 0:
                score -= min(5, null_count / 100)  # 每100个缺失值扣1分，最多扣5分
                if 'null_values' not in quality_metrics['issue_categories']:
                    quality_metrics['issue_categories']['null_values'] = 0
                quality_metrics['issue_categories']['null_values'] += 1
            
            # 检查日期连续性
            if 'date_range' in file_info:
                missing_ratio = file_info['date_range']['missing_days'] / file_info['date_range']['total_days']
                if missing_ratio > 0.1:  # 超过10%的日期缺失
                    score -= 20
                    if 'missing_dates' not in quality_metrics['issue_categories']:
                        quality_metrics['issue_categories']['missing_dates'] = 0
                    quality_metrics['issue_categories']['missing_dates'] += 1
                elif missing_ratio > 0.05:  # 5-10%的日期缺失
                    score -= 10
                    if 'missing_dates' not in quality_metrics['issue_categories']:
                        quality_metrics['issue_categories']['missing_dates'] = 0
                    quality_metrics['issue_categories']['missing_dates'] += 1
            
            quality_metrics['quality_scores'][stock_code] = score
            
            if score < 90:
                quality_metrics['stocks_with_issues'] += 1
                self.report['issues'].append({
                    'type': 'low_quality',
                    'stock': stock_code,
                    'score': score,
                    'severity': 'warning' if score >= 70 else 'error'
                })
        
        self.report['summary'].update(quality_metrics)
        return self.report
    
    def generate_recommendations(self) -> Dict:
        """生成改进建议"""
        logger.info("生成改进建议...")
        
        # 基于检查结果生成建议
        if self.report['summary']['invalid_files'] > 0:
            self.report['recommendations'].append({
                'priority': 'high',
                'action': '修复无效文件',
                'description': f'发现 {self.report["summary"]["invalid_files"]} 个无效文件，需要重新下载或修复'
            })
        
        if self.report['summary']['stocks_with_issues'] > 0:
            issue_ratio = self.report['summary']['stocks_with_issues'] / self.report['summary']['total_files']
            if issue_ratio > 0.3:
                self.report['recommendations'].append({
                    'priority': 'high',
                    'action': '数据质量提升',
                    'description': f'{issue_ratio:.1%} 的股票存在数据质量问题，建议重新下载或清洗数据'
                })
            else:
                self.report['recommendations'].append({
                    'priority': 'medium',
                    'action': '数据质量优化',
                    'description': f'发现 {self.report["summary"]["stocks_with_issues"]} 只股票存在数据质量问题，建议针对性修复'
                })
        
        # 检查数据覆盖范围
        if 'date_range' in self.report['stock_files']:
            min_date = min([info['date_range']['start'] for info in self.report['stock_files'].values()])
            max_date = max([info['date_range']['end'] for info in self.report['stock_files'].values()])
            
            if max_date < datetime.now().strftime('%Y-%m-%d'):
                self.report['recommendations'].append({
                    'priority': 'medium',
                    'action': '更新最新数据',
                    'description': f'数据最新日期为 {max_date}，建议更新至最新交易日'
                })
        
        # 建议定期检查
        self.report['recommendations'].append({
            'priority': 'low',
            'action': '定期检查',
            'description': '建议每月执行一次数据质量检查，确保数据完整性'
        })
        
        return self.report
    
    def run_full_check(self) -> Dict:
        """运行完整的数据质量检查"""
        logger.info("开始完整的数据质量检查...")
        
        self.check_file_integrity()
        self.check_data_continuity()
        self.check_data_quality()
        self.generate_recommendations()
        
        # 生成报告
        report_file = os.path.join(self.data_dir, 'data_quality_report.json')
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(self.report, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info(f"数据质量检查完成，报告已保存至: {report_file}")
        return self.report
    
    def print_summary(self):
        """打印检查摘要"""
        print("\n" + "="*50)
        print("数据质量检查摘要")
        print("="*50)
        print(f"检查时间: {self.report['check_time']}")
        print(f"数据目录: {self.report['data_dir']}")
        print(f"总文件数: {self.report['summary']['total_files']}")
        print(f"有效文件: {self.report['summary']['valid_files']}")
        print(f"无效文件: {self.report['summary']['invalid_files']}")
        print(f"问题股票: {self.report['summary']['stocks_with_issues']}/{self.report['summary']['total_files']}")
        
        if self.report['issues']:
            print("\n发现的问题:")
            for issue in self.report['issues'][:5]:  # 只显示前5个问题
                print(f"  - {issue['stock']}: {issue['type']} ({issue['severity']})")
        
        if self.report['recommendations']:
            print("\n改进建议:")
            for rec in self.report['recommendations'][:3]:  # 只显示前3个建议
                print(f"  - [{rec['priority']}] {rec['action']}: {rec['description']}")
        
        print("="*50)

def main():
    """主函数"""
    data_dir = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data/practical_data"
    
    if not os.path.exists(data_dir):
        print(f"数据目录不存在: {data_dir}")
        return
    
    # 创建数据质量检查器
    checker = DataQualityChecker(data_dir)
    
    # 运行检查
    report = checker.run_full_check()
    
    # 打印摘要
    checker.print_summary()
    
    # 计算平均质量分数
    if report['summary']['quality_scores']:
        avg_score = sum(report['summary']['quality_scores'].values()) / len(report['summary']['quality_scores'])
        print(f"\n平均质量分数: {avg_score:.1f}/100")
    
    return report

if __name__ == "__main__":
    main()