"""
HTTP日志解析器测试
"""
import pytest
from src.parsers.http_parser import HTTPParser


class TestHTTPParser:
    """HTTP解析器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.parser = HTTPParser()

    def test_parse_http_log(self):
        """测试解析HTTP日志"""
        line = '192.168.1.1 - - [2026-06-01T10:00:00] "GET /api/orders HTTP/1.1" 200 123 "REQ001"'
        result = self.parser.parse_line(line)

        assert "GET" in result["message"]
        assert result["request_id"] == "REQ001"

    def test_detect_format_http(self):
        """测试HTTP日志格式检测"""
        line = '192.168.1.1 - - [01/Jun/2026:10:00:00] "POST /api/test HTTP/1.1" 500 456'
        assert self.parser.detect_format(line) is True

    def test_parse_http_error(self):
        """测试解析HTTP错误日志"""
        line = '192.168.1.1 - - [2026-06-01T10:00:00] "POST /api/orders HTTP/1.1" 503 0 "REQ002"'
        result = self.parser.parse_line(line)

        assert "503" in result["message"] or result["log_level"] == "503"