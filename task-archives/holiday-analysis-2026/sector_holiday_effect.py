"""
A股板块节日效应分析
分析春节、国庆等主要节假日前后不同板块的市场表现
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
import json
from typing import Dict, List, Tuple

# 节日定义（农历春节按公历日期近似）
HOLIDAYS = {
    "春节": {
        "dates": ["2021-02-12", "2022-02-01", "2023-01-22", "2024-02-10", "2025-01-29", "2026-02-17"],
        "name": "春节",
        "pre_days": 5,
        "during_days": 3,
        "post_days": 5
    },
    "国庆": {
        "dates": ["2021-10-01", "2022-10-01", "2023-10-01", "2024-10-01", "2025-10-01", "2026-10-01"],
        "name": "国庆",
        "pre_days": 5,
        "during_days": 7,
        "post_days": 5
    }
}

# 板块分类（基于实际数据）
SECTOR_GROUPS = {
    "主板": {
        "prefix": ["60", "00"],
        "description": "沪市主板、深市主板"
    },
    "创业板": {
        "prefix": ["30"],
        "description": "创业板（暂无数据）"
    },
    "科创板": {
        "prefix": ["68"],
        "description": "科创板（暂无数据）"
    },
    "北交所": {
        "prefix": ["43", "83", "87", "88"],
        "description": "北交所（暂无数据）"
    }
}

class HolidayEffectAnalyzer:
    def __init__(self, data_dir: str = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data"):
        self.data_dir = Path(data_dir)
        self.results = {}
        
    def load_stock_data(self) -> Dict[str, pd.DataFrame]:
        """加载股票数据"""
        stock_dir = self.data_dir / "mainboard_stocks"
        data = {}
        
        for file in stock_dir.glob("*_daily.csv"):
            code = file.stem.split("_")[0]
            try:
                df = pd.read_csv(file, encoding="utf-8-sig")
                df["date"] = pd.to_datetime(df["date"])
                df = df.set_index("date").sort_index()
                # 基础指标
                df["return"] = df["close"].pct_change()
                df["volume_ma5"] = df["volume"].rolling(5).mean()
                df["volatility"] = df["return"].rolling(20).std() * np.sqrt(252)
                data[code] = df
            except Exception as e:
                print(f"加载 {code} 失败: {e}")
                
        return data
    
    def load_etf_data(self) -> Dict[str, pd.DataFrame]:
        """加载ETF数据"""
        etf_dir = self.data_dir / "etf_universe"
        data = {}
        
        for file in etf_dir.glob("*.csv"):
            code = file.stem
            try:
                df = pd.read_csv(file, encoding="utf-8-sig")
                if "date" not in df.columns:
                    print(f"跳过 {code}: 缺少date列")
                    continue
                    
                df["date"] = pd.to_datetime(df["date"])
                df = df.set_index("date").sort_index()
                # 基础指标
                df["return"] = df["close"].pct_change()
                df["volume_ma5"] = df["volume"].rolling(5).mean()
                df["volatility"] = df["return"].rolling(20).std() * np.sqrt(252)
                data[code] = df
            except Exception as e:
                print(f"加载 {code} 失败: {e}")
                
        return data
    
    def get_sector_stocks(self, stocks_data: Dict[str, pd.DataFrame], sector: str) -> List[str]:
        """获取指定板块的股票代码"""
        if sector == "全部":
            return list(stocks_data.keys())
        
        sector_info = SECTOR_GROUPS.get(sector, {})
        codes = []
        for code in stocks_data.keys():
            if any(code.startswith(prefix) for prefix in sector_info.get("prefix", [])):
                codes.append(code)
        return codes
    
    def calculate_holiday_period(self, holiday_date: str, pre_days: int, during_days: int, post_days: int) -> Tuple[str, str, str, str]:
        """计算节日前后时间段"""
        hd = pd.to_datetime(holiday_date)
        pre_start = (hd - timedelta(days=pre_days)).strftime("%Y-%m-%d")
        pre_end = (hd - timedelta(days=1)).strftime("%Y-%m-%d")
        
        during_start = hd.strftime("%Y-%m-%d")
        during_end = (hd + timedelta(days=during_days - 1)).strftime("%Y-%m-%d")
        
        post_start = (hd + timedelta(days=1)).strftime("%Y-%m-%d")
        post_end = (hd + timedelta(days=post_days)).strftime("%Y-%m-%d")
        
        return pre_start, pre_end, during_start, during_end, post_start, post_end
    
    def analyze_sector_performance(self, data: Dict[str, pd.DataFrame], codes: List[str], 
                                start_date: str, end_date: str) -> Dict:
        """分析指定板块在时间段内的表现"""
        if not codes:
            return {}
        
        returns = []
        volumes = []
        volatilities = []
        valid_days = 0
        
        for code in codes:
            if code not in data:
                continue
                
            df = data[code]
            mask = (df.index >= start_date) & (df.index <= end_date)
            period_data = df[mask]
            
            if len(period_data) < 3:  # 至少3个交易日
                continue
                
            # 计算区间收益率
            total_return = (period_data["close"].iloc[-1] / period_data["close"].iloc[0]) - 1
            returns.append(total_return)
            
            # 平均成交量
            avg_volume = period_data["volume"].mean()
            volumes.append(avg_volume)
            
            # 平均波动率
            avg_volatility = period_data["volatility"].mean()
            volatilities.append(avg_volatility)
            
            valid_days += 1
        
        if not returns:
            return {}
            
        return {
            "avg_return": np.mean(returns),
            "median_return": np.median(returns),
            "positive_ratio": np.mean([r > 0 for r in returns]),
            "avg_volume": np.mean(volumes) if volumes else 0,
            "avg_volatility": np.mean(volatilities) if volatilities else 0,
            "sample_size": valid_days,
            "all_returns": returns,
            "all_volumes": volumes,
            "all_volatilities": volatilities
        }
    
    def analyze_holiday_effect(self, stocks_data: Dict[str, pd.DataFrame], 
                             etf_data: Dict[str, pd.DataFrame]) -> Dict:
        """分析节日效应"""
        results = {}
        
        for holiday_name, holiday_info in HOLIDAYS.items():
            holiday_results = {}
            
            for holiday_date in holiday_info["dates"]:
                print(f"分析 {holiday_name} ({holiday_date})...")
                
                # 计算时间段
                pre_start, pre_end, during_start, during_end, post_start, post_end = \
                    self.calculate_holiday_period(holiday_date, 
                                                 holiday_info["pre_days"], 
                                                 holiday_info["during_days"], 
                                                 holiday_info["post_days"])
                
                period_results = {}
                
                # 分析各板块
                for sector in SECTOR_GROUPS.keys():
                    codes = self.get_sector_stocks(stocks_data, sector)
                    
                    period_results[f"{sector}_pre"] = self.analyze_sector_performance(
                        stocks_data, codes, pre_start, pre_end)
                    period_results[f"{sector}_during"] = self.analyze_sector_performance(
                        stocks_data, codes, during_start, during_end)
                    period_results[f"{sector}_post"] = self.analyze_sector_performance(
                        stocks_data, codes, post_start, post_end)
                
                # 分析ETF
                etf_codes = list(etf_data.keys())
                period_results["ETF_pre"] = self.analyze_sector_performance(
                    etf_data, etf_codes, pre_start, pre_end)
                period_results["ETF_during"] = self.analyze_sector_performance(
                    etf_data, etf_codes, during_start, during_end)
                period_results["ETF_post"] = self.analyze_sector_performance(
                    etf_data, etf_codes, post_start, post_end)
                
                holiday_results[holiday_date] = period_results
            
            results[holiday_name] = holiday_results
        
        return results
    
    def summarize_holiday_patterns(self, results: Dict) -> Dict:
        """总结节日模式"""
        summary = {}
        
        for holiday_name, holiday_data in results.items():
            holiday_summary = {}
            
            for period in ["pre", "during", "post"]:
                period_summary = {}
                
                # 板块汇总
                for sector in SECTOR_GROUPS.keys():
                    key = f"{sector}_{period}"
                    if key in holiday_data:
                        data = holiday_data[key]
                        if data and data.get("sample_size", 0) > 0:
                            period_summary[sector] = {
                                "avg_return": data["avg_return"],
                                "median_return": data["median_return"],
                                "positive_ratio": data["positive_ratio"],
                                "sample_size": data["sample_size"]
                            }
                
                # ETF汇总
                key = f"ETF_{period}"
                if key in holiday_data:
                    data = holiday_data[key]
                    if data and data.get("sample_size", 0) > 0:
                        period_summary["ETF"] = {
                            "avg_return": data["avg_return"],
                            "median_return": data["median_return"],
                            "positive_ratio": data["positive_ratio"],
                            "sample_size": data["sample_size"]
                        }
                
                holiday_summary[period] = period_summary
            
            summary[holiday_name] = holiday_summary
        
        return summary
    
    def generate_visualizations(self, results: Dict, output_dir: str):
        """生成数据表格和简单可视化（使用文本格式）"""
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        # 1. 生成详细的节日表现表格
        with open(output_path / "holiday_performance_table.txt", "w", encoding="utf-8") as f:
            f.write("A股板块节日效应详细分析报告\n")
            f.write("=" * 80 + "\n\n")
            
            periods = ['pre', 'during', 'post']
            period_names = ['节前5日', '节中3日', '节后5日']
            
            for holiday_name, holiday_data in results.items():
                f.write(f"{holiday_name}分析\n")
                f.write("-" * 60 + "\n")
                
                # 生成表格头
                header = f"{'板块':<8}"
                for period_name in period_names:
                    header += f"{period_name:<12}"
                f.write(header + "\n")
                
                # 生成表格内容
                for sector in SECTOR_GROUPS.keys():
                    row = f"{sector:<8}"
                    for period, period_name in zip(periods, period_names):
                        key = f"{sector}_{period}"
                        if key in holiday_data and holiday_data[key].get("sample_size", 0) > 0:
                            data = holiday_data[key]
                            cell = f"{data['avg_return']:+6.2%}"
                            row += f"{cell:<12}"
                        else:
                            row += f"{'N/A':<12}"
                    f.write(row + "\n")
                
                # ETF表现
                f.write("\nETF表现:\n")
                for period, period_name in zip(periods, period_names):
                    key = f"ETF_{period}"
                    if key in holiday_data and holiday_data[key].get("sample_size", 0) > 0:
                        data = holiday_data[key]
                        f.write(f"{period_name}: 平均收益 {data['avg_return']:+6.2%}, "
                               f"胜率 {data['positive_ratio']:.2%}, 样本数 {data['sample_size']}\n")
                
                f.write("\n" + "=" * 80 + "\n\n")
        
        # 2. 生成汇总统计
        with open(output_path / "holiday_summary_statistics.txt", "w", encoding="utf-8") as f:
            f.write("节日效应汇总统计\n")
            f.write("=" * 60 + "\n\n")
            
            # 计算各板块平均表现
            sector_stats = {}
            for sector in SECTOR_GROUPS.keys():
                sector_stats[sector] = {"pre": [], "during": [], "post": []}
            
            etf_stats = {"pre": [], "during": [], "post": []}
            
            for holiday_name, holiday_data in results.items():
                for period in periods:
                    # 板块统计
                    for sector in SECTOR_GROUPS.keys():
                        key = f"{sector}_{period}"
                        if key in holiday_data and holiday_data[key].get("sample_size", 0) > 0:
                            data = holiday_data[key]
                            sector_stats[sector][period].append(data["avg_return"])
                    
                    # ETF统计
                    key = f"ETF_{period}"
                    if key in holiday_data and holiday_data[key].get("sample_size", 0) > 0:
                        data = holiday_data[key]
                        etf_stats[period].append(data["avg_return"])
            
            # 输出板块汇总
            f.write("各板块平均收益率（按时间段）:\n")
            f.write("-" * 50 + "\n")
            
            period_names_cn = {'pre': '节前', 'during': '节中', 'post': '节后'}
            
            for sector in SECTOR_GROUPS.keys():
                f.write(f"\n{sector}:\n")
                for period in periods:
                    returns = sector_stats[sector][period]
                    if returns:
                        avg_ret = np.mean(returns)
                        f.write(f"  {period_names_cn[period]}: {avg_ret:+6.2%} (基于{len(returns)}个节日)\n")
            
            # ETF汇总
            f.write(f"\nETF整体表现:\n")
            for period in periods:
                returns = etf_stats[period]
                if returns:
                    avg_ret = np.mean(returns)
                    positive_count = sum(1 for r in returns if r > 0)
                    f.write(f"  {period_names_cn[period]}: {avg_ret:+6.2%}, "
                           f"胜率{positive_count/len(returns):.1%} (基于{len(returns)}个节日)\n")
            
            # 3. 生成趋势分析
            f.write(f"\n\n趋势分析:\n")
            f.write("-" * 30 + "\n")
            
            for sector in SECTOR_GROUPS.keys():
                f.write(f"\n{sector}趋势:\n")
                pre_avg = np.mean(sector_stats[sector]['pre']) if sector_stats[sector]['pre'] else 0
                during_avg = np.mean(sector_stats[sector]['during']) if sector_stats[sector]['during'] else 0
                post_avg = np.mean(sector_stats[sector]['post']) if sector_stats[sector]['post'] else 0
                
                f.write(f"  节前→节中: {((during_avg - pre_avg) / abs(pre_avg + 0.001) * 100):+5.1f}% 变化\n")
                f.write(f"  节中→节后: {((post_avg - during_avg) / abs(during_avg + 0.001) * 100):+5.1f}% 变化\n")
                f.write(f"  节前→节后: {((post_avg - pre_avg) / abs(pre_avg + 0.001) * 100):+5.1f}% 变化\n")
            
            # ETF趋势
            f.write(f"\nETF整体趋势:\n")
            pre_avg = np.mean(etf_stats['pre']) if etf_stats['pre'] else 0
            during_avg = np.mean(etf_stats['during']) if etf_stats['during'] else 0
            post_avg = np.mean(etf_stats['post']) if etf_stats['post'] else 0
            
            f.write(f"  节前→节中: {((during_avg - pre_avg) / abs(pre_avg + 0.001) * 100):+5.1f}% 变化\n")
            f.write(f"  节中→节后: {((post_avg - during_avg) / abs(during_avg + 0.001) * 100):+5.1f}% 变化\n")
            f.write(f"  节前→节后: {((post_avg - pre_avg) / abs(pre_avg + 0.001) * 100):+5.1f}% 变化\n")
    
    def run_analysis(self) -> Dict:
        """运行完整分析"""
        print("开始加载股票数据...")
        stocks_data = self.load_stock_data()
        print(f"加载了 {len(stocks_data)} 只股票")
        
        print("开始加载ETF数据...")
        etf_data = self.load_etf_data()
        print(f"加载了 {len(etf_data)} 只ETF")
        
        print("开始分析节日效应...")
        results = self.analyze_holiday_effect(stocks_data, etf_data)
        
        print("总结节日模式...")
        summary = self.summarize_holiday_patterns(results)
        
        print("生成可视化图表...")
        output_dir = "D:/新建文件夹/2026-12-18-21-58-36/holiday_analysis"
        self.generate_visualizations(results, output_dir)
        
        # 保存结果
        output_path = Path(output_dir)
        final_results = {
            "analysis_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "holiday_patterns": summary,
            "detailed_results": results,
            "output_directory": str(output_path)
        }
        
        with open(output_path / "holiday_analysis_results.json", "w", encoding="utf-8") as f:
            json.dump(final_results, f, ensure_ascii=False, indent=2, default=str)
        
        print(f"分析完成，结果保存至: {output_dir}")
        return final_results

if __name__ == "__main__":
    analyzer = HolidayEffectAnalyzer()
    results = analyzer.run_analysis()
    
    # 打印主要结论
    print("\n=== A股板块节日效应主要结论 ===")
    for holiday_name, holiday_data in results["holiday_patterns"].items():
        print(f"\n{holiday_name}:")
        for period, period_data in holiday_data.items():
            print(f"  {period}:")
            for sector, data in period_data.items():
                if data:
                    print(f"    {sector}: 平均收益 {data['avg_return']:.2%}, 胜率 {data['positive_ratio']:.2%}, 样本数 {data['sample_size']}")
    
    print(f"\n详细结果和图表已保存至: {results['output_directory']}")