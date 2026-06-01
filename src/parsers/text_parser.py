"""
纯文本日志解析器
支持常见日志格式如 nginx、Apache 以及其他半结构化文本
"""
import re
from datetime import datetime
from typing import Any


from .base import LogParser, ParserError


# 默认正则配置
DEFAULT_TIMESTAMP_PATTERN = r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)"
DEFAULT_LEVEL_PATTERN = r"\b(DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL|TRACE)\b"
DEFAULT_MESSAGE_PATTERN = r"(?:\[.*?\] )?(.*)$"

# 常用日志格式正则
NGINX_LOG_PATTERN = r'^(\S+) - \S+ \[(\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4})\] "(\S+) (\S+) \S+" (\d{3}) (\d+)'

COMMON_LOG_PATTERN = r"^(\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+(\S+)\s+(\S+?)(?:\[(\d+)\])?:?\s*(.*)$"


class TextLogParser(LogParser):
    """纯文本格式日志解析器"""

    def __init__(
        self,
        name: str = "text",
        timestamp_pattern: str = DEFAULT_TIMESTAMP_PATTERN,
        level_pattern: str = DEFAULT_LEVEL_PATTERN,
        message_pattern: str = DEFAULT_MESSAGE_PATTERN,
    ):
        """
        初始化纯文本解析器

        Args:
            name: 解析器名称
            timestamp_pattern: 时间戳正则表达式
            level_pattern: 日志级别正则表达式
            message_pattern: 消息内容正则表达式
        """
        super().__init__(name)
        self.timestamp_pattern = timestamp_pattern
        self.level_pattern = level_pattern
        self.message_pattern = message_pattern

        self.ts_re = re.compile(timestamp_pattern)
        self.level_re = re.compile(level_pattern, re.IGNORECASE)
        self.msg_re = re.compile(message_pattern)

    def detect_format(self, line: str) -> bool:
        """检测是否为纯文本格式（非JSON、非HL7）"""
        line = line.strip()
        if not line:
            return False

        # 排除明显非文本格式
        if line.startswith("{") and line.endswith("}"):
            return False
        if line.startswith("MSH|") or line.startswith("FHS|"):
            return False
        if line.startswith("GET ") or line.startswith("POST ") or line.startswith("PUT ") or line.startswith("DELETE "):
            return False

        # 检查是否包含常见时间戳模式
        if self.ts_re.search(line):
            return True

        # 检查是否包含常见日志级别
        if self.level_re.search(line):
            return True

        return False

    def parse_line(self, line: str) -> dict[str, Any] | None:
        """
        解析单行纯文本日志

        Args:
            line: 日志行内容

        Returns:
            解析后的字典，若解析失败返回 None
        """
        line = line.strip()
        if not line:
            return None

        try:
            result = {
                "raw_content": line,
                "timestamp": None,
                "source_system": None,
                "interface_type": None,
                "log_level": None,
                "message": None,
                "patient_ids": None,
                "request_id": None,
            }

            # 尝试提取时间戳
            ts_match = self.ts_re.search(line)
            if ts_match:
                result["timestamp"] = self._parse_timestamp(ts_match.group(1))

            # 尝试提取日志级别
            level_match = self.level_re.search(line)
            if level_match:
                result["log_level"] = level_match.group(1).upper()

            # 尝试提取消息内容
            msg_match = self.msg_re.search(line)
            if msg_match:
                result["message"] = msg_match.group(1).strip()

            # 尝试匹配 nginx 日志格式
            nginx_match = re.match(NGINX_LOG_PATTERN, line)
            if nginx_match:
                result["source_system"] = nginx_match.group(1)
                result["timestamp"] = self._parse_nginx_timestamp(nginx_match.group(2))
                result["message"] = f"{nginx_match.group(3)} {nginx_match.group(4)} - Status {nginx_match.group(5)}"

            # 尝试匹配通用日志格式
            common_match = re.match(COMMON_LOG_PATTERN, line)
            if common_match and not nginx_match:
                result["timestamp"] = self._parse_common_timestamp(common_match.group(1))
                result["source_system"] = common_match.group(3)
                result["message"] = common_match.group(5)

            # 提取请求ID（常见格式）
            request_id_patterns = [
                r"\breq(?:uest)?[_-]?id[:=]\s*(\S+)",
                r"\btrace[_-]?id[:=]\s*(\S+)",
                r"\bcorrelation[_-]?id[:=]\s*(\S+)",
                r"\brequest[_-]?id[:=]\s*(\S+)",
            ]
            for pattern in request_id_patterns:
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    result["request_id"] = match.group(1)
                    break

            # 如果没有提取到 message，使用整行
            if not result["message"]:
                result["message"] = line[:500]

            return result

        except Exception as e:
            raise ParserError(
                message=f"文本解析失败: {e}",
                parser_name=self.name,
                line_content=line[:200]
            )

    def parse_file(self, file_path: str) -> list[dict[str, Any]]:
        """
        批量解析纯文本文件

        Args:
            file_path: 日志文件路径

        Returns:
            解析后的字典列表
        """
        results = []
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            for line_num, line in enumerate(f, 1):
                line = line.rstrip("\n\r")
                if not line.strip():
                    continue
                try:
                    result = self.parse_line(line)
                    if result:
                        result["_line_num"] = line_num
                        results.append(result)
                except ParserError:
                    continue
        return results

    def _parse_timestamp(self, ts_str: str) -> str | None:
        """解析时间戳字符串"""
        if not ts_str:
            return None

        formats = [
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(ts_str.replace("Z", "+0000").strip()[:19], fmt[:len(ts_str.replace("Z", "+0000").strip()[:19])])
                return dt.isoformat()
            except ValueError:
                continue

        return ts_str

    def _parse_nginx_timestamp(self, ts_str: str) -> str | None:
        """解析 nginx 日志时间戳"""
        # nginx 格式: 10/Oct/2023:14:55:36 +0000
        try:
            dt = datetime.strptime(ts_str, "%d/%b/%Y:%H:%M:%S %z")
            return dt.isoformat()
        except ValueError:
            return ts_str

    def _parse_common_timestamp(self, ts_str: str) -> str | None:
        """解析通用日志时间戳"""
        # 格式: Oct 10 14:55:36
        try:
            dt = datetime.strptime(ts_str, "%b %d %H:%M:%S")
            return dt.isoformat()
        except ValueError:
            return ts_str

    def set_custom_patterns(
        self,
        timestamp_pattern: str | None = None,
        level_pattern: str | None = None,
        message_pattern: str | None = None,
    ) -> None:
        """
        设置自定义正则模式

        Args:
            timestamp_pattern: 时间戳正则表达式
            level_pattern: 日志级别正则表达式
            message_pattern: 消息内容正则表达式
        """
        if timestamp_pattern:
            self.timestamp_pattern = timestamp_pattern
            self.ts_re = re.compile(timestamp_pattern)
        if level_pattern:
            self.level_pattern = level_pattern
            self.level_re = re.compile(level_pattern, re.IGNORECASE)
        if message_pattern:
            self.message_pattern = message_pattern
            self.msg_re = re.compile(message_pattern)