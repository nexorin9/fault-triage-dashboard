"""
HL7 v2.x 消息解析器
支持解析 MSH、ERR、PID 等关键段，提取消息头、错误信息和患者信息
"""
import re
from datetime import datetime
from typing import Any

from .base import LogParser, ParserError
from src.models import InterfaceType


# HL7 消息段分隔符
SEGMENT_SEPARATOR = "\r"
FIELD_SEPARATOR = "|"
COMPONENT_SEPARATOR = "^"
REPETITION_SEPARATOR = "~"
ESCAPE_CHAR = "\\"


class HL7Parser(LogParser):
    """HL7 v2.x 消息解析器"""

    def __init__(self, name: str = "hl7"):
        super().__init__(name)
        self.field_sep = FIELD_SEPARATOR
        self.component_sep = COMPONENT_SEPARATOR

    def detect_format(self, line: str) -> bool:
        """
        检测是否为 HL7 消息格式

        HL7 消息通常以 MSH| 开头
        """
        line = line.strip()
        if not line:
            return False

        # HL7 消息段以 MSH| 或 FHS| 开头
        if line.startswith("MSH|") or line.startswith("FHS|"):
            return True

        # 检查是否符合 HL7 段格式（段ID + 分隔符 + 字段）
        # 例如: PID| 或 ERR| 或 OBX|
        segment_pattern = r"^[A-Z]{2,3}\|"
        if re.match(segment_pattern, line):
            # 进一步检查是否包含 HL7 典型字段
            if self.field_sep in line and len(line) > 3:
                return True

        return False

    def parse_line(self, line: str) -> dict[str, Any] | None:
        """
        解析单行 HL7 消息（可能包含多个段）

        Args:
            line: HL7 消息行（可能以 CR/LF 分隔多个段）

        Returns:
            解析后的字典，若解析失败返回 None
        """
        line = line.strip()
        if not line:
            return None

        try:
            # 处理多段消息（用 CR 或 LF 分割）
            segments = re.split(r"[\r\n]+", line)

            result = {
                "raw_content": line,
                "timestamp": None,
                "source_system": None,
                "interface_type": "HL7",
                "log_level": "INFO",
                "message": None,
                "patient_ids": None,
                "request_id": None,
                "hl7_segments": {},
            }

            for segment in segments:
                segment = segment.strip()
                if not segment:
                    continue

                fields = segment.split(self.field_sep)
                if not fields:
                    continue

                segment_type = fields[0]

                if segment_type == "MSH":
                    self._parse_msh(fields, result)
                elif segment_type == "ERR":
                    self._parse_err(fields, result)
                elif segment_type == "PID":
                    self._parse_pid(fields, result)
                elif segment_type == "MSA":
                    self._parse_msa(fields, result)

            # 生成综合消息描述
            if not result["message"]:
                result["message"] = self._generate_message_summary(result)

            return result

        except Exception as e:
            raise ParserError(
                message=f"HL7解析失败: {e}",
                parser_name=self.name,
                line_content=line[:200]
            )

    def parse_file(self, file_path: str) -> list[dict[str, Any]]:
        """
        批量解析 HL7 消息文件

        Args:
            file_path: HL7 消息文件路径

        Returns:
            解析后的字典列表（每条完整 HL7 消息返回一个条目）
        """
        results = []

        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        # 按消息分隔符分割（HL7 消息通常以 CR 或 CR+LF 分隔）
        # 完整 HL7 消息以 MSH 开头
        messages = self._split_messages(content)

        for msg_idx, message in enumerate(messages, 1):
            message = message.strip()
            if not message:
                continue

            try:
                # 将消息按段分割
                segments = re.split(r"[\r\n]+", message)

                result = {
                    "raw_content": message,
                    "timestamp": None,
                    "source_system": None,
                    "interface_type": "HL7",
                    "log_level": "INFO",
                    "message": None,
                    "patient_ids": None,
                    "request_id": None,
                    "hl7_segments": {},
                    "_message_idx": msg_idx,
                }

                for segment in segments:
                    segment = segment.strip()
                    if not segment:
                        continue

                    fields = segment.split(self.field_sep)
                    if not fields:
                        continue

                    segment_type = fields[0]

                    if segment_type == "MSH":
                        self._parse_msh(fields, result)
                    elif segment_type == "ERR":
                        self._parse_err(fields, result)
                    elif segment_type == "PID":
                        self._parse_pid(fields, result)
                    elif segment_type == "MSA":
                        self._parse_msa(fields, result)

                if not result["message"]:
                    result["message"] = self._generate_message_summary(result)

                results.append(result)

            except ParserError:
                continue

        return results

    def _split_messages(self, content: str) -> list[str]:
        """
        分割多个 HL7 消息

        策略：查找所有以 MSH| 开头的位置，作为新消息的起点
        """
        # 查找所有 MSH 段起始位置
        pattern = r"(?=MSH\|)"
        matches = list(re.finditer(pattern, content))

        if not matches:
            return [content] if content.strip() else []

        messages = []
        for i, match in enumerate(matches):
            start = match.start()
            # 消息结束位置是下一个 MSH 开始前，或内容末尾
            end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
            msg = content[start:end]
            if msg.strip():
                messages.append(msg)

        return messages

    def _parse_msh(self, fields: list[str], result: dict[str, Any]) -> None:
        """
        解析 MSH 段（消息头）

        MSH 字段布局：
        MSH|1-12|13-... (实际从 MSH| 后的第一个字符算作字段1)
        字段3: 发送方系统
        字段4: 发送方设施
        字段5: 接收方系统
        字段6: 接收方设施
        字段7: 消息时间戳
        字段8: 安全
        字段9: 消息类型
        字段10: 消息控制ID
        字段11: 处理ID
        字段12: 版本号
        """
        result["hl7_segments"]["MSH"] = fields

        if len(fields) > 3:
            # 发送方（字段3）
            sending_app = fields[2] if len(fields) > 2 else ""
            result["source_system"] = sending_app

        if len(fields) > 4:
            # 发送方设施（字段4）
            sending_facility = fields[3] if len(fields) > 3 else ""
            if sending_facility and not result["source_system"]:
                result["source_system"] = sending_facility
            elif sending_facility:
                result["source_system"] = f"{sending_app}^{sending_facility}"

        if len(fields) > 7:
            # 消息时间戳（字段7）
            timestamp_str = fields[6] if len(fields) > 6 else ""
            if timestamp_str:
                result["timestamp"] = self._parse_hl7_timestamp(timestamp_str)

        if len(fields) > 9:
            # 消息类型（字段9）
            # 格式: 消息类型^触发事件^消息结构
            msg_type = fields[8] if len(fields) > 8 else ""
            if msg_type:
                result["message"] = f"HL7消息类型: {msg_type}"
                # 从消息类型推断 interface_type
                if "ADT" in msg_type.upper():
                    result["interface_type"] = InterfaceType.其他
                elif "ORM" in msg_type.upper():
                    result["interface_type"] = InterfaceType.其他
                elif "ORU" in msg_type.upper():
                    result["interface_type"] = InterfaceType.其他
                elif "ACK" in msg_type.upper():
                    result["interface_type"] = InterfaceType.其他

        if len(fields) > 10:
            # 消息控制ID（字段10）- 可用作 request_id
            result["request_id"] = fields[9] if len(fields) > 9 else None

    def _parse_err(self, fields: list[str], result: dict[str, Any]) -> None:
        """
        解析 ERR 段（错误段）

        ERR 字段布局：
        字段1: 错误代码序列
        字段2: 错误代码
        字段3: 错误位置
        字段4: 错误代码系统
        字段5: 错误严重程度
        """
        result["hl7_segments"]["ERR"] = fields

        if len(fields) > 1:
            # 错误代码信息
            error_info = []
            if len(fields) > 2:
                # 错误代码（字段2）
                error_code = fields[1] if len(fields) > 1 else ""
                if error_code:
                    error_info.append(f"错误码: {error_code}")

            if len(fields) > 3:
                # 错误位置（字段3）
                error_location = fields[2] if len(fields) > 2 else ""
                if error_location:
                    error_info.append(f"位置: {error_location}")

            if len(fields) > 4:
                # 错误描述（字段3 的下一级，通常在复合字段中）
                error_desc = fields[2] if len(fields) > 2 else ""
                if error_desc:
                    error_info.append(f"描述: {error_desc}")

            # 错误严重程度（字段5）
            if len(fields) > 5:
                severity = fields[4] if len(fields) > 4 else ""
                if severity:
                    error_info.append(f"严重程度: {severity}")
                    # 映射到 log_level
                    severity_upper = severity.upper()
                    if severity_upper in ("E", "ER", "ERROR"):
                        result["log_level"] = "ERROR"
                    elif severity_upper in ("W", "WARN", "WARNING"):
                        result["log_level"] = "WARNING"

            if error_info:
                existing_msg = result.get("message", "")
                err_msg = "; ".join(error_info)
                result["message"] = f"{existing_msg} {err_msg}".strip() if existing_msg else err_msg

    def _parse_pid(self, fields: list[str], result: dict[str, Any]) -> None:
        """
        解析 PID 段（患者信息段）

        PID 字段布局：
        字段1: 设置ID
        字段2: 患者ID（外部）
        字段3: 患者ID（内部）
        字段4: 备用患者ID
        字段5: 患者姓名
        ...
        """
        result["hl7_segments"]["PID"] = fields

        patient_ids = []

        # 尝试多个字段获取患者ID
        # 字段3: 患者内部ID（最常用）
        if len(fields) > 3:
            patient_id = fields[2] if len(fields) > 2 else ""
            if patient_id:
                # 可能包含多个组件，按 ^ 分割
                components = patient_id.split(self.component_sep)
                patient_ids.extend([c for c in components if c])

        # 字段2: 患者外部ID
        if len(fields) > 2:
            ext_patient_id = fields[1] if len(fields) > 1 else ""
            if ext_patient_id and ext_patient_id not in patient_ids:
                patient_ids.append(ext_patient_id)

        # 字段4: 备用患者ID
        if len(fields) > 4:
            alt_patient_id = fields[3] if len(fields) > 3 else ""
            if alt_patient_id and alt_patient_id not in patient_ids:
                patient_ids.append(alt_patient_id)

        if patient_ids:
            result["patient_ids"] = patient_ids if len(patient_ids) > 1 else patient_ids[0]

    def _parse_msa(self, fields: list[str], result: dict[str, Any]) -> None:
        """
        解析 MSA 段（消息确认段）

        MSA 字段布局：
        字段1: 确认码（AA=成功, AE=错误, AR=拒绝）
        字段2: 消息控制ID
        字段3: 文本消息
        """
        result["hl7_segments"]["MSA"] = fields

        if len(fields) > 1:
            # 确认码
            ack_code = fields[1] if len(fields) > 1 else ""

            if ack_code == "AA":
                result["log_level"] = "INFO"
            elif ack_code in ("AE", "AR"):
                result["log_level"] = "ERROR"

            if len(fields) > 3:
                # 文本消息
                text_msg = fields[2] if len(fields) > 2 else ""
                if text_msg:
                    existing_msg = result.get("message", "")
                    result["message"] = f"{existing_msg} [MSA] {text_msg}".strip() if existing_msg else f"[MSA] {text_msg}"

    def _parse_hl7_timestamp(self, ts_str: str) -> str | None:
        """
        解析 HL7 时间戳

        HL7 时间戳格式: YYYYMMDDHHMMSS[.SSSS][+/-ZZZZ]
        例如: 20230615143000 或 20230615143000.1234+0800
        """
        if not ts_str:
            return None

        # 清理时间戳字符串
        ts_str = ts_str.strip()

        if len(ts_str) < 14:
            return ts_str

        try:
            # 提取基本部分 YYYYMMDDHHMMSS
            date_str = ts_str[:14]

            # 判断格式
            formats = [
                "%Y%m%d%H%M%S",
                "%Y%m%d%H%M",
                "%Y%m%d",
            ]

            for fmt in formats:
                try:
                    dt = datetime.strptime(date_str[:len(fmt.replace("%", ""))], fmt)
                    return dt.isoformat()
                except ValueError:
                    continue

            return ts_str

        except Exception:
            return ts_str

    def _generate_message_summary(self, result: dict[str, Any]) -> str:
        """生成消息摘要"""
        parts = []

        if result.get("source_system"):
            parts.append(f"发送方: {result['source_system']}")

        if "MSH" in result["hl7_segments"]:
            msh = result["hl7_segments"]["MSH"]
            if len(msh) > 8:
                msg_type = msh[8] if len(msh) > 8 else ""
                if msg_type:
                    parts.append(f"类型: {msg_type}")

        if "ERR" in result["hl7_segments"]:
            parts.append("含错误信息")

        if result.get("patient_ids"):
            parts.append("含患者信息")

        return "; ".join(parts) if parts else "HL7消息"