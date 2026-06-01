"""
CLI模块
提供命令行界面和故障大屏功能
"""
from src.cli.dashboard import (
    DashboardConfig,
    DashboardRenderer,
    DashboardTable,
    create_dashboard,
    render_results,
    SeverityColors,
    CategoryColors,
)

__all__ = [
    "DashboardConfig",
    "DashboardRenderer",
    "DashboardTable",
    "create_dashboard",
    "render_results",
    "SeverityColors",
    "CategoryColors",
]