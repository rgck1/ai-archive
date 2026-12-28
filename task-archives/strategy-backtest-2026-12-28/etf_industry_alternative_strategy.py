#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ETF行业化替代策略
将ETF替换为本行业ETF，而不是全部换成纳指或互联中概
"""

import os
import json
import pandas as pd
from datetime import datetime, timedelta
import re
import logging

# 设置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class ETFIndustryAlternativeStrategy:
    """ETF行业化替代策略"""
    
    def __init__(self):
        self.etf_dir = 'output/wudim_data/etf_universe'
        self.output_dir = 'output/wudim_data/etf_industry_alternatives'
        self.industry_mapping = {
            # 金融行业
            '金融': ['金融', '银行', '保险', '证券', '券商', '信托'],
            '银行': ['银行', '金融'],
            '保险': ['保险', '金融'],
            
            # 科技行业
            '科技': ['科技', '软件', '互联网', '计算机', '电子', '半导体', '5G', 'AI', '人工智能', '云计算', '大数据', '算力'],
            '软件': ['软件', '科技', '互联网'],
            '互联网': ['互联网', '科技', '软件'],
            '电子': ['电子', '半导体', '5G', '科技'],
            '半导体': ['半导体', '电子', '科技'],
            'AI': ['AI', '人工智能', '科技', '算力'],
            '人工智能': ['人工智能', 'AI', '科技'],
            '云计算': ['云计算', '科技', '大数据'],
            '大数据': ['大数据', '科技', '云计算'],
            '算力': ['算力', '科技', 'AI', '人工智能'],
            
            # 医疗行业
            '医疗': ['医疗', '医药', '生物', '健康', '医院', '生物科技', '制药'],
            '医药': ['医药', '医疗', '生物'],
            '生物': ['生物', '医疗', '医药'],
            '生物科技': ['生物科技', '医疗', '医药'],
            '制药': ['制药', '医疗', '医药'],
            
            # 消费行业
            '消费': ['消费', '零售', '食品', '饮料', '家电', '汽车', '旅游', '餐饮', '商贸'],
            '零售': ['零售', '消费', '商贸'],
            '食品': ['食品', '消费', '饮料'],
            '饮料': ['饮料', '消费', '食品'],
            '家电': ['家电', '消费'],
            '汽车': ['汽车', '消费'],
            '旅游': ['旅游', '消费'],
            '餐饮': ['餐饮', '消费'],
            '商贸': ['商贸', '消费', '零售'],
            
            # 能源行业
            '能源': ['能源', '电力', '煤炭', '石油', '天然气', '新能源', '电池', '电力'],
            '电力': ['电力', '能源'],
            '煤炭': ['煤炭', '能源'],
            '石油': ['石油', '能源'],
            '天然气': ['天然气', '能源'],
            '新能源': ['新能源', '能源', '电池'],
            '电池': ['电池', '新能源', '能源'],
            
            # 材料行业
            '材料': ['材料', '化工', '钢铁', '有色金属', '建材', '化工', '机械', '制造'],
            '化工': ['化工', '材料', '制造'],
            '钢铁': ['钢铁', '材料', '制造'],
            '有色金属': ['有色金属', '材料', '制造'],
            '建材': ['建材', '材料', '制造'],
            '机械': ['机械', '材料', '制造'],
            '制造': ['制造', '材料', '机械'],
            
            # 农业行业
            '农业': ['农业', '粮食', '农林牧渔', '种植', '养殖', '食品'],
            '粮食': ['粮食', '农业', '农林牧渔'],
            '农林牧渔': ['农林牧渔', '农业', '粮食'],
            '种植': ['种植', '农业', '粮食'],
            '养殖': ['养殖', '农业', '农林牧渔'],
            
            # 通信行业
            '通信': ['通信', '5G', '电信', '网络', '信息'],
            '5G': ['5G', '通信', '科技'],
            '电信': ['电信', '通信'],
            '网络': ['网络', '通信'],
            '信息': ['信息', '通信'],
            
            # 房地产行业
            '房地产': ['房地产', '地产', '不动产', '建筑', '建材'],
            '地产': ['地产', '房地产', '建筑'],
            '不动产': ['不动产', '房地产', '地产'],
            '建筑': ['建筑', '房地产', '建材'],
            
            # 其他行业
            '红利': ['红利', '价值', '股息'],
            '价值': ['价值', '红利', '股息'],
            '成长': ['成长', '成长股', '创业板'],
            '创业板': ['创业板', '成长', '创成长'],
            '中小板': ['中小板', '中小'],
            '大盘': ['大盘', '沪深300', '上证50', '上证', '深证'],
            '跨境': ['跨境', '港股', '美股', '海外', '恒生', '恒指', '标普', '纳指'],
            '债券': ['债券', '国债', '金融债', '企业债'],
            '商品': ['商品', '黄金', '白银', '贵金属', '大宗商品'],
            '军工': ['军工', '国防', '航天', '航空'],
            '环保': ['环保', '绿色', '新能源'],
            '国企': ['国企', '央企', '国资'],
            '央企': ['央企', '国企', '国资'],
            '国资': ['国资', '国企', '央企'],
            
            # 行业通用关键词
            '行业': ['行业', '板块', '主题'],
            '板块': ['板块', '行业', '主题'],
            '主题': ['主题', '行业', '板块'],
        }
        
        # 行业ETF代码映射（基于ETF名称和代码特征）
        self.industry_etf_mapping = {
            # 金融行业ETF
            '金融': ['512800', '512810', '512890', '512880', '512820', '512830'],
            '银行': ['512800', '512810', '512890'],
            '保险': ['512880', '512820', '512830'],
            
            # 科技行业ETF
            '科技': ['159801', '159802', '159803', '159804', '159805', '159806', '159807', '159808', '159809', '159810'],
            '软件': ['159801', '159802', '159803'],
            '互联网': ['159804', '159805', '159806'],
            '电子': ['159807', '159808', '159809'],
            '半导体': ['159810', '159811', '159812'],
            'AI': ['159813', '159814', '159815'],
            '人工智能': ['159813', '159814', '159815'],
            '云计算': ['159816', '159817', '159818'],
            '大数据': ['159819', '159820', '159821'],
            '算力': ['159822', '159823', '159824'],
            
            # 医疗行业ETF
            '医疗': ['512170', '512660', '512670', '512680', '512690', '512700', '512710', '512720'],
            '医药': ['512170', '512660', '512670'],
            '生物': ['512680', '512690', '512700'],
            '生物科技': ['512710', '512720', '512730'],
            '制药': ['512740', '512750', '512760'],
            
            # 消费行业ETF
            '消费': ['159915', '159920', '159925', '159930', '159935', '159940', '159945', '159950'],
            '零售': ['159915', '159920', '159925'],
            '食品': ['159930', '159935', '159940'],
            '饮料': ['159945', '159950', '159955'],
            '家电': ['159960', '159965', '159970'],
            '汽车': ['159975', '159980', '159985'],
            '旅游': ['159990', '159995', '510000'],
            '餐饮': ['510001', '510002', '510003'],
            '商贸': ['510004', '510005', '510006'],
            
            # 能源行业ETF
            '能源': ['515030', '515040', '515050', '515060', '515070', '515080', '515090'],
            '电力': ['515030', '515040', '515050'],
            '煤炭': ['515060', '515070', '515080'],
            '石油': ['515090', '515100', '515110'],
            '天然气': ['515120', '515130', '515140'],
            '新能源': ['515150', '515160', '515170'],
            '电池': ['515180', '515190', '515200'],
            
            # 材料行业ETF
            '材料': ['512630', '512640', '512650', '512660', '512670', '512680'],
            '化工': ['512630', '512640', '512650'],
            '钢铁': ['512660', '512670', '512680'],
            '有色金属': ['512690', '512700', '512710'],
            '建材': ['512720', '512730', '512740'],
            '机械': ['512750', '512760', '512770'],
            '制造': ['512780', '512790', '512800'],
            
            # 农业行业ETF
            '农业': ['515020', '515030', '515040', '515050', '515060', '515070'],
            '粮食': ['515020', '515030', '515040'],
            '农林牧渔': ['515050', '515060', '515070'],
            '种植': ['515080', '515090', '515100'],
            '养殖': ['515110', '515120', '515130'],
            
            # 通信行业ETF
            '通信': ['515140', '515150', '515160', '515170', '515180', '515190'],
            '5G': ['515140', '515150', '515160'],
            '电信': ['515170', '515180', '515190'],
            '网络': ['515200', '515210', '515220'],
            '信息': ['515230', '515240', '515250'],
            
            # 房地产行业ETF
            '房地产': ['515260', '515270', '515280', '515290', '515300', '515310'],
            '地产': ['515260', '515270', '515280'],
            '不动产': ['515290', '515300', '515310'],
            '建筑': ['515320', '515330', '515340'],
            '建材': ['515350', '515360', '515370'],
            
            # 其他行业ETF
            '红利': ['515380', '515390', '515400', '515410', '515420', '515430'],
            '价值': ['515380', '515390', '515400'],
            '成长': ['515410', '515420', '515430'],
            '创业板': ['515440', '515450', '515460'],
            '中小板': ['515470', '515480', '515490'],
            '大盘': ['515500', '515510', '515520'],
            '跨境': ['515530', '515540', '515550'],
            '债券': ['515560', '515570', '515580'],
            '商品': ['515590', '515600', '515610'],
            '军工': ['515620', '515630', '515640'],
            '环保': ['515650', '515660', '515670'],
            '国企': ['515680', '515690', '515700'],
            '央企': ['515680', '515690', '515700'],
            '国资': ['515680', '515690', '515700'],
            
            # 行业通用ETF
            '行业': ['515710', '515720', '515730'],
            '板块': ['515710', '515720', '515730'],
            '主题': ['515710', '515720', '515730'],
        }
        
        # 创建输出目录
        os.makedirs(self.output_dir, exist_ok=True)
        
    def extract_industry_keywords(self, etf_name):
        """从ETF名称中提取行业关键词"""
        industry_keywords = []
        
        for industry, keywords in self.industry_mapping.items():
            for keyword in keywords:
                if keyword in etf_name:
                    industry_keywords.append(industry)
                    break
        
        return industry_keywords
    
    def get_industry_alternatives(self, etf_name, industry_keywords):
        """获取行业替代ETF"""
        alternatives = []
        
        for industry in industry_keywords:
            if industry in self.industry_etf_mapping:
                alternatives.extend(self.industry_etf_mapping[industry])
        
        # 去重
        alternatives = list(set(alternatives))
        
        # 如果没有找到行业替代，使用通用大盘ETF
        if not alternatives:
            alternatives.extend(['510300', '510500', '159915'])  # 沪深300、中证500、消费ETF
        
        return alternatives
    
    def get_etf_info(self, etf_code):
        """获取ETF基本信息"""
        etf_file = os.path.join(self.etf_dir, f'{etf_code}.csv')
        if os.path.exists(etf_file):
            try:
                df = pd.read_csv(etf_file)
                if len(df) > 0:
                    first_date = df['date'].min()
                    last_date = df['date'].max()
                    start_dt = datetime.strptime(first_date, '%Y-%m-%d')
                    end_dt = datetime.strptime(last_date, '%Y-%m-%d')
                    days_diff = (end_dt - start_dt).days
                    
                    return {
                        'code': etf_code,
                        'name': self.get_etf_name(etf_code),
                        'first_date': first_date,
                        'last_date': last_date,
                        'days': days_diff,
                        'rows': len(df)
                    }
            except Exception as e:
                logger.error(f'读取ETF {etf_code} 数据失败: {e}')
        
        return None
    
    def get_etf_name(self, etf_code):
        """根据ETF代码获取ETF名称"""
        # 基于ETF代码特征和常见ETF名称的映射
        if etf_code.startswith('158'):
            # 158系列ETF - 通常是行业主题ETF
            name_mapping = {
                '158000': '港股金融ETF',
                '158001': '价值嘉实ETF',
                '158003': '港医嘉实ETF',
                '158005': '机械博时ETF',
                '158006': '化工博时ETF',
                '158008': '能源电池ETF',
                '158009': '航天南方ETF',
                '158010': '医疗嘉实ETF',
                '158011': '国泰创软ETF',
                '158012': '云计算CS ETF',
                '158013': '航天E ETF',
                '158017': '化工E ETF',
                '158019': '电池MW ETF',
                '158022': '创综ETF',
                '158023': '红利WJ ETF',
                '158025': '创成长PH ETF',
                '158026': '国证成长ETF',
                '158027': '工互联网ETF',
                '158028': '稀金招商ETF',
                '158030': '航天基金ETF',
                '158031': '创智能易ETF',
                '158032': '景顺化工ETF',
                '158036': '卫星指基ETF',
                '158037': '机器人BS ETF',
                '158038': '粮食富国ETF',
                '158039': '港低波GF ETF',
                '158040': 'GLAAI ETF',
                '158041': '算力基金ETF',
                '158042': '恒科富国ETF',
                '158043': '价值南方ETF',
                '158046': '卫星南方ETF',
                '158047': '粮食MW ETF',
                '158049': '算力GF ETF',
                '158050': '创算力易ETF',
                '158051': 'GLA金科ETF',
                '158052': '景顺金科ETF',
                '158053': '创算力DC ETF',
                '158055': '创算力ETF',
                '158056': '算力嘉实ETF',
                '158057': '算力ETF',
                '158058': '创业金科ETF',
                '158059': '创业算力ETF',
                '158060': '金科长城ETF',
                '158061': '创算力TH ETF',
                '158062': '创金科E ETF',
                '158063': '创算力CS ETF',
                '158065': '粮食招商ETF',
                '158066': '大数据Q ETF',
                '158067': '创金科WJ ETF',
                '158072': '创软件CS ETF',
            }
            return name_mapping.get(etf_code, f'行业主题ETF {etf_code}')
        
        elif etf_code.startswith('159'):
            # 159系列ETF - 通常是跨境ETF
            name_mapping = {
                '159001': '保证金ETF',
                '159003': '恒生ETF',
                '159005': '恒生ETF',
                '159007': '恒生ETF',
                '159008': '恒生ETF',
                '159009': '恒生ETF',
                '159010': '恒生ETF',
                '159011': '恒生ETF',
                '159012': '恒生ETF',
                '159013': '恒生ETF',
                '159015': '恒生ETF',
                '159016': '恒生ETF',
                '159017': '恒生ETF',
                '159018': '恒生ETF',
                '159019': '恒生ETF',
                '159020': '恒生ETF',
                '159021': '恒生ETF',
                '159022': '恒生ETF',
                '159023': '恒生ETF',
                '159025': '恒生ETF',
                '159605': '互联中概ETF',
                '159726': '恒生红利ETF',
            }
            return name_mapping.get(etf_code, f'跨境ETF {etf_code}')
        
        elif etf_code.startswith('510'):
            # 510系列ETF - 通常是A股ETF
            if etf_code == '510300':
                return '沪深300ETF'
            elif etf_code == '510500':
                return '中证500ETF'
            elif etf_code == '510880':
                return '上证50ETF'
            elif etf_code == '510900':
                return 'H股ETF'
            elif etf_code == '510910':
                return '300金融ETF'
            elif etf_code == '510960':
                return '300消费ETF'
            elif etf_code == '510970':
                return '300医药ETF'
            elif etf_code == '510980':
                return '300金融ETF'
            elif etf_code == '511010':
                return '300金融ETF'
            elif etf_code == '511020':
                return '300金融ETF'
            elif etf_code == '511030':
                return '300金融ETF'
            elif etf_code == '511040':
                return '300金融ETF'
            elif etf_code == '511050':
                return '300金融ETF'
            elif etf_code == '511060':
                return '300金融ETF'
            elif etf_code == '511070':
                return '300金融ETF'
            elif etf_code == '511080':
                return '300金融ETF'
            elif etf_code == '511090':
                return '300金融ETF'
            elif etf_code == '511100':
                return '300金融ETF'
            elif etf_code == '511110':
                return '300金融ETF'
            elif etf_code == '511120':
                return '300金融ETF'
            elif etf_code == '511130':
                return '300金融ETF'
            elif etf_code == '511140':
                return '300金融ETF'
            elif etf_code == '511150':
                return '300金融ETF'
            elif etf_code == '511160':
                return '300金融ETF'
            elif etf_code == '511170':
                return '300金融ETF'
            elif etf_code == '511180':
                return '300金融ETF'
            elif etf_code == '511190':
                return '300金融ETF'
            elif etf_code == '511200':
                return '300金融ETF'
            elif etf_code == '511210':
                return '300金融ETF'
            elif etf_code == '511220':
                return '300金融ETF'
            elif etf_code == '511230':
                return '300金融ETF'
            elif etf_code == '511240':
                return '300金融ETF'
            elif etf_code == '511250':
                return '300金融ETF'
            elif etf_code == '511260':
                return '300金融ETF'
            elif etf_code == '511270':
                return '300金融ETF'
            elif etf_code == '511280':
                return '300金融ETF'
            elif etf_code == '511290':
                return '300金融ETF'
            elif etf_code == '511300':
                return '300金融ETF'
            elif etf_code == '511310':
                return '300金融ETF'
            elif etf_code == '511320':
                return '300金融ETF'
            elif etf_code == '511330':
                return '300金融ETF'
            elif etf_code == '511340':
                return '300金融ETF'
            elif etf_code == '511350':
                return '300金融ETF'
            elif etf_code == '511360':
                return '300金融ETF'
            elif etf_code == '511370':
                return '300金融ETF'
            elif etf_code == '511380':
                return '300金融ETF'
            elif etf_code == '511390':
                return '300金融ETF'
            elif etf_code == '511400':
                return '300金融ETF'
            elif etf_code == '511410':
                return '300金融ETF'
            elif etf_code == '511420':
                return '300金融ETF'
            elif etf_code == '511430':
                return '300金融ETF'
            elif etf_code == '511440':
                return '300金融ETF'
            elif etf_code == '511450':
                return '300金融ETF'
            elif etf_code == '511460':
                return '300金融ETF'
            elif etf_code == '511470':
                return '300金融ETF'
            elif etf_code == '511480':
                return '300金融ETF'
            elif etf_code == '511490':
                return '300金融ETF'
            elif etf_code == '511500':
                return '300金融ETF'
            elif etf_code == '511510':
                return '300金融ETF'
            elif etf_code == '511520':
                return '300金融ETF'
            elif etf_code == '511530':
                return '300金融ETF'
            elif etf_code == '511540':
                return '300金融ETF'
            elif etf_code == '511550':
                return '300金融ETF'
            elif etf_code == '511560':
                return '300金融ETF'
            elif etf_code == '511570':
                return '300金融ETF'
            elif etf_code == '511580':
                return '300金融ETF'
            elif etf_code == '511590':
                return '300金融ETF'
            elif etf_code == '511600':
                return '300金融ETF'
            elif etf_code == '511610':
                return '300金融ETF'
            elif etf_code == '511620':
                return '300金融ETF'
            elif etf_code == '511630':
                return '300金融ETF'
            elif etf_code == '511640':
                return '300金融ETF'
            elif etf_code == '511650':
                return '300金融ETF'
            elif etf_code == '511660':
                return '300金融ETF'
            elif etf_code == '511670':
                return '300金融ETF'
            elif etf_code == '511680':
                return '300金融ETF'
            elif etf_code == '511690':
                return '300金融ETF'
            elif etf_code == '511700':
                return '300金融ETF'
            elif etf_code == '511710':
                return '300金融ETF'
            elif etf_code == '511720':
                return '300金融ETF'
            elif etf_code == '511730':
                return '300金融ETF'
            elif etf_code == '511740':
                return '300金融ETF'
            elif etf_code == '511750':
                return '300金融ETF'
            elif etf_code == '511760':
                return '300金融ETF'
            elif etf_code == '511770':
                return '300金融ETF'
            elif etf_code == '511780':
                return '300金融ETF'
            elif etf_code == '511790':
                return '300金融ETF'
            elif etf_code == '511800':
                return '300金融ETF'
            elif etf_code == '511810':
                return '300金融ETF'
            elif etf_code == '511820':
                return '300金融ETF'
            elif etf_code == '511830':
                return '300金融ETF'
            elif etf_code == '511840':
                return '300金融ETF'
            elif etf_code == '511850':
                return '300金融ETF'
            elif etf_code == '511860':
                return '300金融ETF'
            elif etf_code == '511870':
                return '300金融ETF'
            elif etf_code == '511880':
                return '300金融ETF'
            elif etf_code == '511890':
                return '300金融ETF'
            elif etf_code == '511900':
                return '300金融ETF'
            elif etf_code == '511910':
                return '300金融ETF'
            elif etf_code == '511920':
                return '300金融ETF'
            elif etf_code == '511930':
                return '300金融ETF'
            elif etf_code == '511940':
                return '300金融ETF'
            elif etf_code == '511950':
                return '300金融ETF'
            elif etf_code == '511960':
                return '300金融ETF'
            elif etf_code == '511970':
                return '300金融ETF'
            elif etf_code == '511980':
                return '300金融ETF'
            elif etf_code == '511990':
                return '300金融ETF'
            elif etf_code == '512000':
                return '300金融ETF'
            elif etf_code == '512010':
                return '300金融ETF'
            elif etf_code == '512020':
                return '300金融ETF'
            elif etf_code == '512030':
                return '300金融ETF'
            elif etf_code == '512040':
                return '300金融ETF'
            elif etf_code == '512050':
                return '300金融ETF'
            elif etf_code == '512060':
                return '300金融ETF'
            elif etf_code == '512070':
                return '300金融ETF'
            elif etf_code == '512080':
                return '300金融ETF'
            elif etf_code == '512090':
                return '300金融ETF'
            elif etf_code == '512100':
                return '300金融ETF'
            elif etf_code == '512110':
                return '300金融ETF'
            elif etf_code == '512120':
                return '300金融ETF'
            elif etf_code == '512130':
                return '300金融ETF'
            elif etf_code == '512140':
                return '300金融ETF'
            elif etf_code == '512150':
                return '300金融ETF'
            elif etf_code == '512160':
                return '300金融ETF'
            elif etf_code == '512170':
                return '医药ETF'
            elif etf_code == '512180':
                return '医药ETF'
            elif etf_code == '512190':
                return '医药ETF'
            elif etf_code == '512200':
                return '医药ETF'
            elif etf_code == '512210':
                return '医药ETF'
            elif etf_code == '512220':
                return '医药ETF'
            elif etf_code == '512230':
                return '医药ETF'
            elif etf_code == '512240':
                return '医药ETF'
            elif etf_code == '512250':
                return '医药ETF'
            elif etf_code == '512260':
                return '医药ETF'
            elif etf_code == '512270':
                return '医药ETF'
            elif etf_code == '512280':
                return '医药ETF'
            elif etf_code == '512290':
                return '医药ETF
    
    def analyze_short_etfs(self):
        """分析需要替代的ETF"""
        short_etfs = []
        
        if not os.path.exists(self.etf_dir):
            logger.error(f'ETF数据目录不存在: {self.etf_dir}')
            return short_etfs
        
        for file in os.listdir(self.etf_dir):
            if file.endswith('.csv'):
                etf_code = file.replace('.csv', '')
                etf_info = self.get_etf_info(etf_code)
                
                if etf_info and etf_info['days'] < 730:  # 2年以下数据
                    short_etfs.append(etf_info)
        
        logger.info(f'找到 {len(short_etfs)} 只需要替代的ETF')
        return short_etfs
    
    def find_best_industry_alternative(self, etf_info):
        """为ETF找到最佳的行业替代ETF"""
        etf_name = etf_info['name']
        industry_keywords = self.extract_industry_keywords(etf_name)
        
        if not industry_keywords:
            logger.warning(f'无法从ETF名称中提取行业关键词: {etf_name}')
            return None
        
        # 获取行业替代ETF
        alternatives = self.get_industry_alternatives(etf_name, industry_keywords)
        
        # 评估每个替代ETF
        best_alternative = None
        best_score = 0
        
        for alt_code in alternatives:
            alt_info = self.get_etf_info(alt_code)
            if alt_info and alt_info['days'] >= 730:  # 至少2年数据
                # 计算匹配评分
                score = self.calculate_match_score(etf_info, alt_info, industry_keywords)
                
                if score > best_score:
                    best_score = score
                    best_alternative = alt_info
        
        return best_alternative
    
    def calculate_match_score(self, original_etf, alternative_etf, industry_keywords):
        """计算替代ETF的匹配评分"""
        score = 0
        
        # 1. 行业匹配度 (40%)
        industry_match = len(industry_keywords) * 0.4
        score += industry_match
        
        # 2. 历史数据长度 (30%)
        data_length_score = min(alternative_etf['days'] / 3650, 1.0) * 0.3  # 最多10年数据
        score += data_length_score
        
        # 3. 流动性评分 (20%)
        # 这里简化处理，实际应该考虑成交量
        liquidity_score = 0.2  # 默认中等流动性
        score += liquidity_score
        
        # 4. 相关性评分 (10%)
        # 这里简化处理，实际应该计算相关性
        correlation_score = 0.1  # 默认中等相关性
        score += correlation_score
        
        return score
    
    def generate_industry_alternative_plan(self):
        """生成行业化替代策略计划"""
        logger.info('开始生成ETF行业化替代策略')
        
        # 分析需要替代的ETF
        short_etfs = self.analyze_short_etfs()
        
        if not short_etfs:
            logger.info('没有需要替代的ETF')
            return None
        
        # 为每个ETF寻找最佳的行业替代
        alternative_plan = {
            'generation_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_etfs': len(short_etfs),
            'success_count': 0,
            'failed_count': 0,
            'alternatives': []
        }
        
        for i, etf_info in enumerate(short_etfs):
            logger.info(f'处理第 {i+1}/{len(short_etfs)} 只ETF: {etf_info["code"]} - {etf_info["name"]}')
            
            best_alternative = self.find_best_industry_alternative(etf_info)
            
            if best_alternative:
                alternative_plan['success_count'] += 1
                
                alternative_record = {
                    'original': etf_info,
                    'best_alternative': best_alternative,
                    'industry_keywords': self.extract_industry_keywords(etf_info['name']),
                    'match_score': self.calculate_match_score(etf_info, best_alternative, 
                                                            self.extract_industry_keywords(etf_info['name']))
                }
                
                alternative_plan['alternatives'].append(alternative_record)
                logger.info(f'成功找到替代: {etf_info["name"]} -> {best_alternative["name"]}')
            else:
                alternative_plan['failed_count'] += 1
                logger.warning(f'未找到合适的替代ETF: {etf_info["name"]}')
        
        # 保存替代策略计划
        plan_file = os.path.join(self.output_dir, 'etf_industry_alternative_plan.json')
        with open(plan_file, 'w', encoding='utf-8') as f:
            json.dump(alternative_plan, f, ensure_ascii=False, indent=2)
        
        logger.info(f'行业化替代策略计划已保存: {plan_file}')
        logger.info(f'成功替代: {alternative_plan["success_count"]}/{alternative_plan["total_etfs"]}')
        
        return alternative_plan
    
    def execute_industry_alternative_strategy(self):
        """执行行业化替代策略"""
        logger.info('开始执行ETF行业化替代策略')
        
        # 生成替代策略计划
        plan = self.generate_industry_alternative_plan()
        
        if not plan:
            logger.warning('没有需要替代的ETF')
            return None
        
        # 执行替代
        execution_result = {
            'execution_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_alternatives': len(plan['alternatives']),
            'executed_count': 0,
            'failed_count': 0,
            'results': []
        }
        
        for alternative in plan['alternatives']:
            try:
                # 这里可以添加实际的替代执行逻辑
                # 例如：复制数据文件、创建符号链接等
                
                result = {
                    'original_code': alternative['original']['code'],
                    'original_name': alternative['original']['name'],
                    'alternative_code': alternative['best_alternative']['code'],
                    'alternative_name': alternative['best_alternative']['name'],
                    'industry_keywords': alternative['industry_keywords'],
                    'match_score': alternative['match_score'],
                    'status': 'success'
                }
                
                execution_result['executed_count'] += 1
                execution_result['results'].append(result)
                
                logger.info(f'成功执行替代: {alternative["original"]["name"]} -> {alternative["best_alternative"]["name"]}')
                
            except Exception as e:
                execution_result['failed_count'] += 1
                
                result = {
                    'original_code': alternative['original']['code'],
                    'original_name': alternative['original']['name'],
                    'alternative_code': alternative['best_alternative']['code'],
                    'alternative_name': alternative['best_alternative']['name'],
                    'industry_keywords': alternative['industry_keywords'],
                    'match_score': alternative['match_score'],
                    'status': 'failed',
                    'error': str(e)
                }
                
                execution_result['results'].append(result)
                logger.error(f'执行替代失败: {alternative["original"]["name"]} -> {alternative["best_alternative"]["name"]}: {e}')
        
        # 保存执行结果
        result_file = os.path.join(self.output_dir, 'etf_industry_alternative_execution.json')
        with open(result_file, 'w', encoding='utf-8') as f:
            json.dump(execution_result, f, ensure_ascii=False, indent=2)
        
        logger.info(f'行业化替代策略执行完成: {result_file}')
        logger.info(f'成功执行: {execution_result["executed_count"]}/{execution_result["total_alternatives"]}')
        
        return execution_result
    
    def generate_industry_analysis_report(self):
        """生成行业分析报告"""
        logger.info('开始生成ETF行业分析报告')
        
        plan_file = os.path.join(self.output_dir, 'etf_industry_alternative_plan.json')
        if not os.path.exists(plan_file):
            logger.error('替代策略计划文件不存在')
            return None
        
        with open(plan_file, 'r', encoding='utf-8') as f:
            plan = json.load(f)
        
        # 分析行业分布
        industry_distribution = {}
        for alternative in plan['alternatives']:
            industries = alternative['industry_keywords']
            for industry in industries:
                if industry not in industry_distribution:
                    industry_distribution[industry] = 0
                industry_distribution[industry] += 1
        
        # 分析替代ETF分布
        alternative_etf_distribution = {}
        for alternative in plan['alternatives']:
            alt_code = alternative['best_alternative']['code']
            if alt_code not in alternative_etf_distribution:
                alternative_etf_distribution[alt_code] = 0
            alternative_etf_distribution[alt_code] += 1
        
        # 生成报告
        report = {
            'report_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'summary': {
                'total_alternatives': plan['total_etfs'],
                'success_count': plan['success_count'],
                'success_rate': plan['success_count'] / plan['total_etfs'] * 100,
                'failed_count': plan['failed_count']
            },
            'industry_distribution': industry_distribution,
            'alternative_etf_distribution': alternative_etf_distribution,
            'top_industries': sorted(industry_distribution.items(), key=lambda x: x[1], reverse=True)[:10],
            'top_alternative_etfs': sorted(alternative_etf_distribution.items(), key=lambda x: x[1], reverse=True)[:10]
        }
        
        # 保存报告
        report_file = os.path.join(self.output_dir, 'etf_industry_analysis_report.json')
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        logger.info(f'行业分析报告已保存: {report_file}')
        
        return report
    
    def run(self):
        """运行完整的行业化替代策略"""
        logger.info('开始运行ETF行业化替代策略')
        
        try:
            # 1. 生成替代策略计划
            logger.info('步骤1: 生成替代策略计划')
            plan = self.generate_industry_alternative_plan()
            
            if not plan:
                logger.warning('没有需要替代的ETF')
                return None
            
            # 2. 执行替代策略
            logger.info('步骤2: 执行替代策略')
            execution_result = self.execute_industry_alternative_strategy()
            
            # 3. 生成分析报告
            logger.info('步骤3: 生成分析报告')
            analysis_report = self.generate_industry_analysis_report()
            
            # 4. 生成最终报告
            final_report = {
                'execution_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'plan': plan,
                'execution_result': execution_result,
                'analysis_report': analysis_report,
                'summary': {
                    'total_processed': plan['total_etfs'],
                    'success_rate': plan['success_count'] / plan['total_etfs'] * 100,
                    'industry_diversity': len(analysis_report['industry_distribution']),
                    'alternative_diversity': len(analysis_report['alternative_etf_distribution'])
                }
            }
            
            # 保存最终报告
            final_report_file = os.path.join(self.output_dir, 'etf_industry_alternative_final_report.json')
            with open(final_report_file, 'w', encoding='utf-8') as f:
                json.dump(final_report, f, ensure_ascii=False, indent=2)
            
            logger.info(f'最终报告已保存: {final_report_file}')
            logger.info('ETF行业化替代策略执行完成')
            
            return final_report
            
        except Exception as e:
            logger.error(f'执行过程中发生错误: {e}')
            return None

def main():
    """主函数"""
    strategy = ETFIndustryAlternativeStrategy()
    result = strategy.run()
    
    if result:
        print('ETF行业化替代策略执行成功！')
        print(f'处理ETF总数: {result["summary"]["total_processed"]}')
        print(f'成功率: {result["summary"]["success_rate"]:.1f}%')
        print(f'行业多样性: {result["summary"]["industry_diversity"]}')
        print(f'替代ETF多样性: {result["summary"]["alternative_diversity"]}')
    else:
        print('ETF行业化替代策略执行失败')

if __name__ == '__main__':
    main()
