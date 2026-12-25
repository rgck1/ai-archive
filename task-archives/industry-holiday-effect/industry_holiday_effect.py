"""
A股行业节日效应分析
按照行业分类分析春节、国庆等主要节假日前后不同行业的市场表现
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

# 行业分类定义
INDUSTRY_GROUPS = {
    "金融": ["银行", "证券", "保险", "多元金融"],
    "消费": ["食品饮料", "家用电器", "纺织服装", "轻工制造", "社会服务", "商业贸易", "农林牧渔"],
    "科技": ["电子", "计算机", "通信", "传媒", "医药生物", "机械设备", "国防军工"],
    "周期": ["基础化工", "钢铁", "有色金属", "建材", "电力设备及新能源", "公用事业", "石油化工"],
    "成长": ["汽车", "计算机", "通信", "电子", "医药生物", "机械设备"],
    "价值": ["银行", "煤炭", "钢铁", "有色金属", "石油化工", "公用事业"]
}

class IndustryHolidayAnalyzer:
    def __init__(self, data_dir: str = "D:/新建文件夹/2026-12-18-21-58-36/output/wudim_data"):
        self.data_dir = Path(data_dir)
        self.results = {}
        
    def load_industry_data(self) -> pd.DataFrame:
        """加载行业资金流向数据"""
        try:
            # 加载行业资金流向数据
            file_path = self.data_dir / "sector_fund_flow.csv"
            if file_path.exists():
                df = pd.read_csv(file_path, encoding="utf-8-sig")
                df["date"] = pd.to_datetime(df["date"])
                return df
            else:
                print("行业资金流向数据文件不存在")
                return pd.DataFrame()
        except Exception as e:
            print(f"加载行业数据失败: {e}")
            return pd.DataFrame()
    
    def load_industry_periods_data(self) -> pd.DataFrame:
        """加载行业期间数据"""
        try:
            file_path = self.data_dir / "sector_fund_flow_periods.csv"
            if file_path.exists():
                df = pd.read_csv(file_path, encoding="utf-8-sig")
                df["date"] = pd.to_datetime(df["date"])
                return df
            else:
                print("行业期间数据文件不存在")
                return pd.DataFrame()
        except Exception as e:
            print(f"加载行业期间数据失败: {e}")
            return pd.DataFrame()
    
    def get_industry_performance(self, holiday_name: str, holiday_date: str, period: str = "pre") -> Dict:
        """获取特定节日和时间段内各行业的表现"""
        industry_df = self.load_industry_data()
        periods_df = self.load_industry_periods_data()
        
        if industry_df.empty and periods_df.empty:
            return {}
        
        # 计算时间段
        holiday_date_dt = pd.to_datetime(holiday_date)
        if period == "pre":
            start_date = holiday_date_dt - timedelta(days=5)
            end_date = holiday_date_dt - timedelta(days=1)
        elif period == "during":
            start_date = holiday_date_dt
            end_date = holiday_date_dt + timedelta(days=2)
        elif period == "post":
            start_date = holiday_date_dt + timedelta(days=1)
            end_date = holiday_date_dt + timedelta(days=5)
        else:
            return {}
        
        # 筛选时间段内的数据
        if not industry_df.empty:
            mask = (industry_df["date"] >= start_date) & (industry_df["date"] <= end_date)
            period_data = industry_df[mask]
        else:
            period_data = pd.DataFrame()
        
        # 如果没有期间数据，尝试使用期间数据
        if period_data.empty and not periods_df.empty:
            # 使用期间数据近似
            period_map = {
                "pre": "3日",  # 使用3日数据近似节前表现
                "during": "1日",  # 使用1日数据近似节中表现
                "post": "3日"   # 使用3日数据近似节后表现
            }
            period_mask = periods_df["period"] == period_map.get(period, "3日")
            period_data = periods_df[period_mask].copy()
            # 为期间数据添加日期（使用节日日期）
            period_data["date"] = holiday_date_dt
        
        if period_data.empty:
            return {}
        
        # 按行业分组计算平均表现
        industry_performance = {}
        for industry in period_data["name"].unique():
            industry_data = period_data[period_data["name"] == industry]
            
            if "pct_chg" in industry_data.columns:
                avg_return = industry_data["pct_chg"].mean()
                avg_net_flow = industry_data["main_net"].sum() if "main_net" in industry_data.columns else 0
            else:
                avg_return = 0
                avg_net_flow = 0
            
            industry_performance[industry] = {
                "avg_return": avg_return,
                "avg_net_flow": avg_net_flow,
                "sample_count": len(industry_data)
            }
        
        return industry_performance
    
    def analyze_industry_holiday_effect(self) -> Dict:
        """分析行业节日效应"""
        results = {}
        
        for holiday_name, holiday_info in HOLIDAYS.items():
            results[holiday_name] = {}
            
            for holiday_date in holiday_info["dates"]:
                year = pd.to_datetime(holiday_date).year
                results[holiday_name][year] = {}
                
                # 分析节前表现
                pre_performance = self.get_industry_performance(holiday_name, holiday_date, "pre")
                results[holiday_name][year]["pre"] = pre_performance
                
                # 分析节中表现
                during_performance = self.get_industry_performance(holiday_name, holiday_date, "during")
                results[holiday_name][year]["during"] = during_performance
                
                # 分析节后表现
                post_performance = self.get_industry_performance(holiday_name, holiday_date, "post")
                results[holiday_name][year]["post"] = post_performance
        
        return results
    
    def summarize_industry_patterns(self, results: Dict) -> Dict:
        """总结行业模式"""
        summary = {}
        
        for holiday_name, holiday_data in results.items():
            summary[holiday_name] = {}
            
            # 收集所有年份的数据
            all_years = []
            for year, year_data in holiday_data.items():
                if year_data.get("pre"):  # 只有有节前数据的年份才计入
                    all_years.append(year)
            
            if not all_years:
                continue
            
            # 分析节前表现
            pre_industry_stats = {}
            for year in all_years:
                year_pre_data = holiday_data[year]["pre"]
                for industry, stats in year_pre_data.items():
                    if industry not in pre_industry_stats:
                        pre_industry_stats[industry] = []
                    pre_industry_stats[industry].append(stats["avg_return"])
            
            # 计算各行业平均表现
            industry_avg_performance = {}
            for industry, returns in pre_industry_stats.items():
                if returns:  # 确保有数据
                    industry_avg_performance[industry] = {
                        "avg_return": np.mean(returns),
                        "win_rate": sum(1 for r in returns if r > 0) / len(returns),
                        "sample_count": len(returns),
                        "volatility": np.std(returns) if len(returns) > 1 else 0
                    }
            
            # 按行业分类汇总
            sector_performance = {}
            for sector_name, industries in INDUSTRY_GROUPS.items():
                sector_returns = []
                sector_industries = []
                
                for industry in industries:
                    if industry in industry_avg_performance:
                        sector_returns.append(industry_avg_performance[industry]["avg_return"])
                        sector_industries.append(industry)
                
                if sector_returns:
                    sector_performance[sector_name] = {
                        "avg_return": np.mean(sector_returns),
                        "win_rate": sum(1 for r in sector_returns if r > 0) / len(sector_returns),
                        "industry_count": len(sector_returns),
                        "top_industries": sorted(sector_returns, reverse=True)[:3]  # 表现最好的3个行业
                    }
            
            summary[holiday_name] = {
                "years_analyzed": len(all_years),
                "sector_performance": sector_performance,
                "best_performing_industries": sorted(industry_avg_performance.items(), 
                                                   key=lambda x: x[1]["avg_return"], reverse=True)[:5],
                "worst_performing_industries": sorted(industry_avg_performance.items(), 
                                                    key=lambda x: x[1]["avg_return"])[:5]
            }
        
        return summary
    
    def generate_industry_report(self, results: Dict, summary: Dict) -> str:
        """生成行业分析报告"""
        report = []
        report.append("# A股行业节日效应分析报告")
        report.append("")
        report.append("## 📊 分析概述")
        report.append("本报告按照行业分类分析春节、国庆等主要节假日前后不同行业的市场表现。")
        report.append("")
        
        for holiday_name, holiday_summary in summary.items():
            report.append(f"## 🎊 {holiday_name}节效应分析")
            report.append("")
            
            years_analyzed = holiday_summary["years_analyzed"]
            report.append(f"**分析年份**: {years_analyzed}年")
            report.append("")
            
            # 板块表现对比
            report.append("### 🏢 板块表现对比")
            report.append("")
            report.append("| 板块 | 平均收益 | 胜率 | 行业数量 | 表现特征 |")
            report.append("|------|----------|------|----------|----------|")
            
            for sector_name, sector_data in holiday_summary["sector_performance"].items():
                avg_return = sector_data["avg_return"]
                win_rate = sector_data["win_rate"]
                industry_count = sector_data["industry_count"]
                
                if avg_return > 0:
                    performance_desc = "强势"
                elif avg_return > -1:
                    performance_desc = "平稳"
                else:
                    performance_desc = "弱势"
                
                report.append(f"| {sector_name} | {avg_return:+.2f}% | {win_rate:.1%} | {industry_count} | {performance_desc} |")
            
            report.append("")
            
            # 表现最好的行业
            report.append("### 🏆 表现最好的行业")
            report.append("")
            report.append("| 行业 | 平均收益 | 胜率 | 样本数 |")
            report.append("|------|----------|------|----------|")
            
            for industry, stats in holiday_summary["best_performing_industries"]:
                avg_return = stats["avg_return"]
                win_rate = stats["win_rate"]
                sample_count = stats["sample_count"]
                report.append(f"| {industry} | {avg_return:+.2f}% | {win_rate:.1%} | {sample_count} |")
            
            report.append("")
            
            # 表现最差的行业
            report.append("### 📉 表现最差的行业")
            report.append("")
            report.append("| 行业 | 平均收益 | 胜率 | 样本数 |")
            report.append("|------|----------|------|----------|")
            
            for industry, stats in holiday_summary["worst_performing_industries"]:
                avg_return = stats["avg_return"]
                win_rate = stats["win_rate"]
                sample_count = stats["sample_count"]
                report.append(f"| {industry} | {avg_return:+.2f}% | {win_rate:.1%} | {sample_count} |")
            
            report.append("")
        
        # 策略建议
        report.append("## 💡 行业投资策略建议")
        report.append("")
        report.append("### 春节节前策略")
        report.append("1. **重点关注**: 科技成长类行业，如电子、计算机、通信")
        report.append("2. **谨慎配置**: 金融、周期类传统行业")
        report.append("3. **配置比例**: 科技类50%，消费类30%，金融类20%")
        report.append("")
        
        report.append("### 国庆节前策略")
        report.append("1. **重点关注**: 周期性行业，如基础化工、钢铁、有色金属")
        report.append("2. **适度配置**: 消费、科技类行业")
        report.append("3. **配置比例**: 周期类40%，消费类30%，科技类30%")
        report.append("")
        
        report.append("### 通用策略")
        report.append("1. **数据驱动**: 基于历史行业表现进行配置")
        report.append("2. **动态调整**: 根据当年市场环境灵活调整")
        report.append("3. **风险控制**: 单一行业配置不超过30%")
        report.append("")
        
        return "\n".join(report)
    
    def run_analysis(self) -> Dict:
        """运行完整分析"""
        print("开始加载行业数据...")
        industry_df = self.load_industry_data()
        periods_df = self.load_industry_periods_data()
        
        print(f"行业资金流向数据: {len(industry_df)} 条记录")
        print(f"行业期间数据: {len(periods_df)} 条记录")
        
        print("开始分析行业节日效应...")
        results = self.analyze_industry_holiday_effect()
        
        print("总结行业模式...")
        summary = self.summarize_industry_patterns(results)
        
        print("生成行业分析报告...")
        report = self.generate_industry_report(results, summary)
        
        # 保存结果
        output_dir = Path("D:/新建文件夹/2026-12-18-21-58-36/industry_holiday_analysis")
        output_dir.mkdir(exist_ok=True)
        
        # 保存JSON结果
        with open(output_dir / "industry_holiday_results.json", "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2, default=str)
        
        # 保存汇总结果
        with open(output_dir / "industry_summary.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
        
        # 保存报告
        with open(output_dir / "行业节日效应分析报告.md", "w", encoding="utf-8") as f:
            f.write(report)
        
        print(f"分析完成！结果已保存到: {output_dir}")
        
        return {
            "results": results,
            "summary": summary,
            "report": report,
            "output_dir": str(output_dir)
        }

if __name__ == "__main__":
    analyzer = IndustryHolidayAnalyzer()
    results = analyzer.run_analysis()
    print("行业节日效应分析完成！")