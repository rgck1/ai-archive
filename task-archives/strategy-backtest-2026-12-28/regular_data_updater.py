#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
定期数据更新脚本
用于定期获取最新数据，保持数据时效性
"""

import os
import pandas as pd
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import glob
import shutil
from pathlib import Path

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('regular_data_update.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class RegularDataUpdater:
    """定期数据更新器"""
    
    def __init__(self, data_dir: str, backup_dir: str = None):
        self.data_dir = data_dir
        self.backup_dir = backup_dir or os.path.join(data_dir, 'backup')
        self.config_file = os.path.join(data_dir, 'update_config.json')
        
        # 确保备份目录存在
        os.makedirs(self.backup_dir, exist_ok=True)
        
        # 加载配置
        self.config = self.load_config()
        
        # 数据源配置
        self.data_sources = {
            'baostock': {
                'enabled': True,
                'priority': 1,
                'retry_count': 3,
                'timeout': 30
            },
            'pytdx': {
                'enabled': True,
                'priority': 2,
                'retry_count': 2,
                'timeout': 15
            },
            'tushare': {
                'enabled': False,  # 需要积分
                'priority': 3,
                'retry_count': 1,
                'timeout': 20
            }
        }
    
    def load_config(self) -> Dict:
        """加载更新配置"""
        default_config = {
            'last_update': None,
            'update_frequency': 'daily',  # daily, weekly, monthly
            'max_backups': 30,
            'auto_clean': True,
            'update_stocks': [],
            'update_indices': True,
            'update_range_days': 30
        }
        
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    # 合并默认配置
                    for key, value in default_config.items():
                        if key not in config:
                            config[key] = value
                    return config
            except Exception as e:
                logger.warning(f"加载配置文件失败: {e}，使用默认配置")
        
        return default_config
    
    def save_config(self):
        """保存更新配置"""
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
    
    def should_update(self) -> bool:
        """检查是否应该更新"""
        if self.config['last_update'] is None:
            return True
        
        last_update = datetime.fromisoformat(self.config['last_update'])
        now = datetime.now()
        
        if self.config['update_frequency'] == 'daily':
            # 每天更新，检查是否是新的一天
            return last_update.date() < now.date()
        elif self.config['update_frequency'] == 'weekly':
            # 每周更新，检查是否过了7天
            return (now - last_update).days >= 7
        elif self.config['update_frequency'] == 'monthly':
            # 每月更新，检查是否过了30天
            return (now - last_update).days >= 30
        
        return False
    
    def backup_existing_data(self):
        """备份现有数据"""
        logger.info("备份现有数据...")
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = os.path.join(self.backup_dir, f'backup_{timestamp}')
        os.makedirs(backup_path, exist_ok=True)
        
        # 复制所有数据文件
        files_to_backup = glob.glob(os.path.join(self.data_dir, '*.csv')) + \
                         glob.glob(os.path.join(self.data_dir, '*.json'))
        
        for file_path in files_to_backup:
            if os.path.exists(file_path):
                filename = os.path.basename(file_path)
                shutil.copy2(file_path, os.path.join(backup_path, filename))
        
        # 清理旧备份
        if self.config['auto_clean']:
            self.clean_old_backups()
        
        logger.info(f"数据备份完成: {backup_path}")
        return backup_path
    
    def clean_old_backups(self):
        """清理旧备份"""
        logger.info("清理旧备份...")
        
        # 获取所有备份目录
        backup_dirs = [d for d in os.listdir(self.backup_dir) 
                      if d.startswith('backup_') and os.path.isdir(os.path.join(self.backup_dir, d))]
        
        # 按时间排序
        backup_dirs.sort(reverse=True)
        
        # 删除超过最大备份数量的旧备份
        for backup_dir in backup_dirs[self.config['max_backups']:]:
            backup_path = os.path.join(self.backup_dir, backup_dir)
            try:
                shutil.rmtree(backup_path)
                logger.info(f"删除旧备份: {backup_path}")
            except Exception as e:
                logger.error(f"删除备份失败 {backup_path}: {e}")
    
    def get_latest_stocks(self) -> List[str]:
        """获取需要更新的股票列表"""
        # 从现有文件中提取股票代码
        existing_files = glob.glob(os.path.join(self.data_dir, '*_daily.csv'))
        stock_codes = [f.replace('_daily.csv', '').replace(os.path.sep, '') 
                      for f in existing_files]
        
        # 转换为正确的格式
        formatted_codes = []
        for code in stock_codes:
            # 确保是6位数字
            if code.isdigit() and len(code) == 6:
                # 判断是沪市还是深市
                if code.startswith('6'):
                    formatted_code = f'sh.{code}'
                else:
                    formatted_code = f'sz.{code}'
                formatted_codes.append(formatted_code)
        
        return formatted_codes
    
    def update_stock_data(self, stock_codes: List[str]) -> Dict:
        """更新股票数据"""
        logger.info(f"更新 {len(stock_codes)} 只股票数据...")
        
        results = {
            'success': 0,
            'failed': 0,
            'errors': []
        }
        
        for stock_code in stock_codes:
            try:
                logger.info(f"更新股票: {stock_code}")
                
                # 获取最新数据
                new_data = self.fetch_latest_data(stock_code)
                
                if new_data is not None and len(new_data) > 0:
                    # 合并数据
                    merged_data = self.merge_data(stock_code, new_data)
                    
                    # 保存数据
                    output_file = os.path.join(self.data_dir, f'{stock_code}_daily.csv')
                    merged_data.to_csv(output_file, index=False, encoding='utf-8-sig')
                    
                    results['success'] += 1
                    logger.info(f"  ✓ {stock_code} 更新成功，新增 {len(new_data)} 行数据")
                else:
                    results['failed'] += 1
                    logger.warning(f"  ⚠ {stock_code} 无新增数据")
                    
            except Exception as e:
                results['failed'] += 1
                error_msg = f"  ✗ {stock_code} 更新失败: {str(e)}"
                logger.error(error_msg)
                results['errors'].append(error_msg)
        
        return results
    
    def fetch_latest_data(self, stock_code: str) -> Optional[pd.DataFrame]:
        """获取最新数据"""
        # 尝试不同的数据源
        for source_name, source_config in self.data_sources.items():
            if not source_config['enabled']:
                continue
            
            try:
                if source_name == 'baostock':
                    return self.fetch_from_baostock(stock_code)
                elif source_name == 'pytdx':
                    return self.fetch_from_pytdx(stock_code)
                elif source_name == 'tushare':
                    return self.fetch_from_tushare(stock_code)
                    
            except Exception as e:
                logger.warning(f"从 {source_name} 获取 {stock_code} 数据失败: {e}")
                continue
        
        return None
    
    def fetch_from_baostock(self, stock_code: str) -> Optional[pd.DataFrame]:
        """从Baostock获取数据"""
        import baostock as bs
        
        # 获取现有数据的最新日期
        # 将9位代码转换为6位用于文件名
        code_6digit = stock_code.split('.')[1]
        existing_file = os.path.join(self.data_dir, f'{code_6digit}_daily.csv')
        
        if os.path.exists(existing_file):
            existing_df = pd.read_csv(existing_file)
            existing_df['date'] = pd.to_datetime(existing_df['date'])
            latest_date = existing_df['date'].max()
            
            # 计算起始日期
            start_date = (latest_date + timedelta(days=1)).strftime('%Y-%m-%d')
            end_date = datetime.now().strftime('%Y-%m-%d')
        else:
            start_date = '2020-01-01'
            end_date = datetime.now().strftime('%Y-%m-%d')
        
        logger.info(f"从Baostock获取 {stock_code} 数据: {start_date} 到 {end_date}")
        
        # 获取数据
        bs.login()
        rs = bs.query_history_k_data_plus(
            stock_code,
            "date,code,open,high,low,close,preclose,volume,amount,adjustflag,turn,tradestatus,pctChg,peTTM,pbMRQ,psTTM,pcfNcfTTM,isST",
            start_date=start_date,
            end_date=end_date,
            frequency="d",
            adjustflag="3"
        )
        
        data_list = []
        while rs.error_code == '0' and rs.next():
            data_list.append(rs.get_row_data())
        
        bs.logout()
        
        if data_list:
            df = pd.DataFrame(data_list, columns=rs.fields)
            logger.info(f"成功获取 {len(data_list)} 行数据")
            return df
        
        logger.warning(f"未获取到数据")
        return None
    
    def fetch_from_pytdx(self, stock_code: str) -> Optional[pd.DataFrame]:
        """从pytdx获取数据（实时行情备份）"""
        # 这里可以添加pytdx的实时行情获取逻辑
        # 由于pytdx主要用于实时行情，这里留空
        return None
    
    def fetch_from_tushare(self, stock_code: str) -> Optional[pd.DataFrame]:
        """从Tushare获取数据（需要积分）"""
        # 这里可以添加Tushare的数据获取逻辑
        # 由于需要积分，这里留空
        return None
    
    def merge_data(self, stock_code: str, new_data: pd.DataFrame) -> pd.DataFrame:
        """合并新旧数据"""
        # 将9位代码转换为6位用于文件名
        code_6digit = stock_code.split('.')[1]
        existing_file = os.path.join(self.data_dir, f'{code_6digit}_daily.csv')
        
        if not os.path.exists(existing_file):
            return new_data
        
        # 读取现有数据
        existing_df = pd.read_csv(existing_file)
        existing_df['date'] = pd.to_datetime(existing_df['date'])
        
        # 转换新数据
        new_data['date'] = pd.to_datetime(new_data['date'])
        
        # 合并数据
        merged_df = pd.concat([existing_df, new_data], ignore_index=True)
        
        # 去重并排序
        merged_df = merged_df.drop_duplicates(subset=['date'], keep='last')
        merged_df = merged_df.sort_values('date').reset_index(drop=True)
        
        return merged_df
    
    def update_indices_data(self) -> Dict:
        """更新指数数据"""
        logger.info("更新指数数据...")
        
        indices = {
            '000001': '上证指数',
            '000300': '沪深300',
            '000905': '中证500',
            '399006': '创业板指',
            '000852': '中证1000'
        }
        
        results = {
            'success': 0,
            'failed': 0,
            'errors': []
        }
        
        for index_code, index_name in indices.items():
            try:
                logger.info(f"更新指数: {index_code} ({index_name})")
                
                # 获取最新数据
                new_data = self.fetch_latest_data(index_code)
                
                if new_data is not None and len(new_data) > 0:
                    # 合并数据
                    merged_data = self.merge_data(index_code, new_data)
                    
                    # 保存数据
                    output_file = os.path.join(self.data_dir, f'{index_code}_index.csv')
                    merged_data.to_csv(output_file, index=False, encoding='utf-8-sig')
                    
                    results['success'] += 1
                    logger.info(f"  ✓ {index_code} 更新成功，新增 {len(new_data)} 行数据")
                else:
                    results['failed'] += 1
                    logger.warning(f"  ⚠ {index_code} 无新增数据")
                    
            except Exception as e:
                results['failed'] += 1
                error_msg = f"  ✗ {index_code} 更新失败: {str(e)}"
                logger.error(error_msg)
                results['errors'].append(error_msg)
        
        return results
    
    def run_update(self) -> Dict:
        """运行数据更新"""
        logger.info("开始定期数据更新...")
        
        # 检查是否需要更新
        if not self.should_update():
            logger.info("数据无需更新")
            return {'status': 'no_update_needed'}
        
        # 备份现有数据
        backup_path = self.backup_existing_data()
        
        # 获取需要更新的股票
        stock_codes = self.get_latest_stocks()
        
        # 更新股票数据
        stock_results = self.update_stock_data(stock_codes)
        
        # 更新指数数据
        index_results = self.update_indices_data()
        
        # 更新配置
        self.config['last_update'] = datetime.now().isoformat()
        self.save_config()
        
        # 生成更新报告
        update_report = {
            'update_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'backup_path': backup_path,
            'stock_results': stock_results,
            'index_results': index_results,
            'summary': {
                'total_stocks': len(stock_codes),
                'successful_stocks': stock_results['success'],
                'failed_stocks': stock_results['failed'],
                'successful_indices': index_results['success'],
                'failed_indices': index_results['failed']
            }
        }
        
        # 保存更新报告
        report_file = os.path.join(self.data_dir, 'update_report.json')
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(update_report, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info("数据更新完成")
        return update_report
    
    def print_summary(self, update_report: Dict):
        """打印更新摘要"""
        print("\n" + "="*50)
        print("数据更新摘要")
        print("="*50)
        
        if isinstance(update_report, dict) and 'status' in update_report:
            if update_report['status'] == 'no_update_needed':
                print("状态: 数据无需更新")
                print("原因: 数据已是最新")
            else:
                print(f"更新时间: {update_report.get('update_time', 'N/A')}")
                print(f"备份路径: {update_report.get('backup_path', 'N/A')}")
                
                if 'summary' in update_report:
                    summary = update_report['summary']
                    print(f"\n股票更新结果:")
                    print(f"  总股票数: {summary['total_stocks']}")
                    print(f"  成功更新: {summary['successful_stocks']}")
                    print(f"  更新失败: {summary['failed_stocks']}")
                    
                    print(f"\n指数更新结果:")
                    print(f"  成功更新: {summary['successful_indices']}")
                    print(f"  更新失败: {summary['failed_indices']}")
                
                if 'stock_results' in update_report and update_report['stock_results']['errors']:
                    print(f"\n更新失败的股票:")
                    for error in update_report['stock_results']['errors'][:5]:
                        print(f"  {error}")
        else:
            print("状态: 更新完成")
            print(f"更新时间: {update_report.get('update_time', 'N/A')}")
            print(f"备份路径: {update_report.get('backup_path', 'N/A')}")
        
        print("="*50)

def main():
    """主函数"""
    data_dir = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data/practical_data"
    
    if not os.path.exists(data_dir):
        print(f"数据目录不存在: {data_dir}")
        return
    
    # 创建定期数据更新器
    updater = RegularDataUpdater(data_dir)
    
    # 运行更新
    update_report = updater.run_update()
    
    # 打印摘要
    updater.print_summary(update_report)
    
    return update_report

if __name__ == "__main__":
    main()