"""
基础日志解析器
提供所有解析器的抽象基类
"""
from abc import ABC, abstractmethod
from typing import Optional
import json
import re


class ParserError(Exception):
    """解析器错误异常"""
    pass


class LogParser(ABC):
    """日志解析器抽象基类"""

    def __init__(self, name: str = "default"):
        """初始化解析器

        Args:
            name: 解析器名称
        """
        self.name = name

    @abstractmethod
    def parse_line(self, line: str) -> Optional[dict]:
        """
        解析单行日志

        Args:
            line: 原始日志行

        Returns:
            解析后的字典，若解析失败返回 None
        """
        pass

    @abstractmethod
    def parse_file(self, file_path: str) -> list[dict]:
        """
        批量解析文件

        Args:
            file_path: 日志文件路径

        Returns:
            解析后的字典列表
        """
        pass

    @classmethod
    def detect_format(cls, content: str) -> str:
        """
        自动检测日志格式

        Args:
            content: 日志内容（取前几行）

        Returns:
            格式类型：json, text, kv, hl7, http
        """
        content = content.strip()

        # 检查 JSON 格式
        if content.startswith('{') and content.endswith('}'):
            try:
                json.loads(content)
                return "json"
            except json.JSONDecodeError:
                pass

        # 检查 HL7 格式（以 MSH|^~\& 开头）
        if content.startswith('MSH|'):
            return "hl7"

        # 检查 HTTP 日志格式（常见的 nginx/apache 格式）
        http_pattern = r'^\d+\.\d+\.\d+\.\d+\s+-\s+-\s+\['
        if re.match(http_pattern, content):
            return "http"

        # 检查键值对格式（key=value&key2=value2）
        kv_pattern = r'^\w+=\S+(&\w+=\S+)+'
        if re.match(kv_pattern, content):
            return "kv"

        # 默认纯文本
        return "text"

    def validate_parsed(self, parsed: dict) -> bool:
        """
        验证解析结果是否有效

        Args:
            parsed: 解析后的字典

        Returns:
            是否有效
        """
        if not isinstance(parsed, dict):
            return False
        return True
