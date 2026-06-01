"""
综合分类流水线
将解析器、规则引擎、置信度计算、LLM辅助、影响评估串联为完整处理流程
"""
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from src.models import (
    ClassificationResult,
    FaultCategory,
    ImpactAssessmentResult,
    LogEntry,
)
from src.parsers.registry import ParserRegistry
from src.engine.rule_classifier import RuleClassifier
from src.engine.confidence import ConfidenceCalculator
from src.engine.llm_helper import LLMHelper, LLMConfig


logger = logging.getLogger(__name__)


@dataclass
class PipelineConfig:
    """流水线配置"""
    enable_llm: bool = False  # 是否启用LLM辅助
    low_confidence_threshold: float = 0.5  # 低置信度阈值
    rule_match_weight: float = 0.6  # 规则匹配权重
    evidence_weight: float = 0.4  # 证据充分度权重


@dataclass
class PipelineStats:
    """流水线统计"""
    total_logs: int = 0
    parse_time: float = 0.0
    classify_time: float = 0.0
    impact_time: float = 0.0
    llm_time: float = 0.0
    total_time: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_logs": self.total_logs,
            "parse_time": round(self.parse_time, 4),
            "classify_time": round(self.classify_time, 4),
            "impact_time": round(self.impact_time, 4),
            "llm_time": round(self.llm_time, 4),
            "total_time": round(self.total_time, 4),
        }


@dataclass
class TriageResult:
    """单条日志的完整分类结果"""
    log_entry: LogEntry
    classification: ClassificationResult
    impact: ImpactAssessmentResult
    alert_message: str = ""
    processing_time: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "log_entry": self.log_entry.to_dict(),
            "classification": self.classification.to_dict(),
            "impact": self.impact.to_dict(),
            "alert_message": self.alert_message,
            "processing_time": round(self.processing_time, 4),
        }


class FaultTriagePipeline:
    """故障分类流水线"""

    def __init__(self, config: Optional[PipelineConfig] = None):
        """
        初始化流水线

        Args:
            config: 流水线配置，默认使用默认配置
        """
        self.config = config or PipelineConfig()
        self.parser_registry = ParserRegistry.get_instance()
        self.rule_classifier = RuleClassifier()
        self.confidence_calculator = ConfidenceCalculator(
            rule_match_weight=self.config.rule_match_weight,
            evidence_weight=self.config.evidence_weight,
            low_confidence_threshold=self.config.low_confidence_threshold,
        )
        self.llm_helper = LLMHelper()
        self.stats = PipelineStats()
        self._logs: list[TriageResult] = []

    def parse(self, raw_line: str) -> Optional[LogEntry]:
        """
        解析日志行

        Args:
            raw_line: 原始日志行

        Returns:
            LogEntry 或 None（解析失败时）
        """
        try:
            parsed = self.parser_registry.parse_with_autodetect(raw_line)
            if parsed is None:
                return None
            return LogEntry(**parsed)
        except Exception as e:
            logger.warning(f"解析失败: {e}, 内容: {raw_line[:100]}")
            return None

    def classify(
        self,
        log_entry: LogEntry,
        llm_fallback: bool = False,
    ) -> ClassificationResult:
        """
        对日志进行分类

        Args:
            log_entry: 日志条目
            llm_fallback: 是否允许LLM辅助（当规则无法判断时）

        Returns:
            ClassificationResult
        """
        category, evidence, rule_name = self.rule_classifier.classify(log_entry.message)

        # 计算置信度
        priority = 0
        matched = category != FaultCategory.未知待查
        if matched and rule_name:
            rule = self.rule_classifier.get_rule_by_name(rule_name)
            if rule:
                priority = rule.priority

        confidence = self.confidence_calculator.calculate_confidence(
            matched=matched,
            evidence=evidence,
            priority=priority,
            num_matching_rules=1,
        )

        # 低置信度时是否使用LLM辅助
        if llm_fallback and self.confidence_calculator.should_mark_unknown(confidence):
            options = list(FaultCategory)
            llm_result = self.llm_helper.classify_with_options(
                message=log_entry.message,
                options=options,
                rule_category=category,
                rule_confidence=confidence,
            )
            return llm_result

        return ClassificationResult(
            category=category,
            confidence=confidence,
            evidence=evidence,
            rule_applied=rule_name,
            llm_assisted=False,
        )

    def assess_impact(self, log_entry: LogEntry) -> ImpactAssessmentResult:
        """
        评估日志影响

        Args:
            log_entry: 日志条目

        Returns:
            ImpactAssessmentResult
        """
        from src.engine.impact_calculator import ImpactCalculator
        calculator = ImpactCalculator()
        return calculator.assess_single(log_entry)

    def format_output(
        self,
        log_entry: LogEntry,
        classification: ClassificationResult,
        impact: ImpactAssessmentResult,
    ) -> str:
        """
        格式化输出告警措辞

        Args:
            log_entry: 日志条目
            classification: 分类结果
            impact: 影响评估

        Returns:
            告警措辞
        """
        return self.llm_helper.generate_alert_message(
            category=classification.category,
            impact=impact,
            evidence=classification.evidence,
        )

    def process_single(
        self,
        raw_line: str,
        enable_llm: Optional[bool] = None,
    ) -> Optional[TriageResult]:
        """
        处理单条日志

        Args:
            raw_line: 原始日志行
            enable_llm: 是否启用LLM辅助，默认使用配置

        Returns:
            TriageResult 或 None（处理失败时）
        """
        start_time = time.time()

        # 解析
        parse_start = time.time()
        log_entry = self.parse(raw_line)
        self.stats.parse_time += time.time() - parse_start

        if log_entry is None:
            return None

        # 分类
        classify_start = time.time()
        llm_enabled = enable_llm if enable_llm is not None else self.config.enable_llm
        classification = self.classify(log_entry, llm_fallback=llm_enabled)
        self.stats.classify_time += time.time() - classify_start

        # 影响评估
        impact_start = time.time()
        impact = self.assess_impact(log_entry)
        self.stats.impact_time += time.time() - impact_start

        # LLM生成告警措辞
        alert_start = time.time()
        alert_message = ""
        if llm_enabled:
            alert_message = self.format_output(log_entry, classification, impact)
        else:
            alert_message = self.llm_helper._mock_generate_alert(
                classification.category, impact, classification.evidence
            )
        self.stats.llm_time += time.time() - alert_start

        self.stats.total_logs += 1
        self.stats.total_time += time.time() - start_time

        result = TriageResult(
            log_entry=log_entry,
            classification=classification,
            impact=impact,
            alert_message=alert_message,
            processing_time=time.time() - start_time,
        )
        self._logs.append(result)
        return result

    def process_batch(
        self,
        raw_lines: list[str],
        enable_llm: Optional[bool] = None,
    ) -> list[TriageResult]:
        """
        批量处理日志

        Args:
            raw_lines: 原始日志行列表
            enable_llm: 是否启用LLM辅助

        Returns:
            TriageResult列表
        """
        results = []
        for line in raw_lines:
            result = self.process_single(line, enable_llm=enable_llm)
            if result:
                results.append(result)
        return results

    def process_file(
        self,
        file_path: str,
        enable_llm: Optional[bool] = None,
    ) -> list[TriageResult]:
        """
        处理日志文件

        Args:
            file_path: 日志文件路径
            enable_llm: 是否启用LLM辅助

        Returns:
            TriageResult列表
        """
        raw_lines: list[str] = []
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line:
                    raw_lines.append(line)

        logger.info(f"从文件 {file_path} 读取了 {len(raw_lines)} 条日志")
        return self.process_batch(raw_lines, enable_llm=enable_llm)

    def get_results(self) -> list[TriageResult]:
        """获取所有处理结果"""
        return self._logs

    def get_stats(self) -> dict[str, Any]:
        """获取流水线统计"""
        return self.stats.to_dict()

    def clear_results(self) -> None:
        """清空处理结果"""
        self._logs.clear()

    def get_summary(self) -> dict[str, Any]:
        """
        获取处理摘要

        Returns:
            包含分类统计、影响统计的字典
        """
        if not self._logs:
            return {
                "total": 0,
                "by_category": {},
                "by_severity": {},
            }

        by_category: dict[str, int] = {}
        by_severity: dict[str, int] = {}

        for result in self._logs:
            cat = result.classification.category.value
            by_category[cat] = by_category.get(cat, 0) + 1

            sev = result.impact.severity.value
            by_severity[sev] = by_severity.get(sev, 0) + 1

        return {
            "total": len(self._logs),
            "by_category": by_category,
            "by_severity": by_severity,
        }


def create_pipeline(
    enable_llm: bool = False,
    low_confidence_threshold: float = 0.5,
) -> FaultTriagePipeline:
    """
    便捷工厂函数：创建流水线

    Args:
        enable_llm: 是否启用LLM辅助
        low_confidence_threshold: 低置信度阈值

    Returns:
        FaultTriagePipeline实例
    """
    config = PipelineConfig(
        enable_llm=enable_llm,
        low_confidence_threshold=low_confidence_threshold,
    )
    return FaultTriagePipeline(config)