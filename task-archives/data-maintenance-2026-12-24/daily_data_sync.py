#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
每日数据自动下载与同步工具
功能：自动下载最新数据，避免重复导入，建立自动化数据更新机制
"""

import os
import json
import pandas as pd
import requests
from datetime import datetime, timedelta
import logging
import hashlib
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Set
# import schedule  # 可选，用于定时任务
import time
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed

@dataclass
class DataSource:
    """数据源配置"""
    name: str
    type: str  # stock, etf, northbound, dragon_tiger, margin
    url: str
    api_key: Optional[str] = None
    enabled: bool = True
    last_update: Optional[str] = None
    update_frequency: str = "daily"  # daily, weekly, monthly
    retry_count: int = 3
    timeout: int = 30

@dataclass
class SyncRecord:
    """同步记录"""
    id: int
    source_name: str
    data_type: str
    sync_date: str
    file_hash: str
    file_size: int
    status: str  # success, failed, partial
    error_message: Optional[str] = None
    execution_time: float = 0.0

class DailyDataSync:
    """每日数据同步管理器"""
    
    def __init__(self, project_root):
        self.project_root = Path(project_root)
        self.data_dir = self.project_root / 'data_standardized' / 'data'
        self.log_dir = self.project_root / 'logs' / 'data'
        self.db_path = self.project_root / 'sync_records.db'
        
        # 确保目录存在
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # 配置日志
        self.logger = self.setup_logging()
        
        # 初始化数据库
        self.init_database()
        
        # 配置数据源
        self.data_sources = self.configure_data_sources()
        
        # 同步状态
        self.sync_status = {
            'last_sync': None,
            'total_syncs': 0,
            'successful_syncs': 0,
            'failed_syncs': 0,
            'data_sources_status': {}
        }
        
    def setup_logging(self):
        """设置日志"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(self.log_dir / 'daily_sync.log', encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        return logging.getLogger(__name__)
    
    def init_database(self):
        """初始化数据库"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 创建同步记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS sync_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_name TEXT NOT NULL,
                    data_type TEXT NOT NULL,
                    sync_date TEXT NOT NULL,
                    file_hash TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    execution_time REAL DEFAULT 0.0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建数据源状态表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS source_status (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_name TEXT UNIQUE NOT NULL,
                    last_update TEXT,
                    last_status TEXT,
                    error_count INTEGER DEFAULT 0,
                    success_count INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建文件哈希表（避免重复下载）
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS file_hashes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT UNIQUE NOT NULL,
                    file_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
            conn.close()
            
            self.logger.info("数据库初始化完成")
            
        except Exception as e:
            self.logger.error(f"数据库初始化失败: {e}")
            raise
    
    def configure_data_sources(self) -> Dict[str, DataSource]:
        """配置数据源"""
        return {
            'sina_stock': DataSource(
                name='新浪股票数据',
                type='stock',
                url='https://hq.sinajs.cn/list=',
                enabled=True,
                update_frequency='daily'
            ),
            'sina_etf': DataSource(
                name='新浪ETF数据',
                type='etf',
                url='https://hq.sinajs.cn/list=',
                enabled=True,
                update_frequency='daily'
            ),
            'east_money_northbound': DataSource(
                name='东方财富北向资金',
                type='northbound',
                url='http://push2.eastmoney.com/api/qt/stock/get',
                enabled=True,
                update_frequency='daily'
            ),
            'tdx_margin': DataSource(
                name='通达信两融数据',
                type='margin',
                url='http://push2.eastmoney.com/api/qt/stock/get',
                enabled=True,
                update_frequency='daily'
            ),
            'tdx_dragon_tiger': DataSource(
                name='通达信龙虎榜',
                type='dragon_tiger',
                url='http://push2.eastmoney.com/api/qt/stock/get',
                enabled=True,
                update_frequency='daily'
            )
        }
    
    def get_today_date(self) -> str:
        """获取今天的日期"""
        return datetime.now().strftime('%Y-%m-%d')
    
    def check_need_sync(self, source_name: str) -> bool:
        """检查是否需要同步"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 检查今天是否已经同步过
            today = self.get_today_date()
            cursor.execute('''
                SELECT COUNT(*) FROM sync_records 
                WHERE source_name = ? AND sync_date = ? AND status = 'success'
            ''', (source_name, today))
            
            count = cursor.fetchone()[0]
            
            conn.close()
            
            return count == 0
            
        except Exception as e:
            self.logger.error(f"检查同步状态失败: {e}")
            return True
    
    def download_data(self, source: DataSource) -> Optional[Dict]:
        """下载数据"""
        try:
            start_time = time.time()
            
            if source.type == 'stock':
                return self.download_stock_data(source)
            elif source.type == 'etf':
                return self.download_etf_data(source)
            elif source.type == 'northbound':
                return self.download_northbound_data(source)
            elif source.type == 'margin':
                return self.download_margin_data(source)
            elif source.type == 'dragon_tiger':
                return self.download_dragon_tiger_data(source)
            else:
                raise ValueError(f"不支持的数据类型: {source.type}")
                
        except Exception as e:
            self.logger.error(f"下载数据失败 {source.name}: {e}")
            return None
    
    def download_stock_data(self, source: DataSource) -> Optional[Dict]:
        """下载股票数据"""
        try:
            # 获取股票代码列表
            stock_codes = self.get_stock_codes()
            
            data = []
            for code in stock_codes[:100]:  # 限制数量避免超时
                url = f"{source.url}{code}"
                response = requests.get(url, timeout=source.timeout)
                
                if response.status_code == 200:
                    # 解析新浪数据格式
                    content = response.text
                    if content and ',' in content:
                        parts = content.split(',')
                        if len(parts) >= 10:
                            stock_data = {
                                'code': code,
                                'name': parts[0],
                                'open': float(parts[1]) if parts[1] else 0,
                                'high': float(parts[2]) if parts[2] else 0,
                                'low': float(parts[3]) if parts[3] else 0,
                                'close': float(parts[4]) if parts[4] else 0,
                                'volume': float(parts[5]) if parts[5] else 0,
                                'amount': float(parts[6]) if parts[6] else 0,
                                'date': self.get_today_date()
                            }
                            data.append(stock_data)
            
            return {
                'data': data,
                'data_type': 'stock',
                'source_name': source.name,
                'record_count': len(data)
            }
            
        except Exception as e:
            self.logger.error(f"下载股票数据失败: {e}")
            return None
    
    def download_etf_data(self, source: DataSource) -> Optional[Dict]:
        """下载ETF数据"""
        try:
            # 获取ETF代码列表
            etf_codes = self.get_etf_codes()
            
            data = []
            for code in etf_codes[:50]:  # 限制数量
                url = f"{source.url}{code}"
                response = requests.get(url, timeout=source.timeout)
                
                if response.status_code == 200:
                    content = response.text
                    if content and ',' in content:
                        parts = content.split(',')
                        if len(parts) >= 10:
                            etf_data = {
                                'code': code,
                                'name': parts[0],
                                'open': float(parts[1]) if parts[1] else 0,
                                'high': float(parts[2]) if parts[2] else 0,
                                'low': float(parts[3]) if parts[3] else 0,
                                'close': float(parts[4]) if parts[4] else 0,
                                'volume': float(parts[5]) if parts[5] else 0,
                                'amount': float(parts[6]) if parts[6] else 0,
                                'date': self.get_today_date()
                            }
                            data.append(etf_data)
            
            return {
                'data': data,
                'data_type': 'etf',
                'source_name': source.name,
                'record_count': len(data)
            }
            
        except Exception as e:
            self.logger.error(f"下载ETF数据失败: {e}")
            return None
    
    def download_northbound_data(self, source: DataSource) -> Optional[Dict]:
        """下载北向资金数据"""
        try:
            # 东方财富北向资金API
            url = f"{source.url}?fields=f12,f14,f62&secid=1.000001"  # 沪深300
            
            response = requests.get(url, timeout=source.timeout)
            
            if response.status_code == 200:
                data = response.json()
                
                northbound_data = {
                    'date': self.get_today_date(),
                    'main_index': '沪深300',
                    'northbound_inflow': data.get('f62', 0),
                    'market_cap': data.get('f14', 0),
                    'update_time': datetime.now().strftime('%H:%M:%S')
                }
                
                return {
                    'data': [northbound_data],
                    'data_type': 'northbound',
                    'source_name': source.name,
                    'record_count': 1
                }
            
        except Exception as e:
            self.logger.error(f"下载北向资金数据失败: {e}")
            return None
    
    def download_margin_data(self, source: DataSource) -> Optional[Dict]:
        """下载两融数据"""
        try:
            # 通达信两融数据
            url = f"{source.url}?fields=f12,f14,f62&secid=1.000001"
            
            response = requests.get(url, timeout=source.timeout)
            
            if response.status_code == 200:
                data = response.json()
                
                margin_data = {
                    'date': self.get_today_date(),
                    'total_margin': data.get('f62', 0),
                    'market_cap': data.get('f14', 0),
                    'update_time': datetime.now().strftime('%H:%M:%S')
                }
                
                return {
                    'data': [margin_data],
                    'data_type': 'margin',
                    'source_name': source.name,
                    'record_count': 1
                }
            
        except Exception as e:
            self.logger.error(f"下载两融数据失败: {e}")
            return None
    
    def download_dragon_tiger_data(self, source: DataSource) -> Optional[Dict]:
        """下载龙虎榜数据"""
        try:
            # 通达信龙虎榜数据
            url = f"{source.url}?fields=f12,f14,f62&secid=1.000001"
            
            response = requests.get(url, timeout=source.timeout)
            
            if response.status_code == 200:
                data = response.json()
                
                dragon_tiger_data = {
                    'date': self.get_today_date(),
                    'total_amount': data.get('f62', 0),
                    'update_time': datetime.now().strftime('%H:%M:%S')
                }
                
                return {
                    'data': [dragon_tiger_data],
                    'data_type': 'dragon_tiger',
                    'source_name': source.name,
                    'record_count': 1
                }
            
        except Exception as e:
            self.logger.error(f"下载龙虎榜数据失败: {e}")
            return None
    
    def get_stock_codes(self) -> List[str]:
        """获取股票代码列表"""
        # 这里可以从配置文件或数据库中获取
        return [
            'sh600000', 'sh600001', 'sh600002', 'sh600003', 'sh600004',
            'sz000001', 'sz000002', 'sz000003', 'sz000004', 'sz000005'
        ]
    
    def get_etf_codes(self) -> List[str]:
        """获取ETF代码列表"""
        return [
            'sh510050', 'sh510300', 'sh510500', 'sz159915', 'sz159919'
        ]
    
    def save_data(self, download_result: Dict) -> bool:
        """保存数据"""
        try:
            data_type = download_result['data_type']
            source_name = download_result['source_name']
            data = download_result['data']
            
            # 确定保存路径
            if data_type == 'stock':
                save_dir = self.data_dir / 'daily' / 'stock'
            elif data_type == 'etf':
                save_dir = self.data_dir / 'daily' / 'etf'
            elif data_type == 'northbound':
                save_dir = self.data_dir / 'daily' / 'northbound'
            elif data_type == 'margin':
                save_dir = self.data_dir / 'daily' / 'margin'
            elif data_type == 'dragon_tiger':
                save_dir = self.data_dir / 'daily' / 'dragon_tiger'
            else:
                save_dir = self.data_dir / 'daily' / 'other'
            
            save_dir.mkdir(parents=True, exist_ok=True)
            
            # 生成文件名
            filename = f"{data_type}_{self.get_today_date()}.csv"
            filepath = save_dir / filename
            
            # 保存为CSV
            df = pd.DataFrame(data)
            df.to_csv(filepath, index=False, encoding='utf-8')
            
            # 计算文件哈希
            file_hash = self.calculate_file_hash(filepath)
            file_size = filepath.stat().st_size
            
            # 记录到数据库
            self.record_sync(source_name, data_type, file_hash, file_size, 'success')
            
            self.logger.info(f"数据保存成功: {filepath}")
            return True
            
        except Exception as e:
            self.logger.error(f"保存数据失败: {e}")
            return False
    
    def calculate_file_hash(self, filepath: Path) -> str:
        """计算文件哈希"""
        hash_md5 = hashlib.md5()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()
    
    def record_sync(self, source_name: str, data_type: str, file_hash: str, file_size: int, status: str, error_message: Optional[str] = None):
        """记录同步结果"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO sync_records (source_name, data_type, sync_date, file_hash, file_size, status, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (source_name, data_type, self.get_today_date(), file_hash, file_size, status, error_message))
            
            # 更新数据源状态
            cursor.execute('''
                INSERT OR REPLACE INTO source_status (source_name, last_update, last_status, error_count, success_count, updated_at)
                VALUES (?, ?, ?, 
                    (SELECT error_count FROM source_status WHERE source_name = ?) + 
                    CASE WHEN ? = 'failed' THEN 1 ELSE 0 END,
                    (SELECT success_count FROM source_status WHERE source_name = ?) + 
                    CASE WHEN ? = 'success' THEN 1 ELSE 0 END,
                    CURRENT_TIMESTAMP)
            ''', (source_name, self.get_today_date(), status, source_name, status, source_name, status))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            self.logger.error(f"记录同步结果失败: {e}")
    
    def sync_single_source(self, source_name: str) -> Dict:
        """同步单个数据源"""
        source = self.data_sources.get(source_name)
        if not source:
            return {'success': False, 'error': '数据源不存在'}
        
        if not source.enabled:
            return {'success': False, 'error': '数据源已禁用'}
        
        if not self.check_need_sync(source_name):
            return {'success': False, 'error': '今天已经同步过'}
        
        try:
            start_time = time.time()
            
            # 下载数据
            download_result = self.download_data(source)
            
            if download_result:
                # 保存数据
                save_success = self.save_data(download_result)
                
                execution_time = time.time() - start_time
                
                if save_success:
                    self.sync_status['successful_syncs'] += 1
                    return {
                        'success': True,
                        'source_name': source_name,
                        'record_count': download_result['record_count'],
                        'execution_time': execution_time
                    }
                else:
                    self.sync_status['failed_syncs'] += 1
                    return {
                        'success': False,
                        'source_name': source_name,
                        'error': '数据保存失败',
                        'execution_time': execution_time
                    }
            else:
                self.sync_status['failed_syncs'] += 1
                return {
                    'success': False,
                    'source_name': source_name,
                    'error': '数据下载失败',
                    'execution_time': time.time() - start_time
                }
                
        except Exception as e:
            self.sync_status['failed_syncs'] += 1
            self.logger.error(f"同步数据源失败 {source_name}: {e}")
            return {
                'success': False,
                'source_name': source_name,
                'error': str(e),
                'execution_time': time.time() - start_time
            }
    
    def sync_all_sources(self) -> Dict:
        """同步所有数据源"""
        self.logger.info("开始同步所有数据源")
        
        results = []
        successful_count = 0
        failed_count = 0
        
        # 使用线程池并行同步
        with ThreadPoolExecutor(max_workers=5) as executor:
            future_to_source = {
                executor.submit(self.sync_single_source, source_name): source_name
                for source_name in self.data_sources.keys()
            }
            
            for future in as_completed(future_to_source):
                source_name = future_to_source[future]
                try:
                    result = future.result()
                    results.append(result)
                    
                    if result['success']:
                        successful_count += 1
                    else:
                        failed_count += 1
                        
                except Exception as e:
                    self.logger.error(f"同步任务失败 {source_name}: {e}")
                    results.append({
                        'success': False,
                        'source_name': source_name,
                        'error': str(e)
                    })
                    failed_count += 1
        
        # 更新同步状态
        self.sync_status['last_sync'] = datetime.now().isoformat()
        self.sync_status['total_syncs'] = len(results)
        self.sync_status['successful_syncs'] = successful_count
        self.sync_status['failed_syncs'] = failed_count
        
        # 生成同步报告
        sync_report = {
            'sync_time': datetime.now().isoformat(),
            'total_sources': len(self.data_sources),
            'successful_count': successful_count,
            'failed_count': failed_count,
            'success_rate': successful_count / len(self.data_sources) if self.data_sources else 0,
            'results': results,
            'summary': self.generate_sync_summary(results)
        }
        
        # 保存同步报告
        report_file = self.log_dir / f"sync_report_{self.get_today_date()}.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(sync_report, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"同步完成: {successful_count}/{len(self.data_sources)} 成功")
        return sync_report
    
    def generate_sync_summary(self, results: List[Dict]) -> Dict:
        """生成同步汇总"""
        summary = {
            'total_records': 0,
            'total_execution_time': 0.0,
            'fastest_source': None,
            'slowest_source': None,
            'sources_with_errors': []
        }
        
        for result in results:
            if result['success']:
                summary['total_records'] += result.get('record_count', 0)
                summary['total_execution_time'] += result.get('execution_time', 0)
                
                # 记录最快和最慢的源
                if not summary['fastest_source'] or result.get('execution_time', 0) < summary['fastest_source']['time']:
                    summary['fastest_source'] = {
                        'name': result['source_name'],
                        'time': result.get('execution_time', 0)
                    }
                
                if not summary['slowest_source'] or result.get('execution_time', 0) > summary['slowest_source']['time']:
                    summary['slowest_source'] = {
                        'name': result['source_name'],
                        'time': result.get('execution_time', 0)
                    }
            else:
                summary['sources_with_errors'].append({
                    'name': result['source_name'],
                    'error': result.get('error', 'Unknown error')
                })
        
        return summary
    
    def get_sync_status(self) -> Dict:
        """获取同步状态"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # 获取最近的同步记录
            cursor.execute('''
                SELECT source_name, data_type, sync_date, status, execution_time
                FROM sync_records 
                ORDER BY created_at DESC 
                LIMIT 50
            ''')
            
            recent_records = []
            for row in cursor.fetchall():
                recent_records.append({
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
                'recent_syncs': recent_records,
                'source_statuses': source_statuses,
                'overall_status': self.sync_status
            }
            
        except Exception as e:
            self.logger.error(f"获取同步状态失败: {e}")
            return {'error': str(e)}
    
    def run_sync_job(self):
        """运行同步任务"""
        try:
            self.logger.info("开始执行每日同步任务")
            
            # 同步所有数据源
            sync_report = self.sync_all_sources()
            
            # 检查是否有失败的同步
            failed_sources = [r for r in sync_report['results'] if not r['success']]
            
            if failed_sources:
                self.logger.warning(f"发现 {len(failed_sources)} 个数据源同步失败")
                # 可以在这里添加通知逻辑
            
            self.logger.info("每日同步任务完成")
            return sync_report
            
        except Exception as e:
            self.logger.error(f"同步任务执行失败: {e}")
            return {'error': str(e)}
    
    def schedule_daily_sync(self, hour=9, minute=30):
        """设置每日定时同步（需要安装schedule包）"""
        try:
            import schedule
            schedule.every().day.at(f"{hour:02d}:{minute:02d}").do(self.run_sync_job)
            self.logger.info(f"每日同步已安排在 {hour:02d}:{minute:02d}")
            return True
        except ImportError:
            self.logger.warning("未安装schedule包，无法使用定时功能")
            return False
    
    def run_scheduler(self):
        """运行调度器（需要安装schedule包）"""
        try:
            import schedule
            self.logger.info("启动数据同步调度器")
            
            # 设置每日同步
            self.schedule_daily_sync()
            
            # 立即执行一次同步
            self.run_sync_job()
            
            # 保持调度器运行
            while True:
                schedule.run_pending()
                time.sleep(60)  # 每分钟检查一次
        except ImportError:
            self.logger.warning("未安装schedule包，无法使用调度器功能")
            self.run_sync_job()

def main():
    """主函数"""
    project_root = "D:/新建文件夹/2026-12-18-21-58-36"
    
    # 创建同步管理器
    sync_manager = DailyDataSync(project_root)
    
    # 执行同步
    try:
        # 单次同步测试
        print("开始执行数据同步...")
        result = sync_manager.run_sync_job()
        print(f"同步完成: {result}")
        
        # 获取同步状态
        status = sync_manager.get_sync_status()
        print(f"同步状态: {status}")
        
    except KeyboardInterrupt:
        print("用户中断同步任务")
    except Exception as e:
        print(f"同步执行失败: {e}")

if __name__ == "__main__":
    main()
