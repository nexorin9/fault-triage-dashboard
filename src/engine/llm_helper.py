"""
弱LLM辅助模块
用于分类决策支持（给定选项选择）和告警措辞生成
"""
import os
from dataclasses import dataclass
from typing import Optional

from src.models import ClassificationResult, FaultCategory, ImpactAssessmentResult


@dataclass
class LLMConfig:
    """LLM配置"""
    api_type: str = "mock"  # openai / anthropic / mock
    api_key_env: str = "OPENAI_API_KEY"
    model: str = "gpt-4o-mini"
    base_url: Optional[str] = None
    temperature: float = 0.1
    max_tokens: int = 256


class LLMHelper:
    """弱LLM辅助类"""

    def __init__(self, config: Optional[LLMConfig] = None):
        """
        初始化LLM辅助模块

        Args:
            config: LLM配置，默认使用mock模式
        """
        self.config = config or LLMConfig()
        self._client = None

    def _get_client(self):
        """获取LLM客户端（延迟初始化）"""
        if self._client is not None:
            return self._client

        api_type = self.config.api_type.lower()
        api_key = os.environ.get(self.config.api_key_env)

        if api_type == "openai":
            try:
                from openai import OpenAI
                self._client = OpenAI(api_key=api_key, base_url=self.config.base_url)
            except ImportError:
                raise RuntimeError("openai package not installed")
        elif api_type == "anthropic":
            try:
                from anthropic import Anthropic
                self._client = Anthropic(api_key=api_key, base_url=self.config.base_url)
            except ImportError:
                raise RuntimeError("anthropic package not installed")
        else:
            self._client = None
        return self._client

    def _mock_classify(self, message: str, options: list[FaultCategory]) -> FaultCategory:
        """
        Mock分类：基于简单启发式规则选择分类

        Args:
            message: 日志消息
            options: 可选分类列表

        Returns:
            选择的分类
        """
        message_lower = message.lower()

        # 简单启发式映射
        hints = {
            FaultCategory.本院HIS故障: ["本院", "his", "数据库", "oracle", "sql server", "redis", "mongodb"],
            FaultCategory.网络问题: ["网络", "dns", "连接超时", "connection timeout", "路由", "network"],
            FaultCategory.对方系统故障: ["对方", "医保平台", "lis", "pacs", "upstream", "外部系统"],
        }

        scores = {cat: 0 for cat in options}
        for cat, keywords in hints.items():
            if cat in options:
                for kw in keywords:
                    if kw.lower() in message_lower:
                        scores[cat] += 1

        # 选择得分最高的
        best_cat = options[0]
        best_score = -1
        for cat in options:
            if scores[cat] > best_score:
                best_score = scores[cat]
                best_cat = cat

        return best_cat

    def _mock_generate_alert(
        self,
        category: FaultCategory,
        impact: ImpactAssessmentResult,
        evidence: list[str],
    ) -> str:
        """
        Mock告警措辞生成

        Args:
            category: 分类结果
            impact: 影响评估
            evidence: 证据列表

        Returns:
            告警措辞
        """
        severity_str = impact.severity.value
        ops_str = f"{impact.affected_operations}次操作"
        patients_str = f"{impact.affected_patients}位患者"

        category_desc = {
            FaultCategory.本院HIS故障: "本院HIS系统故障",
            FaultCategory.网络问题: "网络连接异常",
            FaultCategory.对方系统故障: "对方系统故障",
            FaultCategory.未知待查: "未知待查",
        }.get(category, "未知")

        evidence_str = "、".join(evidence[:3]) if evidence else "无明确证据"

        template = f"【{severity_str}】{category_desc}，影响{ops_str}、{patients_str}。关键证据：{evidence_str}。请{self._suggest_action(category)}"

        return template

    def _suggest_action(self, category: FaultCategory) -> str:
        """根据分类给出建议操作"""
        suggestions = {
            FaultCategory.本院HIS故障: "检查本院HIS服务状态和数据库连接",
            FaultCategory.网络问题: "检查网络连通性和DNS配置",
            FaultCategory.对方系统故障: "联系对方系统管理员确认",
            FaultCategory.未知待查: "进一步排查日志来源和关联事件",
        }
        return suggestions.get(category, "排查处理")

    def classify_with_options(
        self,
        message: str,
        options: list[FaultCategory],
        rule_category: Optional[FaultCategory] = None,
        rule_confidence: float = 0.0,
    ) -> ClassificationResult:
        """
        给定日志+分类选项，由LLM选择最可能分类
        仅在规则无法判断时调用（置信度低于阈值）

        Args:
            message: 日志消息
            options: 可选分类列表
            rule_category: 规则初步分类（可为None）
            rule_confidence: 规则置信度

        Returns:
            分类结果（含LLM辅助标记）
        """
        # 如果规则置信度足够，直接返回规则结果
        if rule_confidence >= 0.5:
            return ClassificationResult(
                category=rule_category or FaultCategory.未知待查,
                confidence=rule_confidence,
                evidence=[],
                rule_applied=None,
                llm_assisted=False,
            )

        # 使用mock LLM
        if self.config.api_type == "mock":
            chosen = self._mock_classify(message, options)
            return ClassificationResult(
                category=chosen,
                confidence=0.6,
                evidence=["mock_llm_selection"],
                rule_applied=None,
                llm_assisted=True,
            )

        # 真实LLM调用
        client = self._get_client()
        options_str = " / ".join([o.value for o in options])

        prompt = f"""根据以下日志消息，从给定选项中选择最可能的故障分类。

日志消息: {message}

可选分类: {options_str}

请只回复一个分类名称，不要解释。"""

        try:
            if self.config.api_type == "openai":
                response = client.chat.completions.create(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
                chosen_name = response.choices[0].message.content.strip()
            else:
                response = client.messages.create(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
                chosen_name = response.content[0].text.strip()

            # 解析选择
            for opt in options:
                if opt.value in chosen_name or chosen_name in opt.value:
                    return ClassificationResult(
                        category=opt,
                        confidence=0.7,
                        evidence=["llm_selection"],
                        rule_applied=None,
                        llm_assisted=True,
                    )

        except Exception:
            pass

        # 降级到mock
        chosen = self._mock_classify(message, options)
        return ClassificationResult(
            category=chosen,
            confidence=0.5,
            evidence=["mock_fallback"],
            rule_applied=None,
            llm_assisted=True,
        )

    def generate_alert_message(
        self,
        category: FaultCategory,
        impact: ImpactAssessmentResult,
        evidence: Optional[list[str]] = None,
        template: Optional[str] = None,
    ) -> str:
        """
        生成告警措辞

        Args:
            category: 分类结果
            impact: 影响评估
            evidence: 证据列表（可选）
            template: 自定义模板（可选）

        Returns:
            告警文字
        """
        evidence = evidence or []

        # 使用mock生成
        if self.config.api_type == "mock":
            return self._mock_generate_alert(category, impact, evidence)

        # 模板优先
        if template:
            return template.format(
                severity=impact.severity.value,
                category=category.value,
                operations=impact.affected_operations,
                patients=impact.affected_patients,
                evidence="、".join(evidence),
            )

        # 真实LLM调用
        client = self._get_client()
        prompt = f"""根据以下信息生成一条简洁的告警通知。

故障分类: {category.value}
严重程度: {impact.severity.value}
影响操作数: {impact.affected_operations}
影响患者数: {impact.affected_patients}
证据: {', '.join(evidence) if evidence else '无'}

要求：
- 简洁明了，不超过50字
- 包含关键信息和处理建议
- 使用中文医院信息科常用表述"""

        try:
            if self.config.api_type == "openai":
                response = client.chat.completions.create(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
                return response.choices[0].message.content.strip()
            else:
                response = client.messages.create(
                    model=self.config.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                )
                return response.content[0].text.strip()
        except Exception:
            pass

        # 降级到mock
        return self._mock_generate_alert(category, impact, evidence)


def create_llm_helper(
    api_type: str = "mock",
    api_key_env: str = "OPENAI_API_KEY",
    model: str = "gpt-4o-mini",
) -> LLMHelper:
    """
    便捷工厂函数：创建LLM辅助模块

    Args:
        api_type: API类型 (openai/anthropic/mock)
        api_key_env: API密钥环境变量名
        model: 模型名称

    Returns:
        LLMHelper实例
    """
    config = LLMConfig(
        api_type=api_type,
        api_key_env=api_key_env,
        model=model,
    )
    return LLMHelper(config)