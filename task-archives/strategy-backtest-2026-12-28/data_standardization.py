#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据标准化工具
功能：统一数据结构与存放规则，创建标准化的数据目录结构
"""

import os
import json
import pandas as pd
import shutil
from datetime import datetime
import logging
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Optional

@dataclass
class DataStandard:
    """数据标准规范"""
    # 标准目录结构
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
    
    # 数据文件命名规范
    naming_conventions = {
        'stock_data': 'STOCK_{code}_{date}_{type}.csv',
        'etf_data': 'ETF_{code}_{date}_{type}.csv',
        'northbound_data': 'NORTHBOUND_{date}_{type}.csv',
        'dragon_tiger_data': 'DRAGON_TIGER_{date}_{type}.csv',
        'margin_data': 'MARGIN_{date}_{type}.csv',
        'daily_report': 'DAILY_REPORT_{date}.csv',
        'backup_file': 'BACKUP_{date}_{hash}.csv'
    }
    
    # 数据质量规则
    quality_rules = {
        'required_fields': ['date', 'code'],
        'date_format': '%Y-%m-%d',
        'numeric_fields': ['open', 'high', 'low', 'close', 'volume', 'amount'],
        'validation_rules': {
            'price_range': (0, 10000),  # 价格范围
            'volume_range': (0, None),  # 交易量范围
            'date_range': ('2010-01-01', '2030-12-31')  # 日期范围
        }
    }

class DataStandardization:
    """数据标准化处理器"""
    
    def __init__(self, project_root):
        self.project_root = Path(project_root)
        self.standard = DataStandard()
        self.logger = self.setup_logging()
        
        # 原始数据映射
        self.data_mapping = {
            'output/': 'data/processed/',
            'multi_source_backup/': 'data/backup/',
            'douyin_new/': 'data/raw/douyin/'
        }
        
    def setup_logging(self):
        """设置日志"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.project_root / 'data_standardization.log', encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        return logging.getLogger(__name__)
    
    def create_standard_structure(self):
        """创建标准目录结构"""
        self.logger.info("开始创建标准目录结构")
        
        def create_directory(structure, base_path):
            for dir_name, description in structure.items():
                full_path = base_path / dir_name
                full_path.mkdir(parents=True, exist_ok=True)
                self.logger.info(f"创建目录: {full_path} ({description})")
                
                if isinstance(description, dict):
                    create_directory(description, full_path)
        
        # 在项目根目录下创建标准结构
        create_directory(self.standard.standard_structure, self.project_root)
        
        # 创建标准化后的数据目录
        standardized_data_dir = self.project_root / 'data_standardized'
        standardized_data_dir.mkdir(parents=True, exist_ok=True)
        
        self.logger.info("标准目录结构创建完成")
        return standardized_data_dir
    
    def analyze_current_structure(self):
        """分析当前数据结构"""
        self.logger.info("开始分析当前数据结构")
        
        current_structure = {}
        
        for source_dir, target_dir in self.data_mapping.items():
            source_path = self.project_root / source_dir
            if source_path.exists():
                current_structure[source_dir] = {
                    'path': str(source_path),
                    'target': target_dir,
                    'files': self.count_files(source_path),
                    'size_mb': self.get_directory_size(source_path)
                }
        
        # 保存结构分析结果
        analysis_file = self.project_root / 'current_structure_analysis.json'
        with open(analysis_file, 'w', encoding='utf-8') as f:
            json.dump(current_structure, f, ensure_ascii=False, indent=2)
        
        self.logger.info("当前数据结构分析完成")
        return current_structure
    
    def count_files(self, directory):
        """统计目录中的文件数量"""
        count = 0
        for file_path in directory.rglob('*'):
            if file_path.is_file():
                count += 1
        return count
    
    def get_directory_size(self, directory):
        """获取目录大小（MB）"""
        total_size = 0
        for file_path in directory.rglob('*'):
            if file_path.is_file():
                total_size += file_path.stat().st_size
        return round(total_size / (1024 * 1024), 2)
    
    def generate_standardization_plan(self):
        """生成标准化计划"""
        self.logger.info("开始生成标准化计划")
        
        # 分析当前结构
        current_structure = self.analyze_current_structure()
        
        # 生成迁移计划
        migration_plan = {
            'plan_generated_time': datetime.now().isoformat(),
            'source_to_target_mapping': {},
            'file_classification': {},
            'estimated_workload': {},
            'risk_assessment': {}
        }
        
        # 分析文件分类
        for source_dir, info in current_structure.items():
            target_dir = info['target']
            
            # 分析文件类型
            file_types = self.analyze_file_types(Path(info['path']))
            
            migration_plan['source_to_target_mapping'][source_dir] = target_dir
            migration_plan['file_classification'][source_dir] = file_types
            migration_plan['estimated_workload'][source_dir] = {
                'file_count': info['files'],
                'size_mb': info['size_mb'],
                'estimated_time_minutes': max(10, info['files'] // 100)  # 估算时间
            }
            
            # 风险评估
            migration_plan['risk_assessment'][source_dir] = self.assess_migration_risks(
                Path(info['path']), file_types
            )
        
        # 保存标准化计划
        plan_file = self.project_root / 'standardization_plan.json'
        with open(plan_file, 'w', encoding='utf-8') as f:
            json.dump(migration_plan, f, ensure_ascii=False, indent=2)
        
        self.logger.info("标准化计划生成完成")
        return migration_plan
    
    def analyze_file_types(self, directory):
        """分析文件类型分布"""
        file_types = {}
        
        for file_path in directory.rglob('*'):
            if file_path.is_file():
                file_ext = file_path.suffix.lower()
                if file_ext not in file_types:
                    file_types[file_ext] = {
                        'count': 0,
                        'total_size_mb': 0,
                        'sample_files': []
                    }
                
                file_types[file_ext]['count'] += 1
                file_types[file_ext]['total_size_mb'] += file_path.stat().st_size / (1024 * 1024)
                
                # 收集样本文件
                if len(file_types[file_ext]['sample_files']) < 3:
                    file_types[file_ext]['sample_files'].append(file_path.name)
        
        return file_types
    
    def assess_migration_risks(self, directory, file_types):
        """评估迁移风险"""
        risks = []
        
        # 检查大文件
        large_files = []
        for file_path in directory.rglob('*'):
            if file_path.is_file() and file_path.stat().st_size > 100 * 1024 * 1024:  # 100MB
                large_files.append(file_path.name)
        
        if large_files:
            risks.append({
                'type': 'large_files',
                'severity': 'medium',
                'description': f'发现 {len(large_files)} 个大文件（>100MB）',
                'affected_files': large_files
            })
        
        # 检查特殊文件类型
        special_extensions = ['.exe', '.dll', '.bin', '.tmp']
        special_files = []
        for ext, info in file_types.items():
            if ext in special_extensions:
                special_files.extend(info['sample_files'])
        
        if special_files:
            risks.append({
                'type': 'special_files',
                'severity': 'low',
                'description': f'发现特殊文件类型: {special_extensions}',
                'affected_files': special_files
            })
        
        # 检查文件名问题
        naming_issues = []
        for file_path in directory.rglob('*'):
            if file_path.is_file():
                filename = file_path.name
                if any(char in filename for char in [' ', '#', '$', '%', '&', '*', '(', ')', '+', '=', '@', '~', '`', '|', '\\', '/', ':', ';', '"', "'", '<', '>', '?', '[', ']', '{', '}']):
                    naming_issues.append(filename)
        
        if naming_issues:
            risks.append({
                'type': 'naming_issues',
                'severity': 'medium',
                'description': f'发现 {len(naming_issues)} 个文件名包含特殊字符',
                'affected_files': naming_issues[:10]  # 只显示前10个
            })
        
        return risks
    
    def execute_standardization(self, confirm=True):
        """执行标准化操作"""
        if not confirm:
            print("标准化操作需要确认，请设置 confirm=True")
            return False
        
        self.logger.info("开始执行标准化操作")
        
        # 生成标准化计划
        plan = self.generate_standardization_plan()
        
        # 创建标准目录结构
        standardized_data_dir = self.create_standard_structure()
        
        # 执行文件迁移
        migration_results = {}
        
        for source_dir, target_dir in plan['source_to_target_mapping'].items():
            source_path = self.project_root / source_dir
            target_path = standardized_data_dir / target_dir
            
            if source_path.exists():
                migration_result = self.migrate_directory(source_path, target_path)
                migration_results[source_dir] = migration_result
        
        # 生成迁移报告
        migration_report = {
            'execution_time': datetime.now().isoformat(),
            'standardized_data_dir': str(standardized_data_dir),
            'migration_results': migration_results,
            'summary': self.generate_migration_summary(migration_results),
            'quality_check': self.perform_quality_check(standardized_data_dir)
        }
        
        # 保存迁移报告
        report_file = self.project_root / 'standardization_report.json'
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(migration_report, f, ensure_ascii=False, indent=2)
        
        self.logger.info("标准化操作执行完成")
        return migration_report
    
    def migrate_directory(self, source_path, target_path):
        """迁移目录"""
        self.logger.info(f"开始迁移目录: {source_path} -> {target_path}")
        
        migration_result = {
            'source_path': str(source_path),
            'target_path': str(target_path),
            'files_moved': 0,
            'files_failed': 0,
            'errors': [],
            'start_time': datetime.now().isoformat()
        }
        
        try:
            # 确保目标目录存在
            target_path.mkdir(parents=True, exist_ok=True)
            
            # 移动文件
            for file_path in source_path.rglob('*'):
                if file_path.is_file():
                    try:
                        # 计算相对路径
                        relative_path = file_path.relative_to(source_path)
                        target_file_path = target_path / relative_path
                        
                        # 确保目标目录存在
                        target_file_path.parent.mkdir(parents=True, exist_ok=True)
                        
                        # 移动文件
                        shutil.move(str(file_path), str(target_file_path))
                        migration_result['files_moved'] += 1
                        
                        self.logger.debug(f"移动文件: {file_path} -> {target_file_path}")
                        
                    except Exception as e:
                        migration_result['files_failed'] += 1
                        migration_result['errors'].append({
                            'file': str(file_path),
                            'error': str(e)
                        })
                        self.logger.error(f"移动文件失败: {file_path} - {e}")
            
            migration_result['end_time'] = datetime.now().isoformat()
            migration_result['duration_seconds'] = (
                datetime.fromisoformat(migration_result['end_time']) - 
                datetime.fromisoformat(migration_result['start_time'])
            ).total_seconds()
            
        except Exception as e:
            migration_result['error'] = str(e)
            self.logger.error(f"目录迁移失败: {e}")
        
        self.logger.info(f"目录迁移完成: {migration_result['files_moved']} 个文件成功, {migration_result['files_failed']} 个文件失败")
        return migration_result
    
    def generate_migration_summary(self, migration_results):
        """生成迁移汇总"""
        summary = {
            'total_files_moved': 0,
            'total_files_failed': 0,
            'success_rate': 0,
            'total_duration_seconds': 0,
            'directories_processed': len(migration_results)
        }
        
        for result in migration_results.values():
            summary['total_files_moved'] += result['files_moved']
            summary['total_files_failed'] += result['files_failed']
            summary['total_duration_seconds'] += result.get('duration_seconds', 0)
        
        total_files = summary['total_files_moved'] + summary['total_files_failed']
        if total_files > 0:
            summary['success_rate'] = summary['total_files_moved'] / total_files
        
        return summary
    
    def perform_quality_check(self, data_directory):
        """执行质量检查"""
        self.logger.info("开始执行数据质量检查")
        
        quality_report = {
            'check_time': datetime.now().isoformat(),
            'total_files': 0,
            'passed_files': 0,
            'failed_files': 0,
            'issues_found': []
        }
        
        # 检查CSV文件格式
        for csv_file in data_directory.rglob('*.csv'):
            quality_report['total_files'] += 1
            
            try:
                # 读取CSV文件
                df = pd.read_csv(csv_file)
                
                # 检查必需字段
                required_fields = self.standard.quality_rules['required_fields']
                missing_fields = [field for field in required_fields if field not in df.columns]
                
                if missing_fields:
                    quality_report['failed_files'] += 1
                    quality_report['issues_found'].append({
                        'file': str(csv_file),
                        'type': 'missing_required_fields',
                        'missing_fields': missing_fields
                    })
                else:
                    quality_report['passed_files'] += 1
                    
            except Exception as e:
                quality_report['failed_files'] += 1
                quality_report['issues_found'].append({
                    'file': str(csv_file),
                    'type': 'format_error',
                    'error': str(e)
                })
        
        # 检查目录结构
        required_dirs = [
            'data/raw',
            'data/processed',
            'data/daily',
            'data/historical',
            'data/backup',
            'reports/daily',
            'logs/system'
        ]
        
        for dir_path in required_dirs:
            full_path = data_directory / dir_path
            if not full_path.exists():
                quality_report['issues_found'].append({
                    'type': 'missing_directory',
                    'directory': dir_path,
                    'path': str(full_path)
                })
        
        self.logger.info(f"质量检查完成: {quality_report['passed_files']}/{quality_report['total_files']} 文件通过检查")
        return quality_report
    
    def create_data_catalog(self, data_directory):
        """创建数据目录"""
        self.logger.info("开始创建数据目录")
        
        catalog = {
            'created_time': datetime.now().isoformat(),
            'data_directory': str(data_directory),
            'categories': {},
            'file_statistics': {},
            'access_patterns': {}
        }
        
        # 按类别组织文件
        for category_dir in ['raw', 'processed', 'daily', 'historical', 'backup']:
            category_path = data_directory / 'data' / category_dir
            if category_path.exists():
                catalog['categories'][category_dir] = {
                    'path': str(category_path),
                    'files': [],
                    'total_size_mb': 0
                }
                
                for file_path in category_path.rglob('*'):
                    if file_path.is_file():
                        file_info = {
                            'name': file_path.name,
                            'size_mb': file_path.stat().st_size / (1024 * 1024),
                            'modified_time': datetime.fromtimestamp(file_path.stat().st_mtime).isoformat(),
                            'file_type': file_path.suffix.lower()
                        }
                        catalog['categories'][category_dir]['files'].append(file_info)
                        catalog['categories'][category_dir]['total_size_mb'] += file_info['size_mb']
        
        # 保存数据目录
        catalog_file = data_directory / 'data_catalog.json'
        with open(catalog_file, 'w', encoding='utf-8') as f:
            json.dump(catalog, f, ensure_ascii=False, indent=2)
        
        self.logger.info("数据目录创建完成")
        return catalog

def main():
    """主函数"""
    project_root = "D:/新建文件夹/2026-12-18-21-58-36"
    
    # 创建标准化处理器
    standardizer = DataStandardization(project_root)
    
    # 执行标准化
    try:
        # 先生成计划供用户确认
        plan = standardizer.generate_standardization_plan()
        print("标准化计划已生成，请确认后执行")
        print(f"计划包含 {len(plan['source_to_target_mapping'])} 个目录的迁移")
        print(f"预计工作量: {plan['estimated_workload']}")
        
        # 执行标准化（需要用户确认）
        # migration_report = standardizer.execute_standardization(confirm=True)
        
    except Exception as e:
        print(f"标准化执行失败: {e}")

if __name__ == "__main__":
    main()
