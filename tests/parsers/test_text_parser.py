"""
纯文本日志解析器测试
"""
import pytest
from src.parsers.text_parser import TextLogParser


class TestTextLogParser:
    """文本解析器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.parser = TextLogParser()

    def test_detect_format_common_log(self):
        """测试常见日志格式检测"""
        line = "[2026-06-01 10:00:00] [ERROR] Database connection timeout"
        assert self.parser.detect_format(line) is True

    def test_parse_line_with_timestamp(self):
        """测试解析带时间戳的行"""
        line = "[2026-06-01 10:00:00] [ERROR] Database connection timeout"
        result = self.parser.parse_line(line)

        assert result["log_level"] == "ERROR"
        assert "Database connection timeout" in result["message"]

    def test_detect_format_nginx(self):
        """测试Nginx日志格式检测"""
        line = '192.168.1.1 - - [01/Jun/2026:10:00:00 +0800] "GET /api/test HTTP/1.1" 500 123'
        assert self.parser.detect_format(line) is True

    def test_parse_line_nginx(self):
        """测试解析Nginx日志"""
        line = '192.168.1.1 - - [01/Jun/2026:10:00:00 +0800] "GET /api/test HTTP/1.1" 500 123'
        result = self.parser.parse_line(line)

        assert "GET" in result["message"]
        assert result["log_level"] == "500"  # 状态码作为级别