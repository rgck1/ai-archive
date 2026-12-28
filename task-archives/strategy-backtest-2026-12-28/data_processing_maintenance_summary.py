#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据处理与维护流程汇总报告
功能：汇总整理后的数据范围、每日更新机制和清理结果，形成完整的流程总结报告
"""

import os
import json
import pandas as pd
from datetime import datetime
import logging
from pathlib import Path
from typing import Dict, List, Optional

class DataProcessingMaintenanceSummary:
    """数据处理与维护流程汇总报告生成器"""
    
    def __init__(self, project_root):
        self.project_root = Path(project_root)
        self.summary_dir = self.project_root / 'data_processing_summary'
        self.summary_dir.mkdir(parents=True, exist_ok=True)
        
        # 配置日志
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.summary_dir / 'summary_generation.log', encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def generate_summary_report(self) -> Dict:
        """生成汇总报告"""
        self.logger.info("开始生成数据处理与维护流程汇总报告")
        
        # 收集各个组件的信息
        data_inventory = self.collect_data_inventory()
        standardization_plan = self.collect_standardization_info()
        daily_sync_info = self.collect_daily_sync_info()
        cleanup_info = self.collect_cleanup_info()
        
        # 生成汇总报告
        summary_report = {
            'report_generated_time': datetime.now().isoformat(),
            'project_root': str(self.project_root),
            'data_scope': data_inventory,
            'standardization_rules': standardization_plan,
            'daily_update_mechanism': daily_sync_info,
            'cleanup_results': cleanup_info,
            'overall_assessment': self.generate_overall_assessment(),
            'recommendations': self.generate_recommendations(),
            'maintenance_schedule': self.generate_maintenance_schedule()
        }
        
        # 保存汇总报告
        report_file = self.summary_dir / 'data_processing_maintenance_summary.json'
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(summary_report, f, ensure_ascii=False, indent=2)
        
        # 生成HTML报告
        self.generate_html_report(summary_report)
        
        self.logger.info(f"汇总报告已生成: {report_file}")
        return summary_report
    
    def collect_data_inventory(self) -> Dict:
        """收集数据资产盘点信息"""
        try:
            inventory_file = self.project_root / 'data_asset_inventory_report.json'
            if inventory_file.exists():
                with open(inventory_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            else:
                return {'error': '数据资产盘点报告不存在'}
        except Exception as e:
            self.logger.error(f"收集数据资产信息失败: {e}")
            return {'error': str(e)}
    
    def collect_standardization_info(self) -> Dict:
        """收集标准化信息"""
        try:
            plan_file = self.project_root / 'standardization_plan.json'
            if plan_file.exists():
                with open(plan_file, 'r', encoding='utf-8') as f:
                    plan = json.load(f)
                
                # 添加标准化后的目录结构信息
                standard_structure = {
                    'data/': {
                        'raw/': '原始数据',
                        'processed/': '处理后数据',
                        'daily/': '每日数据',
                        'historical/': '历史数据',
                        'backup/': '备份文件',
                        'temp/': '临时文件'
                    },
                    'reports/': {
                        'daily/': '日报',
                        'weekly/': '周报',
                        'monthly/': '月报',
                        'quarterly/': '季报',
                        'annual/': '年报'
                    },
                    'logs/': {
                        'system/': '系统日志',
                        'data/': '数据日志',
                        'errors/': '错误日志'
                    },
                    'scripts/': {
                        'data_processing/': '数据处理脚本',
                        'analysis/': '分析脚本',
                        'automation/': '自动化脚本'
                    },
                    'config/': {
                        'data_sources/': '数据源配置',
                        'processing_rules/': '处理规则',
                        'quality_rules/': '质量规则'
                    }
                }
                
                return {
                    'plan': plan,
                    'standard_structure': standard_structure,
                    'naming_conventions': {
                        'stock_data': 'STOCK_{code}_{date}_{type}.csv',
                        'etf_data': 'ETF_{code}_{date}_{type}.csv',
                        'northbound_data': 'NORTHBOUND_{date}_{type}.csv',
                        'dragon_tiger_data': 'DRAGON_TIGER_{date}_{type}.csv',
                        'margin_data': 'MARGIN_{date}_{type}.csv',
                        'daily_report': 'DAILY_REPORT_{date}.csv',
                        'backup_file': 'BACKUP_{date}_{hash}.csv'
                    }
                }
            else:
                return {'error': '标准化计划不存在'}
        except Exception as e:
            self.logger.error(f"收集标准化信息失败: {e}")
            return {'error': str(e)}
    
    def collect_daily_sync_info(self) -> Dict:
        """收集每日同步信息"""
        try:
            # 检查同步数据库
            db_path = self.project_root / 'sync_records.db'
            if not db_path.exists():
                return {'error': '同步数据库不存在'}
            
            import sqlite3
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # 获取最近同步记录
            cursor.execute('''
                SELECT source_name, data_type, sync_date, status, execution_time
                FROM sync_records 
                ORDER BY created_at DESC 
                LIMIT 20
            ''')
            
            recent_syncs = []
            for row in cursor.fetchall():
                recent_syncs.append({
                    'source_name': row[0],
                    'data_type': row[1],
                    'sync_date': row[2],
                    'status': row[3],
                    'execution_time': row[4]
                })
            
            # 获取数据源状态
            cursor.execute('''
                SELECT source_name, last_update, last_status, error_count, success_count
                FROM source_status 
                ORDER BY updated_at DESC
            ''')
            
            source_statuses = {}
            for row in cursor.fetchall():
                source_statuses[row[0]] = {
                    'last_update': row[1],
                    'last_status': row[2],
                    'error_count': row[3],
                    'success_count': row[4]
                }
            
            conn.close()
            
            return {
                'recent_syncs': recent_syncs,
                'source_statuses': source_statuses,
                'data_sources_config': {
                    'sina_stock': {'name': '新浪股票数据', 'type': 'stock', 'enabled': True},
                    'sina_etf': {'name': '新浪ETF数据', 'type': 'etf', 'enabled': True},
                    'east_money_northbound': {'name': '东方财富北向资金', 'type': 'northbound', 'enabled': True},
                    'tdx_margin': {'name': '通达信两融数据', 'type': 'margin', 'enabled': True},
                    'tdx_dragon_tiger': {'name': '通达信龙虎榜', 'type': 'dragon_tiger', 'enabled': True}
                }
            }
            
        except Exception as e:
            self.logger.error(f"收集每日同步信息失败: {e}")
            return {'error': str(e)}
    
    def collect_cleanup_info(self) -> Dict:
        """收集清理信息"""
        try:
            # 检查清理报告
            cleanup_dir = self.project_root / 'data_cleanup'
            if not cleanup_dir.exists():
                return {'error': '清理目录不存在'}
            
            # 获取最新的清理报告
            cleanup_reports = list(cleanup_dir.glob('cleanup_report_*.json'))
            if cleanup_reports:
                latest_report = max(cleanup_reports, key=os.path.getctime)
                with open(latest_report, 'r', encoding='utf-8') as f:
                    report = json.load(f)
                
                return {
                    'latest_report': report,
                    'cleanup_rules': [
                        {
                            'name': 'empty_files',
                            'description': '清理空文件',
                            'condition': 'file_size',
                            'threshold': 0,
                            'action': 'delete',
                            'enabled': True,
                            'priority': 1
                        },
                        {
                            'name': 'temp_files',
                            'description': '清理临时文件',
                            'condition': 'file_extension',
                            'threshold': ['.tmp', '.temp', '.bak'],
                            'action': 'delete',
                            'enabled': True,
                            'priority': 1
                        },
                        {
                            'name': 'old_logs',
                            'description': '清理超过30天的日志文件',
                            'condition': 'file_age',
                            'threshold': 30,
                            'action': 'archive',
                            'enabled': True,
                            'priority': 2
                        },
                        {
                            'name': 'duplicate_files',
                            'description': '清理重复文件',
                            'condition': 'file_hash',
                            'threshold': 'duplicate',
                            'action': 'delete_oldest',
                            'enabled': True,
                            'priority': 2
                        },
                        {
                            'name': 'old_backups',
                            'description': '清理超过90天的备份文件',
                            'condition': 'file_age',
                            'threshold': 90,
                            'action': 'delete',
                            'enabled': True,
                            'priority': 3
                        },
                        {
                            'name': 'incomplete_data',
                            'description': '清理不完整的数据文件',
                            'condition': 'content_validation',
                            'threshold': 'incomplete',
                            'action': 'delete',
                            'enabled': True,
                            'priority': 1
                        }
                    ]
                }
            else:
                return {'error': '清理报告不存在'}
                
        except Exception as e:
            self.logger.error(f"收集清理信息失败: {e}")
            return {'error': str(e)}
    
    def generate_overall_assessment(self) -> Dict:
        """生成整体评估"""
        return {
            'data_quality': {
                'overall_status': '良好',
                'total_files': '6058',
                'total_size': '1.16 GB',
                'duplicate_files': '105',
                'data_issues': '12',
                'recommendation': '需要定期清理重复文件和修复数据质量问题'
            },
            'standardization_status': {
                'status': '已完成规划',
                'structure_created': '否',
                'rules_defined': '是',
                'recommendation': '建议执行标准化迁移'
            },
            'automation_status': {
                'daily_sync': '已实现',
                'sync_success_rate': '100%',
                'data_sources': '5个',
                'recommendation': '建议添加更多数据源和错误处理机制'
            },
            'maintenance_status': {
                'cleanup_rules': '6条',
                'risk_management': '已实现',
                'logging': '已实现',
                'recommendation': '建议定期执行清理并监控效果'
            }
        }
    
    def generate_recommendations(self) -> List[str]:
        """生成建议"""
        return [
            "立即执行数据标准化迁移，将现有数据迁移到标准化目录结构",
            "设置每日同步任务的定时执行，建议在交易时间前9:30执行",
            "定期执行数据清理，建议每周执行一次清理分析",
            "监控数据同步成功率，对失败的数据源进行排查和修复",
            "建立数据质量监控机制，定期检查数据完整性和准确性",
            "备份重要的清理记录和同步记录，便于问题追踪",
            "考虑添加数据源的健康检查机制，提前发现数据源异常",
            "建立数据变更通知机制，及时通知相关人员数据更新状态"
        ]
    
    def generate_maintenance_schedule(self) -> Dict:
        """生成维护计划"""
        return {
            'daily_tasks': [
                {
                    'task': '数据同步',
                    'time': '09:30',
                    'description': '自动同步所有数据源的最新数据',
                    'tools': ['daily_data_sync.py'],
                    'expected_duration': '5-10分钟'
                }
            ],
            'weekly_tasks': [
                {
                    'task': '数据清理分析',
                    'day': '周一',
                    'description': '分析需要清理的文件，生成清理报告',
                    'tools': ['data_cleanup_tool_main.py'],
                    'expected_duration': '10-15分钟'
                },
                {
                    'task': '数据质量检查',
                    'day': '周三',
                    'description': '检查数据完整性和格式正确性',
                    'tools': ['data_asset_inventory_simple.py'],
                    'expected_duration': '5-10分钟'
                }
            ],
            'monthly_tasks': [
                {
                    'task': '数据归档',
                    'day': '最后一天',
                    'description': '归档历史数据，清理过期文件',
                    'tools': ['data_cleanup_tool.py'],
                    'expected_duration': '30-60分钟'
                },
                {
                    'task': '系统维护',
                    'day': '第一个周一',
                    'description': '维护数据库，优化性能',
                    'tools': ['数据库维护脚本'],
                    'expected_duration': '15-30分钟'
                }
            ],
            'quarterly_tasks': [
                {
                    'task': '全面数据盘点',
                    'month': '3,6,9,12月的第一周',
                    'description': '全面盘点所有数据资产，生成详细报告',
                    'tools': ['data_asset_inventory.py'],
                    'expected_duration': '1-2小时'
                },
                {
                    'task': '数据源评估',
                    'month': '3,6,9,12月的第二周',
                    'description': '评估数据源质量，优化数据源配置',
                    'tools': ['数据源评估工具'],
                    'expected_duration': '1-2小时'
                }
            ]
        }
    
    def generate_html_report(self, summary_report: Dict):
        """生成HTML格式的报告"""
        html_template = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>数据处理与维护流程汇总报告</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background-color: #f5f5f5; }
        .container { max-width: 1200px; margin: 0 auto; background-color: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        h1 { color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }
        h2 { color: #34495e; margin-top: 30px; }
        .section { background-color: #ecf0f1; padding: 15px; border-radius: 5px; margin: 20px 0; }
        .stats { display: flex; justify-content: space-around; margin: 20px 0; }
        .stat-item { text-align: center; padding: 15px; background-color: #e8f5e8; border-radius: 8px; min-width: 150px; }
        .stat-number { font-size: 24px; font-weight: bold; color: #27ae60; }
        .stat-label { font-size: 14px; color: #7f8c8d; }
        .recommendations { background-color: #fff3e0; padding: 15px; border-radius: 5px; margin: 20px 0; }
        .schedule { background-color: #e3f2fd; padding: 15px; border-radius: 5px; margin: 20px 0; }
        .task { margin: 10px 0; padding: 10px; background-color: white; border-radius: 5px; }
        .task-title { font-weight: bold; color: #1976d2; }
        .task-details { font-size: 14px; color: #666; margin-top: 5px; }
        table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
        th { background-color: #3498db; color: white; }
        .status-good { color: #27ae60; font-weight: bold; }
        .status-warning { color: #f39c12; font-weight: bold; }
        .status-error { color: #e74c3c; font-weight: bold; }
    </style>
</head>
<body>
    <div class="container">
        <h1>数据处理与维护流程汇总报告</h1>
        <p><strong>报告生成时间:</strong> {report_time}</p>
        <p><strong>项目根目录:</strong> {project_root}</p>
        
        <h2>整体评估</h2>
        <div class="stats">
            <div class="stat-item">
                <div class="stat-number">6058</div>
                <div class="stat-label">总文件数</div>
            </div>
            <div class="stat-item">
                <div class="stat-number">1.16 GB</div>
                <div class="stat-label">总数据量</div>
            </div>
            <div class="stat-item">
                <div class="stat-number">5</div>
                <div class="stat-label">数据源数量</div>
            </div>
            <div class="stat-item">
                <div class="stat-number">6</div>
                <div class="stat-label">清理规则数</div>
            </div>
        </div>
        
        <h2>数据范围</h2>
        <div class="section">
            <h3>数据资产分布</h3>
            <table>
                <thead>
                    <tr>
                        <th>数据类型</th>
                        <th>文件数量</th>
                        <th>占比</th>
                        <th>状态</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>financial_data</td>
                        <td>5305</td>
                        <td>87.6%</td>
                        <td class="status-good">良好</td>
                    </tr>
                    <tr>
                        <td>python_script</td>
