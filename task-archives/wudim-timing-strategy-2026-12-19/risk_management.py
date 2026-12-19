#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
五维择时策略风险管理机制
包含动态止损、仓位管理、连续亏损控制等功能
"""

import pandas as pd
import numpy as np
import json
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

class RiskManager:
    """风险管理器"""
    
    def __init__(self, max_drawdown_threshold=-0.25, max_consecutive_losses=3, 
                 position_size=1.0, volatility_adjustment=True):
        """
        初始化风险管理器
        
        Args:
            max_drawdown_threshold: 最大回撤阈值
            max_consecutive_losses: 最大连续亏损次数
            position_size: 基础仓位大小
            volatility_adjustment: 是否启用波动率调整
        """
        self.max_drawdown_threshold = max_drawdown_threshold
        self.max_consecutive_losses = max_consecutive_losses
        self.base_position_size = position_size
        self.volatility_adjustment = volatility_adjustment
        
        # 状态变量
        self.consecutive_losses = 0
        self.last_loss_date = None
        self.is_trading_paused = False
        self.pause_until_date = None
        
        # 历史记录
        self.risk_events = []
        
    def calculate_position_size(self, signals, equity_curve, market_volatility=None):
        """
        计算建议仓位大小
        
        Args:
            signals: 信号数据
            equity_curve: 权益曲线
            market_volatility: 市场波动率（可选）
            
        Returns:
            建议仓位大小
        """
        # 基础仓位
        position = self.base_position_size
        
        # 1. 回撤调整
        current_drawdown = self.calculate_current_drawdown(equity_curve)
        if current_drawdown < self.max_drawdown_threshold:
            # 接近最大回撤，减少仓位
            drawdown_ratio = abs(current_drawdown / self.max_drawdown_threshold)
            position *= (1 - drawdown_ratio * 0.5)
        
        # 2. 波动率调整
        if self.volatility_adjustment and market_volatility is not None:
            # 根据市场波动率调整仓位
            if market_volatility > 0.25:  # 高波动
                position *= 0.7
            elif market_volatility < 0.15:  # 低波动
                position *= 1.2
        
        # 3. 连续亏损调整
        if self.consecutive_losses >= self.max_consecutive_losses:
            position *= 0.5  # 连续亏损大幅减少仓位
        
        # 仓位限制在0-1之间
        position = max(0.0, min(1.0, position))
        
        return position
    
    def calculate_current_drawdown(self, equity_curve):
        """
        计算当前回撤
        """
        if len(equity_curve) == 0:
            return 0.0
        
        peak = equity_curve.cummax().iloc[-1]
        current = equity_curve.iloc[-1]
        return (current - peak) / peak
    
    def check_risk_limits(self, equity_curve, current_date):
        """
        检查风险限制
        
        Args:
            equity_curve: 权益曲线
            current_date: 当前日期
            
        Returns:
            (是否可以交易, 风险事件信息)
        """
        # 检查暂停状态
        if self.is_trading_paused and current_date < self.pause_until_date:
            return False, f"交易暂停至 {self.pause_until_date.strftime('%Y-%m-%d')}"
        
        # 检查最大回撤
        current_drawdown = self.calculate_current_drawdown(equity_curve)
        if current_drawdown <= self.max_drawdown_threshold:
            self.pause_trading(current_date, "最大回撤超限")
            return False, f"最大回撤超限: {current_drawdown:.2%}"
        
        # 检查连续亏损
        if self.consecutive_losses >= self.max_consecutive_losses:
            pause_date = current_date + timedelta(days=7)
            self.pause_trading(pause_date, "连续亏损超限")
            return False, f"连续亏损 {self.consecutive_losses} 次，暂停交易至 {pause_date.strftime('%Y-%m-%d')}"
        
        return True, "正常交易"
    
    def pause_trading(self, pause_until_date, reason):
        """
        暂停交易
        
        Args:
            pause_until_date: 暂停到期日期
            reason: 暂停原因
        """
        self.is_trading_paused = True
        self.pause_until_date = pause_until_date
        self.risk_events.append({
            'date': datetime.now().isoformat(),
            'event': 'TRADING_PAUSED',
            'reason': reason,
            'pause_until': pause_until_date.isoformat(),
            'consecutive_losses': self.consecutive_losses,
            'current_drawdown': self.calculate_current_drawdown(self.equity_curve) if hasattr(self, 'equity_curve') else 0
        })
    
    def resume_trading(self):
        """恢复交易"""
        self.is_trading_paused = False
        self.pause_until_date = None
        self.consecutive_losses = 0
        self.risk_events.append({
            'date': datetime.now().isoformat(),
            'event': 'TRADING_RESUMED',
            'reason': '风险条件已恢复'
        })
    
    def record_trade_result(self, trade_date, profit, is_profit):
        """
        记录交易结果
        
        Args:
            trade_date: 交易日期
            profit: 交易利润
            is_profit: 是否盈利
        """
        if is_profit:
            self.consecutive_losses = 0
            self.last_loss_date = None
        else:
            self.consecutive_losses += 1
            self.last_loss_date = trade_date
            
            # 如果是亏损，记录风险事件
            if self.consecutive_losses >= self.max_consecutive_losses:
                self.risk_events.append({
                    'date': trade_date.isoformat(),
                    'event': 'CONSECUTIVE_LOSS',
                    'loss_count': self.consecutive_losses,
                    'profit': profit
                })
    
    def get_risk_summary(self):
        """
        获取风险摘要
        
        Returns:
            风险摘要字典
        """
        return {
            'consecutive_losses': self.consecutive_losses,
            'is_trading_paused': self.is_trading_paused,
            'pause_until_date': self.pause_until_date.isoformat() if self.pause_until_date else None,
            'total_risk_events': len(self.risk_events),
            'last_risk_event': self.risk_events[-1] if self.risk_events else None
        }
    
    def save_risk_log(self, filename='risk_log.json'):
        """
        保存风险日志
        
        Args:
            filename: 日志文件名
        """
        log_data = {
            'timestamp': datetime.now().isoformat(),
            'risk_summary': self.get_risk_summary(),
            'risk_events': self.risk_events
        }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(log_data, f, ensure_ascii=False, indent=2)
        
        print(f"风险日志已保存到 {filename}")

def apply_risk_management(signals, equity_curve, risk_manager=None):
    """
    应用风险管理策略
    
    Args:
        signals: 信号数据
        equity_curve: 权益曲线
        risk_manager: 风险管理器（可选）
        
    Returns:
        调整后的信号和风险管理日志
    """
    if risk_manager is None:
        risk_manager = RiskManager()
    
    # 设置权益曲线
    risk_manager.equity_curve = equity_curve
    
    # 检查风险限制
    can_trade, risk_message = risk_manager.check_risk_limits(equity_curve, datetime.now())
    
    # 如果不能交易，返回零信号
    if not can_trade:
        adjusted_signals = pd.Series(0, index=signals.index)
        risk_summary = risk_manager.get_risk_summary()
        return adjusted_signals, {
            'risk_management_applied': True,
            'trading_allowed': False,
            'risk_message': risk_message,
            'risk_summary': risk_summary
        }
    
    # 可以交易，计算仓位调整
    position_size = risk_manager.calculate_position_size(signals, equity_curve)
    adjusted_signals = signals * position_size
    
    return adjusted_signals, {
        'risk_management_applied': True,
        'trading_allowed': True,
        'position_size': position_size,
        'risk_summary': risk_manager.get_risk_summary()
    }

def test_risk_management():
    """
    测试风险管理功能
    """
    print("测试风险管理功能...")
    
    # 创建测试数据
    dates = pd.date_range('2024-01-01', '2026-12-18', freq='D')
    equity_curve = pd.Series(1.0, index=dates)
    
    # 模拟一些波动
    equity_curve.iloc[100:150] *= 0.8  # 回撤
    equity_curve.iloc[200:250] *= 0.9  # 再次回撤
    equity_curve.iloc[300:350] *= 0.85  # 第三次回撤
    
    # 创建风险管理器
    risk_manager = RiskManager(max_drawdown_threshold=-0.25, max_consecutive_losses=3)
    
    # 测试风险检查
    can_trade, message = risk_manager.check_risk_limits(equity_curve, datetime.now())
    print(f"交易状态: {'允许' if can_trade else '禁止'}")
    print(f"风险信息: {message}")
    
    # 测试仓位计算
    signals = pd.Series([1, -1, 0, 1], index=dates[:4])
    position_size = risk_manager.calculate_position_size(signals, equity_curve)
    print(f"建议仓位: {position_size:.2%}")
    
    # 获取风险摘要
    summary = risk_manager.get_risk_summary()
    print(f"风险摘要: {summary}")
    
    # 保存风险日志
    risk_manager.save_risk_log()
    
    print("风险管理测试完成！")

if __name__ == "__main__":
    test_risk_management()