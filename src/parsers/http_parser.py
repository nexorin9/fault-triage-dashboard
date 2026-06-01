"""
HTTP日志解析器
支持常见HTTP服务日志格式（如nginx、Apache）以及JSON格式的HTTP API日志
"""
import json
import re
from typing import Any, Optional
from datetime import datetime

from .base import LogParser, ParserError
from src.models import InterfaceType


class HTTPParser(LogParser):
    """HTTP日志解析器"""

    # nginx/Apache Combined Log Format 正则
    # 127.0.0.1 - - [10/Oct/2023:13:55:36 +0000] "GET /api/his/patient HTTP/1.1" 200 1234 "-" "Mozilla/5.0"
    NGINX_PATTERN = re.compile(
        r'(?P<remote_addr>\S+)\s+'
        r'(?P<remote_user>\S+)\s+'
        r'(?P<http_x_real_ip>\S+)\s+'
        r'\[(?P<timestamp>[^\]]+)\]\s+'
        r'"(?P<request_method>\S+)\s+(?P<request_uri>\S+)\s+(?P<http_version>\S+)"\s+'
        r'(?P<status>\d+)\s+'
        r'(?P<body_bytes_sent>\S+)\s+'
        r'"(?P<http_referer>[^"]*)"\s+'
        r'"(?P<http_user_agent>[^"]*)"'
    )

    # 简单HTTP日志格式（无用户信息）
    # GET /api/patient?id=123 200 0.023s
    SIMPLE_PATTERN = re.compile(
        r'(?P<request_method>\S+)\s+'
        r'(?P<request_uri>\S+)\s+'
        r'(?P<status>\d+)\s+'
        r'(?P<response_time>\S+)'
    )

    # JSON格式HTTP日志
    JSON_PATTERN = re.compile(r'^\s*\{.*\}\s*$')

    # XML-RPC 格式检测
    XMLRPC_PATTERN = re.compile(r'<\?xml.*methodCall.*\?>.*', re.DOTALL | re.IGNORECASE)

    def __init__(self):
        super().__init__(name="http")

    def detect_format(self, line: str) -> bool:
        """检测是否为HTTP日志格式"""
        if not line or not line.strip():
            return False

        # JSON格式检测
        if self.JSON_PATTERN.match(line):
            try:
                data = json.loads(line)
                # 检查是否有HTTP相关字段
                if any(k in data for k in ['method', 'url', 'uri', 'request', 'status', 'response_time']):
                    return True
                # 检查是否有请求方法字段
                if 'request_method' in data or 'http_method' in data:
                    return True
            except json.JSONDecodeError:
                pass

        # nginx/Apache格式检测
        if '[' in line and ']' in line and '"' in line:
            if self.NGINX_PATTERN.match(line):
                return True

        # 简单格式检测
        if self.SIMPLE_PATTERN.match(line):
            return True

        # XML-RPC检测
        if self.XMLRPC_PATTERN.search(line):
            return True

        return False

    def parse_line(self, line: str) -> dict[str, Any] | None:
        """
        解析单行HTTP日志

        Args:
            line: HTTP日志行

        Returns:
            解析后的字典
        """
        if not line or not line.strip():
            return None

        line = line.strip()

        # 尝试JSON格式解析
        if self.JSON_PATTERN.match(line):
            result = self._parse_json_log(line)
            if result:
                return result

        # 尝试nginx/Apache格式解析
        match = self.NGINX_PATTERN.match(line)
        if match:
            return self._parse_nginx_log(match, line)

        # 尝试简单格式解析
        match = self.SIMPLE_PATTERN.match(line)
        if match:
            return self._parse_simple_log(match, line)

        # 尝试XML-RPC格式解析
        if self.XMLRPC_PATTERN.search(line):
            return self._parse_xmlrpc_log(line)

        return None

    def _parse_json_log(self, line: str) -> Optional[dict[str, Any]]:
        """解析JSON格式HTTP日志"""
        try:
            data = json.loads(line)

            # 标准化字段名
            result = {
                "raw_content": line,
                "timestamp": datetime.now(),
                "log_level": "INFO",
            }

            # 请求方法
            method = data.get("method") or data.get("request_method") or data.get("http_method") or ""
            result["request_method"] = method.upper() if method else ""

            # URL/URI
            url = data.get("url") or data.get("uri") or data.get("request_uri") or data.get("path") or ""
            result["request_uri"] = url

            # 状态码
            status = data.get("status") or data.get("status_code") or data.get("code") or 0
            result["status"] = int(status)

            # 请求ID
            request_id = data.get("request_id") or data.get("trace_id") or data.get("correlation_id") or ""
            result["request_id"] = request_id

            # 响应时间
            response_time = data.get("response_time") or data.get("duration") or data.get("elapsed") or 0
            try:
                result["response_time"] = float(response_time)
            except (ValueError, TypeError):
                result["response_time"] = 0

            # 患者ID（可能在header或body中）
            patient_id = data.get("patient_id") or data.get("patientId") or ""
            if patient_id:
                result["patient_ids"] = [str(patient_id)] if patient_id else []
            else:
                result["patient_ids"] = []

            # 来源系统
            source = data.get("source") or data.get("service") or data.get("system") or "HTTP"
            result["source_system"] = source

            # 接口类型
            interface_type = data.get("interface_type") or data.get("interfaceType") or "其他"
            # 转换为InterfaceType枚举
            try:
                result["interface_type"] = InterfaceType(interface_type)
            except ValueError:
                result["interface_type"] = InterfaceType.其他

            # 构建消息
            result["message"] = f"{result['request_method']} {result['request_uri']} -> {result['status']}"

            return result

        except json.JSONDecodeError:
            return None

    def _parse_nginx_log(self, match: re.Match, line: str) -> dict[str, Any]:
        """解析nginx/Apache日志"""
        data = match.groupdict()

        result = {
            "raw_content": line,
            "source_system": data.get("remote_addr", ""),
            "timestamp": self._parse_nginx_timestamp(data.get("timestamp", "")),
            "request_method": data.get("request_method", ""),
            "request_uri": data.get("request_uri", ""),
            "status": int(data.get("status", 0)),
            "response_time": 0,  # nginx默认不记录响应时间在这种格式中
            "request_id": "",
            "patient_ids": [],
            "interface_type": InterfaceType.其他,
            "log_level": self._status_to_level(int(data.get("status", 200))),
        }

        # 尝试从URI提取患者ID
        patient_id = self._extract_patient_id_from_uri(result["request_uri"])
        if patient_id:
            result["patient_ids"] = [patient_id]

        # 尝试从user_agent提取请求ID
        request_id = self._extract_request_id(data.get("http_user_agent", ""))
        if request_id:
            result["request_id"] = request_id

        result["message"] = f"{result['request_method']} {result['request_uri']} -> {result['status']}"

        return result

    def _parse_simple_log(self, match: re.Match, line: str) -> dict[str, Any]:
        """解析简单HTTP日志格式"""
        data = match.groupdict()

        result = {
            "raw_content": line,
            "timestamp": datetime.now(),
            "source_system": "HTTP",
            "request_method": data.get("request_method", ""),
            "request_uri": data.get("request_uri", ""),
            "status": int(data.get("status", 0)),
            "response_time": self._parse_response_time(data.get("response_time", "0")),
            "request_id": "",
            "patient_ids": [],
            "interface_type": InterfaceType.其他,
            "log_level": self._status_to_level(int(data.get("status", 200))),
        }

        # 尝试从URI提取患者ID
        patient_id = self._extract_patient_id_from_uri(result["request_uri"])
        if patient_id:
            result["patient_ids"] = [patient_id]

        result["message"] = f"{result['request_method']} {result['request_uri']} -> {result['status']}"

        return result

    def _parse_xmlrpc_log(self, line: str) -> dict[str, Any]:
        """解析XML-RPC格式日志"""
        result = {
            "raw_content": line,
            "timestamp": datetime.now(),
            "source_system": "XML-RPC",
            "request_method": "POST",
            "request_uri": "",
            "status": 0,
            "response_time": 0,
            "request_id": "",
            "patient_ids": [],
            "interface_type": InterfaceType.其他,
            "log_level": "WARNING",
        }

        # 提取methodName
        method_match = re.search(r'<methodName>([^<]+)</methodName>', line)
        if method_match:
            result["request_uri"] = method_match.group(1)
            result["message"] = f"XML-RPC: {result['request_uri']}"

        # 提取fault
        if "<fault>" in line:
            result["log_level"] = "ERROR"
            result["status"] = 500
            result["message"] += " (fault)"

        return result

    def _parse_nginx_timestamp(self, ts: str) -> datetime:
        """解析nginx时间戳格式：10/Oct/2023:13:55:36 +0000"""
        formats = [
            "%d/%b/%Y:%H:%M:%S %z",
            "%d/%b/%Y:%H:%M:%S",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(ts, fmt)
            except ValueError:
                continue
        return datetime.now()

    def _parse_response_time(self, time_str: str) -> float:
        """解析响应时间字符串"""
        if not time_str:
            return 0.0

        # 移除单位
        time_str = time_str.strip()

        # 处理带单位的格式如 "0.023s"
        if time_str.endswith("s"):
            time_str = time_str[:-1]
        elif time_str.endswith("ms"):
            time_str = str(float(time_str[:-2]) / 1000)
        elif time_str.endswith("m"):
            time_str = str(float(time_str[:-1]) * 60)

        try:
            return float(time_str)
        except ValueError:
            return 0.0

    def _status_to_level(self, status: int) -> str:
        """根据HTTP状态码确定日志级别"""
        if status >= 500:
            return "ERROR"
        elif status >= 400:
            return "WARNING"
        else:
            return "INFO"

    def _extract_patient_id_from_uri(self, uri: str) -> Optional[str]:
        """从URI中提取患者ID"""
        # 常见模式：/patient/123, /patient?id=123, /patient/123/details
        patterns = [
            r'/patient[/_-]?id[=/](\w+)',
            r'/patients?/(\d+)',
            r'[?&]patient_id=(\w+)',
            r'[?&]id=(\w+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, uri, re.IGNORECASE)
            if match:
                return match.group(1)

        return None

    def _extract_request_id(self, user_agent: str) -> Optional[str]:
        """从user agent或其他字段中提取请求ID"""
        # 某些系统会在user_agent中携带request_id
        patterns = [
            r'request[_-]?id[=:]([\w-]+)',
            r'trace[_-]?id[=:]([\w-]+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, user_agent, re.IGNORECASE)
            if match:
                return match.group(1)

        return None

    def parse_file(self, file_path: str) -> list[dict[str, Any]]:
        """
        批量解析HTTP日志文件

        Args:
            file_path: 日志文件路径

        Returns:
            解析后的字典列表
        """
        results = []
        errors = []

        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue

                    parsed = self.parse_line(line)
                    if parsed:
                        results.append(parsed)
                    else:
                        # 记录无法解析的行
                        errors.append({
                            "line_num": line_num,
                            "content": line[:200],  # 截断保留
                        })

        except FileNotFoundError:
            raise ParserError(
                f"文件不存在: {file_path}",
                parser_name=self.name,
                line_content=file_path
            )
        except Exception as e:
            raise ParserError(
                f"读取文件失败: {str(e)}",
                parser_name=self.name,
                line_content=file_path
            )

        return results
