#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ETF系统2周快速改进执行脚本
自动执行2周快速改进计划，包括任务管理、进度跟踪、质量控制等
"""

import os
import json
import time
import datetime
import subprocess
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import logging
from pathlib import Path

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('etf_improvement.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class TaskStatus(Enum):
    PENDING = "⬜ 待开始"
    IN_PROGRESS = "🟡 进行中"
    COMPLETED = "✅ 已完成"
    BLOCKED = "🔴 阻塞"
    FAILED = "❌ 失败"

class TaskPriority(Enum):
    HIGH = "高"
    MEDIUM = "中"
    LOW = "低"

@dataclass
class Task:
    """任务数据类"""
    id: str
    name: str
    day: int
    date: str
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM
    description: str = ""
    deliverables: List[str] = field(default_factory=list)
    expected_effects: List[str] = field(default_factory=list)
    assignee: str = ""
    estimated_hours: float = 0.0
    actual_hours: float = 0.0
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    notes: str = ""
    
    def to_dict(self) -> Dict:
        """转换为字典格式"""
        return {
            'id': self.id,
            'name': self.name,
            'day': self.day,
            'date': self.date,
            'status': self.status.value,
            'priority': self.priority.value,
            'description': self.description,
            'deliverables': self.deliverables,
            'expected_effects': self.expected_effects,
            'assignee': self.assignee,
            'estimated_hours': self.estimated_hours,
            'actual_hours': self.actual_hours,
            'start_time': self.start_time,
            'end_time': self.end_time,
            'notes': self.notes
        }

class ETFImprovementManager:
    """ETF系统改进管理器"""
    
    def __init__(self):
        self.tasks: List[Task] = []
        self.current_day = 0
        self.start_date = datetime.datetime(2026, 12, 27)
        self.project_dir = Path("D:/新建文件夹/2026-12-18-21-58-36")
        self.output_dir = self.project_dir / "output" / "etf_improvement"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 初始化任务列表
        self.initialize_tasks()
        
    def initialize_tasks(self):
        """初始化2周任务列表"""
        tasks_data = [
            # Day 1: 匹配算法优化
            {
                'id': 'D1-T1', 'name': '需求分析', 'day': 1, 'date': '2026-12-27',
                'priority': TaskPriority.HIGH, 'estimated_hours': 0.5,
                'deliverables': ['需求分析文档'], 'expected_effects': ['明确评分标准'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D1-T2', 'name': '算法设计', 'day': 1, 'date': '2026-12-27',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['算法设计文档'], 'expected_effects': ['多维度评分架构'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D1-T3', 'name': '代码实现', 'day': 1, 'date': '2026-12-27',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['enhanced_match_score.py'], 'expected_effects': ['评分系统实现'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D1-T4', 'name': '单元测试', 'day': 1, 'date': '2026-12-27',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['test_enhanced_match_score.py'], 'expected_effects': ['算法验证'],
                'assignee': '测试工程师'
            },
            
            # Day 2: 替代选择策略优化
            {
                'id': 'D2-T1', 'name': '策略分析', 'day': 2, 'date': '2026-12-28',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['策略分析文档'], 'expected_effects': ['明确优化方向'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D2-T2', 'name': '策略设计', 'day': 2, 'date': '2026-12-28',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['策略设计文档'], 'expected_effects': ['多级替代策略'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D2-T3', 'name': '代码实现', 'day': 2, 'date': '2026-12-28',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['optimized_selection_strategy.py'], 'expected_effects': ['策略实现'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D2-T4', 'name': '集成测试', 'day': 2, 'date': '2026-12-28',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['test_selection_strategy.py'], 'expected_effects': ['策略验证'],
                'assignee': '测试工程师'
            },
            
            # Day 3: 替代候选库扩展
            {
                'id': 'D3-T1', 'name': '候选库分析', 'day': 3, 'date': '2026-12-29',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['候选库分析文档'], 'expected_effects': ['明确扩展方向'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D3-T2', 'name': '候选库设计', 'day': 3, 'date': '2026-12-29',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['候选库设计文档'], 'expected_effects': ['多级候选库架构'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D3-T3', 'name': '代码实现', 'day': 3, 'date': '2026-12-29',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['expanded_alternatives_db.py'], 'expected_effects': ['候选库实现'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D3-T4', 'name': '数据验证', 'day': 3, 'date': '2026-12-29',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['候选库验证报告'], 'expected_effects': ['数据质量验证'],
                'assignee': '测试工程师'
            },
            
            # Day 4: 数据清洗算法实现
            {
                'id': 'D4-T1', 'name': '清洗需求分析', 'day': 4, 'date': '2026-12-30',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['清洗需求文档'], 'expected_effects': ['明确清洗标准'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D4-T2', 'name': '清洗算法设计', 'day': 4, 'date': '2026-12-30',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['清洗算法设计文档'], 'expected_effects': ['清洗架构设计'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D4-T3', 'name': '代码实现', 'day': 4, 'date': '2026-12-30',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['data_cleaning.py'], 'expected_effects': ['清洗算法实现'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D4-T4', 'name': '清洗效果验证', 'day': 4, 'date': '2026-12-30',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['清洗效果报告'], 'expected_effects': ['清洗质量验证'],
                'assignee': '测试工程师'
            },
            
            # Day 5: 数据质量控制体系
            {
                'id': 'D5-T1', 'name': '质量控制需求分析', 'day': 5, 'date': '2026-12-31',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['质量控制需求文档'], 'expected_effects': ['明确质量标准'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D5-T2', 'name': '质量控制体系设计', 'day': 5, 'date': '2026-12-31',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['质量控制设计文档'], 'expected_effects': ['质量监控架构'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D5-T3', 'name': '代码实现', 'day': 5, 'date': '2026-12-31',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['data_quality_control.py'], 'expected_effects': ['质量控制实现'],
                'assignee': '数据工程师'
            },
            {
                'id': 'D5-T4', 'name': '质量控制验证', 'day': 5, 'date': '2026-12-31',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['质量控制验证报告'], 'expected_effects': ['质量监控验证'],
                'assignee': '测试工程师'
            },
            
            # Day 6: 并行处理实现
            {
                'id': 'D6-T1', 'name': '并行处理需求分析', 'day': 6, 'date': '2027-01-01',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['并行需求文档'], 'expected_effects': ['明确性能目标'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D6-T2', 'name': '并行处理架构设计', 'day': 6, 'date': '2027-01-01',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['并行架构设计文档'], 'expected_effects': ['并行处理架构'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D6-T3', 'name': '代码实现', 'day': 6, 'date': '2027-01-01',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['parallel_processing.py'], 'expected_effects': ['并行处理实现'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D6-T4', 'name': '性能测试', 'day': 6, 'date': '2027-01-01',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['性能测试报告'], 'expected_effects': ['性能验证'],
                'assignee': '测试工程师'
            },
            
            # Day 7: 缓存机制实现
            {
                'id': 'D7-T1', 'name': '缓存需求分析', 'day': 7, 'date': '2027-01-02',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['缓存需求文档'], 'expected_effects': ['明确缓存策略'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D7-T2', 'name': '缓存架构设计', 'day': 7, 'date': '2027-01-02',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['缓存架构设计文档'], 'expected_effects': ['缓存架构设计'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D7-T3', 'name': '代码实现', 'day': 7, 'date': '2027-01-02',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['cache_system.py'], 'expected_effects': ['缓存实现'],
                'assignee': '算法工程师'
            },
            {
                'id': 'D7-T4', 'name': '缓存效果验证', 'day': 7, 'date': '2027-01-02',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['缓存效果报告'], 'expected_effects': ['缓存验证'],
                'assignee': '测试工程师'
            },
            
            # Day 8: 系统集成和测试
            {
                'id': 'D8-T1', 'name': '系统集成需求分析', 'day': 8, 'date': '2027-01-03',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['集成需求文档'], 'expected_effects': ['明确集成需求'],
                'assignee': '系统工程师'
            },
            {
                'id': 'D8-T2', 'name': '系统集成设计', 'day': 8, 'date': '2027-01-03',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['集成设计文档'], 'expected_effects': ['集成架构设计'],
                'assignee': '系统工程师'
            },
            {
                'id': 'D8-T3', 'name': '系统集成实现', 'day': 8, 'date': '2027-01-03',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['system_integration.py'], 'expected_effects': ['系统集成实现'],
                'assignee': '系统工程师'
            },
            {
                'id': 'D8-T4', 'name': '集成测试', 'day': 8, 'date': '2027-01-03',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['集成测试报告'], 'expected_effects': ['集成验证'],
                'assignee': '测试工程师'
            },
            
            # Day 9: 性能优化和调优
            {
                'id': 'D9-T1', 'name': '性能需求分析', 'day': 9, 'date': '2027-01-04',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['性能需求文档'], 'expected_effects': ['明确性能目标'],
                'assignee': '系统工程师'
            },
            {
                'id': 'D9-T2', 'name': '性能优化设计', 'day': 9, 'date': '2027-01-04',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['性能优化设计文档'], 'expected_effects': ['优化方案设计'],
                'assignee': '系统工程师'
            },
            {
                'id': 'D9-T3', 'name': '性能优化实现', 'day': 9, 'date': '2027-01-04',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['performance_optimization.py'], 'expected_effects': ['优化实现'],
                'assignee': '系统工程师'
            },
            {
                'id': 'D9-T4', 'name': '性能测试', 'day': 9, 'date': '2027-01-04',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['性能测试报告'], 'expected_effects': ['性能验证'],
                'assignee': '测试工程师'
            },
            
            # Day 10: 用户界面优化
            {
                'id': 'D10-T1', 'name': 'UI需求分析', 'day': 10, 'date': '2027-01-05',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['UI需求文档'], 'expected_effects': ['明确UI目标'],
                'assignee': '前端工程师'
            },
            {
                'id': 'D10-T2', 'name': 'UI设计', 'day': 10, 'date': '2027-01-05',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['UI设计文档'], 'expected_effects': ['界面设计'],
                'assignee': '前端工程师'
            },
            {
                'id': 'D10-T3', 'name': 'UI实现', 'day': 10, 'date': '2027-01-05',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['ui_optimization.py'], 'expected_effects': ['UI实现'],
                'assignee': '前端工程师'
            },
            {
                'id': 'D10-T4', 'name': 'UI测试', 'day': 10, 'date': '2027-01-05',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['ui_test_report.md'], 'expected_effects': ['UI验证'],
                'assignee': '测试工程师'
            },
            
            # Day 11: 部署准备和验证
            {
                'id': 'D11-T1', 'name': '部署需求分析', 'day': 11, 'date': '2027-01-06',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['部署需求文档'], 'expected_effects': ['明确部署需求'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D11-T2', 'name': '部署环境准备', 'day': 11, 'date': '2027-01-06',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['部署环境配置'], 'expected_effects': ['环境准备'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D11-T3', 'name': '部署脚本实现', 'day': 11, 'date': '2027-01-06',
                'priority': TaskPriority.HIGH, 'estimated_hours': 3.0,
                'deliverables': ['deployment_script.py'], 'expected_effects': ['部署脚本'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D11-T4', 'name': '部署测试', 'day': 11, 'date': '2027-01-06',
                'priority': TaskPriority.MEDIUM, 'estimated_hours': 1.0,
                'deliverables': ['部署测试报告'], 'expected_effects': ['部署验证'],
                'assignee': '测试工程师'
            },
            
            # Day 12: 生产环境部署
            {
                'id': 'D12-T1', 'name': '生产环境准备', 'day': 12, 'date': '2027-01-07',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['生产环境配置'], 'expected_effects': ['环境准备完成'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D12-T2', 'name': '系统部署', 'day': 12, 'date': '2027-01-07',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['系统部署完成'], 'expected_effects': ['系统上线'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D12-T3', 'name': '部署验证', 'day': 12, 'date': '2027-01-07',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['部署验证报告'], 'expected_effects': ['部署验证'],
                'assignee': '测试工程师'
            },
            {
                'id': 'D12-T4', 'name': '上线监控', 'day': 12, 'date': '2027-01-07',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['系统监控启动'], 'expected_effects': ['监控启动'],
                'assignee': '运维工程师'
            },
            
            # Day 13-14: 监控和优化
            {
                'id': 'D13-T1', 'name': '系统监控', 'day': 13, 'date': '2027-01-08',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['监控报告'], 'expected_effects': ['系统状态监控'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D13-T2', 'name': '问题处理', 'day': 13, 'date': '2027-01-08',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['问题处理报告'], 'expected_effects': ['问题解决'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D13-T3', 'name': '效果评估', 'day': 13, 'date': '2027-01-08',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['效果评估报告'], 'expected_effects': ['效果评估'],
                'assignee': '项目经理'
            },
            {
                'id': 'D13-T4', 'name': '项目总结', 'day': 13, 'date': '2027-01-08',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['项目总结报告'], 'expected_effects': ['项目总结'],
                'assignee': '项目经理'
            },
            
            # Day 14: 最终监控和优化
            {
                'id': 'D14-T1', 'name': '系统监控', 'day': 14, 'date': '2027-01-09',
                'priority': TaskPriority.HIGH, 'estimated_hours': 1.0,
                'deliverables': ['最终监控报告'], 'expected_effects': ['系统监控完成'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D14-T2', 'name': '问题处理', 'day': 14, 'date': '2027-01-09',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['最终问题处理报告'], 'expected_effects': ['问题处理完成'],
                'assignee': '运维工程师'
            },
            {
                'id': 'D14-T3', 'name': '效果评估', 'day': 14, 'date': '2027-01-09',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['最终效果评估报告'], 'expected_effects': ['效果评估完成'],
                'assignee': '项目经理'
            },
            {
                'id': 'D14-T4', 'name': '项目总结', 'day': 14, 'date': '2027-01-09',
                'priority': TaskPriority.HIGH, 'estimated_hours': 2.0,
                'deliverables': ['最终项目总结报告'], 'expected_effects': ['项目总结完成'],
                'assignee': '项目经理'
            }
        ]
        
        # 创建任务对象
        for task_data in tasks_data:
            task = Task(
                id=task_data['id'],
                name=task_data['name'],
                day=task_data['day'],
                date=task_data['date'],
                priority=TaskPriority(task_data['priority']),
                estimated_hours=task_data['estimated_hours'],
                deliverables=task_data.get('deliverables', []),
                expected_effects=task_data.get('expected_effects', []),
                assignee=task_data.get('assignee', '')
            )
            self.tasks.append(task)
    
    def get_tasks_by_day(self, day: int) -> List[Task]:
        """获取指定日期的任务"""
        return [task for task in self.tasks if task.day == day]
    
    def get_tasks_by_status(self, status: TaskStatus) -> List[Task]:
        """获取指定状态的任务"""
        return [task for task in self.tasks if task.status == status]
    
    def get_tasks_by_assignee(self, assignee: str) -> List[Task]:
        """获取指定负责人的任务"""
        return [task for task in self.tasks if task.assignee == assignee]
    
    def start_task(self, task_id: str) -> bool:
        """开始执行任务"""
        task = next((t for t in self.tasks if t.id == task_id), None)
        if task and task.status == TaskStatus.PENDING:
            task.status = TaskStatus.IN_PROGRESS
            task.start_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            logger.info(f"任务 {task_id} 开始执行: {task.name}")
            return True
        return False
    
    def complete_task(self, task_id: str, notes: str = "") -> bool:
        """完成任务"""
        task = next((t for t in self.tasks if t.id == task_id), None)
        if task and task.status == TaskStatus.IN_PROGRESS:
            task.status = TaskStatus.COMPLETED
            task.end_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            task.notes = notes
            task.actual_hours = self.calculate_actual_hours(task)
            logger.info(f"任务 {task_id} 完成: {task.name}")
            return True
        return False
    
    def calculate_actual_hours(self, task: Task) -> float:
        """计算任务实际耗时"""
        if task.start_time and task.end_time:
            start_dt = datetime.datetime.strptime(task.start_time, "%Y-%m-%d %H:%M:%S")
            end_dt = datetime.datetime.strptime(task.end_time, "%Y-%m-%d %H:%M:%S")
            return (end_dt - start_dt).total_seconds() / 3600
        return 0.0
    
    def generate_daily_report(self, day: int) -> Dict:
        """生成每日报告"""
        day_tasks = self.get_tasks_by_day(day)
        completed_tasks = [t for t in day_tasks if t.status == TaskStatus.COMPLETED]
        in_progress_tasks = [t for t in day_tasks if t.status == TaskStatus.IN_PROGRESS]
        pending_tasks = [t for t in day_tasks if t.status == TaskStatus.PENDING]
        
        # 计算进度
        total_tasks = len(day_tasks)
        completed_count = len(completed_tasks)
        progress = (completed_count / total_tasks) * 100 if total_tasks > 0 else 0
        
        # 计算实际耗时
        total_estimated = sum(t.estimated_hours for t in day_tasks)
        total_actual = sum(t.actual_hours for t in completed_tasks)
        
        return {
            'day': day,
            'date': (self.start_date + datetime.timedelta(days=day-1)).strftime("%Y-%m-%d"),
            'total_tasks': total_tasks,
            'completed_tasks': completed_count,
            'in_progress_tasks': len(in_progress_tasks),
            'pending_tasks': len(pending_tasks),
            'progress': progress,
            'total_estimated_hours': total_estimated,
            'total_actual_hours': total_actual,
            'efficiency': (total_actual / total_estimated) if total_estimated > 0 else 0,
            'completed_task_details': [t.to_dict() for t in completed_tasks],
            'in_progress_task_details': [t.to_dict() for t in in_progress_tasks],
            'pending_task_details': [t.to_dict() for t in pending_tasks]
        }
    
    def generate_weekly_report(self, week: int) -> Dict:
        """生成每周报告"""
        start_day = (week - 1) * 7 + 1
        end_day = min(week * 7, 14)  # 最多14天
        
        week_tasks = [t for t in self.tasks if start_day <= t.day <= end_day]
        completed_tasks = [t for t in week_tasks if t.status == TaskStatus.COMPLETED]
        
        # 计算进度
        total_tasks = len(week_tasks)
        completed_count = len(completed_tasks)
        progress = (completed_count / total_tasks) * 100 if total_tasks > 0 else 0
        
        # 按负责人统计
        assignee_stats = {}
        for task in week_tasks:
            if task.assignee not in assignee_stats:
                assignee_stats[task.assignee] = {
                    'total': 0,
                    'completed': 0,
                    'in_progress': 0,
                    'pending': 0
                }
            assignee_stats[task.assignee]['total'] += 1
            if task.status == TaskStatus.COMPLETED:
                assignee_stats[task.assignee]['completed'] += 1
            elif task.status == TaskStatus.IN_PROGRESS:
                assignee_stats[task.assignee]['in_progress'] += 1
            else:
                assignee_stats[task.assignee]['pending'] += 1
        
        return {
            'week': week,
            'start_day': start_day,
            'end_day': end_day,
            'total_tasks': total_tasks,
            'completed_tasks': completed_count,
            'progress': progress,
            'assignee_stats': assignee_stats,
            'completed_task_details': [t.to_dict() for t in completed_tasks],
            'daily_reports': [self.generate_daily_report(day) for day in range(start_day, end_day + 1)]
        }
    
    def save_progress(self):
        """保存进度"""
        progress_data = {
            'tasks': [task.to_dict() for task in self.tasks],
            'current_day': self.current_day,
            'last_update': datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        with open(self.output_dir / 'progress.json', 'w', encoding='utf-8') as f:
            json.dump(progress_data, f, ensure_ascii=False, indent=2)
        
        logger.info("进度已保存")
    
    def load_progress(self):
        """加载进度"""
        progress_file = self.output_dir / 'progress.json'
        if progress_file.exists():
            with open(progress_file, 'r', encoding='utf-8') as f:
                progress_data = json.load(f)
            
            # 恢复任务状态
            for task_data in progress_data['tasks']:
                task = next((t for t in self.tasks if t.id == task_data['id']), None)
                if task:
                    task.status = TaskStatus(task_data['status'])
                    task.start_time = task_data.get('start_time')
                    task.end_time = task_data.get('end_time')
                    task.notes = task_data.get('notes', '')
            
            self.current_day = progress_data.get('current_day', 0)
            logger.info("进度已加载")
    
    def show_dashboard(self):
        """显示项目仪表板"""
        print("\n" + "="*60)
        print("ETF系统2周快速改进项目仪表板")
        print("="*60)
        
        # 总体进度
        total_tasks = len(self.tasks)
        completed_tasks = len(self.get_tasks_by_status(TaskStatus.COMPLETED))
        in_progress_tasks = len(self.get_tasks_by_status(TaskStatus.IN_PROGRESS))
        pending_tasks = len(self.get_tasks_by_status(TaskStatus.PENDING))
        
        progress = (completed_tasks / total_tasks) * 100 if total_tasks > 0 else 0
        
        print(f"总任务数: {total_tasks}")
        print(f"已完成: {completed_tasks} ({progress:.1f}%)")
        print(f"进行中: {in_progress_tasks}")
        print(f"待开始: {pending_tasks}")
        print(f"当前日期: 第{self.current_day}天")
        
        # 按天显示进度
        print("\n按天进度:")
        for day in range(1, 15):
            day_tasks = self.get_tasks_by_day(day)
            if day_tasks:
                day_completed = len([t for t in day_tasks if t.status == TaskStatus.COMPLETED])
                day_total = len(day_tasks)
                day_progress = (day_completed / day_total) * 100 if day_total > 0 else 0
                
                date_str = (self.start_date + datetime.timedelta(days=day-1)).strftime("%Y-%m-%d")
                print(f"  第{day}天 ({date_str}): {day_completed}/{day_total} ({day_progress:.1f}%)")
        
        # 按负责人统计
        print("\n按负责人统计:")
        assignees = set(task.assignee for task in self.tasks if task.assignee)
        for assignee in assignees:
            assignee_tasks = self.get_tasks_by_assignee(assignee)
            assignee_completed = len([t for t in assignee_tasks if t.status == TaskStatus.COMPLETED])
            assignee_total = len(assignee_tasks)
            assignee_progress = (assignee_completed / assignee_total) * 100 if assignee_total > 0 else 0
            
            print(f"  {assignee}: {assignee_completed}/{assignee_total} ({assignee_progress:.1f}%)")
        
        print("="*60)
    
    def run_daily_tasks(self, day: int):
        """运行每日任务"""
        day_tasks = self.get_tasks_by_day(day)
        
        print(f"\n=== 第{day}天任务 ({day_tasks[0].date}) ===")
        
        for task in day_tasks:
            print(f"\n任务: {task.name} ({task.id})")
            print(f"负责人: {task.assignee}")
            print(f"预计耗时: {task.estimated_hours}小时")
            print(f"交付物: {', '.join(task.deliverables)}")
            print(f"预期效果: {', '.join(task.expected_effects)}")
            
            # 模拟任务执行
            print("正在执行任务...")
            time.sleep(1)  # 模拟执行时间
            
            # 完成任务
            self.start_task(task.id)
            time.sleep(0.5)  # 模拟执行时间
            self.complete_task(task.id, f"任务{task.name}已完成")
            
            print(f"任务 {task.name} 完成!")
        
        # 保存进度
        self.save_progress()
        
        # 生成每日报告
        daily_report = self.generate_daily_report(day)
        report_file = self.output_dir / f'day_{day}_report.json'
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(daily_report, f, ensure_ascii=False, indent=2)
        
        print(f"\n第{day}天完成! 进度已保存到 {report_file}")
    
    def run_project(self):
        """运行项目"""
        print("ETF系统2周快速改进项目启动!")
        
        # 加载进度
        self.load_progress()
        
        # 运行每日任务
        for day in range(self.current_day + 1, 15):
            self.run_daily_tasks(day)
            self.current_day = day
            
            # 显示进度
            self.show_dashboard()
            
            # 检查是否完成
            if day == 14:
                print("\n🎉 项目完成!")
                final_report = self.generate_weekly_report(2)
                report_file = self.output_dir / 'final_report.json'
                with open(report_file, 'w', encoding='utf-8') as f:
                    json.dump(final_report, f, ensure_ascii=False, indent=2)
                print(f"最终报告已保存到 {report_file}")
                break
        
        print("项目执行完成!")

def main():
    """主函数"""
    manager = ETFImprovementManager()
    
    # 显示项目信息
    print("ETF系统2周快速改进项目")
    print("="*50)
    print(f"项目周期: 2026-12-27 至 2027-01-09")
    print(f"总任务数: {len(manager.tasks)}")
    print(f"预计总工时: {sum(t.estimated_hours for t in manager.tasks):.1f}小时")
    print("="*50)
    
    # 显示仪表板
    manager.show_dashboard()
    
    # 自动开始执行项目
    print("\n开始执行项目...")
    manager.run_project()

if __name__ == "__main__":
    main()