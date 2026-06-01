"""
影响评估引擎模块
计算受影响操作数/患者数/超时率/严重程度/预计恢复时间
"""
from dataclasses import dataclass
from typing import Optional

from src.models import LogEntry, ImpactAssessmentResult, Severity


# 超时相关日志级别关键词
TIMEOUT_KEYWORDS = [
    "timeout", "超时", "连接超时", "响应超时", "请求超时",
    "timed out", "connection timeout", "request timeout"
]


def is_timeout_log(log_entry: LogEntry) -> bool:
    """判断日志是否为超时相关"""
    message_lower = log_entry.message.lower()
    return any(kw.lower() in message_lower for kw in TIMEOUT_KEYWORDS)


@dataclass
class TimeoutStats:
    """超时统计数据"""
    total_requests: int = 0
    timeout_count: int = 0
    timeout_rate: float = 0.0

    def calculate_rate(self) -> float:
        """计算超时率"""
        if self.total_requests == 0:
            return 0.0
        self.timeout_rate = self.timeout_count / self.total_requests
        return self.timeout_rate


class ImpactCalculator:
    """影响评估计算器"""

    def __init__(self, severity_thresholds: Optional[dict] = None):
        """
        初始化影响评估计算器

        Args:
            severity_thresholds: 严重程度阈值配置
                默认: {
                    'high_timeout_rate': 0.3,   # >30% 超时率
                    'medium_patients': 10,      # >10 患者
                    'high_patients': 50,        # >50 患者
                    'critical_patients': 200   # >200 患者
                }
        """
        self.severity_thresholds = severity_thresholds or {
            'high_timeout_rate': 0.3,
            'medium_patients': 10,
            'high_patients': 50,
            'critical_patients': 200,
        }

    def assess_single(self, log_entry: LogEntry) -> ImpactAssessmentResult:
        """
        评估单条日志的影响

        Args:
            log_entry: 日志条目

        Returns:
            ImpactAssessmentResult
        """
        affected_ops = 1  # 单条日志默认影响1个操作
        patient_ids = log_entry.patient_ids or []
        affected_patients = len(set(patient_ids)) if patient_ids else 0

        # 判断是否为超时
        is_timeout = is_timeout_log(log_entry)
        timeout_rate = 1.0 if is_timeout else 0.0

        # 计算严重程度
        severity = self._calculate_severity(timeout_rate, affected_patients)

        # 估算恢复时间（分钟）
        recovery_time = self._estimate_recovery_time(timeout_rate, severity)

        return ImpactAssessmentResult(
            affected_operations=affected_ops,
            affected_patients=affected_patients,
            timeout_rate=timeout_rate,
            severity=severity,
            estimated_recovery_time=recovery_time,
        )

    def _calculate_severity(self, timeout_rate: float, affected_patients: int) -> Severity:
        """
        计算严重程度

        规则：
        - 超时率 > 30% 或 影响患者 > 200：严重
        - 超时率 10%-30% 或 影响患者 50-200：高
        - 超时率 5%-10% 或 影响患者 10-50：中
        - 其他：低
        """
        thresholds = self.severity_thresholds

        # 严重判断
        if timeout_rate > thresholds['high_timeout_rate'] or affected_patients > thresholds['critical_patients']:
            return Severity.严重

        # 高判断
        if timeout_rate > thresholds['high_timeout_rate'] / 2 or affected_patients > thresholds['high_patients']:
            return Severity.高

        # 中判断
        if timeout_rate > 0.05 or affected_patients > thresholds['medium_patients']:
            return Severity.中

        return Severity.低

    def _estimate_recovery_time(self, timeout_rate: float, severity: Severity) -> int:
        """
        估算恢复时间（分钟）

        基于超时率和严重程度估算
        """
        base_times = {
            Severity.低: 5,
            Severity.中: 15,
            Severity.高: 30,
            Severity.严重: 60,
        }

        base_time = base_times.get(severity, 15)

        # 超时率高则增加恢复时间
        if timeout_rate > 0.5:
            base_time *= 2
        elif timeout_rate > 0.3:
            base_time *= 1.5

        return int(base_time)


class ImpactAggregator:
    """批量日志影响聚合器"""

    def __init__(self):
        """初始化聚合器"""
        self.logs: list[LogEntry] = []
        self.timeout_stats = TimeoutStats()

    def add(self, log_entry: LogEntry) -> None:
        """添加日志条目"""
        self.logs.append(log_entry)
        self.timeout_stats.total_requests += 1
        if is_timeout_log(log_entry):
            self.timeout_stats.timeout_count += 1

    def add_batch(self, log_entries: list[LogEntry]) -> None:
        """批量添加日志条目"""
        for entry in log_entries:
            self.add(entry)

    def aggregate(self) -> ImpactAssessmentResult:
        """
        聚合计算总体影响评估

        Returns:
            ImpactAssessmentResult
        """
        if not self.logs:
            return ImpactAssessmentResult()

        # 统计受影响操作数
        total_operations = len(self.logs)

        # 收集所有患者ID并去重
        all_patient_ids: set[str] = set()
        for log in self.logs:
            if log.patient_ids:
                all_patient_ids.update(log.patient_ids)

        # 计算超时率
        timeout_rate = self.timeout_stats.calculate_rate()

        # 计算严重程度
        calculator = ImpactCalculator()
        severity = calculator._calculate_severity(timeout_rate, len(all_patient_ids))

        # 估算恢复时间
        recovery_time = calculator._estimate_recovery_time(timeout_rate, severity)

        return ImpactAssessmentResult(
            affected_operations=total_operations,
            affected_patients=len(all_patient_ids),
            timeout_rate=round(timeout_rate, 3),
            severity=severity,
            estimated_recovery_time=recovery_time,
        )

    def get_stats_by_category(self) -> dict[str, int]:
        """按分类统计日志数量"""
        stats: dict[str, int] = {}
        for log in self.logs:
            cat = log.interface_type.value
            stats[cat] = stats.get(cat, 0) + 1
        return stats

    def clear(self) -> None:
        """清空聚合器"""
        self.logs.clear()
        self.timeout_stats = TimeoutStats()


def assess_impact(log_entry: LogEntry) -> ImpactAssessmentResult:
    """
    便捷函数：评估单条日志影响

    Args:
        log_entry: 日志条目

    Returns:
        ImpactAssessmentResult
    """
    calculator = ImpactCalculator()
    return calculator.assess_single(log_entry)


def aggregate_impact(log_entries: list[LogEntry]) -> ImpactAssessmentResult:
    """
    便捷函数：聚合评估多条日志影响

    Args:
        log_entries: 日志条目列表

    Returns:
        ImpactAssessmentResult
    """
    aggregator = ImpactAggregator()
    aggregator.add_batch(log_entries)
    return aggregator.aggregate()