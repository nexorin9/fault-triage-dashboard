"""
端到端集成测试
"""
import pytest
from src.engine.pipeline import FaultTriagePipeline, create_pipeline, PipelineConfig
from src.models import FaultCategory, Severity


class TestPipeline:
    """流水线集成测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.pipeline = create_pipeline()

    def test_end_to_end_single_log(self):
        """测试单条日志的端到端处理"""
        raw_log = '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"数据库连接超时"}'
        result = self.pipeline.process_single(raw_log)

        assert result is not None
        assert result.log_entry.source_system == "HIS"
        assert result.classification.category == FaultCategory.本院HIS故障
        assert result.impact.severity in [Severity.严重, Severity.高, Severity.中]

    def test_end_to_end_batch(self):
        """测试批量日志处理"""
        raw_logs = [
            '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"数据库连接超时"}',
            '{"timestamp":"2026-06-01T10:01:00","source":"LIS","level":"ERROR","message":"LIS系统连接失败"}',
            '{"timestamp":"2026-06-01T10:02:00","source":"医保平台","level":"ERROR","message":"医保平台响应超时"}',
            '{"timestamp":"2026-06-01T10:03:00","source":"PACS","level":"ERROR","message":"PACS影像服务返回错误"}',
        ]

        results = self.pipeline.process_batch(raw_logs)

        assert len(results) == 4
        categories = {r.classification.category for r in results}
        assert FaultCategory.本院HIS故障 in categories
        assert FaultCategory.网络问题 in categories or FaultCategory.对方系统故障 in categories

    def test_pipeline_stats(self):
        """测试流水线统计"""
        raw_log = '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"数据库连接超时"}'
        self.pipeline.process_single(raw_log)

        stats = self.pipeline.get_stats()
        assert stats["total_logs"] == 1
        assert stats["parse_time"] >= 0
        assert stats["classify_time"] >= 0

    def test_pipeline_summary(self):
        """测试流水线摘要"""
        raw_logs = [
            '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"数据库连接超时"}',
            '{"timestamp":"2026-06-01T10:01:00","source":"HIS","level":"ERROR","message":"数据库连接超时"}',
        ]
        self.pipeline.process_batch(raw_logs)

        summary = self.pipeline.get_summary()
        assert summary["total"] == 2
        assert len(summary["by_category"]) > 0
        assert len(summary["by_severity"]) > 0

    def test_configurable_pipeline(self):
        """测试可配置流水线"""
        config = PipelineConfig(
            enable_llm=False,
            low_confidence_threshold=0.3,
        )
        pipeline = FaultTriagePipeline(config)
        assert pipeline.config.low_confidence_threshold == 0.3

    def test_multi_format_support(self):
        """测试多格式支持"""
        # JSON格式
        json_log = '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"database timeout"}'
        result = self.pipeline.process_single(json_log)
        assert result is not None

    def test_clear_results(self):
        """测试清空结果"""
        raw_log = '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"error"}'
        self.pipeline.process_single(raw_log)
        assert len(self.pipeline.get_results()) == 1

        self.pipeline.clear_results()
        assert len(self.pipeline.get_results()) == 0


class TestReportGeneration:
    """报告生成测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.pipeline = create_pipeline()

    def test_json_report_format(self):
        """测试JSON报告格式"""
        import json

        raw_logs = [
            '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"数据库连接超时"}',
        ]
        results = self.pipeline.process_batch(raw_logs)

        # 转换为字典
        report = [r.to_dict() for r in results]
        report_json = json.dumps(report, ensure_ascii=False)

        assert "本院HIS故障" in report_json
        assert "数据库连接超时" in report_json

    def test_csv_report_data(self):
        """测试CSV报告数据"""
        raw_logs = [
            '{"timestamp":"2026-06-01T10:00:00","source":"HIS","level":"ERROR","message":"数据库连接超时"}',
        ]
        results = self.pipeline.process_batch(raw_logs)

        # 提取CSV需要的数据
        for r in results:
            assert r.log_entry.timestamp is not None
            assert r.log_entry.source_system
            assert r.classification.category.value