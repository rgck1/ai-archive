#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据清理与维护工具
功能：制定并执行无用数据判定规则，清理重复、无效或不再需要的数据，删除前生成待清理清单，避免误删有效数据，并保留更新与清理日志
"""

import os
import json
import pandas as pd
import shutil
from datetime import datetime, timedelta
import logging
import hashlib
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed

@dataclass
class CleanupRule:
    """清理规则"""
    name: str
    description: str
    condition: str  # 文件大小、文件年龄、文件类型、内容匹配等
    threshold: any  # 阈值
    action: str  # delete, archive, move_to_quarantine
    enabled: bool = True
    priority: int = 1  # 1-5, 1最高优先级

@dataclass
class CleanupCandidate:
    """清理候选文件"""
    file_path: str
    file_size: int
    file_age_days: int
    file_type: str
    file_hash: str
    match_rule: str
    risk_level: str  # low, medium, high
    recommendation: str

class DataCleanupTool:
    """数据清理工具"""
    
    def __init__(self, project_root):
        self.project_root = Path(project_root)
        self.data_dir = self.project_root / 'data_standardized' / 'data'
        self.cleanup_dir = self.project_root / 'data_cleanup'
        self.quarantine_dir = self.project_root / 'data_cleanup' / 'quarantine'
        self.log_dir = self.project_root / 'logs' / 'cleanup'
        self.db_path = self.project_root / 'cleanup_records.db'
        
        # 确保目录存在
        self.cleanup_dir.mkdir(parents=True, exist_ok=True)
        self.quarantine_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # 配置日志
        self.logger = self.setup_logging()
        
        # 初始化数据库
        self.init_database()
        
        # 配置清理规则
        self.cleanup_rules = self.configure_cleanup_rules()
        
        # 清理统计
        self.cleanup_stats = {
            'total_files_scanned': 0,
            'total_files_cleaned': 0,
            'total_space_freed': 0,
            'rules_applied': {},
            'cleanup_sessions': []
        }
        
    def setup_logging(self):
        """设置日志"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.log_dir / 'data_cleanup.log', encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        return logging.getLogger(__name__)
    
    def init_database(self):
        """初始化数据库"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 创建清理记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS cleanup_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    file_hash TEXT NOT NULL,
                    rule_name TEXT NOT NULL,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建清理会话表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS cleanup_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT UNIQUE NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT,
                    total_files_scanned INTEGER DEFAULT 0,
                    total_files_cleaned INTEGER DEFAULT 0,
                    total_space_freed INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'running',
                    summary TEXT
                )
            ''')
            
            # 创建文件统计表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS file_statistics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT UNIQUE NOT NULL,
                    file_size INTEGER NOT NULL,
                    file_hash TEXT NOT NULL,
                    last_accessed TEXT,
                    last_modified TEXT,
                    file_type TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
            conn.close()
            
            self.logger.info("清理数据库初始化完成")
            
        except Exception as e:
            self.logger.error(f"数据库初始化失败: {e}")
            raise
    
    def configure_cleanup_rules(self) -> List[CleanupRule]:
        """配置清理规则"""
        return [
            CleanupRule(
                name="empty_files",
                description="清理空文件",
                condition="file_size",
                threshold=0,
                action="delete",
                enabled=True,
                priority=1
            ),
            CleanupRule(
                name="temp_files",
                description="清理临时文件",
                condition="file_extension",
                threshold=[".tmp", ".temp", ".bak"],
                action="delete",
                enabled=True,
                priority=1
            ),
            CleanupRule(
                name="old_logs",
                description="清理超过30天的日志文件",
                condition="file_age",
                threshold=30,
                action="archive",
                enabled=True,
                priority=2
            ),
            CleanupRule(
                name="duplicate_files",
                description="清理重复文件",
                condition="file_hash",
                threshold="duplicate",
                action="delete_oldest",
                enabled=True,
                priority=2
            ),
            CleanupRule(
                name="large_files",
                description="清理超过100MB的文件",
                condition="file_size",
                threshold=100 * 1024 * 1024,  # 100MB
                action="move_to_quarantine",
                enabled=False,
                priority=3
            ),
            CleanupRule(
                name="old_backups",
                description="清理超过90天的备份文件",
                condition="file_age",
                threshold=90,
                action="delete",
                enabled=True,
                priority=3
            ),
            CleanupRule(
                name="incomplete_data",
                description="清理不完整的数据文件",
                condition="content_validation",
                threshold="incomplete",
                action="delete",
                enabled=True,
                priority=1
            ),
            CleanupRule(
                name="unused_media",
                description="清理超过180天未使用的媒体文件",
                condition="file_age_and_type",
                threshold=180,
                action="archive",
                enabled=False,
                priority=4
            )
        ]
    
    def scan_files(self, directories: List[Path]) -> List[CleanupCandidate]:
        """扫描文件并生成清理候选列表"""
        self.logger.info("开始扫描文件")
        
        candidates = []
        scanned_count = 0
        
        for directory in directories:
            if not directory.exists():
                self.logger.warning(f"目录不存在: {directory}")
                continue
            
            for file_path in directory.rglob('*'):
                if file_path.is_file():
                    scanned_count += 1
                    
                    # 获取文件信息
                    file_info = self.get_file_info(file_path)
                    if file_info:
                        candidate = self.evaluate_file_for_cleanup(file_info)
                        if candidate:
                            candidates.append(candidate)
                    
                    # 更新统计
                    if scanned_count % 1000 == 0:
                        self.logger.info(f"已扫描 {scanned_count} 个文件")
        
        self.cleanup_stats['total_files_scanned'] = scanned_count
        self.logger.info(f"文件扫描完成，共扫描 {scanned_count} 个文件，发现 {len(candidates)} 个清理候选")
        
        return candidates
    
    def get_file_info(self, file_path: Path) -> Optional[Dict]:
        """获取文件信息"""
        try:
            stat = file_path.stat()
            file_size = stat.st_size
            
            # 计算文件年龄（天）
            file_age_days = (datetime.now() - datetime.fromtimestamp(stat.st_mtime)).days
            
            # 计算文件哈希
            file_hash = self.calculate_file_hash(file_path)
            
            # 获取文件类型
            file_ext = file_path.suffix.lower()
            file_type = self.classify_file_type(file_ext)
            
            return {
                'path': str(file_path),
                'size': file_size,
                'age_days': file_age_days,
                'extension': file_ext,
                'type': file_type,
                'hash': file_hash,
                'modified_time': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                'created_time': datetime.fromtimestamp(stat.st_ctime).isoformat()
            }
            
        except Exception as e:
            self.logger.error(f"获取文件信息失败 {file_path}: {e}")
            return None
    
    def calculate_file_hash(self, file_path: Path) -> str:
        """计算文件哈希"""
        hash_md5 = hashlib.md5()
        try:
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except Exception as e:
            self.logger.error(f"计算文件哈希失败 {file_path}: {e}")
            return ""
    
    def classify_file_type(self, extension: str) -> str:
        """分类文件类型"""
        type_mapping = {
            '.csv': 'data',
            '.json': 'data',
            '.log': 'log',
            '.py': 'code',
            '.txt': 'text',
            '.tmp': 'temp',
            '.bak': 'backup',
            '.jpg': 'image',
            '.png': 'image',
            '.mp4': 'video',
            '.m4a': 'audio',
            '.wav': 'audio',
            '.html': 'web',
            '.md': 'markdown'
        }
        return type_mapping.get(extension, 'unknown')
    
    def evaluate_file_for_cleanup(self, file_info: Dict) -> Optional[CleanupCandidate]:
        """评估文件是否需要清理"""
        candidates = []
        
        for rule in self.cleanup_rules:
            if not rule.enabled:
                continue
            
            if self.matches_rule(file_info, rule):
                candidate = self.create_cleanup_candidate(file_info, rule)
                candidates.append(candidate)
        
        # 如果文件匹配多个规则，选择优先级最高的
        if candidates:
            candidates.sort(key=lambda x: x.risk_level == 'high', reverse=True)
            candidates.sort(key=lambda x: x.match_rule.priority)
            return candidates[0]
        
        return None
    
    def matches_rule(self, file_info: Dict, rule: CleanupRule) -> bool:
        """检查文件是否匹配清理规则"""
        try:
            if rule.condition == "file_size":
                return file_info['size'] <= rule.threshold
            
            elif rule.condition == "file_extension":
                return file_info['extension'] in rule.threshold
            
            elif rule.condition == "file_age":
                return file_info['age_days'] >= rule.threshold
            
            elif rule.condition == "file_hash":
                return file_info['hash'] in self.get_duplicate_hashes()
            
            elif rule.condition == "content_validation":
                return self.is_incomplete_data(file_info['path'])
            
            elif rule.condition == "file_age_and_type":
                return (file_info['age_days'] >= rule.threshold and 
                       file_info['type'] in ['image', 'video', 'audio'])
            
            return False
            
        except Exception as e:
            self.logger.error(f"检查规则匹配失败 {rule.name}: {e}")
            return False
    
    def get_duplicate_hashes(self) -> Set[str]:
        """获取重复文件哈希"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT file_hash, COUNT(*) as count
                FROM file_statistics
                GROUP BY file_hash
                HAVING count > 1
            ''')
            
            duplicates = set()
            for row in cursor.fetchall():
                duplicates.add(row[0])
            
            conn.close()
            return duplicates
            
        except Exception as e:
            self.logger.error(f"获取重复哈希失败: {e}")
            return set()
    
    def is_incomplete_data(self, file_path: str) -> bool:
        """检查数据文件是否不完整"""
        try:
            path = Path(file_path)
            if path.suffix.lower() == '.csv':
                df = pd.read_csv(path, nrows=1)
                # 检查必需字段是否存在
                required_fields = ['date', 'code']
                return any(field not in df.columns for field in required_fields)
            return False
        except Exception:
            return True
    
    def create_cleanup_candidate(self, file_info: Dict, rule: CleanupRule) -> CleanupCandidate:
        """创建清理候选"""
        # 计算风险等级
        risk_level = self.calculate_risk_level(file_info, rule)
        
        # 生成建议
        recommendation = self.generate_recommendation(file_info, rule, risk_level)
        
        return CleanupCandidate(
            file_path=file_info['path'],
            file_size=file_info['size'],
            file_age_days=file_info['age_days'],
            file_type=file_info['type'],
            file_hash=file_info['hash'],
            match_rule=rule,
            risk_level=risk_level,
            recommendation=recommendation
        )
    
    def calculate_risk_level(self, file_info: Dict, rule: CleanupRule) -> str:
        """计算清理风险等级"""
        if rule.action == "delete":
            if file_info['type'] == 'data':
                return "high"
            elif file_info['type'] in ['image', 'video', 'audio']:
                return "medium"
            else:
                return "low"
        elif rule.action == "archive":
            return "low"
        elif rule.action == "move_to_quarantine":
            return "medium"
        else:
            return "low"
    
    def generate_recommendation(self, file_info: Dict, rule: CleanupRule, risk_level: str) -> str:
        """生成清理建议"""
        if risk_level == "high":
            return f"高风险：{rule.description}，建议手动确认后删除"
        elif risk_level == "medium":
            return f"中风险：{rule.description}，建议检查后处理"
        else:
            return f"低风险：{rule.description}，可以安全处理"
    
    def generate_cleanup_report(self, candidates: List[CleanupCandidate]) -> Dict:
        """生成清理报告"""
        self.logger.info("生成清理报告")
        
        # 按风险等级统计
        risk_stats = {"high": 0, "medium": 0, "low": 0}
        type_stats = {}
        rule_stats = {}
        
        total_size = 0
        
        for candidate in candidates:
            risk_stats[candidate.risk_level] += 1
            total_size += candidate.file_size
            
            # 按文件类型统计
            if candidate.file_type not in type_stats:
                type_stats[candidate.file_type] = 0
            type_stats[candidate.file_type] += 1
            
            # 按规则统计
            rule_name = candidate.match_rule.name
            if rule_name not in rule_stats:
                rule_stats[rule_name] = 0
            rule_stats[rule_name] += 1
        
        report = {
            'generated_time': datetime.now().isoformat(),
            'total_candidates': len(candidates),
            'total_size_mb': round(total_size / (1024 * 1024), 2),
            'total_size_gb': round(total_size / (1024 * 1024 * 1024), 2),
            'risk_distribution': risk_stats,
            'type_distribution': type_stats,
            'rule_distribution': rule_stats,
            'candidates': [
                {
                    'file_path': c.file_path,
                    'file_size_mb': round(c.file_size / (1024 * 1024), 2),
                    'file_type': c.file_type,
                    'risk_level': c.risk_level,
                    'recommendation': c.recommendation,
                    'match_rule': c.match_rule.name
                }
                for c in candidates
            ]
        }
        
        # 保存清理报告
        report_file = self.cleanup_dir / f"cleanup_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"清理报告已保存: {report_file}")
        return report
    
    def execute_cleanup(self, candidates: List[CleanupCandidate], confirm: bool = False) -> Dict:
        """执行清理操作"""
        if not confirm:
            return {'error': '清理操作需要确认，请设置 confirm=True'}
        
        self.logger.info("开始执行清理操作")
        
        # 创建清理会话
        session_id = self.create_cleanup_session()
        
        results = []
        cleaned_count = 0
        freed_space = 0
        
        for candidate in candidates:
            try:
                result = self.cleanup_single_file(candidate, session_id)
                results.append(result)
                
                if result['success']:
                    cleaned_count += 1
                    freed_space += candidate.file_size
                    
                    # 更新统计
                    self.cleanup_stats['total_files_cleaned'] += 1
                    self.cleanup_stats['total_space_freed'] += candidate.file_size
                    
                    rule_name = candidate.match_rule.name
                    if rule_name not in self.cleanup_stats['rules_applied']:
                        self.cleanup_stats['rules_applied'][rule_name] = 0
                    self.cleanup_stats['rules_applied'][rule_name] += 1
                
            except Exception as e:
                self.logger.error(f"清理文件失败 {candidate.file_path}: {e}")
                results.append({
                    'file_path': candidate.file_path,
                    'success': False,
                    'error': str(e)
                })
        
        # 完成清理会话
        self.complete_cleanup_session(session_id, cleaned_count, freed_space)
        
        # 生成执行报告
        execution_report = {
            'session_id': session_id,
            'execution_time': datetime.now().isoformat(),
            'total_candidates': len(candidates),
            'cleaned_files': cleaned_count,
            'failed_files': len(candidates) - cleaned_count,
            'space_freed_mb': round(freed_space / (1024 * 1024), 2),
            'space_freed_gb': round(freed_space / (1024 * 1024 * 1024), 2),
            'success_rate': cleaned_count / len(candidates) if candidates else 0,
            'results': results
        }
        
        # 保存执行报告
        report_file = self.cleanup_dir / f"cleanup_execution_{session_id}.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(execution_report, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"清理执行完成: {cleaned_count}/{len(candidates)} 文件被清理，释放 {round(freed_space / (1024 * 1024), 2)} MB 空间")
        return execution_report
    
    def run_cleanup_analysis(self, directories: List[Path] = None) -> Dict:
        """运行清理分析"""
        if directories is None:
            directories = [self.data_dir]
        
        self.logger.info("开始清理分析")
        
        # 扫描文件
        candidates = self.scan_files(directories)
        
        # 生成清理报告
        report = self.generate_cleanup_report(candidates)
        
        return {
            'analysis_time': datetime.now().isoformat(),
            'directories_scanned': [str(d) for d in directories],
            'total_candidates': len(candidates),
            'report': report,
            'recommendation': self.generate_cleanup_recommendation_simple(candidates)
        }
    
    def generate_cleanup_recommendation_simple(self, candidates: List[CleanupCandidate]) -> str:
        """生成清理建议（简化版）"""
        if not candidates:
            return "当前没有需要清理的文件"
        
        high_risk = [c for c in candidates if c.risk_level == "high"]
        medium_risk = [c for c in candidates if c.risk_level == "medium"]
        low_risk = [c for c in candidates if c.risk_level == "low"]
        
        total_size = sum(c.file_size for c in candidates)
        
        recommendation = f"""
清理建议：
- 发现 {len(candidates)} 个候选文件，总共可释放 {total_size / (1024 * 1024):.2f} MB 空间
- 高风险文件：{len(high_risk)} 个，建议手动检查后处理
- 中风险文件：{len(medium_risk)} 个，建议谨慎处理
- 低风险文件：{len(low_risk)} 个，可以安全处理

建议按风险等级分批处理，优先处理低风险文件，高风险文件需要人工确认。
"""
        
        return recommendation
    
    def get_cleanup_history(self, limit: int = 10) -> List[Dict]:
        """获取清理历史"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cols = {r[1] for r in cursor.execute('PRAGMA table_info(cleanup_sessions)').fetchall()}
            if 'cleaned' in cols and 'freed_mb' in cols:
                cursor.execute('''
                    SELECT session_id, start_time, end_time,
                           COALESCE(NULLIF(cleaned, 0), total_files_cleaned, 0),
                           COALESCE(NULLIF(freed_mb, 0), total_space_freed / 1048576, 0),
                           status
                    FROM cleanup_sessions
                    ORDER BY start_time DESC
                    LIMIT ?
                ''', (limit,))
                history = [{
                    'session_id': r[0], 'start_time': r[1], 'end_time': r[2],
                    'files_cleaned': r[3], 'space_freed_mb': round(float(r[4] or 0), 2),
                    'status': r[5]
                } for r in cursor.fetchall()]
            else:
                cursor.execute('''
                    SELECT session_id, start_time, end_time, total_files_cleaned, total_space_freed, status
                    FROM cleanup_sessions
                    ORDER BY start_time DESC
                    LIMIT ?
                ''', (limit,))
                history = [{
                    'session_id': r[0], 'start_time': r[1], 'end_time': r[2],
                    'files_cleaned': r[3], 'space_freed_mb': round(float(r[4] or 0) / (1024 * 1024), 2),
                    'status': r[5]
                } for r in cursor.fetchall()]
            
            conn.close()
            return history
            
        except Exception as e:
            self.logger.error(f"获取清理历史失败: {e}")
            return []