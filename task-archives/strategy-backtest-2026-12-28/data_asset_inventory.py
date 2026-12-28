#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据资产盘点工具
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
                    'total_size_gb': sum(f['size_gb'] for f in file_infos),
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
            'total_size_gb': sum(f['size_gb'] for f in all_files),
            'directory_count': len(inventory_data['data_directories']),
            'file_types_count': len(inventory_data['files_by_type']),
            'duplicate_files_count': len(inventory_data['duplicate_files']),
            'data_quality_issues_count': len(inventory_data['data_quality_issues'])
        }
        
        # 保存报告
        report_path = self.project_root / 'data_asset_inventory_report.json'
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(inventory_data, f, ensure_ascii=False, indent=2)
        
        # 生成HTML报告
        self.generate_html_report(inventory_data)
        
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
    
    def generate_html_report(self, inventory_data):
        """生成HTML格式的报告"""
        html_template = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>数据资产盘点报告</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background-color: #f5f5f5; }
        .container { max-width: 1200px; margin: 0 auto; background-color: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        h1 { color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }
        h2 { color: #34495e; margin-top: 30px; }
        .summary { background-color: #ecf0f1; padding: 15px; border-radius: 5px; margin: 20px 0; }
        .table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        .table th, .table td { border: 1px solid #ddd; padding: 8px; text-align: left; }
        .table th { background-color: #3498db; color: white; }
        .table tr:nth-child(even) { background-color: #f2f2f2; }
        .issue { background-color: #ffebee; color: #c62828; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .duplicate { background-color: #fff3e0; color: #e65100; padding: 10px; border-radius: 5px; margin: 10px 0; }
        .stats { display: flex; justify-content: space-around; margin: 20px 0; }
        .stat-item { text-align: center; padding: 15px; background-color: #e8f5e8; border-radius: 8px; min-width: 150px; }
        .stat-number { font-size: 24px; font-weight: bold; color: #27ae60; }
        .stat-label { font-size: 14px; color: #7f8c8d; }
    </style>
</head>
<body>
    <div class="container">
        <h1>数据资产盘点报告</h1>
        <p><strong>扫描时间:</strong> {scan_time}</p>
        <p><strong>项目根目录:</strong> {project_root}</p>
        
        <h2>汇总统计</h2>
        <div class="stats">
            <div class="stat-item">
                <div class="stat-number">{total_files}</div>
                <div class="stat-label">总文件数</div>
            </div>
            <div class="stat-item">
                <div class="stat-number">{total_size_gb:.2f}</div>
                <div class="stat-label">总大小(GB)</div>
            </div>
            <div class="stat-item">
                <div class="stat-number">{directory_count}</div>
                <div class="stat-label">数据目录数</div>
            </div>
            <div class="stat-item">
                <div class="stat-number">{duplicate_files_count}</div>
                <div class="stat-label">重复文件数</div>
            </div>
        </div>
        
        <h2>目录详情</h2>
        {directory_details}
        
        <h2>文件类型分布</h2>
        {file_type_details}
        
        <h2>最大文件</h2>
        {largest_files_table}
        
        <h2>重复文件</h2>
        {duplicate_files_details}
        
        <h2>数据质量问题</h2>
        {data_quality_details}
        
    </div>
</body>
</html>
        """
        
        # 生成目录详情
        directory_details = ""
        for dir_name, dir_data in inventory_data['data_directories'].items():
            directory_details += f"""
            <div class="summary">
                <h3>{dir_name}</h3>
                <p>路径: {dir_data['path']}</p>
                <p>文件数量: {dir_data['file_count']}</p>
                <p>总大小: {dir_data['total_size_mb']:.2f} MB ({dir_data['total_size_gb']:.2f} GB)</p>
            </div>
            """
        
        # 生成文件类型分布
        file_type_details = ""
        for file_type, files in inventory_data['files_by_type'].items():
            file_type_details += f"<p><strong>{file_type}:</strong> {len(files)} 个文件</p>"
        
        # 生成最大文件表格
        largest_files_table = ""
        for file_info in inventory_data['largest_files'][:10]:
            largest_files_table += f"""
            <tr>
                <td>{file_info['filename']}</td>
                <td>{file_info['size_mb']:.2f} MB</td>
                <td>{file_info['file_type']}</td>
                <td>{file_info['modified_time']}</td>
            </tr>
            """
        
        if largest_files_table:
            largest_files_table = f"""
            <table class="table">
                <thead>
                    <tr>
                        <th>文件名</th>
                        <th>大小</th>
                        <th>类型</th>
                        <th>修改时间</th>
                    </tr>
                </thead>
                <tbody>
                    {largest_files_table}
                </tbody>
            </table>
            """
        
        # 生成重复文件详情
        duplicate_files_details = ""
        for dup in inventory_data['duplicate_files']:
            duplicate_files_details += f"""
            <div class="duplicate">
                <h4>重复文件组 (哈希: {dup['hash'][:8]}...)</h4>
                <p>文件数量: {dup['count']}</p>
                <p>总大小: {dup['total_size_mb']:.2f} MB</p>
                <ul>
            """
            for file_info in dup['files']:
                duplicate_files_details += f"<li>{file_info['filename']} - {file_info['size_mb']:.2f} MB</li>"
            duplicate_files_details += "</ul></div>"
        
        # 生成数据质量问题详情
        data_quality_details = ""
        for issue in inventory_data['data_quality_issues']:
            issue_class = "issue" if issue['type'] in ['empty_file', 'csv_format_error', 'json_format_error', 'naming_issue'] else "duplicate"
            data_quality_details += f"""
            <div class="{issue_class}">
                <h4>{issue['type']}</h4>
                <p>文件: {issue['file']}</p>
                <p>路径: {issue['path']}</p>
                <p>问题: {issue['issue']}</p>
            </div>
            """
        
        # 填充HTML模板
        html_content = html_template.format(
            scan_time=inventory_data['scan_time'],
            project_root=inventory_data['project_root'],
            total_files=inventory_data['summary']['total_files'],
            total_size_gb=inventory_data['summary']['total_size_gb'],
            directory_count=inventory_data['summary']['directory_count'],
            duplicate_files_count=inventory_data['summary']['duplicate_files_count'],
            directory_details=directory_details,
            file_type_details=file_type_details,
            largest_files_table=largest_files_table,
            duplicate_files_details=duplicate_files_details,
            data_quality_details=data_quality_details
        )
        
        # 保存HTML报告
        html_path = self.project_root / 'data_asset_inventory_report.html'
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        self.logger.info(f"HTML报告已生成: {html_path}")
        return html_path
    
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