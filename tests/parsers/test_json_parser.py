"""
JSON日志解析器测试
"""
import pytest
from src.parsers.json_parser import JSONLogParser
from src.models import InterfaceType


class TestJSONLogParser:
    """JSON解析器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.parser = JSONLogParser()

    def test_parse_line_valid_json(self):
        """测试解析有效JSON行"""
        line = '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"test error"}'
        result = self.parser.parse_line(line)

        assert result["source_system"] == "HIS"
        assert result["log_level"] == "ERROR"
        assert result["message"] == "test error"
        assert "timestamp" in result

    def test_parse_line_with_patient_ids(self):
        """测试解析带患者ID的JSON"""
        line = '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"test","patient_ids":["P001","P002"]}'
        result = self.parser.parse_line(line)

        assert result["patient_ids"] == ["P001", "P002"]

    def test_parse_line_with_comma_separated_patient_ids(self):
        """测试解析逗号分隔的患者ID"""
        line = '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"test","patient_ids":"P001,P002"}'
        result = self.parser.parse_line(line)

        assert result["patient_ids"] == ["P001", "P002"]

    def test_detect_format_valid_json(self):
        """测试JSON格式检测"""
        line = '{"timestamp":"2026-06-01T10:00:00","message":"test"}'
        assert self.parser.detect_format(line) is True

    def test_detect_format_invalid_json(self):
        """测试无效JSON检测"""
        line = "not a json line"
        assert self.parser.detect_format(line) is False

    def test_parse_file(self):
        """测试文件解析"""
        import tempfile
        import os

        # 创建临时文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            f.write('{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"test1"}\n')
            f.write('{"timestamp":"2026-06-01T10:01:00","source":"LIS","level":"WARN","message":"test2"}\n')
            temp_path = f.name

        try:
            results = self.parser.parse_file(temp_path)
            assert len(results) == 2
            assert results[0]["source_system"] == "HIS"
            assert results[1]["source_system"] == "LIS"
        finally:
            os.unlink(temp_path)