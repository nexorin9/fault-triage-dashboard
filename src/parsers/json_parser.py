"""
JSON格式日志解析器
"""
import json
from datetime import datetime
from typing import Any

from .base import LogParser, ParserError


class JSONLogParser(LogParser):
    """JSON格式日志解析器"""

    def __init__(self, name: str = "json"):
        super().__init__(name)

    def detect_format(self, line: str) -> bool:
        """检测是否为JSON格式"""
        line = line.strip()
        if not line:
            return False
        # JSON行通常以 { 开头
        if line.startswith("{") and line.endswith("}"):
            try:
                json.loads(line)
                return True
            except json.JSONDecodeError:
                return False
        return False

    def parse_line(self, line: str) -> dict[str, Any] | None:
        """
        解析单行JSON日志

        Args:
            line: JSON日志行内容

        Returns:
            解析后的字典，若解析失败返回 None
        """
        line = line.strip()
        if not line:
            return None

        try:
            data = json.loads(line)
            if not isinstance(data, dict):
                return None

            # 标准化字段映射
            normalized = self._normalize_fields(data)
            return normalized
        except json.JSONDecodeError as e:
            raise ParserError(
                message=f"JSON解析失败: {e}",
                parser_name=self.name,
                line_content=line[:200]
            )

    def parse_file(self, file_path: str) -> list[dict[str, Any]]:
        """
        批量解析JSON文件/流

        Args:
            file_path: 日志文件路径

        Returns:
            解析后的字典列表
        """
        results = []
        with open(file_path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    result = self.parse_line(line)
                    if result:
                        result["_line_num"] = line_num
                        results.append(result)
                except ParserError:
                    # 跳过解析失败的行，继续处理
                    continue
        return results

    def _normalize_fields(self, data: dict[str, Any]) -> dict[str, Any]:
        """标准化字段映射，支持多种JSON格式"""
        normalized = {}

        # 时间戳字段映射
        timestamp_fields = [
            "timestamp", "time", "datetime", "date", "@timestamp",
            "ts", "log_time", "created_at"
        ]
        for field in timestamp_fields:
            if field in data:
                normalized["timestamp"] = data[field]
                break

        # 源系统字段映射
        source_fields = [
            "source_system", "source", "system", "host", "hostname",
            "app_name", "service", "source_system"
        ]
        for field in source_fields:
            if field in data:
                normalized["source_system"] = data[field]
                break

        # 接口类型字段映射
        interface_fields = [
            "interface_type", "interface", "type", "interfaceType",
            "integration_type"
        ]
        for field in interface_fields:
            if field in data:
                normalized["interface_type"] = data[field]
                break

        # 日志级别字段映射
        level_fields = [
            "log_level", "level", "severity", "log_level", "loglevel"
        ]
        for field in level_fields:
            if field in data:
                normalized["log_level"] = data[field]
                break

        # 消息字段映射
        message_fields = [
            "message", "msg", "content", "description", "error", "error_msg",
            "error_message", "detail"
        ]
        for field in message_fields:
            if field in data:
                normalized["message"] = data[field]
                break

        # 原始内容
        normalized["raw_content"] = json.dumps(data, ensure_ascii=False)

        # 患者ID字段映射
        patient_id_fields = [
            "patient_ids", "patient_id", "patientIds", "patient",
            "patient_id", "patient_ids"
        ]
        for field in patient_id_fields:
            if field in data:
                normalized["patient_ids"] = data[field]
                break

        # 请求ID字段映射
        request_id_fields = [
            "request_id", "requestId", "trace_id", "traceId", "correlation_id",
            "id", "message_id"
        ]
        for field in request_id_fields:
            if field in data:
                normalized["request_id"] = data[field]
                break

        return normalized