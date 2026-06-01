"""
分类置信度计算模块
综合规则匹配度+证据充分度计算分类置信度
"""
from src.models import ClassificationResult, FaultCategory


class ConfidenceCalculator:
    """分类置信度计算器"""

    def __init__(
        self,
        rule_match_weight: float = 0.6,
        evidence_weight: float = 0.4,
        low_confidence_threshold: float = 0.5,
    ):
        """
        初始化置信度计算器

        Args:
            rule_match_weight: 规则匹配得分权重
            evidence_weight: 证据充分度权重
            low_confidence_threshold: 低置信度阈值，低于此值标记为「未知待查」
        """
        self.rule_match_weight = rule_match_weight
        self.evidence_weight = evidence_weight
        self.low_confidence_threshold = low_confidence_threshold

    def calculate_evidence_score(self, evidence: list[str]) -> float:
        """
        计算证据充分度得分

        评估标准：
        - 有1条证据：0.3分
        - 有2条证据：0.5分
        - 有3条及以上证据：0.7分
        - 证据字段非空（有条目）则额外加0.1分

        Args:
            evidence: 证据列表

        Returns:
            证据得分 (0.0 - 1.0)
        """
        if not evidence:
            return 0.0

        count = len(evidence)
        if count == 1:
            base_score = 0.3
        elif count == 2:
            base_score = 0.5
        else:
            base_score = 0.7

        # 证据字段非空额外加分
        extra_score = 0.1

        return min(base_score + extra_score, 1.0)

    def calculate_rule_match_score(self, matched: bool, priority: int = 0) -> float:
        """
        计算规则匹配得分

        基于规则是否匹配及其优先级计算得分

        Args:
            matched: 是否匹配
            priority: 规则优先级 (0-10)

        Returns:
            规则匹配得分 (0.0 - 1.0)
        """
        if not matched:
            return 0.0

        # 优先级映射到分数：0->0.3, 5->0.65, 10->1.0
        # 使用线性映射
        normalized_priority = min(max(priority, 0), 10) / 10.0
        score = 0.3 + normalized_priority * 0.7

        return min(score, 1.0)

    def adjust_for_conflict(
        self,
        confidence: float,
        num_matching_rules: int,
    ) -> float:
        """
        调整多规则冲突时的置信度

        当多条规则匹配同一日志时，降低置信度以反映不确定性

        Args:
            confidence: 原始置信度
            num_matching_rules: 匹配规则数量

        Returns:
            调整后的置信度
        """
        if num_matching_rules <= 1:
            return confidence

        # 多规则冲突惩罚：每多一条规则降低10%置信度
        penalty = 1.0 - (0.1 * (num_matching_rules - 1))
        adjusted = confidence * penalty

        return max(adjusted, 0.1)  # 最低不低于0.1

    def calculate_confidence(
        self,
        matched: bool,
        evidence: list[str],
        priority: int = 0,
        num_matching_rules: int = 1,
    ) -> float:
        """
        计算综合置信度

        公式: confidence = rule_match_score * rule_match_weight + evidence_score * evidence_weight

        Args:
            matched: 规则是否匹配
            evidence: 证据列表
            priority: 匹配规则的优先级
            num_matching_rules: 匹配规则数量（用于冲突调整）

        Returns:
            综合置信度 (0.0 - 1.0)
        """
        # 计算各部分得分
        rule_score = self.calculate_rule_match_score(matched, priority)
        evidence_score = self.calculate_evidence_score(evidence)

        # 综合计算
        confidence = rule_score * self.rule_match_weight + evidence_score * self.evidence_weight

        # 多规则冲突调整
        confidence = self.adjust_for_conflict(confidence, num_matching_rules)

        return round(confidence, 3)

    def is_low_confidence(self, confidence: float) -> bool:
        """
        判断是否为低置信度

        Args:
            confidence: 置信度值

        Returns:
            True if confidence < threshold
        """
        return confidence < self.low_confidence_threshold

    def should_mark_unknown(self, confidence: float) -> bool:
        """
        判断是否应该标记为「未知待查」

        Args:
            confidence: 置信度值

        Returns:
            True if confidence is below threshold
        """
        return self.is_low_confidence(confidence)


def calculate_classification_confidence(
    category: FaultCategory,
    evidence: list[str],
    priority: int = 0,
    num_matching_rules: int = 1,
    rule_matched: bool = True,
) -> float:
    """
    便捷函数：计算分类置信度

    Args:
        category: 分类结果
        evidence: 证据列表
        priority: 规则优先级
        num_matching_rules: 匹配规则数量
        rule_matched: 是否有规则匹配

    Returns:
        置信度值
    """
    calculator = ConfidenceCalculator()
    confidence = calculator.calculate_confidence(
        matched=rule_matched,
        evidence=evidence,
        priority=priority,
        num_matching_rules=num_matching_rules,
    )

    # 如果分类结果是「未知待查」且置信度低于阈值，返回0.5
    if category == FaultCategory.未知待查 and calculator.should_mark_unknown(confidence):
        return 0.5

    return confidence