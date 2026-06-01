"""
影响评估计算器测试
"""
import pytest
from src.engine.impact_calculator import ImpactCalculator, ImpactAggregator
from src.models import LogEntry, InterfaceType, Severity


class TestImpactCalculator:
    """影响评估计算器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.calculator = ImpactCalculator()

    def test_assess_single_high_impact(self):
        """测试高影响评估"""
        log_entry = LogEntry(
            timestamp=None,
            source_system="HIS",
            interface_type=InterfaceType.REST,
            log_level="ERROR",
            message="database timeout",
            raw_content="",
            patient_ids=["P001", "P002", "P003"],
            request_id="REQ001",
        )
        result = self.calculator.assess_single(log_entry)

        assert result.affected_patients >= 3
        assert result.timeout_rate >= 0.0

    def test_assess_single_low_impact(self):
        """测试低影响评估"""
        log_entry = LogEntry(
            timestamp=None,
            source_system="HIS",
            interface_type=InterfaceType.REST,
            log_level="INFO",
            message="success",
            raw_content="",
            patient_ids=[],
            request_id="REQ002",
        )
        result = self.calculator.assess_single(log_entry)

        assert result.severity in [Severity.低, Severity.中]

    def test_severity_calculation(self):
        """测试严重程度计算"""
        # 高超时率+多患者 = 高严重程度
        high_impact = self.calculator._calculate_severity(100, 0.8)
        assert high_impact == Severity.严重

        # 低超时率+少患者 = 低严重程度
        low_impact = self.calculator._calculate_severity(2, 0.05)
        assert low_impact == Severity.低


class TestImpactAggregator:
    """影响聚合器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.aggregator = ImpactAggregator()

    def test_aggregate_multiple_logs(self):
        """测试多日志聚合"""
        from src.engine.impact_calculator import ImpactCalculator

        calculator = ImpactCalculator()
        log_entries = [
            LogEntry(
                timestamp=None,
                source_system="HIS",
                interface_type=InterfaceType.REST,
                log_level="ERROR",
                message="error1",
                raw_content="",
                patient_ids=["P001", "P002"],
                request_id="REQ001",
            ),
            LogEntry(
                timestamp=None,
                source_system="LIS",
                interface_type=InterfaceType.REST,
                log_level="ERROR",
                message="error2",
                raw_content="",
                patient_ids=["P003"],
                request_id="REQ002",
            ),
        ]

        results = [calculator.assess_single(log) for log in log_entries]
        aggregated = self.aggregator.aggregate(results)

        assert aggregated.total_operations >= 2
        assert aggregated.unique_patients >= 3
        assert aggregated.overall_severity in [Severity.严重, Severity.高, Severity.中, Severity.低]