"""
单元测试：模板债务评分引擎
"""

import pytest
from src.debt_scorer import (
    TemplateDebtScore,
    calculate_debt_score,
    rank_by_debt,
    generate_dept_ranking,
    generate_doctor_ranking,
    generate_trend_report,
    analyze_corpus_debt,
    DEFAULT_WEIGHTS
)


class TestCalculateDebtScore:
    """测试 calculate_debt_score 函数"""

    def test_all_zeros(self):
        """所有维度为 0 时，债务评分应为 0"""
        ngram_result = {"tcr": 0, "template_ngrams": {}}
        temporal_result = {"anomaly_score": 0}
        completeness_result = {"inversion": {"inversion_score": 0}}

        score = calculate_debt_score(ngram_result, temporal_result, completeness_result)
        assert score == 0

    def test_max_tcr(self):
        """TCR 为 1 时，应得到较高评分"""
        ngram_result = {"tcr": 1.0, "template_ngrams": {2: 30}}
        temporal_result = {"anomaly_score": 0}
        completeness_result = {"inversion": {"inversion_score": 0}}
        medical_term_result = {"template_term_ratio": 0}

        score = calculate_debt_score(ngram_result, temporal_result, completeness_result, medical_term_result)
        # tcr: 0.25 * 100 = 25, ngram: min(100, 60) * 0.10 = 6
        assert score == 31.0

    def test_max_temporal(self):
        """时间异常为 100 时，应得到较高评分"""
        ngram_result = {"tcr": 0, "template_ngrams": {}}
        temporal_result = {"anomaly_score": 100}
        completeness_result = {"inversion": {"inversion_score": 0}}
        medical_term_result = {"template_term_ratio": 0}

        score = calculate_debt_score(ngram_result, temporal_result, completeness_result, medical_term_result)
        # temporal * 0.25 = 25
        assert score == 25.0

    def test_max_completeness_inversion(self):
        """章节完整性倒挂为 100 时，应得到较高评分"""
        ngram_result = {"tcr": 0, "template_ngrams": {}}
        temporal_result = {"anomaly_score": 0}
        completeness_result = {"inversion": {"inversion_score": 100}}
        medical_term_result = {"template_term_ratio": 0}

        score = calculate_debt_score(ngram_result, temporal_result, completeness_result, medical_term_result)
        # completeness * 0.20 = 20
        assert score == 20.0

    def test_custom_weights(self):
        """自定义权重测试"""
        ngram_result = {"tcr": 1.0, "template_ngrams": {2: 50}}
        temporal_result = {"anomaly_score": 0}
        completeness_result = {"inversion": {"inversion_score": 0}}
        medical_term_result = {"template_term_ratio": 0}

        weights = {"tcr": 0.5, "temporal": 0.3, "completeness": 0.15, "ngram": 0.05, "medical_term": 0.0}
        score = calculate_debt_score(ngram_result, temporal_result, completeness_result, medical_term_result, weights)
        # tcr: 0.5 * 100 = 50, ngram: min(100, 100) * 0.05 = 5
        assert score == 55.0

    def test_score_capped_at_100(self):
        """评分应限制在 0-100 范围内"""
        ngram_result = {"tcr": 1.0, "template_ngrams": {2: 100}}
        temporal_result = {"anomaly_score": 100}
        completeness_result = {"inversion": {"inversion_score": 100}}

        score = calculate_debt_score(ngram_result, temporal_result, completeness_result)
        assert score <= 100.0


class TestRankByDebt:
    """测试 rank_by_debt 函数"""

    def test_rank_sorted_descending(self):
        """结果应按债务评分从高到低排序"""
        records = [
            {"record_id": "r1", "debt_score": 30},
            {"record_id": "r2", "debt_score": 70},
            {"record_id": "r3", "debt_score": 50}
        ]

        ranked = rank_by_debt(records)
        assert ranked[0]["record_id"] == "r2"
        assert ranked[1]["record_id"] == "r3"
        assert ranked[2]["record_id"] == "r1"

    def test_empty_list(self):
        """空列表应返回空列表"""
        assert rank_by_debt([]) == []

    def test_single_record(self):
        """单条记录应正常返回"""
        records = [{"record_id": "r1", "debt_score": 50}]
        ranked = rank_by_debt(records)
        assert len(ranked) == 1
        assert ranked[0]["record_id"] == "r1"


class TestGenerateDeptRanking:
    """测试 generate_dept_ranking 函数"""

    def test_single_dept(self):
        """单科室测试"""
        records = [
            {"record_id": "r1", "department": "心内科", "debt_score": 60, "dimensions": {"tcr": 50, "temporal": 30, "completeness_inversion": 40}},
            {"record_id": "r2", "department": "心内科", "debt_score": 40, "dimensions": {"tcr": 30, "temporal": 20, "completeness_inversion": 20}}
        ]

        ranking = generate_dept_ranking(records)
        assert len(ranking) == 1
        assert ranking[0]["department"] == "心内科"
        assert ranking[0]["avg_debt_score"] == 50.0
        assert ranking[0]["record_count"] == 2

    def test_multiple_depts(self):
        """多科室测试"""
        records = [
            {"record_id": "r1", "department": "消化内科", "debt_score": 80, "dimensions": {"tcr": 70, "temporal": 60, "completeness_inversion": 50}},
            {"record_id": "r2", "department": "呼吸科", "debt_score": 30, "dimensions": {"tcr": 20, "temporal": 10, "completeness_inversion": 10}}
        ]

        ranking = generate_dept_ranking(records)
        assert len(ranking) == 2
        assert ranking[0]["department"] == "消化内科"  # 债务更高
        assert ranking[0]["rank"] == 1
        assert ranking[1]["rank"] == 2

    def test_empty_records(self):
        """空列表应返回空"""
        assert generate_dept_ranking([]) == []


class TestGenerateDoctorRanking:
    """测试 generate_doctor_ranking 函数"""

    def test_single_doctor(self):
        """单医生测试"""
        records = [
            {"record_id": "r1", "doctor": "张医生", "department": "心内科", "debt_score": 60, "dimensions": {"tcr": 50, "temporal": 30, "completeness_inversion": 40}}
        ]

        ranking = generate_doctor_ranking(records)
        assert len(ranking) == 1
        assert ranking[0]["doctor"] == "张医生"
        assert ranking[0]["avg_debt_score"] == 60.0

    def test_multiple_doctors(self):
        """多医生测试"""
        records = [
            {"record_id": "r1", "doctor": "张医生", "department": "心内科", "debt_score": 75, "dimensions": {"tcr": 60, "temporal": 50, "completeness_inversion": 60}},
            {"record_id": "r2", "doctor": "李医生", "department": "心内科", "debt_score": 35, "dimensions": {"tcr": 20, "temporal": 15, "completeness_inversion": 10}}
        ]

        ranking = generate_doctor_ranking(records)
        assert len(ranking) == 2
        assert ranking[0]["doctor"] == "张医生"  # 债务更高
        assert ranking[0]["rank"] == 1


class TestGenerateTrendReport:
    """测试 generate_trend_report 函数"""

    def test_two_periods_rising(self):
        """上升趋势测试"""
        period1 = [
            {"record_id": "r1", "debt_score": 40, "dimensions": {"tcr": 30, "temporal": 30, "completeness_inversion": 20}}
        ]
        period2 = [
            {"record_id": "r2", "debt_score": 70, "dimensions": {"tcr": 60, "temporal": 50, "completeness_inversion": 50}}
        ]

        report = generate_trend_report([period1, period2], ["2024-01", "2024-02"])
        assert report["trend_analysis"]["trend_direction"] == "上升"
        assert report["trend_analysis"]["score_change"] == 30.0

    def test_two_periods_declining(self):
        """下降趋势测试"""
        period1 = [
            {"record_id": "r1", "debt_score": 70, "dimensions": {"tcr": 60, "temporal": 50, "completeness_inversion": 50}}
        ]
        period2 = [
            {"record_id": "r2", "debt_score": 40, "dimensions": {"tcr": 30, "temporal": 30, "completeness_inversion": 20}}
        ]

        report = generate_trend_report([period1, period2], ["2024-01", "2024-02"])
        assert report["trend_analysis"]["trend_direction"] == "下降"
        assert report["trend_analysis"]["score_change"] == -30.0

    def test_insufficient_data(self):
        """数据不足测试"""
        period1 = [
            {"record_id": "r1", "debt_score": 50, "dimensions": {"tcr": 40, "temporal": 40, "completeness_inversion": 30}}
        ]

        report = generate_trend_report([period1], ["2024-01"])
        assert report["trend_analysis"]["trend_direction"] == "数据不足"

    def test_empty_series(self):
        """空数据测试"""
        report = generate_trend_report([])
        assert "error" in report


class TestTemplateDebtScore:
    """测试 TemplateDebtScore 类"""

    def test_default_weights(self):
        """默认权重检查"""
        scorer = TemplateDebtScore()
        assert scorer.weights == DEFAULT_WEIGHTS
        assert scorer.weights["tcr"] == 0.25
        assert scorer.weights["temporal"] == 0.25
        assert scorer.weights["completeness"] == 0.20
        assert scorer.weights["ngram"] == 0.10
        assert scorer.weights["medical_term"] == 0.20

    def test_custom_weights(self):
        """自定义权重"""
        custom_weights = {"tcr": 0.4, "temporal": 0.4, "completeness": 0.1, "ngram": 0.1}
        scorer = TemplateDebtScore(weights=custom_weights)
        assert scorer.weights == custom_weights

    def test_init_parameters(self):
        """初始化参数检查"""
        scorer = TemplateDebtScore(
            ngram_threshold=0.8,
            temporal_threshold=3.0,
            narrative_threshold=25.0
        )
        assert scorer.ngram_threshold == 0.8
        assert scorer.temporal_threshold == 3.0
        assert scorer.narrative_threshold == 25.0

    def test_get_global_stats_empty(self):
        """未拟合时获取全局统计应返回默认值"""
        scorer = TemplateDebtScore()
        stats = scorer.get_global_stats()
        # 未拟合时 _ngram_results 为 None，avg_tcr 应为 0
        assert stats["ngram"]["avg_tcr"] == 0
        assert stats["ngram"]["template_threshold"] == 0.7
        assert stats["temporal"] == {}
        assert stats["completeness"] == {}


class TestDefaultWeights:
    """测试默认权重"""

    def test_weights_sum_to_one(self):
        """权重之和应等于 1"""
        total = sum(DEFAULT_WEIGHTS.values())
        assert abs(total - 1.0) < 0.001

    def test_weights_positive(self):
        """所有权重应为正数"""
        for v in DEFAULT_WEIGHTS.values():
            assert v > 0
