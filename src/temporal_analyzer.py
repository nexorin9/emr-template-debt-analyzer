"""
时间分布异常分析器
分析病历各章节书写时间戳的分布特征，检测「集中填写」（vs 真实分散书写）模式，
识别疑似后补/模板倒填行为
"""

from typing import List, Dict, Optional, Tuple, Any
from datetime import datetime, timedelta
from collections import defaultdict

import pandas as pd
import numpy as np

from .config import get_config


def parse_timestamps(record: Dict[str, Any]) -> Dict[str, datetime]:
    """
    从病历提取各章节时间戳。

    Args:
        record: 病历记录字典

    Returns:
        字典，键为章节名，值为时间戳（datetime 对象）

    Raises:
        ValueError: 无法解析时间戳
    """
    timestamps = {}

    # 获取入院时间（作为参考基准）
    admission_time_str = record.get("入院时间", record.get("admission_time"))
    if admission_time_str:
        try:
            timestamps["入院时间"] = pd.to_datetime(admission_time_str)
        except Exception:
            pass

    # 获取各章节书写时间
    sections = record.get("章节", record.get("sections", {}))
    if isinstance(sections, dict):
        for section_name, section_data in sections.items():
            if isinstance(section_data, dict):
                write_time_str = section_data.get("书写时间", section_data.get("write_time"))
                if write_time_str:
                    try:
                        timestamps[section_name] = pd.to_datetime(write_time_str)
                    except Exception:
                        pass

    return timestamps


def calculate_time_gaps(timestamps: Dict[str, datetime]) -> List[Tuple[str, str, timedelta]]:
    """
    计算章节间时间差。

    Args:
        timestamps: 章节时间戳字典

    Returns:
        元组列表 [(前一章节, 后一章节, 时间差), ...]，按时间顺序排列
    """
    if not timestamps:
        return []

    # 按时间排序
    sorted_items = sorted(timestamps.items(), key=lambda x: x[1])

    gaps = []
    for i in range(1, len(sorted_items)):
        prev_section, prev_time = sorted_items[i - 1]
        curr_section, curr_time = sorted_items[i]
        gap = curr_time - prev_time
        gaps.append((prev_section, curr_section, gap))

    return gaps


def detect_concentrated_writing(
    gaps: List[Tuple[str, str, timedelta]],
    threshold_minutes: float = 5.0
) -> Dict[str, Any]:
    """
    检测集中填写异常。

    当多个章节之间的书写时间差小于阈值（默认5分钟）时，
    视为集中填写异常，疑似模板倒填。

    Args:
        gaps: 时间差列表
        threshold_minutes: 阈值（分钟），默认5分钟

    Returns:
        包含检测结果的字典
    """
    threshold = timedelta(minutes=threshold_minutes)

    concentrated_pairs = []
    for prev_section, curr_section, gap in gaps:
        if gap < threshold:
            concentrated_pairs.append({
                "from_section": prev_section,
                "to_section": curr_section,
                "gap_minutes": gap.total_seconds() / 60
            })

    return {
        "is_concentrated": len(concentrated_pairs) > 0,
        "concentrated_pairs": concentrated_pairs,
        "concentrated_count": len(concentrated_pairs),
        "total_gaps": len(gaps),
        "concentration_rate": len(concentrated_pairs) / len(gaps) if gaps else 0.0,
        "threshold_minutes": threshold_minutes
    }


def temporal_anomaly_score(record: Dict[str, Any]) -> Dict[str, Any]:
    """
    综合时间异常评分（0-100）。

    评分维度：
    1. 集中填写程度（时间差趋近于0的比例）
    2. 总书写时长异常（过快完成 vs 合理分散）
    3. 书写时间分布离散度

    Args:
        record: 病历记录字典

    Returns:
        包含评分和详细分析结果的字典
    """
    timestamps = parse_timestamps(record)

    if len(timestamps) < 2:
        return {
            "record_id": record.get("病历号", record.get("record_id", "unknown")),
            "department": record.get("科室", record.get("department", "unknown")),
            "doctor": record.get("医生", record.get("doctor", "unknown")),
            "anomaly_score": 0,
            "score_level": "未知",
            "warning": "时间戳不足，无法分析",
            "details": {}
        }

    gaps = calculate_time_gaps(timestamps)
    concentration = detect_concentrated_writing(gaps, threshold_minutes=5.0)

    # 计算总书写时长
    sorted_timestamps = sorted(timestamps.items(), key=lambda x: x[1])
    first_time = sorted_timestamps[0][1]
    last_time = sorted_timestamps[-1][1]
    total_duration = (last_time - first_time).total_seconds() / 60  # 分钟

    # 评分计算
    # 1. 集中填写得分（0-40分）
    concentration_score = concentration["concentration_rate"] * 40

    # 2. 总书写时长得分（0-30分）
    # 正常一份病历各章节书写的总时长应在30-120分钟之间
    # 过快（<15分钟）得高分，过长（>180分钟）得低分
    if total_duration < 15:
        duration_score = 30
    elif total_duration <= 120:
        duration_score = 30 * (1 - (total_duration - 15) / 105)
    elif total_duration <= 180:
        duration_score = 30 * (1 - 0.5 * (total_duration - 120) / 60)
    else:
        duration_score = 15

    # 3. 时间离散度得分（0-30分）
    # 计算各时间差的标准差，离散度低得高分
    if gaps:
        gap_minutes = [gap.total_seconds() / 60 for _, _, gap in gaps]
        gap_std = np.std(gap_minutes) if len(gap_minutes) > 1 else 0
        # 标准差越小，说明时间分布越均匀（正常情况）
        # 标准差越大，说明有异常（有的快有的慢）
        # 但如果标准差接近0，且集中填写率高，说明高度异常
        if concentration["concentration_rate"] > 0.7:
            dispersion_score = 30 * (1 - concentration["concentration_rate"])
        else:
            # 正常情况下标准差应该在5-30之间
            if gap_std < 5:
                dispersion_score = 15  # 异常快
            elif gap_std <= 30:
                dispersion_score = 30 * (1 - abs(gap_std - 15) / 15)
            else:
                dispersion_score = max(0, 30 - (gap_std - 30) / 5)
    else:
        dispersion_score = 0

    # 综合评分
    anomaly_score = concentration_score + duration_score + dispersion_score
    anomaly_score = min(100, max(0, anomaly_score))  # 限制在0-100

    # 评分等级
    if anomaly_score < 20:
        score_level = "正常"
    elif anomaly_score < 40:
        score_level = "可疑"
    elif anomaly_score < 60:
        score_level = "较异常"
    elif anomaly_score < 80:
        score_level = "高度异常"
    else:
        score_level = "极度异常"

    return {
        "record_id": record.get("病历号", record.get("record_id", "unknown")),
        "department": record.get("科室", record.get("department", "unknown")),
        "doctor": record.get("医生", record.get("doctor", "unknown")),
        "anomaly_score": round(anomaly_score, 2),
        "score_level": score_level,
        "details": {
            "concentration_score": round(concentration_score, 2),
            "duration_score": round(duration_score, 2),
            "dispersion_score": round(dispersion_score, 2),
            "concentration": concentration,
            "total_duration_minutes": round(total_duration, 2),
            "timestamp_count": len(timestamps),
            "gap_count": len(gaps),
            "sorted_sections": [s for s, _ in sorted_timestamps]
        }
    }


def analyze_department_temporal(dept_records: pd.DataFrame) -> Dict[str, Any]:
    """
    科室级别时间异常统计。

    Args:
        dept_records: 同一科室的病历 DataFrame

    Returns:
        包含科室级别统计结果的字典
    """
    if dept_records.empty:
        return {
            "department": "unknown",
            "record_count": 0,
            "avg_anomaly_score": 0,
            "scores": [],
            "score_distribution": {},
            "concentration_rates": []
        }

    # 支持中英文字段名
    department = dept_records.iloc[0].get("科室", dept_records.iloc[0].get("department", "unknown"))
    scores = []
    concentration_rates = []

    for _, record in dept_records.iterrows():
        record_dict = record.to_dict()
        result = temporal_anomaly_score(record_dict)
        scores.append(result["anomaly_score"])

        conc_rate = result["details"]["concentration"]["concentration_rate"]
        concentration_rates.append(conc_rate)

    # 评分分布
    score_distribution = {
        "正常 (0-20)": sum(1 for s in scores if s < 20),
        "可疑 (20-40)": sum(1 for s in scores if 20 <= s < 40),
        "较异常 (40-60)": sum(1 for s in scores if 40 <= s < 60),
        "高度异常 (60-80)": sum(1 for s in scores if 60 <= s < 80),
        "极度异常 (80-100)": sum(1 for s in scores if s >= 80)
    }

    return {
        "department": department,
        "record_count": len(scores),
        "avg_anomaly_score": round(sum(scores) / len(scores), 2) if scores else 0,
        "min_anomaly_score": round(min(scores), 2) if scores else 0,
        "max_anomaly_score": round(max(scores), 2) if scores else 0,
        "scores": scores,
        "score_distribution": score_distribution,
        "avg_concentration_rate": round(sum(concentration_rates) / len(concentration_rates), 2) if concentration_rates else 0
    }


def analyze_corpus_temporal(records: pd.DataFrame) -> Dict[str, Any]:
    """
    分析整个病历语料库的时间异常。

    Args:
        records: 病历 DataFrame

    Returns:
        包含完整分析结果的字典
    """
    # 按科室分组分析（支持中英文字段名）
    dept_column = "科室" if "科室" in records.columns else "department"
    departments = records.get(dept_column, pd.Series()).unique()
    dept_results = {}

    for dept in departments:
        if pd.isna(dept):
            continue
        dept_records = records[records[dept_column] == dept]
        dept_results[dept] = analyze_department_temporal(dept_records)

    # 全局统计
    all_scores = []
    all_concentration_rates = []

    for _, record in records.iterrows():
        record_dict = record.to_dict()
        result = temporal_anomaly_score(record_dict)
        all_scores.append(result["anomaly_score"])
        all_concentration_rates.append(result["details"]["concentration"]["concentration_rate"])

    # 全局评分分布
    global_score_distribution = {
        "正常 (0-20)": sum(1 for s in all_scores if s < 20),
        "可疑 (20-40)": sum(1 for s in all_scores if 20 <= s < 40),
        "较异常 (40-60)": sum(1 for s in all_scores if 40 <= s < 60),
        "高度异常 (60-80)": sum(1 for s in all_scores if 60 <= s < 80),
        "极度异常 (80-100)": sum(1 for s in all_scores if s >= 80)
    }

    return {
        "total_records": len(records),
        "total_departments": len(dept_results),
        "global_avg_anomaly_score": round(sum(all_scores) / len(all_scores), 2) if all_scores else 0,
        "global_avg_concentration_rate": round(sum(all_concentration_rates) / len(all_concentration_rates), 2) if all_concentration_rates else 0,
        "global_score_distribution": global_score_distribution,
        "dept_results": dept_results,
        "all_scores": all_scores
    }


class TemporalAnalyzer:
    """
    时间分布异常分析器类

    用于检测病历的时间异常模式
    """

    def __init__(
        self,
        concentration_threshold_minutes: Optional[float] = None,
        enable_detailed_analysis: bool = True
    ):
        """
        初始化时间分析器。

        Args:
            concentration_threshold_minutes: 集中填写阈值（分钟，默认从配置读取）
            enable_detailed_analysis: 是否启用详细分析
        """
        config = get_config()
        self.concentration_threshold_minutes = (
            concentration_threshold_minutes
            if concentration_threshold_minutes is not None
            else config.get_temporal_threshold()
        )
        self.enable_detailed_analysis = enable_detailed_analysis

    def analyze(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        分析单份病历的时间异常。

        Args:
            record: 病历记录字典

        Returns:
            分析结果字典
        """
        result = temporal_anomaly_score(record)

        if self.enable_detailed_analysis:
            # 添加额外分析信息
            timestamps = parse_timestamps(record)
            gaps = calculate_time_gaps(timestamps)

            result["detailed_analysis"] = {
                "timestamps": {k: v.isoformat() for k, v in timestamps.items()},
                "gaps": [
                    {
                        "from": prev,
                        "to": curr,
                        "gap_minutes": gap.total_seconds() / 60
                    }
                    for prev, curr, gap in gaps
                ]
            }

        return result

    def analyze_dataframe(self, records: pd.DataFrame) -> List[Dict[str, Any]]:
        """
        批量分析病历 DataFrame。

        Args:
            records: 病历 DataFrame

        Returns:
            分析结果列表
        """
        results = []
        for _, record in records.iterrows():
            result = self.analyze(record.to_dict())
            results.append(result)
        return results

    def analyze_corpus(self, records: pd.DataFrame) -> Dict[str, Any]:
        """
        分析整个语料库。

        Args:
            records: 病历 DataFrame

        Returns:
            语料库分析结果
        """
        return analyze_corpus_temporal(records)