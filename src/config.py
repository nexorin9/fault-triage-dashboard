"""
配置加载器
支持 YAML 配置文件和环境变量覆盖
"""
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    """LLM配置"""
    api_type: str = "mock"
    api_key_env: str = "OPENAI_API_KEY"
    default_model: str = "gpt-4"
    base_url: Optional[str] = None
    enable_llm: bool = False


@dataclass
class ThresholdConfig:
    """阈值配置"""
    timeout_ms: int = 5000
    low_confidence: float = 0.5
    high_operations: int = 50
    high_timeout_rate: float = 0.3
    medium_operations: int = 20
    medium_timeout_rate: float = 0.15
    low_operations: int = 5
    low_timeout_rate: float = 0.05


@dataclass
class DisplayConfig:
    """显示配置"""
    refresh_interval: int = 5
    default_sort_by: str = "severity"
    default_sort_order: str = "desc"
    page_size: int = 20
    show_severity_colors: bool = True


@dataclass
class APIConfig:
    """API配置"""
    port: int = 8000
    api_key: Optional[str] = None
    rate_limit_per_minute: int = 60


@dataclass
class LoggingConfig:
    """日志配置"""
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"


@dataclass
class RulesConfig:
    """规则配置"""
    rule_file: Optional[str] = None
    default_priority: int = 5


@dataclass
class AppConfig:
    """应用配置"""
    rules: RulesConfig = field(default_factory=RulesConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    thresholds: ThresholdConfig = field(default_factory=ThresholdConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)
    api: APIConfig = field(default_factory=APIConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


class ConfigLoader:
    """配置加载器"""

    _instance: Optional["ConfigLoader"] = None
    _config: Optional[AppConfig] = None
    _config_path: Optional[Path] = None
    _last_modified: float = 0.0

    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置加载器

        Args:
            config_path: 配置文件路径
        """
        self._config_path = Path(config_path) if config_path else None

    @classmethod
    def get_instance(cls, config_path: Optional[str] = None) -> "ConfigLoader":
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls(config_path)
        return cls._instance

    def load(self, config_path: Optional[str] = None) -> AppConfig:
        """
        加载配置

        Args:
            config_path: 配置文件路径

        Returns:
            AppConfig实例
        """
        if config_path:
            self._config_path = Path(config_path)

        # 如果没有指定路径，尝试默认路径
        if not self._config_path:
            default_paths = [
                Path("config.yaml"),
                Path("../config.yaml"),
                Path(__file__).parent.parent / "config.yaml",
            ]
            for p in default_paths:
                if p.exists():
                    self._config_path = p
                    break

        # 加载YAML配置
        yaml_config = self._load_yaml()

        # 转换为AppConfig
        self._config = self._build_config(yaml_config)

        # 用环境变量覆盖
        self._apply_env_overrides(self._config)

        # 验证配置
        self._validate_config(self._config)

        logger.info(f"配置加载完成: {self._config_path}")
        return self._config

    def _load_yaml(self) -> dict[str, Any]:
        """加载YAML配置"""
        if not self._config_path or not self._config_path.exists():
            logger.warning("配置文件不存在，使用默认配置")
            return {}

        try:
            with open(self._config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            return {}

    def _build_config(self, yaml_config: dict[str, Any]) -> AppConfig:
        """从YAML配置构建AppConfig"""
        rules_data = yaml_config.get("rules", {})
        llm_data = yaml_config.get("llm", {})
        thresholds_data = yaml_config.get("thresholds", {})
        display_data = yaml_config.get("display", {})
        api_data = yaml_config.get("api", {})
        logging_data = yaml_config.get("logging", {})

        return AppConfig(
            rules=RulesConfig(
                rule_file=rules_data.get("rule_file"),
                default_priority=rules_data.get("default_priority", 5),
            ),
            llm=LLMConfig(
                api_type=llm_data.get("api_type", "mock"),
                api_key_env=llm_data.get("api_key_env", "OPENAI_API_KEY"),
                default_model=llm_data.get("default_model", "gpt-4"),
                base_url=llm_data.get("base_url"),
                enable_llm=llm_data.get("enable_llm", False),
            ),
            thresholds=ThresholdConfig(
                timeout_ms=thresholds_data.get("timeout_ms", 5000),
                low_confidence=thresholds_data.get("low_confidence", 0.5),
                high_operations=thresholds_data.get("severity", {}).get("high_operations", 50),
                high_timeout_rate=thresholds_data.get("severity", {}).get("high_timeout_rate", 0.3),
                medium_operations=thresholds_data.get("severity", {}).get("medium_operations", 20),
                medium_timeout_rate=thresholds_data.get("severity", {}).get("medium_timeout_rate", 0.15),
                low_operations=thresholds_data.get("severity", {}).get("low_operations", 5),
                low_timeout_rate=thresholds_data.get("severity", {}).get("low_timeout_rate", 0.05),
            ),
            display=DisplayConfig(
                refresh_interval=display_data.get("refresh_interval", 5),
                default_sort_by=display_data.get("default_sort_by", "severity"),
                default_sort_order=display_data.get("default_sort_order", "desc"),
                page_size=display_data.get("page_size", 20),
                show_severity_colors=display_data.get("show_severity_colors", True),
            ),
            api=APIConfig(
                port=api_data.get("port", 8000),
                api_key=api_data.get("api_key"),
                rate_limit_per_minute=api_data.get("rate_limit_per_minute", 60),
            ),
            logging=LoggingConfig(
                level=logging_data.get("level", "INFO"),
                format=logging_data.get("format", "%(asctime)s - %(name)s - %(levelname)s - %(message)s"),
            ),
        )

    def _apply_env_overrides(self, config: AppConfig) -> None:
        """用环境变量覆盖配置"""
        # LLM配置
        api_key = os.environ.get(config.llm.api_key_env)
        if api_key:
            logger.info(f"使用环境变量中的API Key: {config.llm.api_key_env}")

        # 日志级别
        log_level = os.environ.get("LOG_LEVEL")
        if log_level:
            config.logging.level = log_level.upper()

        # API端口
        api_port = os.environ.get("API_PORT")
        if api_port:
            try:
                config.api.port = int(api_port)
            except ValueError:
                pass

    def _validate_config(self, config: AppConfig) -> None:
        """验证配置"""
        # 验证日志级别
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if config.logging.level.upper() not in valid_levels:
            logger.warning(f"无效的日志级别: {config.logging.level}，使用INFO")
            config.logging.level = "INFO"

        # 验证排序字段
        valid_sort_fields = {"severity", "timestamp", "affected_operations"}
        if config.display.default_sort_by not in valid_sort_fields:
            logger.warning(f"无效的排序字段: {config.display.default_sort_by}，使用severity")
            config.display.default_sort_by = "severity"

        # 验证排序顺序
        if config.display.default_sort_order not in {"asc", "desc"}:
            logger.warning(f"无效的排序顺序: {config.display.default_sort_order}，使用desc")
            config.display.default_sort_order = "desc"

    def reload(self) -> AppConfig:
        """重新加载配置（热重载）"""
        logger.info("重新加载配置...")
        return self.load()

    def get_config(self) -> AppConfig:
        """获取当前配置"""
        if self._config is None:
            return self.load()
        return self._config

    @classmethod
    def reset_instance(cls) -> None:
        """重置单例实例（用于测试）"""
        cls._instance = None
        cls._config = None
        cls._config_path = None


def load_config(config_path: Optional[str] = None) -> AppConfig:
    """
    便捷配置加载函数

    Args:
        config_path: 配置文件路径

    Returns:
        AppConfig实例
    """
    return ConfigLoader.get_instance(config_path).get_config()