"""
缓存管理模块
提供分析结果的简单文件持久化，支持按 ID 查询历史记录和缓存过期机制
"""

import os
import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
import shutil

from .logger import get_cache_logger

logger = get_cache_logger()


def generate_result_id(record_id: str, department: str, timestamp: Optional[str] = None) -> str:
    """
    生成唯一的结果 ID

    Args:
        record_id: 病历号
        department: 科室
        timestamp: 时间戳（可选）

    Returns:
        唯一 ID 字符串
    """
    if timestamp is None:
        timestamp = datetime.now().isoformat()

    # 使用病历号、科室和时间戳生成唯一 ID
    raw = f"{record_id}_{department}_{timestamp}"
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:16]


def save_analysis_result(
    result: Dict[str, Any],
    cache_dir: str,
    result_id: Optional[str] = None,
    expire_days: int = 7
) -> str:
    """
    保存分析结果到缓存

    Args:
        result: 分析结果字典
        cache_dir: 缓存目录路径
        result_id: 指定的 result_id（可选，默认自动生成）
        expire_days: 缓存过期天数（默认 7 天）

    Returns:
        保存的 result_id
    """
    # 生成或使用指定的 result_id
    if result_id is None:
        record_id = result.get("record_id", "unknown")
        department = result.get("department", "unknown")
        timestamp = result.get("timestamp") or result.get("admission_time")
        result_id = generate_result_id(record_id, department, timestamp)

    # 确保缓存目录存在
    cache_path = Path(cache_dir)
    cache_path.mkdir(parents=True, exist_ok=True)

    # 构建缓存文件路径
    cache_file = cache_path / f"{result_id}.json"
    meta_file = cache_path / f"{result_id}.meta"

    # 添加元数据
    meta = {
        "result_id": result_id,
        "record_id": result.get("record_id", "unknown"),
        "department": result.get("department", "unknown"),
        "doctor": result.get("doctor", "unknown"),
        "debt_score": result.get("debt_score", 0),
        "debt_level": result.get("debt_level", "未知"),
        "created_at": datetime.now().isoformat(),
        "expire_at": (datetime.now() + timedelta(days=expire_days)).isoformat(),
        "cached": True
    }

    try:
        # 写入结果文件
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        # 写入元数据文件
        with open(meta_file, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        logger.info(f"分析结果已缓存: {result_id}")
        return result_id

    except Exception as e:
        logger.error(f"保存缓存失败: {e}")
        raise


def get_analysis_result(result_id: str, cache_dir: str) -> Optional[Dict[str, Any]]:
    """
    从缓存获取分析结果

    Args:
        result_id: 分析结果 ID
        cache_dir: 缓存目录路径

    Returns:
        分析结果字典，如果不存在或已过期则返回 None
    """
    cache_path = Path(cache_dir)
    cache_file = cache_path / f"{result_id}.json"
    meta_file = cache_path / f"{result_id}.meta"

    # 检查缓存文件是否存在
    if not cache_file.exists():
        logger.debug(f"缓存不存在: {result_id}")
        return None

    # 检查元数据文件
    if not meta_file.exists():
        logger.warning(f"元数据文件缺失: {result_id}")
        # 尝试直接读取（向后兼容）
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    try:
        # 读取元数据
        with open(meta_file, "r", encoding="utf-8") as f:
            meta = json.load(f)

        # 检查是否过期
        expire_at_str = meta.get("expire_at")
        if expire_at_str:
            expire_at = datetime.fromisoformat(expire_at_str)
            if datetime.now() > expire_at:
                logger.info(f"缓存已过期: {result_id}")
                # 删除过期文件
                cache_file.unlink(missing_ok=True)
                meta_file.unlink(missing_ok=True)
                return None

        # 读取结果
        with open(cache_file, "r", encoding="utf-8") as f:
            result = json.load(f)

        logger.debug(f"从缓存获取: {result_id}")
        return result

    except Exception as e:
        logger.error(f"读取缓存失败: {e}")
        return None


def get_analysis_meta(result_id: str, cache_dir: str) -> Optional[Dict[str, Any]]:
    """
    获取分析结果的元数据

    Args:
        result_id: 分析结果 ID
        cache_dir: 缓存目录路径

    Returns:
        元数据字典，如果不存在则返回 None
    """
    cache_path = Path(cache_dir)
    meta_file = cache_path / f"{result_id}.meta"

    if not meta_file.exists():
        return None

    try:
        with open(meta_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def list_cached_results(
    cache_dir: str,
    department: Optional[str] = None,
    include_expired: bool = False
) -> List[Dict[str, Any]]:
    """
    列出缓存的分析结果

    Args:
        cache_dir: 缓存目录路径
        department: 可选，按科室过滤
        include_expired: 是否包含已过期的缓存（默认 False）

    Returns:
        缓存结果元数据列表
    """
    cache_path = Path(cache_dir)

    if not cache_path.exists():
        return []

    results = []

    # 遍历所有 .meta 文件
    for meta_file in cache_path.glob("*.meta"):
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)

            # 检查过期
            expire_at_str = meta.get("expire_at")
            is_expired = False
            if expire_at_str:
                expire_at = datetime.fromisoformat(expire_at_str)
                is_expired = datetime.now() > expire_at

            # 过滤
            if not include_expired and is_expired:
                continue

            if department and meta.get("department") != department:
                continue

            meta["is_expired"] = is_expired
            results.append(meta)

        except Exception as e:
            logger.warning(f"读取元数据失败 {meta_file}: {e}")
            continue

    # 按创建时间倒序排列
    results.sort(key=lambda x: x.get("created_at", ""), reverse=True)

    return results


def clear_expired_cache(cache_dir: str) -> int:
    """
    清理过期的缓存文件

    Args:
        cache_dir: 缓存目录路径

    Returns:
        清理的文件数量
    """
    cache_path = Path(cache_dir)

    if not cache_path.exists():
        return 0

    cleared_count = 0
    now = datetime.now()

    for meta_file in cache_path.glob("*.meta"):
        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)

            expire_at_str = meta.get("expire_at")
            if expire_at_str:
                expire_at = datetime.fromisoformat(expire_at_str)
                if now > expire_at:
                    # 删除缓存文件和元数据文件
                    result_id = meta.get("result_id", meta_file.stem)
                    cache_file = cache_path / f"{result_id}.json"

                    if cache_file.exists():
                        cache_file.unlink()
                    meta_file.unlink()

                    cleared_count += 1
                    logger.debug(f"已清理过期缓存: {result_id}")

        except Exception as e:
            logger.warning(f"清理缓存失败 {meta_file}: {e}")
            continue

    if cleared_count > 0:
        logger.info(f"已清理 {cleared_count} 个过期缓存")

    return cleared_count


def clear_all_cache(cache_dir: str) -> int:
    """
    清理所有缓存文件

    Args:
        cache_dir: 缓存目录路径

    Returns:
        清理的文件数量
    """
    cache_path = Path(cache_dir)

    if not cache_path.exists():
        return 0

    cleared_count = 0

    for cache_file in cache_path.glob("*.json"):
        try:
            cache_file.unlink()
            cleared_count += 1
        except Exception:
            continue

    for meta_file in cache_path.glob("*.meta"):
        try:
            meta_file.unlink()
        except Exception:
            continue

    logger.info(f"已清理所有缓存: {cleared_count} 个文件")
    return cleared_count


def get_cache_stats(cache_dir: str) -> Dict[str, Any]:
    """
    获取缓存统计信息

    Args:
        cache_dir: 缓存目录路径

    Returns:
        缓存统计字典
    """
    cache_path = Path(cache_dir)

    if not cache_path.exists():
        return {
            "total": 0,
            "expired": 0,
            "active": 0,
            "total_size_bytes": 0
        }

    now = datetime.now()
    total = 0
    expired = 0
    total_size = 0

    for meta_file in cache_path.glob("*.meta"):
        total += 1

        try:
            with open(meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)

            expire_at_str = meta.get("expire_at")
            if expire_at_str:
                expire_at = datetime.fromisoformat(expire_at_str)
                if now > expire_at:
                    expired += 1

        except Exception:
            continue

    for cache_file in cache_path.glob("*.json"):
        try:
            total_size += cache_file.stat().st_size
        except Exception:
            continue

    return {
        "total": total,
        "expired": expired,
        "active": total - expired,
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / (1024 * 1024), 2)
    }


class AnalysisCache:
    """
    分析结果缓存类

    封装缓存操作，提供更友好的接口
    """

    def __init__(self, cache_dir: str, expire_days: int = 7):
        """
        初始化缓存管理器

        Args:
            cache_dir: 缓存目录路径
            expire_days: 缓存过期天数（默认 7 天）
        """
        self.cache_dir = cache_dir
        self.expire_days = expire_days

    def save(self, result: Dict[str, Any], result_id: Optional[str] = None) -> str:
        """
        保存分析结果

        Args:
            result: 分析结果字典
            result_id: 指定的 result_id（可选）

        Returns:
            保存的 result_id
        """
        return save_analysis_result(
            result=result,
            cache_dir=self.cache_dir,
            result_id=result_id,
            expire_days=self.expire_days
        )

    def get(self, result_id: str) -> Optional[Dict[str, Any]]:
        """
        获取分析结果

        Args:
            result_id: 分析结果 ID

        Returns:
            分析结果字典，如果不存在或已过期则返回 None
        """
        return get_analysis_result(result_id, self.cache_dir)

    def list(self, department: Optional[str] = None, include_expired: bool = False) -> List[Dict[str, Any]]:
        """
        列出缓存的分析结果

        Args:
            department: 可选，按科室过滤
            include_expired: 是否包含已过期的缓存

        Returns:
            缓存结果元数据列表
        """
        return list_cached_results(self.cache_dir, department, include_expired)

    def clear_expired(self) -> int:
        """
        清理过期的缓存

        Returns:
            清理的文件数量
        """
        return clear_expired_cache(self.cache_dir)

    def clear_all(self) -> int:
        """
        清理所有缓存

        Returns:
            清理的文件数量
        """
        return clear_all_cache(self.cache_dir)

    def stats(self) -> Dict[str, Any]:
        """
        获取缓存统计信息

        Returns:
            缓存统计字典
        """
        return get_cache_stats(self.cache_dir)