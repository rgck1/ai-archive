#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ETF数据补充与替代策略完整执行脚本
基于优化方案执行数据补充和替代策略应用
"""

import os
import json
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import requests
from typing import List, Dict, Optional, Tuple
import logging

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('etf_enhancement.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class ETFDataEnhancement:
    """ETF数据补充与替代策略执行类"""
    
    def __init__(self):
        self.etf_dir = 'output/wudim_data/etf_universe'
        self.output_dir = 'output/wudim_data/etf_enhanced'
        self.replacement_plan = 'etf_alternative_optimization_plan.json'
        
        # 创建输出目录
        os.makedirs(self.output_dir, exist_ok=True)
        
        # 加载ETF数据
        self.etf_data = self.load_etf_data()
        self.replacement_plan_data = self.load_replacement_plan()
        
        logger.info(f"初始化完成，ETF数据: {len(self.etf_data)}只")
    
    def load_etf_data(self) -> Dict:
        """加载ETF数据"""
        etf_data = {}
        
        if not os.path.exists(self.etf_dir):
            logger.error(f"ETF数据目录不存在: {self.etf_dir}")
            return etf_data
        
        for file in os.listdir(self.etf_dir):
            if file.endswith('.csv'):
                code = file.replace('.csv', '')
                file_path = os.path.join(self.etf_dir, file)
                
                try:
                    df = pd.read_csv(file_path)
                    if len(df) > 0:
                        first_date = df['date'].min()
                        last_date = df['date'].max()
                        start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                        end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                        days_diff = (end_dt - start_dt).days
                        
                        etf_data[code] = {
                            'name': file,
                            'first_date': first_date,
                            'last_date': last_date,
                            'days': days_diff,
                            'rows': len(df),
                            'data': df
                        }
                        
                except Exception as e:
                    logger.error(f"读取ETF {code} 数据失败: {e}")
        
        logger.info(f"成功加载 {len(etf_data)} 只ETF数据")
        return etf_data
    
    def load_replacement_plan(self) -> Dict:
        """加载替代策略计划"""
        if not os.path.exists(self.replacement_plan):
            logger.error(f"替代策略计划文件不存在: {self.replacement_plan}")
            return {}
        
        try:
            with open(self.replacement_plan, 'r', encoding='utf-8') as f:
                plan = json.load(f)
            logger.info(f"成功加载替代策略计划")
            return plan
        except Exception as e:
            logger.error(f"加载替代策略计划失败: {e}")
            return {}
    
    def classify_etf_by_data_coverage(self) -> Dict:
        """根据数据覆盖情况分类ETF"""
        classification = {
            'excellent': [],  # >=3年
            'good': [],       # 2-3年
            'fair': [],       # 1-2年
            'poor': [],       # <1年
            'need_replacement': []  # 需要替代
        }
        
        for code, data in self.etf_data.items():
            days = data['days']
            if days >= 1095:  # 3年
                classification['excellent'].append(code)
            elif days >= 730:  # 2年
                classification['good'].append(code)
            elif days >= 365:  # 1年
                classification['fair'].append(code)
            else:
                classification['poor'].append(code)
                classification['need_replacement'].append(code)
        
        return classification
    
    def get_replacement_etf(self, original_code: str) -> Optional[Dict]:
        """获取替代ETF信息"""
        if 'final_alternatives' not in self.replacement_plan_data:
            return None
        
        for alt in self.replacement_plan_data['final_alternatives']:
            if alt['original']['code'] == original_code:
                return alt['best_alternative']
        
        return None
    
    def apply_replacement_strategy(self) -> Dict:
        """应用替代策略"""
        replacement_results = {
            'applied': [],
            'failed': [],
            'statistics': {
                'total_processed': 0,
                'successful': 0,
                'failed': 0
            }
        }
        
        # 获取需要替代的ETF
        classification = self.classify_etf_by_data_coverage()
        need_replacement = classification['need_replacement']
        
        logger.info(f"需要替代的ETF数量: {len(need_replacement)}")
        
        for i, original_code in enumerate(need_replacement):
            logger.info(f"处理ETF {i+1}/{len(need_replacement)}: {original_code}")
            
            # 获取替代ETF
            replacement = self.get_replacement_etf(original_code)
            
            if replacement:
                # 创建替代ETF的数据副本
                replacement_code = replacement['code']
                replacement_file = os.path.join(self.output_dir, f"{original_code}_replaced_{replacement_code}.csv")
                
                # 查找替代ETF的原始数据
                if replacement_code in self.etf_data:
                    original_data = self.etf_data[replacement_code]['data']
                    original_data.to_csv(replacement_file, index=False)
                    
                    replacement_results['applied'].append({
                        'original_code': original_code,
                        'replacement_code': replacement_code,
                        'replacement_name': replacement['name'],
                        'match_score': replacement['match_score'],
                        'history_days': replacement['history_days']
                    })
                    
                    replacement_results['statistics']['successful'] += 1
                    logger.info(f"成功应用替代策略: {original_code} -> {replacement_code}")
                else:
                    replacement_results['failed'].append({
                        'original_code': original_code,
                        'replacement_code': replacement_code,
                        'reason': '替代ETF数据不存在'
                    })
                    replacement_results['statistics']['failed'] += 1
                    logger.error(f"替代ETF {replacement_code} 数据不存在")
            else:
                replacement_results['failed'].append({
                    'original_code': original_code,
                    'reason': '未找到替代ETF'
                })
                replacement_results['statistics']['failed'] += 1
                logger.error(f"未找到ETF {original_code} 的替代方案")
            
            replacement_results['statistics']['total_processed'] += 1
            
            # 避免请求过于频繁
            time.sleep(1)
        
        return replacement_results
    
    def generate_final_report(self) -> Dict:
        """生成最终报告"""
        # 分类统计
        classification = self.classify_etf_by_data_coverage()
        
        # 替代策略结果
        replacement_results = self.apply_replacement_strategy()
        
        # 计算最终覆盖率
        total_etf = len(self.etf_data)
        enhanced_etf = len(classification['excellent']) + len(classification['good'])
        replaced_etf = len(replacement_results['applied'])
        
        final_coverage = (enhanced_etf + replaced_etf) / total_etf * 100
        
        report = {
            'execution_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'data_classification': {
                'excellent': len(classification['excellent']),
                'good': len(classification['good']),
                'fair': len(classification['fair']),
                'poor': len(classification['poor']),
                'need_replacement': len(classification['need_replacement'])
            },
            'replacement_strategy': {
                'total_processed': replacement_results['statistics']['total_processed'],
                'successful': replacement_results['statistics']['successful'],
                'failed': replacement_results['statistics']['failed'],
                'success_rate': replacement_results['statistics']['successful'] / max(replacement_results['statistics']['total_processed'], 1) * 100,
                'applied_replacements': replacement_results['applied']
            },
            'final_coverage': {
                'before': enhanced_etf / total_etf * 100,
                'after': final_coverage,
                'improvement': final_coverage - enhanced_etf / total_etf * 100
            },
            'recommendations': [
                '定期更新ETF数据',
                '持续优化替代策略',
                '建立数据质量监控机制',
                '扩展ETF数据源'
            ]
        }
        
        # 保存报告
        report_file = os.path.join(self.output_dir, 'etf_enhancement_final_report.json')
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        logger.info(f"最终报告已保存: {report_file}")
        return report
    
    def execute(self):
        """执行完整的数据补充和替代策略"""
        logger.info("开始执行ETF数据补充与替代策略")
        
        try:
            # 1. 应用替代策略
            logger.info("步骤1: 应用替代策略")
            replacement_results = self.apply_replacement_strategy()
            
            # 2. 生成最终报告
            logger.info("步骤2: 生成最终报告")
            final_report = self.generate_final_report()
            
            logger.info("ETF数据补充与替代策略执行完成")
            return final_report
            
        except Exception as e:
            logger.error(f"执行过程中发生错误: {e}")
            return None

if __name__ == "__main__":
    enhancer = ETFDataEnhancement()
    result = enhancer.execute()
    if result:
        print("执行成功，结果:")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("执行失败")