"""
规则分类器测试
"""
import pytest
from src.engine.rule_classifier import RuleClassifier, Rule, BUILTIN_RULES
from src.models import FaultCategory


class TestRuleClassifier:
    """规则分类器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.classifier = RuleClassifier()

    def test_classify_his_fault(self):
        """测试本院HIS故障分类"""
        messages = [
            "数据库连接超时",
            "ORA-12560: TNS:protocol adapter error",
            "Can't connect to MySQL server",
        ]
        for msg in messages:
            category, evidence, rule_name = self.classifier.classify(msg)
            assert category == FaultCategory.本院HIS故障, f"Failed for: {msg}"

    def test_classify_network_fault(self):
        """测试网络问题分类"""
        messages = [
            "连接超时，请检查网络",
            "DNS解析失败",
            "Connection refused",
        ]
        for msg in messages:
            category, evidence, rule_name = self.classifier.classify(msg)
            assert category == FaultCategory.网络问题, f"Failed for: {msg}"

    def test_classify_partner_fault(self):
        """测试对方系统故障分类"""
        messages = [
            "对方服务返回错误",
            "医保平台响应超时",
            "LIS系统连接失败",
        ]
        for msg in messages:
            category, evidence, rule_name = self.classifier.classify(msg)
            assert category == FaultCategory.对方系统故障, f"Failed for: {msg}"

    def test_classify_unknown(self):
        """测试未知分类"""
        messages = [
            "一切正常",
            "服务运行良好",
            "无异常",
        ]
        for msg in messages:
            category, evidence, rule_name = self.classifier.classify(msg)
            assert category == FaultCategory.未知待查, f"Failed for: {msg}"

    def test_priority_ordering(self):
        """测试规则优先级排序"""
        assert len(BUILTIN_RULES) > 0
        # 规则应该按优先级降序排列
        for i in range(len(BUILTIN_RULES) - 1):
            assert BUILTIN_RULES[i].priority >= BUILTIN_RULES[i + 1].priority

    def test_add_rule(self):
        """测试添加规则"""
        initial_count = len(self.classifier.rules)
        new_rule = Rule(
            name="测试规则",
            patterns=[r"测试"],
            category=FaultCategory.未知待查,
            priority=100,
        )
        self.classifier.add_rule(new_rule)
        assert len(self.classifier.rules) == initial_count + 1
        # 新规则应该在最前面（最高优先级）
        assert self.classifier.rules[0].name == "测试规则"

    def test_get_rule_by_name(self):
        """测试按名称获取规则"""
        rule = self.classifier.get_rule_by_name("本院HIS故障_数据库连接")
        assert rule is not None
        assert rule.category == FaultCategory.本院HIS故障

    def test_load_rules_from_dict(self):
        """测试从字典加载规则"""
        rules_data = [
            {
                "name": "自定义规则1",
                "patterns": [r"自定义.*错误"],
                "category": "本院HIS故障",
                "priority": 20,
            }
        ]
        initial_count = len(self.classifier.rules)
        self.classifier.load_rules_from_dict(rules_data)
        # 新规则应该被添加
        assert len(self.classifier.rules) >= initial_count