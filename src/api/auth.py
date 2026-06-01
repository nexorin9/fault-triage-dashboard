"""
API认证与限流模块
"""
import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

logger = logging.getLogger(__name__)

# API Key验证
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


class RateLimiter:
    """请求限流器"""

    def __init__(self, requests_per_minute: int = 60):
        """
        初始化限流器

        Args:
            requests_per_minute: 每分钟允许请求数
        """
        self.requests_per_minute = requests_per_minute
        self.requests: dict[str, list[datetime]] = defaultdict(list)

    def is_allowed(self, key: str) -> bool:
        """
        检查是否允许请求

        Args:
            key: 标识键（IP或API Key）

        Returns:
            是否允许
        """
        now = datetime.now()
        cutoff = now - timedelta(minutes=1)

        # 清理旧请求
        self.requests[key] = [
            req_time for req_time in self.requests[key] if req_time > cutoff
        ]

        # 检查是否超限
        if len(self.requests[key]) >= self.requests_per_minute:
            return False

        # 记录新请求
        self.requests[key].append(now)
        return True

    def get_remaining(self, key: str) -> int:
        """获取剩余请求数"""
        now = datetime.now()
        cutoff = now - timedelta(minutes=1)
        recent_requests = [
            req_time for req_time in self.requests[key] if req_time > cutoff
        ]
        return max(0, self.requests_per_minute - len(recent_requests))


# 全局限流器实例
_rate_limiter: Optional[RateLimiter] = None


def init_rate_limiter(requests_per_minute: int = 60):
    """初始化限流器"""
    global _rate_limiter
    _rate_limiter = RateLimiter(requests_per_minute)


def get_rate_limiter() -> RateLimiter:
    """获取限流器实例"""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()
    return _rate_limiter


async def verify_api_key(
    request: Request,
    api_key: Optional[str] = Security(api_key_header),
    config_api_key: Optional[str] = None,
):
    """
    验证API Key

    Args:
        request: 请求对象
        api_key: API Key头
        config_api_key: 配置中的API Key

    Returns:
        验证通过返回True

    Raises:
        HTTPException: 验证失败
    """
    # 如果没有配置API Key，则不验证
    if not config_api_key:
        return True

    # 如果没有提供API Key
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="缺少API Key，请使用 X-API-Key 头提供",
        )

    # 验证API Key
    if api_key != config_api_key:
        raise HTTPException(
            status_code=403,
            detail="无效的API Key",
        )

    return True


async def check_rate_limit(request: Request, config_rate_limit: int = 60):
    """
    检查请求限流

    Args:
        request: 请求对象
        config_rate_limit: 配置的限流值

    Returns:
        验证通过返回True

    Raises:
        HTTPException: 超过限流
    """
    # 获取客户端标识
    client_ip = request.client.host if request.client else "unknown"
    api_key = request.headers.get("X-API-Key", "")

    # 优先使用API Key作为限流键
    limit_key = api_key if api_key else client_ip

    limiter = get_rate_limiter()

    if not limiter.is_allowed(limit_key):
        remaining = limiter.get_remaining(limit_key)
        raise HTTPException(
            status_code=429,
            detail=f"请求过于频繁，请稍后再试。剩余请求数: {remaining}",
        )

    return True


class APIAuthMiddleware:
    """API认证中间件（可选使用）"""

    def __init__(self, api_key: Optional[str] = None, rate_limit: int = 60):
        self.api_key = api_key
        self.rate_limit = rate_limit
        self.limiter = RateLimiter(rate_limit)

    async def __call__(self, request: Request):
        """处理请求"""
        # 验证API Key
        if self.api_key:
            api_key = request.headers.get("X-API-Key")
            if api_key != self.api_key:
                raise HTTPException(
                    status_code=401,
                    detail="无效的API Key",
                )

        # 检查限流
        client_ip = request.client.host if request.client else "unknown"
        if not self.limiter.is_allowed(client_ip):
            raise HTTPException(
                status_code=429,
                detail="请求过于频繁，请稍后再试",
            )