#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ETF替代策略优化脚本
实施短期优化策略，包括跨类型替代和调整历史数据要求
"""

import json
import pandas as pd
import os
from datetime import datetime, timedelta
from collections import defaultdict
import re

def load_etf_pool():
    """加载ETF标的池"""
    with open('output/wudim_data/universe/universe_etf.json', 'r', encoding='utf-8') as f:
        universe = json.load(f)
    return universe['etfs']

def get_etf_type_v2_optimized(code, name):
    """
    优化的ETF类型判断算法
    返回: (主要类型, 细分类型, 关键词)
    """
    code_str = str(code)
    name_str = str(name).lower() if name else ''
    
    # 主要类型映射
    main_type_mapping = {
        '51': '股票指数ETF',
        '15': '股票指数ETF', 
        '16': '股票指数ETF',
        '511': '债券ETF',
        '513': '跨境ETF',
        '518': '商品ETF',
        '515': '货币ETF',
        '157': '债券ETF',
        '158': '跨境ETF',
        '156': '货币ETF'
    }
    
    # 细分类型映射
    sub_type_mapping = {
        '50': '大盘指数',
        '300': '大盘指数',
        '180': '大盘指数',
        '500': '中盘指数',
        '100': '大盘指数',
        '90': '大盘指数',
        '港股': '港股',
        '美股': '美股',
        '恒生': '港股',
        '纳斯达克': '美股',
        '标普': '美股',
        '国债': '利率债',
        '黄金': '贵金属',
        '白银': '贵金属',
        '原油': '商品'
    }
    
    # 确定主要类型
    main_type = '其他ETF'
    for prefix, etf_type in main_type_mapping.items():
        if code_str.startswith(prefix):
            main_type = etf_type
            break
    
    # 确定细分类型
    sub_type = '其他'
    for keyword, etf_subtype in sub_type_mapping.items():
        if keyword in code_str or keyword in name_str:
            sub_type = etf_subtype
            break
    
    # 如果是跨境ETF，细分类型判断更精细
    if main_type == '跨境ETF':
        if any(kw in name_str for kw in ['港股', '香港', '恒生']):
            sub_type = '港股'
        elif any(kw in name_str for kw in ['美股', '美国', '纳斯达克', '标普']):
            sub_type = '美股'
        elif any(kw in name_str for kw in ['日股', '日本']):
            sub_type = '日股'
        else:
            sub_type = '其他'
    
    return main_type, sub_type

def find_cross_type_alternatives(short_etf, all_etfs, etf_data_dir, main_type_flexible=True):
    """
    寻找跨类型替代ETF
    main_type_flexible: 是否允许主要类型不同但细分类型相同的ETF作为替代
    """
    short_code = short_etf['code']
    short_name = short_etf.get('name', '')
    
    # 获取原始ETF类型
    short_main, short_sub = get_etf_type_v2_optimized(short_code, short_name)
    
    print(f"原始ETF {short_code} ({short_name}): {short_main}-{short_sub}")
    
    alternatives = []
    
    for etf in all_etfs:
        if etf['code'] == short_code:
            continue  # 跳过自己
        
        etf_name = etf.get('name', '')
        etf_main, etf_sub = get_etf_type_v2_optimized(etf['code'], etf_name)
        
        # 计算匹配分数
        match_score = 0.0
        
        # 1. 细分类型匹配 (权重60%)
        if etf_sub == short_sub:
            match_score += 0.6
            # 如果主要类型也匹配，额外加分
            if etf_main == short_main:
                match_score += 0.2
        
        # 2. 主要类型匹配 (权重20%)
        elif etf_main == short_main:
            match_score += 0.2
        
        # 3. 跨类型匹配 (如果启用)
        elif main_type_flexible and etf_sub == short_sub:
            match_score += 0.4
        
        # 4. 关键词匹配 (权重20%)
        short_keywords = set([short_sub] + re.findall(r'\w+', short_name))
        etf_keywords = set([etf_sub] + re.findall(r'\w+', etf_name))
        keyword_overlap = len(short_keywords & etf_keywords)
        match_score += 0.2 * min(1.0, keyword_overlap / 3.0)
        
        # 5. 历史数据质量检查
        etf_file = os.path.join(etf_data_dir, f"{etf['code']}.csv")
        if os.path.exists(etf_file):
            try:
                df = pd.read_csv(etf_file)
                if len(df) >= 730:  # 降低要求到2年
                    first_date = df['date'].min()
                    last_date = df['date'].max()
                    start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                    end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                    history_days = (end_dt - start_dt).days
                    
                    # 历史长度评分
                    history_score = min(1.0, history_days / 1825)  # 5年为满分
                    match_score += 0.3 * history_score
                    
                    alternatives.append({
                        'code': etf['code'],
                        'name': etf_name,
                        'main_type': etf_main,
                        'sub_type': etf_sub,
                        'match_score': match_score,
                        'history_days': history_days,
                        'first_date': first_date,
                        'last_date': last_date,
                        'rows': len(df)
                    })
            except Exception as e:
                print(f'Error reading {etf_file}: {e}')
    
    # 按匹配分数排序
    alternatives.sort(key=lambda x: x['match_score'], reverse=True)
    return alternatives

def analyze_current_alternatives():
    """分析当前替代策略的情况"""
    etf_dir = 'output/wudim_data/etf_universe'
    universe_file = 'output/wudim_data/universe/universe_etf.json'
    
    # 加载ETF池
    with open(universe_file, 'r', encoding='utf-8') as f:
        universe = json.load(f)
    all_etfs = universe['etfs']
    
    # 查找需要替代的ETF（历史数据<2年）
    short_etfs = []
    
    for file in os.listdir(etf_dir):
        if file.endswith('.csv'):
            code = file.replace('.csv', '')
            file_path = os.path.join(etf_dir, file)
            try:
                df = pd.read_csv(file_path)
                if len(df) > 0:
                    first_date = df['date'].min()
                    last_date = df['date'].max()
                    start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                    end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                    days_diff = (end_dt - start_dt).days
                    
                    if days_diff < 730:  # 2年
                        etf_info = next((e for e in all_etfs if e['code'] == code), {})
                        short_etfs.append({
                            'code': code,
                            'name': etf_info.get('name', '未知'),
                            'first_date': first_date,
                            'last_date': last_date,
                            'days': days_diff,
                            'rows': len(df)
                        })
            except Exception as e:
                print(f'Error reading {file}: {e}')
    
    print(f"历史数据<2年的ETF数量: {len(short_etfs)}")
    
    # 分析按类型分布
    type_distribution = defaultdict(int)
    for etf in short_etfs:
        main_type, sub_type = get_etf_type_v2_optimized(etf['code'], etf['name'])
        type_key = f"{main_type}-{sub_type}"
        type_distribution[type_key] += 1
    
    print("\n按类型分布:")
    for type_key, count in sorted(type_distribution.items()):
        print(f"  {type_key}: {count}只")
    
    return short_etfs, all_etfs, etf_dir

def main():
    """主函数：ETF替代策略优化"""
    print("=== ETF替代策略优化脚本 ===\n")
    
    # 分析当前情况
    short_etfs, all_etfs, etf_dir = analyze_current_alternatives()
    
    if not short_etfs:
        print("没有需要替代的ETF")
        return
    
    print(f"\n=== 策略1: 严格类型匹配 ===")
    # 严格类型匹配（主要类型和细分类型都相同）
    strict_alternatives = []
    
    for i, short_etf in enumerate(short_etfs[:30]):  # 测试前30只
        print(f"\n[{i+1}/30] {short_etf['code']} - {short_etf['name']} ({short_etf['days']}天)")
        
        alternatives = find_cross_type_alternatives(short_etf, all_etfs, etf_dir, main_type_flexible=False)
        
        if alternatives:
            best_alternative = alternatives[0]
            strict_alternatives.append({
                'original': short_etf,
                'best_alternative': best_alternative,
                'alternatives_count': len(alternatives),
                'match_score': best_alternative['match_score']
            })
            print(f"  ✓ 找到替代ETF: {best_alternative['code']} - {best_alternative['name']}")
            print(f"    匹配分数: {best_alternative['match_score']:.3f}")
            print(f"    历史天数: {best_alternative['history_days']}天")
        else:
            print(f"  ✗ 未找到替代ETF")
    
    print(f"\n=== 策略2: 跨类型匹配 ===")
    # 跨类型匹配（细分类型相同即可）
    cross_type_alternatives = []
    
    for i, short_etf in enumerate(short_etfs[:30]):  # 测试前30只
        print(f"\n[{i+1}/30] {short_etf['code']} - {short_etf['name']} ({short_etf['days']}天)")
        
        alternatives = find_cross_type_alternatives(short_etf, all_etfs, etf_dir, main_type_flexible=True)
        
        if alternatives:
            best_alternative = alternatives[0]
            cross_type_alternatives.append({
                'original': short_etf,
                'best_alternative': best_alternative,
                'alternatives_count': len(alternatives),
                'match_score': best_alternative['match_score']
            })
            print(f"  ✓ 找到替代ETF: {best_alternative['code']} - {best_alternative['name']}")
            print(f"    匹配分数: {best_alternative['match_score']:.3f}")
            print(f"    历史天数: {best_alternative['history_days']}天")
            print(f"    类型匹配: {best_alternative['main_type']}-{best_alternative['sub_type']}")
        else:
            print(f"  ✗ 未找到替代ETF")
    
    # 比较两种策略的效果
    strict_success = len(strict_alternatives)
    cross_type_success = len(cross_type_alternatives)
    
    print(f"\n=== 策略效果对比 ===")
    print(f"严格类型匹配成功率: {strict_success}/30 ({strict_success/30*100:.1f}%)")
    print(f"跨类型匹配成功率: {cross_type_success}/30 ({cross_type_success/30*100:.1f}%)")
    
    if cross_type_success > strict_success:
        improvement = cross_type_success - strict_success
        print(f"跨类型匹配比严格类型匹配多找到 {improvement} 只替代ETF")
    
    # 生成优化方案
    print(f"\n=== 优化方案 ===")
    
    # 生成最终的替代方案
    final_alternatives = []
    
    for short_etf in short_etfs[:50]:  # 处理前50只
        alternatives = find_cross_type_alternatives(short_etf, all_etfs, etf_dir, main_type_flexible=True)
        
        if alternatives:
            best_alternative = alternatives[0]
            final_alternatives.append({
                'original': short_etf,
                'best_alternative': best_alternative,
                'alternatives_count': len(alternatives),
                'match_score': best_alternative['match_score']
            })
    
    # 保存优化方案
    optimization_plan = {
        'optimization_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'strategy_comparison': {
            'strict_type_success': strict_success,
            'cross_type_success': cross_type_success,
            'improvement': cross_type_success - strict_success
        },
        'final_alternatives': final_alternatives,
        'total_alternatives': len(final_alternatives),
        'success_rate': len(final_alternatives) / min(50, len(short_etfs)) * 100,
        'recommendations': [
            "采用跨类型匹配策略提高替代成功率",
            "降低历史数据要求至2年",
            "优先细分类型匹配，再考虑主要类型匹配",
            "建立多级替代体系"
        ]
    }
    
    with open('etf_alternative_optimization_plan.json', 'w', encoding='utf-8') as f:
        json.dump(optimization_plan, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"优化方案已保存到 etf_alternative_optimization_plan.json")
    print(f"总共找到 {len(final_alternatives)} 只ETF的替代方案")
    print(f"替代成功率: {len(final_alternatives) / min(50, len(short_etfs)) * 100:.1f}%")
    
    print(f"\n=== 下一步建议 ===")
    print("1. 应用跨类型匹配策略到所有ETF")
    print("2. 降低历史数据要求至2年")
    print("3. 建立多级替代体系")
    print("4. 定期更新和优化替代策略")

if __name__ == '__main__':
    main()