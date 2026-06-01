"""
置信度计算测试
"""
import pytest
from src.engine.confidence import ConfidenceCalculator


class TestConfidenceCalculator:
    """置信度计算器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.calculator = ConfidenceCalculator()

    def test_high_confidence(self):
        """测试高置信度"""
        confidence = self.calculator.calculate_confidence(
            matched=True,
            evidence=["pattern1", "pattern2"],
            priority=10,
            num_matching_rules=2,
        )
        assert confidence > 0.7

    def test_low_confidence_no_evidence(self):
        """测试低置信度（无证据）"""
        confidence = self.calculator.calculate_confidence(
            matched=True,
            evidence=[],
            priority=1,
            num_matching_rules=1,
        )
        assert confidence < 0.7

    def test_should_mark_unknown(self):
        """测试未知标记"""
        assert self.calculator.should_mark_unknown(0.3) is True
        assert self.calculator.should_mark_unknown(0.6) is False

    def test_confidence_formula(self):
        """测试置信度公式"""
        # 规则匹配度高时
        conf1 = self.calculator.calculate_confidence(
            matched=True, evidence=["ev1"], priority=10, num_matching_rules=1
        )
        # 规则匹配度低时
        conf2 = self.calculator.calculate_confidence(
            matched=True, evidence=[], priority=1, num_matching_rules=1
        )
        assert conf1 > conf2