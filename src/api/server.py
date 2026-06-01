"""
FastAPI Web接口 - 基础框架
支持日志摄入、查询、健康检查等基础功能
"""
import logging
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.models import LogEntry, ClassificationResult, ImpactAssessmentResult, FaultCategory, Severity
from src.engine.pipeline import FaultTriagePipeline, PipelineConfig

logger = logging.getLogger(__name__)

app = FastAPI(
    title="故障值班大屏 API",
    description="接口故障值班大屏 - 日志摄入与查询接口",
    version="0.1.0",
)

# 添加CORS中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局流水线实例
pipeline: Optional[FaultTriagePipeline] = None


class LogInput(BaseModel):
    """日志输入模型"""
    timestamp: Optional[datetime] = None
    source_system: str = ""
    interface_type: str = "其他"
    log_level: str = "INFO"
    message: str = ""
    raw_content: str = ""
    patient_ids: list[str] = []
    request_id: Optional[str] = None


class LogDetailResponse(BaseModel):
    """日志详情响应模型"""
    timestamp: datetime
    source_system: str
    interface_type: str
    log_level: str
    message: str
    raw_content: str
    patient_ids: list[str]
    request_id: Optional[str]


class StatusResponse(BaseModel):
    """状态响应模型"""
    total: int
    by_category: dict[str, int]
    by_severity: dict[str, int]


def get_pipeline() -> FaultTriagePipeline:
    """获取或创建流水线实例"""
    global pipeline
    if pipeline is None:
        pipeline = FaultTriagePipeline()
    return pipeline


@app.post("/logs", response_model=dict)
async def ingest_log(log_input: LogInput):
    """
    摄入单条日志

    Args:
        log_input: 日志输入

    Returns:
        处理结果
    """
    try:
        pl = get_pipeline()
        # 转换为原始日志行
        raw_line = log_input.raw_content or log_input.message
        result = pl.process_single(raw_line)

        if result is None:
            raise HTTPException(status_code=400, detail="日志解析失败")

        return result.to_dict()
    except Exception as e:
        logger.error(f"摄入日志失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/logs/batch", response_model=dict)
async def ingest_logs_batch(log_inputs: list[LogInput]):
    """
    批量摄入日志

    Args:
        log_inputs: 日志输入列表

    Returns:
        处理结果统计
    """
    try:
        pl = get_pipeline()
        raw_lines = [li.raw_content or li.message for li in log_inputs]
        results = pl.process_batch(raw_lines)

        return {
            "total": len(log_inputs),
            "processed": len(results),
            "failed": len(log_inputs) - len(results),
        }
    except Exception as e:
        logger.error(f"批量摄入日志失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/status", response_model=StatusResponse)
async def get_status():
    """
    查询当前故障状态

    Returns:
        状态统计
    """
    try:
        pl = get_pipeline()
        summary = pl.get_summary()

        return StatusResponse(
            total=summary.get("total", 0),
            by_category=summary.get("by_category", {}),
            by_severity=summary.get("by_severity", {}),
        )
    except Exception as e:
        logger.error(f"查询状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/logs/{request_id}", response_model=dict)
async def get_log_detail(request_id: str):
    """
    查询单条日志详情

    Args:
        request_id: 请求ID

    Returns:
        日志详情
    """
    try:
        pl = get_pipeline()
        results = pl.get_results()

        for result in results:
            if result.log_entry.request_id == request_id:
                return result.to_dict()

        raise HTTPException(status_code=404, detail=f"未找到请求ID: {request_id}")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询日志详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health_check():
    """
    健康检查端点

    Returns:
        服务状态
    """
    return {
        "status": "healthy",
        "version": "0.1.0",
        "timestamp": datetime.now().isoformat(),
    }


# ============== 高级查询接口 ==============


@app.get("/logs/filter")
async def filter_logs(
    page: int = Query(1, ge=1, description="页码，从1开始"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    sort_by: str = Query("timestamp", description="排序字段：timestamp/severity/affected_operations"),
    order: str = Query("desc", description="排序方向：asc/desc"),
    source_system: Optional[str] = Query(None, description="按系统过滤"),
    interface_type: Optional[str] = Query(None, description="按接口类型过滤"),
    category: Optional[str] = Query(None, description="按分类结果过滤"),
    severity: Optional[str] = Query(None, description="按严重程度过滤"),
    start_time: Optional[datetime] = Query(None, description="开始时间"),
    end_time: Optional[datetime] = Query(None, description="结束时间"),
    keyword: Optional[str] = Query(None, description="搜索关键字"),
):
    """
    高级过滤查询接口

    Args:
        page: 页码
        page_size: 每页条数
        sort_by: 排序字段
        order: 排序方向
        source_system: 按系统过滤
        interface_type: 按接口类型过滤
        category: 按分类结果过滤
        severity: 按严重程度过滤
        start_time: 开始时间
        end_time: 结束时间
        keyword: 搜索关键字

    Returns:
        分页结果
    """
    try:
        pl = get_pipeline()
        results = pl.get_results()

        # 应用过滤器
        filtered = []
        for result in results:
            # 时间范围过滤
            if start_time and result.log_entry.timestamp < start_time:
                continue
            if end_time and result.log_entry.timestamp > end_time:
                continue

            # 系统过滤
            if source_system and result.log_entry.source_system != source_system:
                continue

            # 接口类型过滤
            if interface_type and result.log_entry.interface_type != interface_type:
                continue

            # 分类过滤
            if category and result.classification.category.value != category:
                continue

            # 严重程度过滤
            if severity and result.impact.severity.value != severity:
                continue

            # 关键字搜索
            if keyword:
                msg = result.log_entry.message.lower()
                raw = result.log_entry.raw_content.lower()
                if keyword.lower() not in msg and keyword.lower() not in raw:
                    continue

            filtered.append(result)

        # 排序
        reverse = order.lower() == "desc"
        if sort_by == "severity":
            severity_order = {"严重": 0, "高": 1, "中": 2, "低": 3, "未知": 4}
            filtered.sort(
                key=lambda x: severity_order.get(x.impact.severity.value, 5), reverse=reverse
            )
        elif sort_by == "affected_operations":
            filtered.sort(
                key=lambda x: x.impact.affected_operations, reverse=reverse
            )
        elif sort_by == "affected_patients":
            filtered.sort(
                key=lambda x: x.impact.affected_patients, reverse=reverse
            )
        else:  # timestamp
            filtered.sort(
                key=lambda x: x.log_entry.timestamp, reverse=reverse
            )

        # 分页
        total = len(filtered)
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        page_items = filtered[start_idx:end_idx]

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
            "items": [r.to_dict() for r in page_items],
        }
    except Exception as e:
        logger.error(f"过滤查询失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/stats/impact")
async def get_impact_stats(
    start_time: Optional[datetime] = Query(None, description="开始时间"),
    end_time: Optional[datetime] = Query(None, description="结束时间"),
):
    """
    影响聚合统计接口

    Args:
        start_time: 开始时间
        end_time: 结束时间

    Returns:
        聚合影响数据
    """
    try:
        pl = get_pipeline()
        results = pl.get_results()

        total_operations = 0
        total_patients: set[str] = set()
        total_count = 0
        timeout_count = 0

        by_category: dict[str, int] = {}
        by_severity: dict[str, int] = {}
        by_interface: dict[str, int] = {}

        for result in results:
            # 时间范围过滤
            if start_time and result.log_entry.timestamp < start_time:
                continue
            if end_time and result.log_entry.timestamp > end_time:
                continue

            total_count += 1
            total_operations += result.impact.affected_operations
            total_patients.update(result.impact.affected_patients)
            timeout_count += 1 if result.impact.timeout_rate > 0 else 0

            cat = result.classification.category.value
            by_category[cat] = by_category.get(cat, 0) + 1

            sev = result.impact.severity.value
            by_severity[sev] = by_severity.get(sev, 0) + 1

            iface = result.log_entry.interface_type
            by_interface[iface] = by_interface.get(iface, 0) + 1

        return {
            "total_logs": total_count,
            "total_affected_operations": total_operations,
            "total_affected_patients": len(total_patients),
            "timeout_count": timeout_count,
            "timeout_rate": round(timeout_count / total_count, 4) if total_count > 0 else 0,
            "by_category": by_category,
            "by_severity": by_severity,
            "by_interface_type": by_interface,
        }
    except Exception as e:
        logger.error(f"影响统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.on_event("startup")
async def startup_event():
    """启动时初始化"""
    logger.info("故障值班大屏 API 启动")
    get_pipeline()


@app.on_event("shutdown")
async def shutdown_event():
    """关闭时清理"""
    logger.info("故障值班大屏 API 关闭")