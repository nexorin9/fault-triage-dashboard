"""
解析器注册表与工厂
支持自动选择正确解析器和性能统计
"""
import time
from typing import Any

from .base import LogParser, ParserError
from .json_parser import JSONLogParser as JSONParser
from .text_parser import TextLogParser as TextParser
from .hl7_parser import HL7Parser
from .http_parser import HTTPParser


class ParserStats:
    """解析器性能统计"""

    def __init__(self, parser_name: str):
        self.parser_name = parser_name
        self.total_calls = 0
        self.total_lines = 0
        self.total_time = 0.0
        self.error_count = 0

    def record(self, lines: int, elapsed: float, error: bool = False):
        """记录一次解析统计"""
        self.total_calls += 1
        self.total_lines += lines
        self.total_time += elapsed
        if error:
            self.error_count += 1

    @property
    def avg_time_per_call(self) -> float:
        """平均每次调用耗时（秒）"""
        return self.total_time / self.total_calls if self.total_calls > 0 else 0.0

    @property
    def avg_time_per_line(self) -> float:
        """平均每行耗时（秒）"""
        return self.total_time / self.total_lines if self.total_lines > 0 else 0.0

    @property
    def throughput(self) -> float:
        """吞吐量（行/秒）"""
        return self.total_lines / self.total_time if self.total_time > 0 else 0.0

    def to_dict(self) -> dict[str, Any]:
        """转换为字典"""
        return {
            "parser_name": self.parser_name,
            "total_calls": self.total_calls,
            "total_lines": self.total_lines,
            "total_time": round(self.total_time, 4),
            "avg_time_per_call": round(self.avg_time_per_call, 6),
            "avg_time_per_line": round(self.avg_time_per_line, 6),
            "throughput": round(self.throughput, 2),
            "error_count": self.error_count,
            "error_rate": round(self.error_count / self.total_calls, 4) if self.total_calls > 0 else 0.0,
        }


class ParserRegistry:
    """解析器注册表"""

    _instance = None

    def __init__(self):
        self._parsers: dict[str, LogParser] = {}
        self._stats: dict[str, ParserStats] = {}

    @classmethod
    def get_instance(cls) -> "ParserRegistry":
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
            cls._instance._register_default_parsers()
        return cls._instance

    def _register_default_parsers(self):
        """注册默认解析器"""
        self.register(JSONParser())
        self.register(TextParser())
        self.register(HL7Parser())
        self.register(HTTPParser())

    def register(self, parser: LogParser) -> None:
        """
        注册解析器

        Args:
            parser: 解析器实例
        """
        self._parsers[parser.name] = parser
        self._stats[parser.name] = ParserStats(parser.name)

    def get(self, name: str) -> LogParser | None:
        """
        获取指定名称的解析器

        Args:
            name: 解析器名称

        Returns:
            解析器实例，若不存在返回 None
        """
        return self._parsers.get(name)

    def list_parsers(self) -> list[str]:
        """列出所有已注册的解析器名称"""
        return list(self._parsers.keys())

    def detect_format(self, line: str) -> str | None:
        """
        检测日志行格式，返回匹配的解析器名称

        Args:
            line: 日志行内容

        Returns:
            匹配的解析器名称，若无匹配返回 None
        """
        for name, parser in self._parsers.items():
            try:
                if parser.detect_format(line):
                    return name
            except Exception:
                continue
        return None

    def parse_with_autodetect(self, line: str) -> dict[str, Any] | None:
        """
        自动检测格式并解析单行日志

        Args:
            line: 日志行内容

        Returns:
            解析后的字典，若无匹配解析器返回 None
        """
        parser_name = self.detect_format(line)
        if not parser_name:
            return None

        parser = self._parsers[parser_name]
        stats = self._stats[parser_name]

        start_time = time.time()
        try:
            result = parser.parse_line(line)
            elapsed = time.time() - start_time
            stats.record(lines=1, elapsed=elapsed, error=False)
            return result
        except Exception as e:
            elapsed = time.time() - start_time
            stats.record(lines=1, elapsed=elapsed, error=True)
            raise ParserError(
                message=f"自动解析失败: {e}",
                parser_name=parser_name,
                line_content=line[:200]
            )

    def parse_file(self, file_path: str, parser_name: str | None = None) -> list[dict[str, Any]]:
        """
        批量解析文件

        Args:
            file_path: 日志文件路径
            parser_name: 指定解析器名称，若为 None 则自动检测

        Returns:
            解析后的字典列表
        """
        if parser_name:
            parser = self._parsers.get(parser_name)
            if not parser:
                raise ParserError(
                    f"未知解析器: {parser_name}",
                    parser_name="registry",
                    line_content=file_path
                )
            stats = self._stats[parser_name]
        else:
            # 自动检测 - 先读取第一行确定格式
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                first_line = f.readline().strip()

            detected_name = self.detect_format(first_line)
            if not detected_name:
                raise ParserError(
                    "无法检测日志格式",
                    parser_name="registry",
                    line_content=first_line[:200]
                )

            parser = self._parsers[detected_name]
            stats = self._stats[detected_name]
            parser_name = detected_name

        start_time = time.time()
        try:
            results = parser.parse_file(file_path)
            elapsed = time.time() - start_time
            stats.record(lines=len(results), elapsed=elapsed, error=False)
            return results
        except Exception as e:
            elapsed = time.time() - start_time
            stats.record(lines=0, elapsed=elapsed, error=True)
            raise

    def get_stats(self) -> dict[str, dict[str, Any]]:
        """
        获取所有解析器的性能统计

        Returns:
            性能统计字典
        """
        return {name: stats.to_dict() for name, stats in self._stats.items()}

    def get_parser_stats(self, name: str) -> dict[str, Any] | None:
        """
        获取指定解析器的性能统计

        Args:
            name: 解析器名称

        Returns:
            性能统计字典，若解析器不存在返回 None
        """
        stats = self._stats.get(name)
        return stats.to_dict() if stats else None

    def reset_stats(self) -> None:
        """重置所有性能统计"""
        for stats in self._stats.values():
            self.total_calls = 0
            self.total_lines = 0
            self.total_time = 0.0
            self.error_count = 0