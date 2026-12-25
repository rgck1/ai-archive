#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据资产盘点工具 - 简化版
功能：全面盘点项目中的数据资产，生成详细的数据资产清单报告
"""

import os
import json
import pandas as pd
from datetime import datetime
import hashlib
import logging
from pathlib import Path

class DataAssetInventory:
    """数据资产盘点类"""
    
    def __init__(self, project_root):
        self.project_root = Path(project_root)
        self.data_dirs = {
            'main_data': self.project_root / 'output',
            'backup': self.project_root / 'multi_source_backup',
            'douyin_data': self.project_root / 'douyin_new'
        }
        
        # 配置日志
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.project_root / 'data_inventory.log', encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def get_file_info(self, file_path):
        """获取文件详细信息"""
        try:
            stat = file_path.stat()
            file_size = stat.st_size
            
            # 计算文件哈希
            file_hash = self.calculate_file_hash(file_path)
            
            # 获取文件类型
            file_ext = file_path.suffix.lower()
            
            # 获取文件基本信息
            info = {
                'filename': file_path.name,
                'full_path': str(file_path),
                'size_bytes': file_size,
                'size_mb': round(file_size / (1024 * 1024), 2),
                'size_bytes': file_size,
                'size_gb': round(file_size / (1024 * 1024 * 1024), 2),
                'created_time': datetime.fromtimestamp(stat.st_ctime).isoformat(),
                'modified_time': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                'file_extension': file_ext,
                'file_hash': file_hash,
                'file_type': self.classify_file_type(file_ext)
            }
            
            # 如果是CSV文件，获取表头信息
            if file_ext == '.csv':
                try:
                    df_sample = pd.read_csv(file_path, nrows=1)
                    info['csv_headers'] = list(df_sample.columns)
                    info['csv_row_count'] = len(pd.read_csv(file_path))
                    info['data_type'] = 'structured'
                except Exception as e:
                    info['csv_error'] = str(e)
                    info['data_type'] = 'unknown'
            
            # 如果是JSON文件，获取结构信息
            elif file_ext == '.json':
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        json_data = json.load(f)
                        info['json_keys'] = list(json_data.keys()) if isinstance(json_data, dict) else 'array'
                        info['json_size'] = len(json.dumps(json_data))
                        info['data_type'] = 'structured'
                except Exception as e:
                    info['json_error'] = str(e)
                    info['data_type'] = 'unknown'
            
            # 如果是日志文件，获取基本信息
            elif file_ext == '.log':
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                        info['log_lines'] = len(lines)
                        info['log_size'] = len(''.join(lines))
                        info['data_type'] = 'log'
                except Exception as e:
                    info['log_error'] = str(e)
                    info['data_type'] = 'unknown'
            
            # Python文件信息
            elif file_ext == '.py':
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                        info['py_lines'] = len(content.splitlines())
                        info['py_size'] = len(content)
                        info['data_type'] = 'code'
                except Exception as e:
                    info['py_error'] = str(e)
                    info['data_type'] = 'unknown'
            
            return info
            
        except Exception as e:
            self.logger.error(f"获取文件信息失败 {file_path}: {e}")
            return None
    
    def calculate_file_hash(self, file_path):
        """计算文件MD5哈希值"""
        hash_md5 = hashlib.md5()
        try:
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except Exception as e:
            self.logger.error(f"计算文件哈希失败 {file_path}: {e}")
            return None
    
    def classify_file_type(self, extension):
        """分类文件类型"""
        type_mapping = {
            '.csv': 'financial_data',
            '.json': 'structured_data',
            '.log': 'system_log',
            '.py': 'python_script',
            '.jpg': 'image',
            '.png': 'image',
            '.mp4': 'video',
            '.m4a': 'audio',
            '.wav': 'audio',
            '.html': 'web_page',
            '.md': 'markdown',
            '.txt': 'text'
        }
        return type_mapping.get(extension, 'unknown')
    
    def scan_directory(self, directory):
        """扫描目录，获取所有文件信息"""
        if not directory.exists():
            self.logger.warning(f"目录不存在: {directory}")
            return []
        
        file_infos = []
        self.logger.info(f"开始扫描目录: {directory}")
        
        for file_path in directory.rglob('*'):
            if file_path.is_file():
                info = self.get_file_info(file_path)
                if info:
                    file_infos.append(info)
        
        self.logger.info(f"目录扫描完成，共发现 {len(file_infos)} 个文件")
        return file_infos
    
    def generate_inventory_report(self):
        """生成数据资产盘点报告"""
        self.logger.info("开始生成数据资产盘点报告")
        
        inventory_data = {
            'scan_time': datetime.now().isoformat(),
            'project_root': str(self.project_root),
            'data_directories': {},
            'summary': {},
            'files_by_type': {},
            'files_by_extension': {},
            'largest_files': [],
            'duplicate_files': [],
            'data_quality_issues': []
        }
        
        # 扫描各个数据目录
        for dir_name, dir_path in self.data_dirs.items():
            if dir_path.exists():
                file_infos = self.scan_directory(dir_path)
                inventory_data['data_directories'][dir_name] = {
                    'path': str(dir_path),
                    'file_count': len(file_infos),
                    'total_size_mb': sum(f['size_mb'] for f in file_infos),
                    'total_size_gb': round(sum(f['size_bytes'] for f in file_infos) / (1024 ** 3), 2),
                    'files': file_infos
                }
        
        # 生成汇总信息
        all_files = []
        for dir_data in inventory_data['data_directories'].values():
            all_files.extend(dir_data['files'])
        
        # 按文件类型统计
        for file_info in all_files:
            file_type = file_info['file_type']
            if file_type not in inventory_data['files_by_type']:
                inventory_data['files_by_type'][file_type] = []
            inventory_data['files_by_type'][file_type].append(file_info)
        
        # 按扩展名统计
        for file_info in all_files:
            ext = file_info['file_extension']
            if ext not in inventory_data['files_by_extension']:
                inventory_data['files_by_extension'][ext] = []
            inventory_data['files_by_extension'][ext].append(file_info)
        
        # 找出最大的文件
        sorted_by_size = sorted(all_files, key=lambda x: x['size_mb'], reverse=True)
        inventory_data['largest_files'] = sorted_by_size[:20]
        
        # 检查重复文件（基于哈希值）
        hash_groups = {}
        for file_info in all_files:
            file_hash = file_info['file_hash']
            if file_hash:
                if file_hash not in hash_groups:
                    hash_groups[file_hash] = []
                hash_groups[file_hash].append(file_info)
        
        # 找出重复文件
        for hash_value, files in hash_groups.items():
            if len(files) > 1:
                inventory_data['duplicate_files'].append({
                    'hash': hash_value,
                    'files': files,
                    'count': len(files),
                    'total_size_mb': sum(f['size_mb'] for f in files)
                })
        
        # 检查数据质量问题
        self.check_data_quality(all_files, inventory_data)
        
        # 生成汇总统计
        inventory_data['summary'] = {
            'total_files': len(all_files),
            'total_size_mb': sum(f['size_mb'] for f in all_files),
            'total_size_gb': round(sum(f['size_bytes'] for f in all_files) / (1024 ** 3), 2),
            'directory_count': len(inventory_data['data_directories']),
            'file_types_count': len(inventory_data['files_by_type']),
            'duplicate_files_count': len(inventory_data['duplicate_files']),
            'data_quality_issues_count': len(inventory_data['data_quality_issues'])
        }
        
        # 保存报告
        report_path = self.project_root / 'data_asset_inventory_report.json'
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(inventory_data, f, ensure_ascii=False, indent=2)
        
        # 生成简单的文本报告
        self.generate_text_report(inventory_data)
        
        self.logger.info(f"数据资产盘点报告已生成: {report_path}")
        return report_path
    
    def check_data_quality(self, all_files, inventory_data):
        """检查数据质量问题"""
        self.logger.info("开始检查数据质量问题")
        
        # 检查空文件
        for file_info in all_files:
            if file_info['size_bytes'] == 0:
                inventory_data['data_quality_issues'].append({
                    'type': 'empty_file',
                    'file': file_info['filename'],
                    'path': file_info['full_path'],
                    'issue': '文件大小为0字节'
                })
        
        # 检查CSV文件格式问题
        csv_files = [f for f in all_files if f['file_extension'] == '.csv']
        for file_info in csv_files:
            if 'csv_error' in file_info:
                inventory_data['data_quality_issues'].append({
                    'type': 'csv_format_error',
                    'file': file_info['filename'],
                    'path': file_info['full_path'],
                    'issue': f'CSV文件格式错误: {file_info["csv_error"]}'
                })
        
        # 检查JSON文件格式问题
        json_files = [f for f in all_files if f['file_extension'] == '.json']
        for file_info in json_files:
            if 'json_error' in file_info:
                inventory_data['data_quality_issues'].append({
                    'type': 'json_format_error',
                    'file': file_info['filename'],
                    'path': file_info['full_path'],
                    'issue': f'JSON文件格式错误: {file_info["json_error"]}'
                })
        
        # 检查文件命名规范
        for file_info in all_files:
            filename = file_info['filename']
            # 检查是否包含特殊字符
            if any(char in filename for char in [' ', '#', '$', '%', '&', '*', '(', ')', '+', '=', '@', '~', '`', '|', '\\', '/', ':', ';', '"', "'", '<', '>', '?', '[', ']', '{', '}']):
                inventory_data['data_quality_issues'].append({
                    'type': 'naming_issue',
                    'file': filename,
                    'path': file_info['full_path'],
                    'issue': '文件名包含特殊字符'
                })
        
        self.logger.info(f"数据质量检查完成，发现 {len(inventory_data['data_quality_issues'])} 个问题")
    
    def generate_text_report(self, inventory_data):
        """生成文本格式的报告"""
        report_lines = []
        report_lines.append("=" * 60)
        report_lines.append("数据资产盘点报告")
        report_lines.append("=" * 60)
        report_lines.append(f"扫描时间: {inventory_data['scan_time']}")
        report_lines.append(f"项目根目录: {inventory_data['project_root']}")
        report_lines.append("")
        
        # 汇总统计
        summary = inventory_data['summary']
        report_lines.append("汇总统计:")
        report_lines.append(f"  总文件数: {summary['total_files']}")
        report_lines.append(f"  总大小: {summary['total_size_gb']:.2f} GB ({summary['total_size_mb']:.2f} MB)")
        report_lines.append(f"  数据目录数: {summary['directory_count']}")
        report_lines.append(f"  文件类型数: {summary['file_types_count']}")
        report_lines.append(f"  重复文件数: {summary['duplicate_files_count']}")
        report_lines.append(f"  数据质量问题数: {summary['data_quality_issues_count']}")
        report_lines.append("")
        
        # 目录详情
        report_lines.append("目录详情:")
        for dir_name, dir_data in inventory_data['data_directories'].items():
            report_lines.append(f"  {dir_name}:")
            report_lines.append(f"    路径: {dir_data['path']}")
            report_lines.append(f"    文件数量: {dir_data['file_count']}")
            report_lines.append(f"    总大小: {dir_data['total_size_mb']:.2f} MB ({dir_data['total_size_gb']:.2f} GB)")
            report_lines.append("")
        
        # 文件类型分布
        report_lines.append("文件类型分布:")
        for file_type, files in inventory_data['files_by_type'].items():
            report_lines.append(f"  {file_type}: {len(files)} 个文件")
        report_lines.append("")
        
        # 最大文件
        report_lines.append("最大文件 (前10个):")
        for i, file_info in enumerate(inventory_data['largest_files'][:10], 1):
            report_lines.append(f"  {i}. {file_info['filename']} - {file_info['size_mb']:.2f} MB ({file_info['file_type']})")
        report_lines.append("")
        
        # 重复文件
        report_lines.append("重复文件:")
        for dup in inventory_data['duplicate_files']:
            report_lines.append(f"  重复组 (哈希: {dup['hash'][:8]}...):")
            report_lines.append(f"    文件数量: {dup['count']}")
            report_lines.append(f"    总大小: {dup['total_size_mb']:.2f} MB")
            for file_info in dup['files']:
                report_lines.append(f"    - {file_info['filename']} ({file_info['size_mb']:.2f} MB)")
            report_lines.append("")
        
        # 数据质量问题
        if inventory_data['data_quality_issues']:
            report_lines.append("数据质量问题:")
            for issue in inventory_data['data_quality_issues']:
                report_lines.append(f"  {issue['type']}: {issue['file']}")
                report_lines.append(f"    路径: {issue['path']}")
                report_lines.append(f"    问题: {issue['issue']}")
                report_lines.append("")
        
        report_lines.append("=" * 60)
        report_lines.append("报告生成完成")
        report_lines.append("=" * 60)
        
        # 保存文本报告
        text_report_path = self.project_root / 'data_asset_inventory_report.txt'
        with open(text_report_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(report_lines))
        
        self.logger.info(f"文本报告已生成: {text_report_path}")
        return text_report_path
    
    def run_inventory(self):
        """运行数据资产盘点"""
        try:
            self.logger.info("开始数据资产盘点")
            report_path = self.generate_inventory_report()
            self.logger.info(f"数据资产盘点完成，报告已保存到: {report_path}")
            return report_path
        except Exception as e:
            self.logger.error(f"数据资产盘点失败: {e}")
            raise

if __name__ == "__main__":
    # 设置项目根目录
    project_root = "D:/新建文件夹/2026-12-18-21-58-36"
    
    # 创建数据资产盘点实例
    inventory = DataAssetInventory(project_root)
    
    # 运行盘点
    try:
        report_path = inventory.run_inventory()
        print(f"数据资产盘点完成，报告已保存到: {report_path}")
    except Exception as e:
        print(f"数据资产盘点失败: {e}")