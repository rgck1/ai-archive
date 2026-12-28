"""
ETF类型映射与替代选择策略
根据ETF代码前缀和名称判断ETF类型，为时间过短的ETF选择同类型替代ETF
"""

import json
import pandas as pd
import os
from datetime import datetime

def load_etf_pool():
    """加载ETF标的池"""
    with open('output/wudim_data/universe/universe_etf.json', 'r', encoding='utf-8') as f:
        universe = json.load(f)
    return universe['etfs']

def get_etf_type_by_code(code, name):
    """
    根据ETF代码和名称判断ETF类型
    返回: (主要类型, 细分类型, 关键词)
    """
    code_str = str(code)
    name_str = str(name).lower() if name else ''
    
    # 基于代码前缀的主要分类
    if code_str.startswith('51'):
        # 上交所ETF
        if code_str.startswith('510'):
            # 传统指数ETF
            if '50' in code_str:
                return ('股票指数ETF', '大盘指数', ['50', '上证50', '沪深300'])
            elif '300' in code_str:
                return ('股票指数ETF', '大盘指数', ['300', '沪深300', '中证300'])
            elif '500' in code_str:
                return ('股票指数ETF', '中盘指数', ['500', '中证500', '中盘'])
            elif '180' in code_str:
                return ('股票指数ETF', '大盘指数', ['180', '上证180', '中证180'])
            else:
                return ('股票指数ETF', '其他指数', ['指数', 'ETF'])
        elif code_str.startswith('511'):
            # 债券ETF
            return ('债券ETF', '利率债', ['国债', '债券', '利率'])
        elif code_str.startswith('512'):
            # 行业/主题ETF
            return ('行业ETF', '行业主题', ['消费', '科技', '医药', '金融', '能源'])
        elif code_str.startswith('513'):
            # 海外ETF
            return ('跨境ETF', '海外市场', ['美股', '港股', '海外', '纳斯达克', '恒生'])
        elif code_str.startswith('518'):
            # 商品ETF
            return ('商品ETF', '贵金属', ['黄金', '白银', '商品', '贵金属'])
        else:
            return ('股票指数ETF', '其他', ['指数', 'ETF'])
    
    elif code_str.startswith('15') or code_str.startswith('16'):
        # 深交所ETF
        if code_str.startswith('159'):
            # 深交所ETF
            if '300' in code_str:
                return ('股票指数ETF', '大盘指数', ['300', '沪深300', '深证300'])
            elif '500' in code_str:
                return ('股票指数ETF', '中盘指数', ['500', '中证500'])
            elif '100' in code_str:
                return ('股票指数ETF', '大盘指数', ['100', '深证100', '中证100'])
            elif '90' in code_str:
                return ('股票指数ETF', '大盘指数', ['90', '上证90'])
            else:
                # 根据名称判断
                if any(x in name_str for x in ['消费', '食品', '农业']):
                    return ('行业ETF', '消费', ['消费', '食品', '农业'])
                elif any(x in name_str for x in ['医药', '医疗', '生物']):
                    return ('行业ETF', '医药', ['医药', '医疗', '生物'])
                elif any(x in name_str for x in ['科技', '电子', '信息']):
                    return ('行业ETF', '科技', ['科技', '电子', '信息'])
                elif any(x in name_str for x in ['金融', '银行', '证券']):
                    return ('行业ETF', '金融', ['金融', '银行', '证券'])
                elif any(x in name_str for x in ['能源', '煤炭', '电力']):
                    return ('行业ETF', '能源', ['能源', '煤炭', '电力'])
                else:
                    return ('股票指数ETF', '其他指数', ['指数', 'ETF'])
        elif code_str.startswith('158'):
            # 深交所ETF
            if any(x in name_str for x in ['港股', '香港']):
                return ('跨境ETF', '港股', ['港股', '香港'])
            elif any(x in name_str for x in ['医药', '医疗']):
                return ('行业ETF', '医药', ['医药', '医疗'])
            elif any(x in name_str for x in ['消费', '食品']):
                return ('行业ETF', '消费', ['消费', '食品'])
            elif any(x in name_str for x in ['金融', '银行']):
                return ('行业ETF', '金融', ['金融', '银行'])
            else:
                return ('跨境ETF', '其他', ['跨境', '海外'])
        else:
            return ('深交所ETF', '其他', ['指数', 'ETF'])
    
    else:
        # 其他ETF
        return ('其他ETF', '其他', ['ETF'])

def find_alternative_etfs(short_etf, all_etfs, min_history_years=3):
    """
    为时间过短的ETF寻找同类型替代ETF
    返回: 替代ETF列表，按历史长度排序
    """
    short_type, short_subtype, short_keywords = get_etf_type_by_code(short_etf['code'], short_etf['name'])
    
    alternatives = []
    for etf in all_etfs:
        if etf['code'] == short_etf['code']:
            continue  # 跳过自己
        
        etf_type, etf_subtype, etf_keywords = get_etf_type_by_code(etf['code'], etf['name'])
        
        # 检查类型匹配度
        type_match = 0
        if etf_type == short_type:
            type_match += 3
        if etf_subtype == short_subtype:
            type_match += 2
        if any(kw in etf_keywords for kw in short_keywords):
            type_match += 1
        
        if type_match >= 3:  # 类型匹配度达到要求
            # 检查历史长度
            etf_file = f"output/wudim_data/etf_universe/{etf['code']}.csv"
            if os.path.exists(etf_file):
                try:
                    df = pd.read_csv(etf_file)
                    if len(df) > 0:
                        first_date = df['date'].min()
                        last_date = df['date'].max()
                        start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                        end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                        days_diff = (end_dt - start_dt).days
                        
                        if days_diff >= min_history_years * 365:  # 至少3年历史
                            alternatives.append({
                                'code': etf['code'],
                                'name': etf['name'],
                                'type_match': type_match,
                                'history_days': days_diff,
                                'first_date': first_date,
                                'last_date': last_date,
                                'rows': len(df)
                            })
                except Exception as e:
                    print(f'Error reading {etf_file}: {e}')
    
    # 按历史长度排序
    alternatives.sort(key=lambda x: x['history_days'], reverse=True)
    return alternatives

def main():
    """主函数：分析时间过短ETF并找到替代方案"""
    # 加载ETF池
    all_etfs = load_etf_pool()
    etf_dict = {etf['code']: etf for etf in all_etfs}
    
    # 查找时间过短的ETF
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
    
    print(f'时间跨度小于3年的ETF数量: {len(short_etfs)}')
    
    # 为每个时间过短的ETF寻找替代
    replacement_plan = []
    for short_etf in short_etfs[:20]:  # 先处理前20个作为示例
        alternatives = find_alternative_etfs(short_etf, all_etfs)
        
        replacement_plan.append({
            'original': short_etf,
            'alternatives': alternatives[:5] if alternatives else []  # 取前5个替代
        })
        
        print(f'\\n原始ETF: {short_etf["code"]} - {short_etf["name"]} ({short_etf["days"]}天)')
        print(f'类型: {get_etf_type_by_code(short_etf["code"], short_etf["name"])}')
        
        if alternatives:
            print(f'替代ETF (按历史长度排序):')
            for alt in alternatives[:3]:
                print(f'  {alt["code"]} - {alt["name"]} ({alt["history_days"]}天, {alt["type_match"]}分)')
        else:
            print('无合适替代ETF')
    
    # 保存替换计划
    with open('etf_replacement_plan.json', 'w', encoding='utf-8') as f:
        json.dump(replacement_plan, f, ensure_ascii=False, indent=2, default=str)
    
    print(f'\\n替换计划已保存到 etf_replacement_plan.json')
    print(f'共分析了 {len(replacement_plan)} 个需要替换的ETF')

if __name__ == '__main__':
    main()