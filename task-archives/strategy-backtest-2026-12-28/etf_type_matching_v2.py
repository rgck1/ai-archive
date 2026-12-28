"""
改进的ETF类型匹配与替代选择策略 v2.0
优化算法，提高替代成功率，支持更精细的类型匹配和替代策略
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

def get_etf_type_v2(code, name, additional_info=None):
    """
    改进的ETF类型判断算法 v2.0
    返回: (主要类型, 细分类型, 关键词, 类型置信度)
    """
    code_str = str(code)
    name_str = str(name).lower() if name else ''
    additional_str = str(additional_info).lower() if additional_info else ''
    
    # 组合所有文本信息
    all_text = f"{code_str} {name_str} {additional_str}"
    
    # 类型权重系统
    type_scores = defaultdict(lambda: {'main': 0, 'sub': 0, 'keywords': []})
    
    # 1. 基于代码前缀的强匹配
    if code_str.startswith('51'):
        # 上交所ETF
        if code_str.startswith('510'):
            type_scores['股票指数ETF']['main'] += 10
            if '50' in code_str:
                type_scores['大盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['50', '上证50', '沪深300'])
            elif '300' in code_str:
                type_scores['大盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['300', '沪深300', '中证300'])
            elif '500' in code_str:
                type_scores['中盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['500', '中证500', '中盘'])
            elif '180' in code_str:
                type_scores['大盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['180', '上证180', '中证180'])
            else:
                type_scores['其他指数']['sub'] += 5
                type_scores['股票指数ETF']['keywords'].extend(['指数', 'ETF'])
                
        elif code_str.startswith('511'):
            type_scores['债券ETF']['main'] += 10
            type_scores['利率债']['sub'] += 8
            type_scores['债券ETF']['keywords'].extend(['国债', '债券', '利率', '可转债'])
            
        elif code_str.startswith('512'):
            type_scores['行业ETF']['main'] += 10
            # 行业细分
            industry_keywords = {
                '消费': ['消费', '食品', '农业', '零售', '白酒', '饮料'],
                '医药': ['医药', '医疗', '生物', '健康', '疫苗'],
                '科技': ['科技', '电子', '信息', '半导体', '5g', '人工智能'],
                '金融': ['金融', '银行', '证券', '保险', '券商'],
                '能源': ['能源', '煤炭', '电力', '石油', '新能源'],
                '军工': ['军工', '国防', '航空', '航天'],
                '房地产': ['房地产', '地产', '物业', '建材']
            }
            for industry, keywords in industry_keywords.items():
                if any(kw in all_text for kw in keywords):
                    type_scores[industry]['sub'] += 8
                    type_scores['行业ETF']['keywords'].extend(keywords)
                    
        elif code_str.startswith('513'):
            type_scores['跨境ETF']['main'] += 10
            # 海外细分
            overseas_keywords = {
                '美股': ['美股', '美国', '纳斯达克', '标普', '道琼斯'],
                '港股': ['港股', '香港', '恒生', 'h股'],
                '日股': ['日股', '日本', '东证'],
                '欧股': ['欧股', '欧洲', '德国dax', '法国cac'],
                '新兴': ['新兴', '新兴市场', '发展中国家']
            }
            for market, keywords in overseas_keywords.items():
                if any(kw in all_text for kw in keywords):
                    type_scores[market]['sub'] += 8
                    type_scores['跨境ETF']['keywords'].extend(keywords)
                    
        elif code_str.startswith('518'):
            type_scores['商品ETF']['main'] += 10
            type_scores['贵金属']['sub'] += 8
            type_scores['商品ETF']['keywords'].extend(['黄金', '白银', '商品', '贵金属', '原油'])
            
        elif code_str.startswith('515'):
            type_scores['货币ETF']['main'] += 10
            type_scores['货币ETF']['keywords'].extend(['货币', '现金', '理财', '同业'])
            
    elif code_str.startswith('15') or code_str.startswith('16'):
        # 深交所ETF
        if code_str.startswith('159'):
            type_scores['股票指数ETF']['main'] += 10
            if '300' in code_str:
                type_scores['大盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['300', '沪深300', '深证300'])
            elif '500' in code_str:
                type_scores['中盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['500', '中证500'])
            elif '100' in code_str:
                type_scores['大盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['100', '深证100', '中证100'])
            elif '90' in code_str:
                type_scores['大盘指数']['sub'] += 8
                type_scores['股票指数ETF']['keywords'].extend(['90', '上证90'])
            else:
                # 行业判断
                industry_keywords = {
                    '消费': ['消费', '食品', '农业', '白酒', '饮料', '家电'],
                    '医药': ['医药', '医疗', '生物', '健康', '疫苗'],
                    '科技': ['科技', '电子', '信息', '半导体', '5g', '人工智能'],
                    '金融': ['金融', '银行', '证券', '保险', '券商'],
                    '能源': ['能源', '煤炭', '电力', '新能源']
                }
                for industry, keywords in industry_keywords.items():
                    if any(kw in all_text for kw in keywords):
                        type_scores[industry]['sub'] += 8
                        type_scores['股票指数ETF']['keywords'].extend(keywords)
                        
        elif code_str.startswith('158'):
            type_scores['跨境ETF']['main'] += 10
            if any(kw in all_text for kw in ['港股', '香港']):
                type_scores['港股']['sub'] += 8
                type_scores['跨境ETF']['keywords'].extend(['港股', '香港', '恒生'])
            elif any(kw in all_text for kw in ['医药', '医疗']):
                type_scores['医药']['sub'] += 8
                type_scores['行业ETF']['keywords'].extend(['医药', '医疗'])
            elif any(kw in all_text for kw in ['消费', '食品']):
                type_scores['消费']['sub'] += 8
                type_scores['行业ETF']['keywords'].extend(['消费', '食品'])
            elif any(kw in all_text for kw in ['金融', '银行']):
                type_scores['金融']['sub'] += 8
                type_scores['行业ETF']['keywords'].extend(['金融', '银行'])
            else:
                type_scores['其他']['sub'] += 5
                type_scores['跨境ETF']['keywords'].extend(['跨境', '海外'])
                
        elif code_str.startswith('157'):
            type_scores['债券ETF']['main'] += 10
            type_scores['利率债']['sub'] += 8
            type_scores['债券ETF']['keywords'].extend(['国债', '债券', '利率', '可转债'])
            
        elif code_str.startswith('156'):
            type_scores['货币ETF']['main'] += 10
            type_scores['货币ETF']['keywords'].extend(['货币', '现金', '理财'])
    
    # 2. 基于名称的模糊匹配
    fuzzy_patterns = {
        '商品ETF': ['黄金', '白银', '原油', '商品', '贵金属'],
        '债券ETF': ['国债', '债券', '利率', '可转债', '信用债'],
        '货币ETF': ['货币', '现金', '理财', '同业', 'shibor'],
        '跨境ETF': ['美股', '港股', '海外', '纳斯达克', '恒生', '标普'],
        '行业ETF': ['消费', '医药', '科技', '金融', '能源', '军工', '地产'],
        '股票指数ETF': ['指数', 'ETF', '沪深300', '中证500', '上证50', '创业板']
    }
    
    for etf_type, patterns in fuzzy_patterns.items():
        for pattern in patterns:
            if pattern in all_text:
                type_scores[etf_type]['main'] += 3
                type_scores[etf_type]['keywords'].append(pattern)
    
    # 3. 选择最佳匹配结果
    if not type_scores:
        return ('其他ETF', '其他', ['ETF'], 0.5)
    
    # 找到主要类型得分最高的
    best_main_type = max(type_scores.keys(), key=lambda x: type_scores[x]['main'])
    best_main_score = type_scores[best_main_type]['main']
    
    # 找到细分类型得分最高的
    best_sub_type = '其他'
    best_sub_score = 0
    for sub_type, scores in type_scores.items():
        if sub_type != best_main_type and scores['sub'] > best_sub_score:
            best_sub_score = scores['sub']
            best_sub_type = sub_type
    
    # 合并关键词
    all_keywords = list(set(type_scores[best_main_type]['keywords']))
    
    # 计算置信度
    confidence = min(1.0, best_main_score / 10.0)
    if best_sub_score > 0:
        confidence += min(0.3, best_sub_score / 20.0)
    
    return (best_main_type, best_sub_type, all_keywords, confidence)

def enhanced_alternative_matching(short_etf, all_etfs, etf_data_dir, min_history_years=3):
    """
    增强的替代ETF匹配算法
    返回: 替代ETF列表，按匹配度和历史质量排序
    """
    short_code = short_etf['code']
    short_name = short_etf.get('name', '')
    
    # 获取原始ETF类型
    short_main, short_sub, short_keywords, short_confidence = get_etf_type_v2(
        short_code, short_name
    )
    
    print(f"原始ETF {short_code} ({short_name}): {short_main}-{short_sub}, 置信度: {short_confidence:.2f}")
    
    alternatives = []
    
    for etf in all_etfs:
        if etf['code'] == short_code:
            continue  # 跳过自己
        
        etf_name = etf.get('name', '')
        etf_main, etf_sub, etf_keywords, etf_confidence = get_etf_type_v2(
            etf['code'], etf_name
        )
        
        # 计算匹配分数
        match_score = 0.0
        
        # 1. 主要类型匹配 (权重40%)
        if etf_main == short_main:
            match_score += 0.4
            # 如果细分类型也匹配，额外加分
            if etf_sub == short_sub:
                match_score += 0.2
        
        # 2. 关键词匹配 (权重30%)
        keyword_matches = len(set(short_keywords) & set(etf_keywords))
        keyword_ratio = keyword_matches / max(len(set(short_keywords)), 1)
        match_score += 0.3 * keyword_ratio
        
        # 3. 历史数据质量 (权重30%)
        etf_file = os.path.join(etf_data_dir, f"{etf['code']}.csv")
        if os.path.exists(etf_file):
            try:
                df = pd.read_csv(etf_file)
                if len(df) > 0:
                    first_date = df['date'].min()
                    last_date = df['date'].max()
                    start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                    end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                    history_days = (end_dt - start_dt).days
                    
                    # 历史长度评分
                    if history_days >= min_history_years * 365:
                        history_score = min(1.0, history_days / (5 * 365))  # 5年为满分
                        match_score += 0.3 * history_score
                        
                        # 检查数据连续性
                        date_range = pd.date_range(start=first_date, end=last_date)
                        missing_days = len(date_range) - len(df)
                        continuity_score = max(0, 1 - missing_days / len(date_range))
                        match_score += 0.1 * continuity_score
                        
                        alternatives.append({
                            'code': etf['code'],
                            'name': etf_name,
                            'main_type': etf_main,
                            'sub_type': etf_sub,
                            'match_score': match_score,
                            'history_days': history_days,
                            'first_date': first_date,
                            'last_date': last_date,
                            'rows': len(df),
                            'continuity_score': continuity_score,
                            'type_confidence': etf_confidence
                        })
            except Exception as e:
                print(f'Error reading {etf_file}: {e}')
    
    # 按匹配分数排序
    alternatives.sort(key=lambda x: x['match_score'], reverse=True)
    return alternatives

def analyze_coverage_and_gaps():
    """分析ETF数据覆盖率和缺口"""
    etf_dir = 'output/wudim_data/etf_universe'
    universe_file = 'output/wudim_data/universe/universe_etf.json'
    
    # 加载ETF池
    with open(universe_file, 'r', encoding='utf-8') as f:
        universe = json.load(f)
    all_etfs = universe['etfs']
    
    # 统计数据覆盖情况
    coverage_stats = {
        'total_etfs': len(all_etfs),
        'with_data': 0,
        'without_data': 0,
        'short_history': 0,
        'long_history': 0,
        'type_distribution': defaultdict(int)
    }
    
    # 按类型统计
    type_coverage = defaultdict(lambda: {'total': 0, 'with_data': 0, 'long_history': 0})
    
    for etf in all_etfs:
        code = etf['code']
        etf_file = os.path.join(etf_dir, f"{code}.csv")
        
        # 类型统计
        main_type, sub_type, _, _ = get_etf_type_v2(code, etf.get('name', ''))
        type_key = f"{main_type}-{sub_type}"
        type_coverage[type_key]['total'] += 1
        type_coverage[main_type]['total'] += 1
        
        if os.path.exists(etf_file):
            coverage_stats['with_data'] += 1
            type_coverage[type_key]['with_data'] += 1
            type_coverage[main_type]['with_data'] += 1
            
            try:
                df = pd.read_csv(etf_file)
                if len(df) > 0:
                    first_date = df['date'].min()
                    last_date = df['date'].max()
                    start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                    end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                    history_days = (end_dt - start_dt).days
                    
                    if history_days >= 1095:  # 3年
                        coverage_stats['long_history'] += 1
                        type_coverage[type_key]['long_history'] += 1
                        type_coverage[main_type]['long_history'] += 1
                    else:
                        coverage_stats['short_history'] += 1
            except Exception as e:
                print(f'Error reading {etf_file}: {e}')
        else:
            coverage_stats['without_data'] += 1
    
    return coverage_stats, type_coverage

def main():
    """主函数：改进的ETF替代策略"""
    print("=== 改进的ETF类型匹配与替代选择策略 v2.0 ===\n")
    
    # 加载ETF池
    all_etfs = load_etf_pool()
    etf_dict = {etf['code']: etf for etf in all_etfs}
    
    # 分析数据覆盖情况
    coverage_stats, type_coverage = analyze_coverage_and_gaps()
    
    print("=== 数据覆盖率分析 ===")
    print(f"总ETF数量: {coverage_stats['total_etfs']}")
    print(f"有数据ETF: {coverage_stats['with_data']} ({coverage_stats['with_data']/coverage_stats['total_etfs']*100:.1f}%)")
    print(f"无数据ETF: {coverage_stats['without_data']} ({coverage_stats['without_data']/coverage_stats['total_etfs']*100:.1f}%)")
    print(f"历史数据<3年: {coverage_stats['short_history']} ({coverage_stats['short_history']/coverage_stats['with_data']*100:.1f}%)")
    print(f"历史数据>=3年: {coverage_stats['long_history']} ({coverage_stats['long_history']/coverage_stats['with_data']*100:.1f}%)")
    
    print("\n=== 按类型覆盖情况 ===")
    for type_key, stats in sorted(type_coverage.items()):
        if stats['total'] > 0:
            coverage_rate = stats['with_data'] / stats['total'] * 100
            long_history_rate = stats['long_history'] / stats['total'] * 100 if stats['total'] > 0 else 0
            print(f"{type_key}: {stats['with_data']}/{stats['total']} ({coverage_rate:.1f}%), 长历史: {stats['long_history']} ({long_history_rate:.1f}%)")
    
    # 查找需要替代的ETF
    etf_dir = 'output/wudim_data/etf_universe'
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
                    
                    if days_diff < 1095:  # 3年
                        etf_info = etf_dict.get(code, {})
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
    
    print(f"\n=== 需要替代的ETF数量: {len(short_etfs)} ===")
    
    # 为每个时间过短的ETF寻找替代
    replacement_plan = []
    successful_replacements = 0
    
    for i, short_etf in enumerate(short_etfs[:50]):  # 先处理前50个
        print(f"\n[{i+1}/{len(short_etfs)}] 处理ETF: {short_etf['code']} - {short_etf['name']}")
        
        alternatives = enhanced_alternative_matching(short_etf, all_etfs, etf_dir)
        
        if alternatives:
            successful_replacements += 1
            # 选择最佳替代
            best_alternative = alternatives[0]
            replacement_plan.append({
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
            replacement_plan.append({
                'original': short_etf,
                'best_alternative': None,
                'alternatives_count': 0,
                'match_score': 0.0
            })
            print(f"  ✗ 未找到合适替代ETF")
    
    # 保存替换计划
    with open('etf_replacement_plan_v2.json', 'w', encoding='utf-8') as f:
        json.dump(replacement_plan, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"\n=== 替代策略结果 ===")
    print(f"成功替代率: {successful_replacements}/{len(short_etfs)} ({successful_replacements/len(short_etfs)*100:.1f}%)")
    print(f"替换计划已保存到 etf_replacement_plan_v2.json")
    
    # 生成改进建议
    print(f"\n=== 改进建议 ===")
    if successful_replacements < len(short_etfs) * 0.5:
        print("1. 数据覆盖率不足，建议继续下载ETF历史数据")
        print("2. 类型匹配算法需要进一步优化")
        print("3. 考虑使用更灵活的替代策略，如跨类型替代")
    else:
        print("1. 替代策略效果良好，可以覆盖大部分ETF")
        print("2. 建议定期更新ETF数据以提高替代成功率")
        print("3. 可以考虑增加更多替代ETF的选择标准")

if __name__ == '__main__':
    main()