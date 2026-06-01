"""
数据模型定义
"""
from datetime import datetime
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class InterfaceType(str, Enum):
    """接口类型枚举"""
    HIS = "HIS"
    医保平台 = "医保平台"
    LIS = "LIS"
    PACS = "PACS"
    其他 = "其他"


class FaultCategory(str, Enum):
    """故障分类枚举"""
    本院HIS故障 = "本院HIS故障"
    网络问题 = "网络问题"
    对方系统故障 = "对方系统故障"
    未知待查 = "未知待查"


class Severity(str, Enum):
    """严重程度枚举"""
    低 = "低"
    中 = "中"
    高 = "高"
    严重 = "严重"


class LogEntry(BaseModel):
    """日志条目模型"""
    timestamp: datetime = Field(default_factory=datetime.now)
    source_system: str = ""
    interface_type: InterfaceType = InterfaceType.其他
    log_level: str = "INFO"
    message: str = ""
    raw_content: str = ""
    patient_ids: list[str] = Field(default_factory=list)
    request_id: Optional[str] = None

    @field_validator("patient_ids", mode="before")
    @classmethod
    def parse_patient_ids(cls, v: Any) -> list[str]:
        """解析 patient_ids 字段，支持列表或逗号分隔字符串"""
        if isinstance(v, str):
            return [pid.strip() for pid in v.split(",") if pid.strip()]
        if isinstance(v, list):
            return [str(pid).strip() for pid in v if pid]
        return []

    @field_validator("timestamp", mode="before")
    @classmethod
    def parse_timestamp(cls, v: Any) -> datetime:
        """解析时间戳字段，支持多种格式"""
        if isinstance(v, datetime):
            return v
        if isinstance(v, str):
            # 尝试多种时间格式
            formats = [
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
                "%Y-%m-%d %H:%M:%S.%f",
                "%Y-%m-%dT%H:%M:%S.%fZ",
            ]
            for fmt in formats:
                try:
                    return datetime.strptime(v, fmt)
                except ValueError:
                    continue
            # 如果都无法解析，返回当前时间
            return datetime.now()
        return datetime.now()

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "timestamp": self.timestamp.isoformat(),
            "source_system": self.source_system,
            "interface_type": self.interface_type.value,
            "log_level": self.log_level,
            "message": self.message,
            "raw_content": self.raw_content,
            "patient_ids": self.patient_ids,
            "request_id": self.request_id,
        }


class ClassificationResult(BaseModel):
    """分类结果模型"""
    category: FaultCategory = FaultCategory.未知待查
    confidence: float = 0.0
    evidence: list[str] = Field(default_factory=list)
    rule_applied: Optional[str] = None
    llm_assisted: bool = False

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "category": self.category.value,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "rule_applied": self.rule_applied,
            "llm_assisted": self.llm_assisted,
        }


class ImpactAssessmentResult(BaseModel):
    """影响评估结果模型"""
    affected_operations: int = 0
    affected_patients: int = 0
    timeout_rate: float = 0.0
    severity: Severity = Severity.低
    estimated_recovery_time: Optional[int] = None  # 分钟

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "affected_operations": self.affected_operations,
            "affected_patients": self.affected_patients,
            "timeout_rate": self.timeout_rate,
            "severity": self.severity.value,
            "estimated_recovery_time": self.estimated_recovery_time,
        }