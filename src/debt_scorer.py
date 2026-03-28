"""
模板债务评分引擎
整合 N-gram、TCR、时间分布、章节完整性四个维度的分析结果，
计算综合「模板债务指数」（0-100），生成科室/医生/全院多层级债务报告
"""

from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing
import pandas as pd

from .ngram_detector import NgramDetector, analyze_corpus_ngrams, analyze_document_ngrams
from .temporal_analyzer import TemporalAnalyzer, temporal_anomaly_score, analyze_corpus_temporal
from .section_completeness import SectionCompletenessAnalyzer, calculate_record_completeness_metrics, output_completeness_report
from .medical_term_detector import MedicalTermDetector, analyze_corpus_medical_terms
from .config import get_config, DEFAULT_CONFIG

# 默认评分权重（保持向后兼容）
DEFAULT_WEIGHTS = DEFAULT_CONFIG["scoring_weights"]


def _analyze_single_record(args: Tuple[int, Dict[str, Any], Dict[str, Any], Dict[str, float]]) -> Dict[str, Any]:
    """
    分析单份病历（用于多进程并行）

    Args:
        args: (index, record_dict, precomputed_results, weights)

    Returns:
        分析结果字典
    """
    i, record_dict, precomputed_results, weights = args

    # N-gram 维度
    ngram_result = precomputed_results["ngram"][i] if i < len(precomputed_results["ngram"]) else {"tcr": 0}

    # 时间异常维度
    temporal_result = temporal_anomaly_score(record_dict)

    # 章节完整性维度
    completeness_result = calculate_record_completeness_metrics(record_dict)

    # 医学术语维度
    medical_term_result = precomputed_results["medical_term"][i] if i < len(precomputed_results["medical_term"]) else {}

    # 计算综合评分
    debt_score = calculate_debt_score(
        ngram_result=ngram_result,
        temporal_result=temporal_result,
        completeness_result=completeness_result,
        medical_term_result=medical_term_result,
        weights=weights
    )

    return {
        "record_id": record_dict.get("病历号", record_dict.get("record_id", f"record_{i}")),
        "department": record_dict.get("科室", record_dict.get("department", "未知")),
        "doctor": record_dict.get("医生", record_dict.get("doctor", "未知")),
        "timestamp": record_dict.get("时间戳", record_dict.get("timestamp", "")),
        "debt_score": debt_score,
        "dimensions": {
            "tcr": ngram_result.get("tcr", 0) * 100,  # 转换为 0-100
            "temporal": temporal_result.get("anomaly_score", 0),
            "completeness_inversion": completeness_result.get("inversion", {}).get("inversion_score", 0),
            "completeness_overall": completeness_result.get("overall_completeness", 0),
            "template_term_ratio": medical_term_result.get("template_term_ratio", 0) * 100,
            "term_density": medical_term_result.get("term_density", 0)
        },
        "ngram_details": ngram_result,
        "temporal_details": temporal_result,
        "completeness_details": completeness_result,
        "medical_term_details": medical_term_result
    }


class TemplateDebtScore:
    """
    模板债务评分引擎类

    整合四个维度的分析结果，计算综合模板债务指数（0-100）
    """

    def __init__(
        self,
        weights: Optional[Dict[str, float]] = None,
        ngram_threshold: Optional[float] = None,
        temporal_threshold: Optional[float] = None,
        narrative_threshold: Optional[float] = None
    ):
        """
        初始化评分引擎。

        Args:
            weights: 各维度权重字典，键为 'tcr', 'temporal', 'completeness', 'ngram'
            ngram_threshold: N-gram 模板检测阈值（默认从配置读取）
            temporal_threshold: 时间异常检测阈值（分钟，默认从配置读取）
            narrative_threshold: 自述型章节完整性阈值（默认从配置读取）
        """
        config = get_config()
        self.weights = weights or config.get_scoring_weights()
        self.ngram_threshold = ngram_threshold if ngram_threshold is not None else config.get_ngram_threshold()
        self.temporal_threshold = temporal_threshold if temporal_threshold is not None else config.get_temporal_threshold()
        self.narrative_threshold = narrative_threshold if narrative_threshold is not None else config.get_narrative_threshold()

        # 分析器实例
        self.ngram_detector: Optional[NgramDetector] = None
        self.temporal_analyzer: Optional[TemporalAnalyzer] = None
        self.completeness_analyzer: Optional[SectionCompletenessAnalyzer] = None
        self.medical_term_detector: Optional[MedicalTermDetector] = None

        # 分析结果缓存
        self._ngram_results: Optional[Dict] = None
        self._temporal_results: Optional[Dict] = None
        self._completeness_results: Optional[Dict] = None
        self._medical_term_results: Optional[List[Dict]] = None

    def fit(self, records: pd.DataFrame) -> 'TemplateDebtScore':
        """
        在病历语料库上拟合模型，运行所有分析器。

        Args:
            records: 病历 DataFrame

        Returns:
            self
        """
        # N-gram 分析
        self.ngram_detector = NgramDetector(
            template_threshold=self.ngram_threshold
        )
        self._ngram_results = self.ngram_detector.fit_transform(records)

        # 时间异常分析
        self.temporal_analyzer = TemporalAnalyzer(
            concentration_threshold_minutes=self.temporal_threshold
        )
        self._temporal_results = self.temporal_analyzer.analyze_corpus(records)

        # 章节完整性分析
        self.completeness_analyzer = SectionCompletenessAnalyzer(
            narrative_threshold=self.narrative_threshold
        )
        self._completeness_results = self.completeness_analyzer.analyze_dataframe(records)

        # 医学术语分析
        self.medical_term_detector = MedicalTermDetector()
        self._medical_term_results = self.medical_term_detector.fit_transform(records)

        return self

    def transform(
        self,
        records: pd.DataFrame,
        parallel: bool = True,
        max_workers: Optional[int] = None,
        progress_callback=None
    ) -> List[Dict[str, Any]]:
        """
        计算每份病历的综合债务评分。

        Args:
            records: 病历 DataFrame
            parallel: 是否使用多进程并行（默认 True）
            max_workers: 最大并行进程数（默认 CPU 核心数）
            progress_callback: 进度回调函数 (current, total) -> None

        Returns:
            包含各维度评分和综合评分的列表
        """
        if self._ngram_results is None:
            raise RuntimeError("必须先调用 fit() 方法")

        # 预处理数据
        records_list = [record.to_dict() for _, record in records.iterrows()]
        precomputed_results = {
            "ngram": self._ngram_results or [],
            "medical_term": self._medical_term_results or []
        }

        # 小数据量或禁用并行时使用串行处理
        if not parallel or len(records_list) < 5:
            results = []
            for i, record_dict in enumerate(records_list):
                args = (i, record_dict, precomputed_results, self.weights)
                result = _analyze_single_record(args)
                results.append(result)
                if progress_callback:
                    progress_callback(i + 1, len(records_list))
            return results

        # 多进程并行处理
        if max_workers is None:
            max_workers = min(multiprocessing.cpu_count(), len(records_list))

        results = [None] * len(records_list)

        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            future_to_idx = {}
            for i, record_dict in enumerate(records_list):
                args = (i, record_dict, precomputed_results, self.weights)
                future = executor.submit(_analyze_single_record, args)
                future_to_idx[future] = i

            # 收集结果
            completed = 0
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    results[idx] = future.result()
                except Exception as e:
                    # 失败时返回默认结果
                    results[idx] = {
                        "record_id": f"record_{idx}",
                        "department": "未知",
                        "doctor": "未知",
                        "timestamp": "",
                        "debt_score": 0,
                        "dimensions": {},
                        "error": str(e)
                    }
                completed += 1
                if progress_callback:
                    progress_callback(completed, len(records_list))

        return results

    def fit_transform(self, records: pd.DataFrame) -> List[Dict[str, Any]]:
        """
        拟合并转换。

        Args:
            records: 病历 DataFrame

        Returns:
            分析结果列表
        """
        self.fit(records)
        return self.transform(records)

    def get_ngram_corpus_info(self) -> Dict[str, Any]:
        """获取 N-gram 语料库信息（模板短语等）。"""
        if self.ngram_detector is None:
            return {}
        return {
            "template_phrases_count": self.ngram_detector.template_phrases,
            "corpus_ngrams": self.ngram_detector.corpus_ngrams,
            "is_fitted": self.ngram_detector.is_fitted
        }

    def get_global_stats(self) -> Dict[str, Any]:
        """获取全局统计信息。"""
        return {
            "ngram": {
                "avg_tcr": self._ngram_results[0].get("tcr", 0) * 100 if self._ngram_results else 0,
                "template_threshold": self.ngram_threshold
            },
            "temporal": self._temporal_results or {},
            "completeness": self._completeness_results or {}
        }


def calculate_debt_score(
    ngram_result: Dict[str, Any],
    temporal_result: Dict[str, Any],
    completeness_result: Dict[str, Any],
    medical_term_result: Optional[Dict[str, Any]] = None,
    weights: Optional[Dict[str, float]] = None
) -> float:
    """
    加权综合评分，计算模板债务指数（0-100）。

    评分维度：
    1. TCR（模板覆盖率）：TCR 越高，债务越高
    2. 时间异常得分：异常得分越高，债务越高
    3. 章节完整性倒挂得分：倒挂得分越高，债务越高
    4. 医学术语分析：模板术语比例越高，债务越高

    Args:
        ngram_result: N-gram 分析结果，需包含 'tcr' 键
        temporal_result: 时间异常分析结果，需包含 'anomaly_score' 键
        completeness_result: 章节完整性分析结果，需包含 'inversion' 键
        medical_term_result: 医学术语分析结果，需包含 'template_term_ratio' 键
        weights: 权重字典

    Returns:
        综合债务评分（0-100）
    """
    weights = weights or get_config().get_scoring_weights()
    medical_term_result = medical_term_result or {}

    # TCR 维度（0-100）
    tcr = ngram_result.get("tcr", 0)
    tcr_score = tcr * 100  # TCR 已是 0-1 范围

    # 时间异常维度（0-100）
    temporal_score = temporal_result.get("anomaly_score", 0)

    # 章节完整性倒挂维度（0-100）
    inversion = completeness_result.get("inversion", {})
    completeness_score = inversion.get("inversion_score", 0)

    # N-gram 模板短语数量维度（0-100）
    # 高频模板短语越多，债务越高
    ngram_details = ngram_result.get("template_ngrams", {})
    total_template_ngrams = sum(ngram_details.values()) if ngram_details else 0
    ngram_score = min(100, total_template_ngrams * 2)  # 简单线性映射

    # 医学术语模板比例维度（0-100）
    # 模板术语比例越高，债务越高
    template_term_ratio = medical_term_result.get("template_term_ratio", 0)
    medical_term_score = template_term_ratio * 100  # 转换为 0-100

    # 加权求和
    debt_score = (
        weights.get("tcr", 0.25) * tcr_score +
        weights.get("temporal", 0.25) * temporal_score +
        weights.get("completeness", 0.20) * completeness_score +
        weights.get("ngram", 0.10) * ngram_score +
        weights.get("medical_term", 0.20) * medical_term_score
    )

    # 限制在 0-100 范围内
    return round(min(100.0, max(0.0, debt_score)), 2)


def rank_by_debt(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    按债务指数排行。

    Args:
        records: 包含 debt_score 的记录列表

    Returns:
        按债务评分从高到低排序的列表
    """
    return sorted(
        records,
        key=lambda x: x.get("debt_score", 0),
        reverse=True
    )


def generate_dept_ranking(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    生成科室债务排行榜。

    Args:
        records: 包含 debt_score 和 department 的记录列表

    Returns:
        科室债务排行榜列表
    """
    # 按科室分组
    dept_records: Dict[str, List[Dict]] = defaultdict(list)
    for record in records:
        dept = record.get("department", "未知")
        dept_records[dept].append(record)

    # 计算各科室统计数据
    dept_stats = []
    for dept, dept_list in dept_records.items():
        scores = [r.get("debt_score", 0) for r in dept_list]
        dimensions = [r.get("dimensions", {}) for r in dept_list]

        # 各维度均值
        avg_tcr = sum(d.get("tcr", 0) for d in dimensions) / len(dimensions) if dimensions else 0
        avg_temporal = sum(d.get("temporal", 0) for d in dimensions) / len(dimensions) if dimensions else 0
        avg_completeness = sum(d.get("completeness_inversion", 0) for d in dimensions) / len(dimensions) if dimensions else 0

        dept_stats.append({
            "department": dept,
            "record_count": len(dept_list),
            "avg_debt_score": round(sum(scores) / len(scores), 2) if scores else 0,
            "max_debt_score": round(max(scores), 2) if scores else 0,
            "min_debt_score": round(min(scores), 2) if scores else 0,
            "avg_tcr": round(avg_tcr, 2),
            "avg_temporal_score": round(avg_temporal, 2),
            "avg_completeness_inversion": round(avg_completeness, 2),
            "records": dept_list
        })

    # 按平均债务评分排序
    dept_stats.sort(key=lambda x: x["avg_debt_score"], reverse=True)

    # 添加排名
    for i, stat in enumerate(dept_stats, 1):
        stat["rank"] = i

    return dept_stats


def generate_doctor_ranking(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    生成医生债务排行榜。

    Args:
        records: 包含 debt_score 和 doctor 的记录列表

    Returns:
        医生债务排行榜列表
    """
    # 按医生分组
    doctor_records: Dict[str, List[Dict]] = defaultdict(list)
    for record in records:
        doctor = record.get("doctor", "未知")
        doctor_records[doctor].append(record)

    # 计算各医生统计数据
    doctor_stats = []
    for doctor, doctor_list in doctor_records.items():
        scores = [r.get("debt_score", 0) for r in doctor_list]
        dimensions = [r.get("dimensions", {}) for r in doctor_list]

        # 各维度均值
        avg_tcr = sum(d.get("tcr", 0) for d in dimensions) / len(dimensions) if dimensions else 0
        avg_temporal = sum(d.get("temporal", 0) for d in dimensions) / len(dimensions) if dimensions else 0
        avg_completeness = sum(d.get("completeness_inversion", 0) for d in dimensions) / len(dimensions) if dimensions else 0

        # 医生所属科室（取第一条记录的科室）
        dept = doctor_list[0].get("department", "未知") if doctor_list else "未知"

        doctor_stats.append({
            "doctor": doctor,
            "department": dept,
            "record_count": len(doctor_list),
            "avg_debt_score": round(sum(scores) / len(scores), 2) if scores else 0,
            "max_debt_score": round(max(scores), 2) if scores else 0,
            "min_debt_score": round(min(scores), 2) if scores else 0,
            "avg_tcr": round(avg_tcr, 2),
            "avg_temporal_score": round(avg_temporal, 2),
            "avg_completeness_inversion": round(avg_completeness, 2),
            "records": doctor_list
        })

    # 按平均债务评分排序
    doctor_stats.sort(key=lambda x: x["avg_debt_score"], reverse=True)

    # 添加排名
    for i, stat in enumerate(doctor_stats, 1):
        stat["rank"] = i

    return doctor_stats


def generate_trend_report(
    records_series: List[List[Dict[str, Any]]],
    time_range: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    债务趋势分析（多时间点对比）。

    Args:
        records_series: 不同时期的病历记录列表（每个元素是一个时间点的记录列表）
        time_range: 时间标签列表（如 ["2024-01", "2024-02", "2024-03"]）

    Returns:
        趋势分析报告
    """
    if not records_series:
        return {"error": "无数据"}

    trend_data = []
    for i, records in enumerate(records_series):
        if not records:
            continue

        scores = [r.get("debt_score", 0) for r in records]
        time_label = time_range[i] if time_range and i < len(time_range) else f"Period_{i + 1}"

        # 计算各维度均值
        dimensions_all = [r.get("dimensions", {}) for r in records]
        avg_tcr = sum(d.get("tcr", 0) for d in dimensions_all) / len(dimensions_all) if dimensions_all else 0
        avg_temporal = sum(d.get("temporal", 0) for d in dimensions_all) / len(dimensions_all) if dimensions_all else 0
        avg_completeness = sum(d.get("completeness_inversion", 0) for d in dimensions_all) / len(dimensions_all) if dimensions_all else 0

        trend_data.append({
            "period": time_label,
            "record_count": len(records),
            "avg_debt_score": round(sum(scores) / len(scores), 2) if scores else 0,
            "max_debt_score": round(max(scores), 2) if scores else 0,
            "min_debt_score": round(min(scores), 2) if scores else 0,
            "avg_tcr": round(avg_tcr, 2),
            "avg_temporal_score": round(avg_temporal, 2),
            "avg_completeness_inversion": round(avg_completeness, 2)
        })

    # 计算趋势变化
    if len(trend_data) >= 2:
        first = trend_data[0]
        last = trend_data[-1]
        score_change = last["avg_debt_score"] - first["avg_debt_score"]

        # 判断趋势方向
        if score_change > 5:
            trend_direction = "上升"
            trend_description = "模板债务呈上升趋势，需关注"
        elif score_change < -5:
            trend_direction = "下降"
            trend_description = "模板债务呈下降趋势，改善明显"
        else:
            trend_direction = "持平"
            trend_description = "模板债务基本稳定"

        trend_analysis = {
            "trend_direction": trend_direction,
            "trend_description": trend_description,
            "score_change": round(score_change, 2),
            "first_period": first["period"],
            "last_period": last["period"],
            "first_score": first["avg_debt_score"],
            "last_score": last["avg_debt_score"]
        }
    else:
        trend_analysis = {
            "trend_direction": "数据不足",
            "trend_description": "数据点不足，无法判断趋势",
            "score_change": 0,
            "first_period": trend_data[0]["period"] if trend_data else "",
            "last_period": trend_data[-1]["period"] if trend_data else "",
            "first_score": trend_data[0]["avg_debt_score"] if trend_data else 0,
            "last_score": trend_data[-1]["avg_debt_score"] if trend_data else 0
        }

    return {
        "trend_data": trend_data,
        "trend_analysis": trend_analysis,
        "period_count": len(trend_data)
    }


def analyze_corpus_debt(
    records: pd.DataFrame,
    parallel: bool = True,
    max_workers: Optional[int] = None,
    progress_callback=None
) -> Dict[str, Any]:
    """
    一次性分析整个语料库的债务情况。

    Args:
        records: 病历 DataFrame
        parallel: 是否使用多进程并行（默认 True）
        max_workers: 最大并行进程数（默认 CPU 核心数）
        progress_callback: 进度回调函数 (current, total) -> None

    Returns:
        包含所有分析结果的字典
    """
    # 初始化评分引擎
    scorer = TemplateDebtScore()
    scorer.fit(records)

    # 计算每份病历的债务评分
    debt_results = scorer.transform(
        records,
        parallel=parallel,
        max_workers=max_workers,
        progress_callback=progress_callback
    )

    # 生成各维度排行榜
    dept_ranking = generate_dept_ranking(debt_results)
    doctor_ranking = generate_doctor_ranking(debt_results)
    ranked = rank_by_debt(debt_results)

    # 全局统计
    all_scores = [r["debt_score"] for r in debt_results]
    all_dimensions = [r["dimensions"] for r in debt_results]

    global_stats = {
        "total_records": len(debt_results),
        "avg_debt_score": round(sum(all_scores) / len(all_scores), 2) if all_scores else 0,
        "max_debt_score": round(max(all_scores), 2) if all_scores else 0,
        "min_debt_score": round(min(all_scores), 2) if all_scores else 0,
        "avg_tcr": round(sum(d.get("tcr", 0) for d in all_dimensions) / len(all_dimensions), 2) if all_dimensions else 0,
        "avg_temporal_score": round(sum(d.get("temporal", 0) for d in all_dimensions) / len(all_dimensions), 2) if all_dimensions else 0,
        "avg_completeness_inversion": round(sum(d.get("completeness_inversion", 0) for d in all_dimensions) / len(all_dimensions), 2) if all_dimensions else 0
    }

    # 债务分布
    debt_distribution = {
        "高风险 (>=60)": sum(1 for s in all_scores if s >= 60),
        "中风险 (40-60)": sum(1 for s in all_scores if 40 <= s < 60),
        "低风险 (20-40)": sum(1 for s in all_scores if 20 <= s < 40),
        "正常 (<20)": sum(1 for s in all_scores if s < 20)
    }

    return {
        "global_stats": global_stats,
        "debt_distribution": debt_distribution,
        "dept_ranking": dept_ranking,
        "doctor_ranking": doctor_ranking,
        "top_debt_records": ranked[:10],  # 前10高债务
        "low_debt_records": list(reversed(ranked))[:10],  # 前10低债务
        "all_records": debt_results
    }
