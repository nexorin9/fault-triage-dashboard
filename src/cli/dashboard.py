"""
CLI大屏渲染模块
使用 Rich 库实现故障状态可视化大屏
"""
import logging
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional

from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.console import Console
from rich.table import Table
from rich.text import Text
from rich import box

from src.models import FaultCategory, Severity, LogEntry, ClassificationResult, ImpactAssessmentResult
from src.engine.pipeline import TriageResult

logger = logging.getLogger(__name__)


class RefreshMode(str, Enum):
    """刷新模式"""
    MANUAL = "manual"
    AUTO = "auto"
    INTERVAL = "interval"


@dataclass
class DashboardConfig:
    """大屏配置"""
    refresh_interval: int = 5  # 秒
    page_size: int = 20  # 每页显示条数
    sort_by: str = "severity"  # 排序字段：severity, timestamp, affected_operations
    sort_order: str = "desc"  # 排序顺序：asc, desc
    show_severity_colors: bool = True  # 是否显示严重程度颜色
    auto_refresh: bool = False  # 是否自动刷新


class SeverityColors:
    """严重程度颜色映射"""
    COLORS = {
        Severity.严重: "red",
        Severity.高: "yellow",
        Severity.中: "blue",
        Severity.低: "green",
        None: "white",
    }

    @classmethod
    def get_color(cls, severity: Severity) -> str:
        return cls.COLORS.get(severity, "white")

    @classmethod
    def get_style(cls, severity: Severity) -> str:
        color = cls.get_color(severity)
        return f"{color} bold"


class CategoryColors:
    """分类颜色映射"""
    COLORS = {
        FaultCategory.本院HIS故障: "red",
        FaultCategory.网络问题: "yellow",
        FaultCategory.对方系统故障: "magenta",
        FaultCategory.未知待查: "white",
        None: "white",
    }

    @classmethod
    def get_color(cls, category: FaultCategory) -> str:
        return cls.COLORS.get(category, "white")


class DashboardTable:
    """故障状态表格"""

    def __init__(self, config: Optional[DashboardConfig] = None):
        self.config = config or DashboardConfig()
        self.console = Console()
        self.results: list[TriageResult] = []
        self.filtered_results: list[TriageResult] = []
        self.current_page: int = 0
        self.selected_index: int = 0

        # 过滤器状态
        self._filter_system: Optional[str] = None
        self._filter_category: Optional[FaultCategory] = None
        self._filter_severity: Optional[Severity] = None
        self._filter_interface_type: Optional[str] = None
        self._filter_start_time: Optional[datetime] = None
        self._filter_end_time: Optional[datetime] = None
        self._search_keyword: Optional[str] = None
        self._top_n: Optional[int] = None

        # 排序状态（从config初始化）
        self.sort_by = self.config.sort_by
        self.sort_order = self.config.sort_order

    def set_results(self, results: list[TriageResult]) -> None:
        """设置处理结果"""
        self.results = results
        self._apply_filters()
        self.current_page = 0

    def _apply_filters(self) -> None:
        """应用过滤器"""
        self.filtered_results = self.results

        # 按系统过滤
        if self._filter_system:
            self.filtered_results = [
                r for r in self.filtered_results
                if r.log_entry.source_system == self._filter_system
            ]

        # 按分类过滤
        if self._filter_category:
            self.filtered_results = [
                r for r in self.filtered_results
                if r.classification.category == self._filter_category
            ]

        # 按严重程度过滤
        if self._filter_severity:
            self.filtered_results = [
                r for r in self.filtered_results
                if r.impact.severity == self._filter_severity
            ]

        # 按接口类型过滤
        if self._filter_interface_type:
            self.filtered_results = [
                r for r in self.filtered_results
                if r.log_entry.interface_type.value == self._filter_interface_type
            ]

        # 按时间范围过滤
        if self._filter_start_time:
            self.filtered_results = [
                r for r in self.filtered_results
                if r.log_entry.timestamp >= self._filter_start_time
            ]
        if self._filter_end_time:
            self.filtered_results = [
                r for r in self.filtered_results
                if r.log_entry.timestamp <= self._filter_end_time
            ]

        # 按关键字搜索
        if self._search_keyword:
            keyword = self._search_keyword.lower()
            self.filtered_results = [
                r for r in self.filtered_results
                if keyword in r.log_entry.message.lower()
                or keyword in (r.log_entry.request_id or "").lower()
                or keyword in r.log_entry.source_system.lower()
            ]

        # 应用排序
        self._apply_sorting()

        # 应用 top N 限制
        if self._top_n is not None and self._top_n > 0:
            self.filtered_results = self.filtered_results[:self._top_n]

    def _apply_sorting(self) -> None:
        """应用排序"""
        if self.sort_order == "desc":
            reverse = False  # 严重=0, 高=1, 中=2, 低=3, desc means 0 first
        else:
            reverse = True

        if self.sort_by == "severity":
            severity_order = {Severity.严重: 0, Severity.高: 1, Severity.中: 2, Severity.低: 3}
            self.filtered_results = sorted(
                self.filtered_results,
                key=lambda r: severity_order.get(r.impact.severity, 99),
                reverse=reverse,
            )
        elif self.sort_by == "timestamp":
            self.filtered_results = sorted(
                self.filtered_results,
                key=lambda r: r.log_entry.timestamp,
                reverse=reverse,
            )
        elif self.sort_by == "affected_operations":
            self.filtered_results = sorted(
                self.filtered_results,
                key=lambda r: r.impact.affected_operations,
                reverse=reverse,
            )

    def set_filter(
        self,
        system: Optional[str] = None,
        category: Optional[FaultCategory] = None,
        severity: Optional[Severity] = None,
        interface_type: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> None:
        """设置过滤器"""
        self._filter_system = system
        self._filter_category = category
        self._filter_severity = severity
        self._filter_interface_type = interface_type
        self._filter_start_time = start_time
        self._filter_end_time = end_time
        self._apply_filters()

    def set_search(self, keyword: Optional[str]) -> None:
        """设置搜索关键字"""
        self._search_keyword = keyword
        self._apply_filters()

    def set_top_n(self, n: Optional[int]) -> None:
        """设置只显示前N条"""
        self._top_n = n
        self._apply_filters()

    def set_sort(self, sort_by: str, sort_order: str) -> None:
        """设置排序"""
        self.sort_by = sort_by
        self.sort_order = sort_order
        self._apply_sorting()

    def get_total_pages(self) -> int:
        """获取总页数"""
        if self.config.page_size <= 0:
            return 1
        return max(1, (len(self.filtered_results) + self.config.page_size - 1) // self.config.page_size)

    def get_page_results(self) -> list[TriageResult]:
        """获取当前页的结果"""
        start = self.current_page * self.config.page_size
        end = start + self.config.page_size
        return self.filtered_results[start:end]

    def next_page(self) -> None:
        """下一页"""
        if self.current_page < self.get_total_pages() - 1:
            self.current_page += 1

    def prev_page(self) -> None:
        """上一页"""
        if self.current_page > 0:
            self.current_page -= 1

    def select_next(self) -> None:
        """选择下一条"""
        if self.selected_index < len(self.get_page_results()) - 1:
            self.selected_index += 1

    def select_prev(self) -> None:
        """选择上一条"""
        if self.selected_index > 0:
            self.selected_index -= 1

    def _format_severity(self, severity: Severity) -> Text:
        """格式化严重程度（带颜色）"""
        color = SeverityColors.get_color(severity)
        return Text(severity.value, style=f"{color} bold")

    def _format_category(self, category: FaultCategory) -> Text:
        """格式化分类（带颜色）"""
        color = CategoryColors.get_color(category)
        return Text(category.value, style=color)

    def _format_timestamp(self, timestamp: datetime) -> str:
        """格式化时间戳"""
        return timestamp.strftime("%m-%d %H:%M:%S")

    def build_table(self) -> Table:
        """构建表格"""
        table = Table(
            title="[bold]接口故障值班大屏[/bold]",
            box=box.ROUNDED,
            show_header=True,
            header_style="bold cyan",
            title_style="bold",
            caption=f"共 {len(self.filtered_results)} 条记录，第 {self.current_page + 1}/{self.get_total_pages()} 页",
        )

        # 添加列
        table.add_column("序号", style="dim", width=5, justify="right")
        table.add_column("时间", width=12)
        table.add_column("系统", width=12)
        table.add_column("接口类型", width=10)
        table.add_column("分类", width=14)
        table.add_column("影响操作", width=10, justify="right")
        table.add_column("影响患者", width=10, justify="right")
        table.add_column("严重程度", width=8, justify="center")

        # 获取当前页数据
        page_results = self.get_page_results()

        for idx, result in enumerate(page_results):
            log_entry = result.log_entry
            classification = result.classification
            impact = result.impact

            # 序号（全局）
            global_idx = self.current_page * self.config.page_size + idx + 1

            # 行样式
            if idx == self.selected_index:
                row_style = "reverse"
            else:
                row_style = ""

            severity_text = self._format_severity(impact.severity)
            category_text = self._format_category(classification.category)

            table.add_row(
                str(global_idx),
                self._format_timestamp(log_entry.timestamp),
                log_entry.source_system,
                log_entry.interface_type.value,
                category_text,
                str(impact.affected_operations),
                str(impact.affected_patients),
                severity_text,
                style=row_style,
            )

        return table

    def build_summary_panel(self) -> Panel:
        """构建汇总面板"""
        # 统计各分类数量
        category_stats: dict[str, int] = {}
        severity_stats: dict[str, int] = {}

        for result in self.filtered_results:
            cat = result.classification.category.value
            sev = result.impact.severity.value
            category_stats[cat] = category_stats.get(cat, 0) + 1
            severity_stats[sev] = severity_stats.get(sev, 0) + 1

        summary_lines = []
        summary_lines.append("[bold]故障分类统计[/bold]")
        for cat, count in sorted(category_stats.items(), key=lambda x: -x[1]):
            summary_lines.append(f"  {cat}: {count}")

        summary_lines.append("")
        summary_lines.append("[bold]严重程度统计[/bold]")
        severity_order = ["严重", "高", "中", "低"]
        for sev in severity_order:
            count = severity_stats.get(sev, 0)
            color = SeverityColors.get_color(Severity(sev))
            summary_lines.append(f"  [{color}]{sev}[/{color}]: {count}")

        summary_lines.append("")
        summary_lines.append(f"[dim]总计: {len(self.filtered_results)} 条[/dim]")

        text = Text("\n".join(summary_lines))
        return Panel(text, title="汇总", box=box.SIMPLE)

    def render(self) -> None:
        """渲染大屏"""
        self.console.print(self.build_table())

    def render_with_summary(self) -> None:
        """渲染大屏（带汇总面板）"""
        layout = Layout()
        layout.split_column(
            Layout(name="table", ratio=3),
            Layout(name="summary", ratio=1),
        )

        table = self.build_table()
        summary = self.build_summary_panel()

        # 使用 Group 替代直接赋值
        layout["table"].update(Panel(table, box=box.ROUNDED))
        layout["summary"].update(summary)

        self.console.print(layout)

    def render_to_string(self) -> str:
        """渲染为字符串（用于测试）"""
        with self.console.capture() as capture:
            self.render()
        return capture.get()

    def get_selected_result(self) -> Optional[TriageResult]:
        """获取选中的结果"""
        page_results = self.get_page_results()
        if 0 <= self.selected_index < len(page_results):
            return page_results[self.selected_index]
        return None

    def build_detail_view(self, result: TriageResult) -> Panel:
        """构建选中条目的详情视图"""
        log_entry = result.log_entry
        classification = result.classification
        impact = result.impact

        detail_lines = []

        # 基础信息
        detail_lines.append("[bold cyan]基本信息[/bold cyan]")
        detail_lines.append(f"  时间戳: {log_entry.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        detail_lines.append(f"  系统: {log_entry.source_system}")
        detail_lines.append(f"  接口类型: {log_entry.interface_type.value}")
        detail_lines.append(f"  日志级别: {log_entry.log_level or 'N/A'}")
        if log_entry.request_id:
            detail_lines.append(f"  请求ID: {log_entry.request_id}")

        detail_lines.append("")

        # 分类结果
        detail_lines.append("[bold cyan]分类结果[/bold cyan]")
        category_color = CategoryColors.get_color(classification.category)
        detail_lines.append(f"  分类: [{category_color}]{classification.category.value}[/{category_color}]")
        detail_lines.append(f"  置信度: {classification.confidence:.2f}")
        detail_lines.append(f"  规则来源: {classification.rule_applied or 'N/A'}")
        detail_lines.append(f"  LLM辅助: {'是' if classification.llm_assisted else '否'}")

        # 证据链
        detail_lines.append("")
        detail_lines.append("[bold cyan]证据链[/bold cyan]")
        if classification.evidence:
            for i, ev in enumerate(classification.evidence, 1):
                detail_lines.append(f"  {i}. {ev}")
        else:
            detail_lines.append("  无")

        detail_lines.append("")

        # 影响评估
        detail_lines.append("[bold cyan]影响评估[/bold cyan]")
        severity_color = SeverityColors.get_color(impact.severity)
        detail_lines.append(f"  严重程度: [{severity_color}]{impact.severity.value}[/{severity_color}]")
        detail_lines.append(f"  受影响操作数: {impact.affected_operations}")
        detail_lines.append(f"  受影响患者数: {impact.affected_patients}")
        detail_lines.append(f"  超时率: {impact.timeout_rate:.2%}")
        if impact.estimated_recovery_time:
            detail_lines.append(f"  预计恢复时间: {impact.estimated_recovery_time}分钟")

        detail_lines.append("")

        # 告警措辞
        detail_lines.append("[bold cyan]告警措辞[/bold cyan]")
        alert_msg = self._generate_alert_message(result)
        detail_lines.append(f"  {alert_msg}")

        detail_lines.append("")

        # 原始日志
        detail_lines.append("[bold cyan]原始日志内容[/bold cyan]")
        raw_lines = log_entry.raw_content.split('\n')
        for line in raw_lines[:20]:  # 限制最多20行
            detail_lines.append(f"  {line}")
        if len(raw_lines) > 20:
            detail_lines.append(f"  ... (还有 {len(raw_lines) - 20} 行)")

        text = Text("\n".join(detail_lines))
        return Panel(
            text,
            title=f"[bold]详情 - {log_entry.source_system} / {log_entry.request_id or 'N/A'}[/bold]",
            box=box.ROUNDED,
            padding=(1, 1),
        )

    def _generate_alert_message(self, result: TriageResult) -> str:
        """生成告警措辞"""
        impact = result.impact
        classification = result.classification

        category_text = classification.category.value
        severity_text = impact.severity.value

        if impact.affected_operations > 100:
            size_desc = "大规模"
        elif impact.affected_operations > 50:
            size_desc = "中规模"
        elif impact.affected_operations > 10:
            size_desc = "小规模"
        else:
            size_desc = "局部"

        if impact.affected_patients > 0:
            patient_desc = f", 影响患者 {impact.affected_patients} 人"
        else:
            patient_desc = ""

        alert = f"[{severity_text}]{size_desc}{category_text}[/{severity_text}]"
        alert += f", {impact.affected_operations} 次操作{patient_desc}"
        alert += f", 超时率 {impact.timeout_rate:.1%}"

        return alert

    def show_detail(self) -> Optional[Panel]:
        """显示选中条目的详情视图"""
        result = self.get_selected_result()
        if result:
            return self.build_detail_view(result)
        return None

    def render_detail(self) -> None:
        """渲染详情视图到控制台"""
        panel = self.show_detail()
        if panel:
            self.console.print(panel)
        else:
            self.console.print("[yellow]没有选中的条目[/yellow]")


class InteractiveDashboard:
    """交互式大屏（支持键盘操作）"""

    def __init__(self, dashboard_table: DashboardTable):
        self.dashboard_table = dashboard_table
        self.console = Console()
        self.is_detail_mode = False

    def _render_main_view(self) -> None:
        """渲染主视图"""
        self.console.clear()
        self.dashboard_table.render_with_summary()
        self._print_help()

    def _render_detail_view(self) -> None:
        """渲染详情视图"""
        self.console.clear()
        self.dashboard_table.render_detail()
        self._print_detail_help()

    def _print_help(self) -> None:
        """打印帮助信息"""
        help_text = Text("\n[dim]操作: j/↓ 下移  k/↑ 上移  Enter 查看详情  r 刷新  q 退出[/dim]")
        self.console.print(help_text)

    def _print_detail_help(self) -> None:
        """打印详情视图帮助信息"""
        help_text = Text("\n[dim]操作: q/ESC 返回列表  r 刷新详情[/dim]")
        self.console.print(help_text)

    def run(self, get_results_callback: Optional[Callable[[], list[TriageResult]]] = None) -> None:
        """运行交互式大屏"""
        running = True
        while running:
            if not self.is_detail_mode:
                self._render_main_view()
                try:
                    key = self.console.input("\n请输入操作: ").strip().lower()
                    if key in ['q', 'quit', 'exit']:
                        running = False
                    elif key in ['j', 'down', 's']:
                        self.dashboard_table.select_next()
                    elif key in ['k', 'up', 'w']:
                        self.dashboard_table.select_prev()
                    elif key in ['', 'enter']:
                        self.is_detail_mode = True
                    elif key in ['r', 'refresh']:
                        if get_results_callback:
                            results = get_results_callback()
                            self.dashboard_table.set_results(results)
                    elif key == 'n':
                        self.dashboard_table.next_page()
                    elif key == 'p':
                        self.dashboard_table.prev_page()
                except (KeyboardInterrupt, EOFError):
                    running = False
            else:
                self._render_detail_view()
                try:
                    key = self.console.input("\n请输入操作: ").strip().lower()
                    if key in ['q', 'quit', 'exit', 'esc', '']:
                        self.is_detail_mode = False
                    elif key in ['r', 'refresh']:
                        # 刷新详情（重新构建视图）
                        pass
                except (KeyboardInterrupt, EOFError):
                    running = False


class DashboardRenderer:
    """大屏渲染器（支持实时刷新）"""

    def __init__(
        self,
        config: Optional[DashboardConfig] = None,
        get_results_callback: Optional[Callable[[], list[TriageResult]]] = None,
    ):
        self.config = config or DashboardConfig()
        self.get_results_callback = get_results_callback
        self.console = Console()
        self.dashboard_table = DashboardTable(self.config)

    def set_results_callback(self, callback: Callable[[], list[TriageResult]]) -> None:
        """设置获取结果的回调函数"""
        self.get_results_callback = callback

    def _refresh(self) -> bool:
        """刷新数据并检查是否有变化"""
        if self.get_results_callback:
            results = self.get_results_callback()
            self.dashboard_table.set_results(results)
            return True
        return False

    def render_static(self, results: list[TriageResult]) -> None:
        """静态渲染"""
        self.dashboard_table.set_results(results)
        self.dashboard_table.render()

    def render_live(
        self,
        results: list[TriageResult],
        auto_refresh: bool = False,
        refresh_interval: int = 5,
    ) -> None:
        """实时渲染"""
        self.dashboard_table.set_results(results)

        if auto_refresh:
            self._run_live(refresh_interval)
        else:
            self.dashboard_table.render()

    def _run_live(self, refresh_interval: int) -> None:
        """运行实时渲染循环"""
        with Live(
            self.dashboard_table.build_table(),
            console=self.console,
            refresh_per_second=1,
            auto_refresh=False,
        ) as live:
            while True:
                self._refresh()
                live.update(self.dashboard_table.build_table())
                time.sleep(refresh_interval)

    def get_dashboard_table(self) -> DashboardTable:
        """获取表格实例（用于交互操作）"""
        return self.dashboard_table


def create_dashboard(
    results: list[TriageResult],
    sort_by: str = "severity",
    sort_order: str = "desc",
    page_size: int = 20,
) -> DashboardTable:
    """
    创建大屏表格的便捷函数

    Args:
        results: 处理结果列表
        sort_by: 排序字段
        sort_order: 排序顺序
        page_size: 每页条数

    Returns:
        DashboardTable实例
    """
    config = DashboardConfig(
        sort_by=sort_by,
        sort_order=sort_order,
        page_size=page_size,
    )
    dashboard = DashboardTable(config)
    dashboard.set_results(results)
    return dashboard


def render_results(
    results: list[TriageResult],
    sort_by: str = "severity",
    sort_order: str = "desc",
    page_size: int = 20,
) -> None:
    """
    渲染结果的便捷函数

    Args:
        results: 处理结果列表
        sort_by: 排序字段
        sort_order: 排序顺序
        page_size: 每页条数
    """
    dashboard = create_dashboard(results, sort_by, sort_order, page_size)
    dashboard.render()