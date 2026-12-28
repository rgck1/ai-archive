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
import re
import argparse
import sys
import subprocess

SINA_HEADERS = {
    'Referer': 'https://finance.sina.com.cn',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
}
EM_HEADERS = {
    'Referer': 'https://data.eastmoney.com/',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
}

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
            
            # 检查今天是否已经同步过（同时兼容英文源键与中文显示名）
            today = self.get_today_date()
            ds = self.data_sources.get(source_name)
            display_name = ds.name if ds else source_name
            cursor.execute('''
                SELECT COUNT(*) FROM sync_records
                WHERE source_name IN (?, ?) AND sync_date = ? AND status = 'success'
            ''', (source_name, display_name, today))

            count = cursor.fetchone()[0]

            # 当日虽有成功记录但落盘文件为空时，允许重新同步修复
            if count > 0:
                cursor.execute('''
                    SELECT data_type FROM sync_records
                    WHERE source_name IN (?, ?) AND sync_date = ? AND status = 'success'
                    ORDER BY id DESC LIMIT 1
                ''', (source_name, display_name, today))
                row = cursor.fetchone()
                if row:
                    fp = self.data_dir / 'daily' / row[0] / f"{row[0]}_{today}.csv"
                    if not fp.exists() or fp.stat().st_size < 20:
                        conn.close()
                        return True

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
    
    def _download_sina_quotes(self, source: DataSource, codes: List[str], data_type: str) -> Optional[Dict]:
        """批量解析新浪行情：需 Referer 请求头，GB18030 编码，格式 var hq_str_sh600000="...";"""
        try:
            data = []
            now = datetime.now().strftime('%H:%M:%S')
            for i in range(0, len(codes), 60):
                batch = codes[i:i + 60]
                url = source.url + ','.join(batch)
                response = requests.get(url, headers=SINA_HEADERS, timeout=source.timeout)
                if response.status_code != 200:
                    self.logger.warning(f"新浪行情批量请求失败: HTTP {response.status_code}")
                    continue
                response.encoding = 'gb18030'
                for m in re.finditer(r'var\s+hq_str_([a-z0-9]+)\s*=\s*"([^"]*)"', response.text):
                    code, content = m.group(1), m.group(2)
                    parts = content.split(',')
                    if len(parts) < 32 or not parts[0]:
                        continue
                    def fnum(idx):
                        try:
                            return float(parts[idx])
                        except (ValueError, IndexError):
                            return 0.0
                    data.append({
                        'date': parts[30] or self.get_today_date(),
                        'code': code[2:] + ('.SH' if code.startswith('sh') else '.SZ'),
                        'name': parts[0],
                        'open': fnum(1),
                        'prev_close': fnum(2),
                        'close': fnum(3),
                        'high': fnum(4),
                        'low': fnum(5),
                        'volume': fnum(8),
                        'amount': fnum(9),
                        'time': parts[31],
                        'source': 'sina',
                        'update_time': now
                    })
            return {
                'data': data,
                'data_type': data_type,
                'source_name': source.name,
                'record_count': len(data)
            }
        except Exception as e:
            self.logger.error(f"下载新浪{data_type}数据失败: {e}")
            return None

    def download_stock_data(self, source: DataSource) -> Optional[Dict]:
        """下载股票日频行情"""
        return self._download_sina_quotes(source, self.get_stock_codes(), 'stock')

    def download_etf_data(self, source: DataSource) -> Optional[Dict]:
        """下载ETF日频行情"""
        return self._download_sina_quotes(source, self.get_etf_codes(), 'etf')

    def download_northbound_data(self, source: DataSource) -> Optional[Dict]:
        """下载北向/南向资金通道状态（东财 kamt 接口）"""
        try:
            url = 'https://push2.eastmoney.com/api/qt/kamt/get?fields1=f1,f2,f3,f4&fields2=f51,f52,f53,f54,f55,f56'
            response = requests.get(url, headers=EM_HEADERS, timeout=source.timeout)
            if response.status_code != 200:
                return None
            payload = response.json().get('data') or {}
            now = datetime.now().strftime('%H:%M:%S')
            mapping = [('hk2sh', '北向-沪股通'), ('hk2sz', '北向-深股通'),
                       ('sh2hk', '南向-港股通沪'), ('sz2hk', '南向-港股通深')]
            rows = []
            for key, label in mapping:
                item = payload.get(key) or {}
                rows.append({
                    'date': (item.get('date2') or self.get_today_date())[:10],
                    'code': key.upper(),
                    'direction': label,
                    'net_inflow': item.get('dayNetAmtIn'),
                    'amount_remain': item.get('dayAmtRemain'),
                    'threshold': item.get('dayAmtThreshold'),
                    'status': item.get('status'),
                    'source': 'eastmoney_kamt',
                    'update_time': now
                })
            return {'data': rows, 'data_type': 'northbound',
                    'source_name': source.name, 'record_count': len(rows)}
        except Exception as e:
            self.logger.error(f"下载北向资金数据失败: {e}")
            return None

    def download_margin_data(self, source: DataSource) -> Optional[Dict]:
        """下载两融个股余额明细（东财 RPTA_WEB_RZRQ_GGMX，按最新交易日）"""
        try:
            url = ('https://datacenter-web.eastmoney.com/api/data/v1/get?'
                   'reportName=RPTA_WEB_RZRQ_GGMX&columns=DATE,MARKET,SCODE,SECNAME,RZYE,RZRQYE,RZMRE,RZCHE,RZJME'
                   '&pageNumber=1&pageSize=200&sortColumns=DATE&sortTypes=-1&source=WEB&client=WEB')
            response = requests.get(url, headers=EM_HEADERS, timeout=source.timeout)
            if response.status_code != 200:
                return None
            result = (response.json() or {}).get('result') or {}
            now = datetime.now().strftime('%H:%M:%S')
            rows = []
            for item in result.get('data') or []:
                rows.append({
                    'date': str(item.get('DATE', ''))[:10],
                    'code': str(item.get('SCODE', '')) + ('.SH' if '沪' in str(item.get('MARKET', '')) else '.SZ'),
                    'name': item.get('SECNAME'),
                    'market': item.get('MARKET'),
                    'rz_ye': item.get('RZYE'),
                    'rzrq_ye': item.get('RZRQYE'),
                    'rz_mre': item.get('RZMRE'),
                    'rz_che': item.get('RZCHE'),
                    'rz_jme': item.get('RZJME'),
                    'source': 'eastmoney_margin',
                    'update_time': now
                })
            return {'data': rows, 'data_type': 'margin',
                    'source_name': source.name, 'record_count': len(rows)}
        except Exception as e:
            self.logger.error(f"下载两融数据失败: {e}")
            return None

    def download_dragon_tiger_data(self, source: DataSource) -> Optional[Dict]:
        """下载龙虎榜明细（东财 RPT_DAILYBILLBOARD_DETAILSNEW，按最新交易日）"""
        try:
            url = ('https://datacenter-web.eastmoney.com/api/data/v1/get?'
                   'reportName=RPT_DAILYBILLBOARD_DETAILSNEW&columns=ALL'
                   '&pageNumber=1&pageSize=200&sortColumns=TRADE_DATE&sortTypes=-1&source=WEB&client=WEB')
            response = requests.get(url, headers=EM_HEADERS, timeout=source.timeout)
            if response.status_code != 200:
                return None
            result = (response.json() or {}).get('result') or {}
            now = datetime.now().strftime('%H:%M:%S')
            rows = []
            for item in result.get('data') or []:
                rows.append({
                    'date': str(item.get('TRADE_DATE', ''))[:10],
                    'code': str(item.get('SECUCODE') or (str(item.get('SECURITY_CODE', '')) + '.SZ')),
                    'name': item.get('SECURITY_NAME_ABBR'),
                    'change_rate': item.get('CHANGE_RATE'),
                    'billboard_deal_amt': item.get('BILLBOARD_DEAL_AMT'),
                    'billboard_buy_amt': item.get('BILLBOARD_BUY_AMT'),
                    'billboard_sell_amt': item.get('BILLBOARD_SELL_AMT'),
                    'deal_amount_ratio': item.get('DEAL_AMOUNT_RATIO'),
                    'explanation': item.get('EXPLANATION'),
                    'source': 'eastmoney_lhb',
                    'update_time': now
                })
            return {'data': rows, 'data_type': 'dragon_tiger',
                    'source_name': source.name, 'record_count': len(rows)}
        except Exception as e:
            self.logger.error(f"下载龙虎榜数据失败: {e}")
            return None

    def _sina_symbol(self, code: str) -> str:
        """6位代码转新浪带交易所前缀代码"""
        code = code.zfill(6)
        return ('sh' if code[0] in ('5', '6') or code.startswith('11') else 'sz') + code

    def get_stock_codes(self, limit: Optional[int] = None) -> List[str]:
        """从本地主板股票全量历史库读取代码，转为新浪代码格式（修复仅取前100只的缺陷）"""
        p = self.project_root / 'output' / 'wudim_data' / 'mainboard_stocks'
        codes = sorted({f.name.split('_')[0] for f in p.glob('*_daily.csv') if f.name.split('_')[0].isdigit()}) \
            if p.exists() else []
        if not codes:
            p2 = self.project_root / 'output' / 'wudim_data' / 'core_stocks_expanded'
            codes = sorted({f.name.split('_')[0] for f in p2.glob('*_daily.csv')}) if p2.exists() else []
        if not codes:
            codes = ['600000', '000001', '000002', '000858', '600519']
        if limit:
            codes = codes[:limit]
        return [self._sina_symbol(c) for c in codes]

    def get_etf_codes(self, limit: Optional[int] = None) -> List[str]:
        """从本地ETF全量历史库读取代码，转为新浪代码格式（修复仅取前100只的缺陷）"""
        p = self.project_root / 'output' / 'wudim_data' / 'etf_universe'
        codes = sorted({f.stem for f in p.glob('*.csv') if f.stem.isdigit()}) if p.exists() else []
        if not codes:
            codes = ['510300', '510050', '510500', '159915', '159919']
        if limit:
            codes = codes[:limit]
        return [self._sina_symbol(c) for c in codes]
    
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
            
            # 统一结构：date/code 必填、按(date,code)去重、列名稳定排序
            df = pd.DataFrame(data)
            if df.empty:
                self.logger.error(f"无有效数据可保存: {data_type}")
                return False
            if 'date' not in df.columns:
                df['date'] = self.get_today_date()
            if 'code' not in df.columns:
                df['code'] = data_type.upper()
            df['date'] = df['date'].astype(str).str[:10]
            df['code'] = df['code'].astype(str)
            df = df.drop_duplicates(subset=['date', 'code'], keep='last')
            ordered = ['date', 'code'] + [c for c in df.columns if c not in ('date', 'code')]
            df = df[ordered].sort_values(['date', 'code']).reset_index(drop=True)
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
            
            today = self.get_today_date()
            # 同日同哈希同状态不重复记账
            cursor.execute('''
                SELECT COUNT(*) FROM sync_records
                WHERE source_name = ? AND sync_date = ? AND file_hash = ? AND status = ?
            ''', (source_name, today, file_hash, status))
            if cursor.fetchone()[0] == 0:
                cursor.execute('''
                    INSERT INTO sync_records (source_name, data_type, sync_date, file_hash, file_size, status, error_message)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (source_name, data_type, today, file_hash, file_size, status, error_message))

            # 更新数据源状态（原子计数，避免 INSERT OR REPLACE 导致计数归零）
            cursor.execute('''
                INSERT INTO source_status (source_name, last_update, last_status, error_count, success_count, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(source_name) DO UPDATE SET
                    last_update = excluded.last_update,
                    last_status = excluded.last_status,
                    error_count = COALESCE(source_status.error_count, 0) + excluded.error_count,
                    success_count = COALESCE(source_status.success_count, 0) + excluded.success_count,
                    updated_at = CURRENT_TIMESTAMP
            ''', (source_name, today, status,
                  1 if status == 'failed' else 0,
                  1 if status == 'success' else 0))

            conn.commit()
            conn.close()
            
        except Exception as e:
            self.logger.error(f"记录同步结果失败: {e}")
    
    def sync_single_source(self, source_name: str, force: bool = False) -> Dict:
        """同步单个数据源；force=True 时忽略当日去重标记强制重拉"""
        source = self.data_sources.get(source_name)
        if not source:
            return {'success': False, 'error': '数据源不存在'}

        if not source.enabled:
            return {'success': False, 'error': '数据源已禁用'}

        if not force and not self.check_need_sync(source_name):
            return {'success': False, 'skipped': True,
                    'source_name': source_name, 'error': '今天已经同步过'}

        start_time = time.time()
        try:
            # 下载数据
            download_result = self.download_data(source)

            if download_result and download_result.get('record_count', 0) > 0:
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
                    self.record_sync(source_name, source.type, '', 0, 'failed', '数据保存失败')
                    return {
                        'success': False,
                        'source_name': source_name,
                        'error': '数据保存失败',
                        'execution_time': execution_time
                    }
            else:
                self.sync_status['failed_syncs'] += 1
                self.record_sync(source_name, source.type, '', 0, 'failed', '数据下载失败或返回0条')
                return {
                    'success': False,
                    'source_name': source_name,
                    'error': '数据下载失败或返回0条',
                    'execution_time': time.time() - start_time
                }

        except Exception as e:
            self.sync_status['failed_syncs'] += 1
            self.logger.error(f"同步数据源失败 {source_name}: {e}")
            self.record_sync(source_name, source.type, '', 0, 'failed', str(e)[:200])
            return {
                'success': False,
                'source_name': source_name,
                'error': str(e),
                'execution_time': time.time() - start_time
            }

    def sync_all_sources(self, force: bool = False) -> Dict:
        """同步所有数据源"""
        self.logger.info(f"开始同步所有数据源(force={force})")

        results = []
        successful_count = 0
        failed_count = 0
        skipped_count = 0

        # 使用线程池并行同步
        with ThreadPoolExecutor(max_workers=5) as executor:
            future_to_source = {
                executor.submit(self.sync_single_source, source_name, force): source_name
                for source_name in self.data_sources.keys()
            }
            
            for future in as_completed(future_to_source):
                source_name = future_to_source[future]
                try:
                    result = future.result()
                    results.append(result)
                    
                    if result['success']:
                        successful_count += 1
                    elif result.get('skipped'):
                        skipped_count += 1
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
        self.sync_status['skipped_syncs'] = skipped_count

        # 生成同步报告
        sync_report = {
            'sync_time': datetime.now().isoformat(),
            'total_sources': len(self.data_sources),
            'successful_count': successful_count,
            'failed_count': failed_count,
            'skipped_count': skipped_count,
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
            elif not result.get('skipped'):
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
    
    def _run_incremental_merge(self, lookback_days: int = 5) -> Dict:
        """P0-3：同步成功后自动串联 qfq 增量合并到回测历史库。

        异常或异常计数不阻断主同步，但写入 scheduled_task_alerts.log 便于监控。
        """
        merger = Path(self.project_root) / 'daily_incremental_merger.py'
        if not merger.exists():
            msg = '增量合并器缺失，跳过回测库合并'
            self.logger.error(msg)
            return {'ok': False, 'error': msg}
        today = datetime.now().date()
        beg = (today - timedelta(days=lookback_days)).strftime('%Y-%m-%d')
        end = today.strftime('%Y-%m-%d')
        cmd = [sys.executable, str(merger), '--beg', beg, '--end', end,
               '--workers', '8', '--only-stale']
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                               errors='replace', timeout=1800)
            report_path = Path(self.project_root) / 'logs' / 'data' / 'incremental_merge_report.json'
            rep = json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {}
            counts = rep.get('counts', {})
            alerts = []
            if p.returncode != 0:
                alerts.append(f'merger_exit={p.returncode}')
            for key in ('price_jump_rejected', 'overlap_mismatch_rejected',
                        'full_refresh', 'exception', 'read_error'):
                if counts.get(key, 0) > 0:
                    alerts.append(f'{key}={counts[key]}')
            if alerts:
                self.logger.warning('回测库增量合并告警: ' + ', '.join(alerts))
                alert_path = Path(self.project_root) / 'logs' / 'data' / 'scheduled_task_alerts.log'
                alert_path.parent.mkdir(parents=True, exist_ok=True)
                with alert_path.open('a', encoding='utf-8') as f:
                    f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} - {', '.join(alerts)}\n")
            else:
                self.logger.info(f'回测库增量合并完成: {counts}')
            return {'ok': p.returncode == 0 and not alerts, 'beg': beg, 'end': end,
                    'counts': counts, 'alerts': alerts, 'returncode': p.returncode}
        except Exception as e:
            msg = f'回测库增量合并执行异常: {type(e).__name__}: {e}'
            self.logger.error(msg)
            return {'ok': False, 'error': msg}

    def run_sync_job(self, force: bool = False, do_merge: bool = True):
        """运行同步任务（P0-3：成功后自动串联 qfq 增量合并）"""
        try:
            self.logger.info(f"开始执行每日同步任务(force={force}, merge={do_merge})")

            # 同步所有数据源
            sync_report = self.sync_all_sources(force=force)

            # 检查是否有失败的同步
            failed_sources = [r for r in sync_report['results']
                              if not r['success'] and not r.get('skipped')]

            if failed_sources:
                self.logger.warning(f"发现 {len(failed_sources)} 个数据源同步失败")

            if do_merge:
                sync_report['incremental_merge'] = self._run_incremental_merge()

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
    ap = argparse.ArgumentParser(description='每日数据自动下载与同步')
    ap.add_argument('--force', action='store_true', help='忽略当日去重标记，强制重新同步')
    ap.add_argument('--status', action='store_true', help='仅打印同步状态')
    ap.add_argument('--schedule', action='store_true', help='常驻调度模式(需schedule包)')
    ap.add_argument('--no-merge', action='store_true', help='跳过同步后的回测历史库增量合并(P0-3)')
    args = ap.parse_args()

    project_root = "D:/新建文件夹/2026-12-18-21-58-36"
    sync_manager = DailyDataSync(project_root)

    try:
        if args.status:
            print(json.dumps(sync_manager.get_sync_status(), ensure_ascii=False, indent=2))
        elif args.schedule:
            sync_manager.run_scheduler()
        else:
            print("开始执行数据同步...")
            result = sync_manager.run_sync_job(force=args.force, do_merge=not args.no_merge)
            print(f"同步完成: {result['successful_count']}成功 / "
                  f"{result['failed_count']}失败 / {result['skipped_count']}跳过")
            for r in result['results']:
                print(f"  - {r.get('source_name', r.get('error'))}: "
                      f"{r.get('record_count', r.get('error', ''))}")
            if 'incremental_merge' in result:
                im = result['incremental_merge']
                print(f"  - 回测库增量合并: ok={im.get('ok')}, counts={im.get('counts')}, "
                      f"alerts={im.get('alerts')}")
    except KeyboardInterrupt:
        print("用户中断同步任务")
    except Exception as e:
        print(f"同步执行失败: {e}")

if __name__ == "__main__":
    main()
