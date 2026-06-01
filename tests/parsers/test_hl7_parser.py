"""
HL7消息解析器测试
"""
import pytest
from src.parsers.hl7_parser import HL7Parser


class TestHL7Parser:
    """HL7解析器测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.parser = HL7Parser()

    def test_parse_hl7_message(self):
        """测试解析HL7消息"""
        message = (
            "MSH|^~\\&|SendingApp|SendingFac|ReceivingApp|ReceivingFac|20260601100000||ACK|\n"
            "ERR|TNI|Transaction error"
        )
        result = self.parser.parse_line(message)

        assert result["source_system"] == "SendingApp"
        assert "ACK" in result["message"]

    def test_parse_hl7_with_pid(self):
        """测试解析带PID段的HL7消息"""
        message = (
            "MSH|^~\\&|LIS|Lab|HIS|Hospital|20260601100000||ORU^\n"
            "PID|12345678"
        )
        result = self.parser.parse_line(message)

        assert "12345678" in result["patient_ids"]