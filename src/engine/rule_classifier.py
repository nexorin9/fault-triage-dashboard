"""
基于规则的分类引擎
将日志归类为：本院HIS故障/网络问题/对方系统故障/未知待查
"""
from dataclasses import dataclass, field
from typing import Any
import re

from src.models import FaultCategory


@dataclass
class Rule:
    """分类规则结构"""
    name: str
    patterns: list[str]  # 正则表达式列表
    category: FaultCategory
    priority: int = 0  # 优先级，数值越大优先级越高
    evidence_template: str = ""

    def match(self, message: str) -> tuple[bool, list[str]]:
        """
        检查消息是否匹配此规则

        Returns:
            (是否匹配, 匹配的证据列表)
        """
        evidence = []
        for pattern in self.patterns:
            try:
                if re.search(pattern, message, re.IGNORECASE):
                    evidence.append(pattern)
            except re.error:
                continue
        return len(evidence) > 0, evidence


# 内置规则库
BUILTIN_RULES: list[Rule] = [
    # 本院HIS故障规则
    Rule(
        name="本院HIS故障_数据库连接",
        patterns=[
            r"数据库连接.*超?时?",
            r"connection.*timeout",
            r"ORA-[\d]+",  # Oracle错误码
            r"SQL Server.*超时",
            r"Can't connect to MySQL",
            r"Redis.*连接失败",
            r"MongoDB.*连接失败",
        ],
        category=FaultCategory.本院HIS故障,
        priority=10,
        evidence_template="数据库连接异常"
    ),
    Rule(
        name="本院HIS故障_服务不可达",
        patterns=[
            r"本院.*服务.*不可达",
            r"HIS服务.*不可用",
            r"服务.*宕机",
            r"service.*unavailable",
            r"本院.*响应.*超?时?",
        ],
        category=FaultCategory.本院HIS故障,
        priority=9,
        evidence_template="本院服务不可达"
    ),
    Rule(
        name="本院HIS故障_进程崩溃",
        patterns=[
            r"进程.*崩溃",
            r"process.*crash",
            r"segmentation fault",
            r"core dumped",
        ],
        category=FaultCategory.本院HIS故障,
        priority=8,
        evidence_template="进程异常"
    ),

    # 网络问题规则
    Rule(
        name="网络问题_连接超时",
        patterns=[
            r"连接超?时?",
            r"connection.*timeout",
            r"Connect Timeout",
            r"网络.*超?时?",
            r"timeout.*while.*connect",
        ],
        category=FaultCategory.网络问题,
        priority=8,
        evidence_template="网络连接超时"
    ),
    Rule(
        name="网络问题_DNS解析",
        patterns=[
            r"DNS.*解析.*失败",
            r"DNS.*fail",
            r"name or service not known",
            r"getaddrinfo.*failed",
        ],
        category=FaultCategory.网络问题,
        priority=9,
        evidence_template="DNS解析失败"
    ),
    Rule(
        name="网络问题_连接拒绝",
        patterns=[
            r"connection.*refused",
            r"连接被拒绝",
            r"Connection refused",
            r"无法连接",
        ],
        category=FaultCategory.网络问题,
        priority=7,
        evidence_template="连接被拒绝"
    ),
    Rule(
        name="网络问题_路由异常",
        patterns=[
            r"路由.*异常",
            r"network.*error",
            r"No route to host",
            r"网络不可达",
            r"Network is unreachable",
        ],
        category=FaultCategory.网络问题,
        priority=8,
        evidence_template="网络路由异常"
    ),

    # 对方系统故障规则
    Rule(
        name="对方系统故障_服务拒绝",
        patterns=[
            r"对方.*服务.*拒绝",
            r"对方.*响应.*超?时?",
            r"对方系统.*不可达",
            r"upstream.*reject",
            r"对方.*连接.*失败",
            r"对方.*超时",
        ],
        category=FaultCategory.对方系统故障,
        priority=9,
        evidence_template="对方系统故障"
    ),
    Rule(
        name="对方系统故障_返回错误",
        patterns=[
            r"对方.*返回.*错误",
            r"对方.*Error",
            r"upstream.*error",
            r"remote.*error",
            r"外部系统.*错误",
        ],
        category=FaultCategory.对方系统故障,
        priority=8,
        evidence_template="对方返回错误"
    ),
    Rule(
        name="对方系统故障_医保平台",
        patterns=[
            r"医保平台.*超时",
            r"医保平台.*不可达",
            r"医保.*连接.*失败",
            r"医保.*响应.*错误",
        ],
        category=FaultCategory.对方系统故障,
        priority=10,
        evidence_template="医保平台故障"
    ),
    Rule(
        name="对方系统故障_LIS系统",
        patterns=[
            r"LIS.*超时",
            r"LIS.*不可达",
            r"检验系统.*连接.*失败",
            r"LIS.*返回.*错误",
        ],
        category=FaultCategory.对方系统故障,
        priority=10,
        evidence_template="LIS系统故障"
    ),
    Rule(
        name="对方系统故障_PACS系统",
        patterns=[
            r"PACS.*超时",
            r"PACS.*不可达",
            r"影像系统.*连接.*失败",
            r"PACS.*返回.*错误",
        ],
        category=FaultCategory.对方系统故障,
        priority=10,
        evidence_template="PACS系统故障"
    ),
]


class RuleClassifier:
    """规则分类引擎"""

    def __init__(self, rules: list[Rule] | None = None):
        """
        初始化分类引擎

        Args:
            rules: 规则列表，默认使用内置规则库
        """
        if rules is None:
            self.rules = list(BUILTIN_RULES)
        else:
            self.rules = rules
        # 按优先级降序排序
        self.rules.sort(key=lambda r: r.priority, reverse=True)

    def add_rule(self, rule: Rule) -> None:
        """添加规则"""
        self.rules.append(rule)
        self.rules.sort(key=lambda r: r.priority, reverse=True)

    def load_rules_from_dict(self, rules_data: list[dict[str, Any]]) -> None:
        """
        从字典列表加载规则

        Args:
            rules_data: 规则数据列表
        """
        for rd in rules_data:
            try:
                rule = Rule(
                    name=rd.get("name", "unnamed"),
                    patterns=rd.get("patterns", []),
                    category=FaultCategory(rd.get("category", "未知待查")),
                    priority=rd.get("priority", 0),
                    evidence_template=rd.get("evidence_template", ""),
                )
                self.add_rule(rule)
            except (ValueError, KeyError):
                continue

    def classify(self, message: str) -> tuple[FaultCategory, list[str], str | None]:
        """
        对日志消息进行分类

        Args:
            message: 日志消息内容

        Returns:
            (分类结果, 证据列表, 匹配的规则名)
        """
        for rule in self.rules:
            matched, evidence = rule.match(message)
            if matched:
                return rule.category, evidence, rule.name

        # 没有匹配任何规则
        return FaultCategory.未知待查, [], None

    def get_rule_by_name(self, name: str) -> Rule | None:
        """根据名称获取规则"""
        for rule in self.rules:
            if rule.name == name:
                return rule
        return None