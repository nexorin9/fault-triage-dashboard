"""
CLI入口点
提供 intake/status/report 命令
"""
import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.cli.dashboard import render_results, create_dashboard
from src.engine.pipeline import FaultTriagePipeline, create_pipeline
from src.engine.llm_helper import LLMConfig

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# 版本信息
__version__ = "0.1.0"


def setup_logging(verbose: bool = False) -> None:
    """设置日志级别"""
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)


def get_pipeline(
    enable_llm: bool = False,
    config_path: Optional[str] = None,
) -> FaultTriagePipeline:
    """
    获取流水线实例

    Args:
        enable_llm: 是否启用LLM
        config_path: 配置文件路径

    Returns:
        FaultTriagePipeline实例
    """
    # 目前配置从代码中设置，后续可扩展从文件加载
    config = {
        "enable_llm": enable_llm,
        "low_confidence_threshold": 0.5,
        "rule_match_weight": 0.6,
        "evidence_weight": 0.4,
    }
    return create_pipeline(
        enable_llm=config["enable_llm"],
        low_confidence_threshold=config["low_confidence_threshold"],
    )


def cmd_intake(
    args: argparse.Namespace,
    pipeline: FaultTriagePipeline,
) -> None:
    """
    intake子命令：摄入日志文件/目录

    Args:
        args: 命令行参数
        pipeline: 流水线实例
    """
    input_path = Path(args.input)
    results = []

    if input_path.is_file():
        # 单个文件
        logger.info(f"摄入日志文件: {input_path}")
        results = pipeline.process_file(str(input_path), enable_llm=not args.no_llm)
        logger.info(f"处理完成，共 {len(results)} 条记录")
    elif input_path.is_dir():
        # 目录
        logger.info(f"摄入日志目录: {input_path}")
        log_files = list(input_path.glob("*.log")) + list(input_path.glob("*.txt"))
        for log_file in log_files:
            file_results = pipeline.process_file(str(log_file), enable_llm=not args.no_llm)
            results.extend(file_results)
        logger.info(f"处理完成，共 {len(results)} 条记录")
    else:
        logger.error(f"输入路径不存在: {input_path}")
        sys.exit(1)

    # 保存结果
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([r.to_dict() for r in results], f, ensure_ascii=False, indent=2)
        logger.info(f"结果已保存到: {output_path}")

    # 显示摘要
    summary = pipeline.get_summary()
    print("\n=== 处理摘要 ===")
    print(f"总计: {summary['total']} 条")
    print("\n按分类统计:")
    for cat, count in summary["by_category"].items():
        print(f"  {cat}: {count}")
    print("\n按严重程度:")
    for sev, count in summary["by_severity"].items():
        print(f"  {sev}: {count}")


def cmd_status(
    args: argparse.Namespace,
    pipeline: FaultTriagePipeline,
) -> None:
    """
    status子命令：查看当前故障状态

    Args:
        args: 命令行参数
        pipeline: 流水线实例
    """
    results = pipeline.get_results()

    if not results:
        print("暂无故障记录")
        return

    # 渲染大屏
    if args.format == "table":
        sort_by = args.sort_by or "severity"
        sort_order = args.sort_order or "desc"
        page_size = args.page_size or 20

        render_results(
            results=results,
            sort_by=sort_by,
            sort_order=sort_order,
            page_size=page_size,
        )
    elif args.format == "json":
        # JSON格式输出
        output_data = [r.to_dict() for r in results]
        print(json.dumps(output_data, ensure_ascii=False, indent=2))
    else:
        # 表格格式（默认）
        render_results(results=results)


def cmd_report(
    args: argparse.Namespace,
    pipeline: FaultTriagePipeline,
) -> None:
    """
    report子命令：生成故障报告

    Args:
        args: 命令行参数
        pipeline: 流水线实例
    """
    results = pipeline.get_results()

    if not results:
        print("暂无故障记录可生成报告")
        return

    # 生成报告
    report_content = generate_report(results, args.format)

    # 输出
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(report_content)
        logger.info(f"报告已保存到: {output_path}")
    else:
        print(report_content)


def generate_report(
    results: list,
    format: str = "markdown",
) -> str:
    """
    生成故障报告

    Args:
        results: 处理结果列表
        format: 报告格式（markdown/json/markdown）

    Returns:
        报告内容
    """
    if format == "json":
        return json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2)
    elif format == "csv":
        return generate_csv_report(results)
    else:
        return generate_markdown_report(results)


def generate_markdown_report(results: list) -> str:
    """生成Markdown格式报告"""
    lines = [
        "# 接口故障报告",
        "",
        f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        f"总计: {len(results)} 条记录",
        "",
    ]

    # 分类统计
    category_stats: dict[str, int] = {}
    severity_stats: dict[str, int] = {}

    for r in results:
        cat = r.classification.category.value
        sev = r.impact.severity.value
        category_stats[cat] = category_stats.get(cat, 0) + 1
        severity_stats[sev] = severity_stats.get(sev, 0) + 1

    lines.append("## 分类统计")
    for cat, count in sorted(category_stats.items(), key=lambda x: -x[1]):
        lines.append(f"- {cat}: {count}")

    lines.append("")
    lines.append("## 严重程度统计")
    for sev, count in sorted(severity_stats.items(), key=lambda x: x[0]):
        lines.append(f"- {sev}: {count}")

    # 详细记录
    lines.append("")
    lines.append("## 详细记录")
    lines.append("")

    for idx, r in enumerate(results, 1):
        lines.append(f"### {idx}. {r.log_entry.source_system} - {r.log_entry.interface_type.value}")
        lines.append("")
        lines.append(f"- **时间**: {r.log_entry.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"- **分类**: {r.classification.category.value} (置信度: {r.classification.confidence:.2f})")
        lines.append(f"- **严重程度**: {r.impact.severity.value}")
        lines.append(f"- **影响操作数**: {r.impact.affected_operations}")
        lines.append(f"- **影响患者数**: {r.impact.affected_patients}")
        lines.append(f"- **消息**: {r.log_entry.message}")
        if r.classification.evidence:
            lines.append(f"- **证据**: {', '.join(r.classification.evidence)}")
        if r.alert_message:
            lines.append(f"- **告警**: {r.alert_message}")
        lines.append("")

    return "\n".join(lines)


def generate_csv_report(results: list) -> str:
    """生成CSV格式报告"""
    import csv
    import io

    output = io.StringIO()
    writer = csv.writer(output)

    # 表头
    writer.writerow([
        "序号",
        "时间",
        "系统",
        "接口类型",
        "分类",
        "置信度",
        "严重程度",
        "影响操作数",
        "影响患者数",
        "消息",
        "证据",
        "告警",
    ])

    # 数据行
    for idx, r in enumerate(results, 1):
        writer.writerow([
            idx,
            r.log_entry.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            r.log_entry.source_system,
            r.log_entry.interface_type.value,
            r.classification.category.value,
            f"{r.classification.confidence:.2f}",
            r.impact.severity.value,
            r.impact.affected_operations,
            r.impact.affected_patients,
            r.log_entry.message,
            "|".join(r.classification.evidence),
            r.alert_message,
        ])

    return output.getvalue()


def create_parser() -> argparse.ArgumentParser:
    """创建命令行解析器"""
    parser = argparse.ArgumentParser(
        prog="fault-triage",
        description="接口故障值班大屏 - 将HIS/医保/LIS/PACS接口日志自动归类",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # 全局参数
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="显示详细日志",
    )
    parser.add_argument(
        "--config",
        type=str,
        help="配置文件路径（暂未实现）",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="禁用LLM辅助",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        help="输出文件路径",
    )

    # 子命令
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # intake子命令
    intake_parser = subparsers.add_parser(
        "intake",
        help="摄入日志文件或目录",
    )
    intake_parser.add_argument(
        "input",
        type=str,
        help="日志文件或目录路径",
    )
    intake_parser.set_defaults(func=cmd_intake)

    # status子命令
    status_parser = subparsers.add_parser(
        "status",
        help="查看当前故障状态",
    )
    status_parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["table", "json"],
        default="table",
        help="输出格式（默认: table）",
    )
    status_parser.add_argument(
        "--sort-by",
        type=str,
        choices=["severity", "timestamp", "affected_operations"],
        help="排序字段",
    )
    status_parser.add_argument(
        "--sort-order",
        type=str,
        choices=["asc", "desc"],
        default="desc",
        help="排序顺序",
    )
    status_parser.add_argument(
        "--page-size",
        type=int,
        default=20,
        help="每页显示条数",
    )
    status_parser.set_defaults(func=cmd_status)

    # report子命令
    report_parser = subparsers.add_parser(
        "report",
        help="生成故障报告",
    )
    report_parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["markdown", "json", "csv"],
        default="markdown",
        help="报告格式（默认: markdown）",
    )
    report_parser.set_defaults(func=cmd_report)

    return parser


def main() -> None:
    """主入口函数"""
    parser = create_parser()
    args = parser.parse_args()

    # 设置日志
    if args.verbose:
        setup_logging(True)

    # 如果没有子命令，显示帮助
    if not args.command:
        parser.print_help()
        sys.exit(0)

    # 获取流水线
    enable_llm = not args.no_llm
    pipeline = get_pipeline(enable_llm=enable_llm)

    # 执行子命令
    try:
        args.func(args, pipeline)
    except Exception as e:
        logger.error(f"执行失败: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()