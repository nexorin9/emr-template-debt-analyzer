"""
单元测试：报告生成器
"""

import pytest
import os
import json
import tempfile
import shutil
from src.report_generator import (
    DebtReport,
    generate_summary_report,
    generate_json_report,
    generate_corpus_summary_report,
    generate_corpus_json_report,
    generate_recommendations,
    generate_comparison_chart,
    generate_dept_ranking_chart,
    generate_temporal_heatmap,
    generate_distribution_chart,
    generate_trend_chart,
    ReportGenerator,
)


# 测试数据：高债务病历评分结果
HIGH_DEBT_RESULT = {
    "record_id": "EMR20260301001",
    "department": "消化内科",
    "doctor": "张主任",
    "debt_score": 72.5,
    "dimensions": {
        "tcr": 45.2,
        "temporal": 68.3,
        "completeness_inversion": 55.0,
        "completeness_overall": 65.0
    },
    "ngram_details": {"template_ngrams": {"常规检查": 5}},
    "temporal_details": {"anomaly_score": 68.3},
    "completeness_details": {"inversion": {"inversion_score": 55.0}}
}

# 测试数据：低债务病历评分结果
LOW_DEBT_RESULT = {
    "record_id": "EMR20260301002",
    "department": "呼吸科",
    "doctor": "李医生",
    "debt_score": 18.3,
    "dimensions": {
        "tcr": 8.5,
        "temporal": 12.0,
        "completeness_inversion": 15.0,
        "completeness_overall": 85.0
    },
    "ngram_details": {"template_ngrams": {}},
    "temporal_details": {"anomaly_score": 12.0},
    "completeness_details": {"inversion": {"inversion_score": 15.0}}
}

# 测试数据：中风险病历评分结果
MEDIUM_DEBT_RESULT = {
    "record_id": "EMR20260301003",
    "department": "心内科",
    "doctor": "王医生",
    "debt_score": 45.0,
    "dimensions": {
        "tcr": 25.0,
        "temporal": 35.0,
        "completeness_inversion": 40.0,
        "completeness_overall": 70.0
    },
    "ngram_details": {"template_ngrams": {}},
    "temporal_details": {"anomaly_score": 35.0},
    "completeness_details": {"inversion": {"inversion_score": 40.0}}
}

# 测试数据：语料库汇总结果
CORPUS_RESULT = {
    "global_stats": {
        "total_records": 15,
        "avg_debt_score": 42.5,
        "max_debt_score": 75.0,
        "min_debt_score": 15.0,
        "avg_tcr": 25.5,
        "avg_temporal_score": 38.0,
        "avg_completeness_inversion": 35.0
    },
    "debt_distribution": {
        "高风险 (>=60)": 4,
        "中风险 (40-60)": 6,
        "低风险 (20-40)": 4,
        "正常 (<20)": 1
    },
    "dept_ranking": [
        {
            "rank": 1,
            "department": "消化内科",
            "record_count": 3,
            "avg_debt_score": 68.5,
            "max_debt_score": 75.0,
            "min_debt_score": 62.0,
            "avg_tcr": 42.0,
            "avg_temporal_score": 55.0,
            "avg_completeness_inversion": 50.0,
            "records": [HIGH_DEBT_RESULT]
        },
        {
            "rank": 2,
            "department": "骨科",
            "record_count": 3,
            "avg_debt_score": 55.0,
            "max_debt_score": 60.0,
            "min_debt_score": 50.0,
            "avg_tcr": 35.0,
            "avg_temporal_score": 45.0,
            "avg_completeness_inversion": 40.0,
            "records": []
        },
        {
            "rank": 3,
            "department": "心内科",
            "record_count": 3,
            "avg_debt_score": 45.0,
            "max_debt_score": 50.0,
            "min_debt_score": 40.0,
            "avg_tcr": 25.0,
            "avg_temporal_score": 35.0,
            "avg_completeness_inversion": 30.0,
            "records": [MEDIUM_DEBT_RESULT]
        }
    ],
    "doctor_ranking": [
        {
            "rank": 1,
            "doctor": "张主任",
            "department": "消化内科",
            "record_count": 5,
            "avg_debt_score": 68.5,
            "max_debt_score": 75.0,
            "min_debt_score": 62.0,
            "avg_tcr": 42.0,
            "avg_temporal_score": 55.0,
            "avg_completeness_inversion": 50.0,
            "records": []
        },
        {
            "rank": 2,
            "doctor": "李医生",
            "department": "呼吸科",
            "record_count": 3,
            "avg_debt_score": 18.3,
            "max_debt_score": 20.0,
            "min_debt_score": 15.0,
            "avg_tcr": 8.5,
            "avg_temporal_score": 12.0,
            "avg_completeness_inversion": 15.0,
            "records": [LOW_DEBT_RESULT]
        }
    ],
    "top_debt_records": [HIGH_DEBT_RESULT],
    "low_debt_records": [LOW_DEBT_RESULT],
    "all_records": [HIGH_DEBT_RESULT, MEDIUM_DEBT_RESULT, LOW_DEBT_RESULT]
}


class TestDebtReport:
    """测试 DebtReport 数据类"""

    def test_from_score_result_high_debt(self):
        """测试从高债务评分结果创建报告"""
        report = DebtReport.from_score_result(HIGH_DEBT_RESULT)

        assert report.record_id == "EMR20260301001"
        assert report.department == "消化内科"
        assert report.doctor == "张主任"
        assert report.debt_score == 72.5
        assert report.debt_level == "高"
        assert report.tcr == 45.2
        assert report.temporal_score == 68.3
        assert report.completeness_inversion_score == 55.0

    def test_from_score_result_low_debt(self):
        """测试从低债务评分结果创建报告"""
        report = DebtReport.from_score_result(LOW_DEBT_RESULT)

        assert report.record_id == "EMR20260301002"
        assert report.department == "呼吸科"
        assert report.debt_level == "正常"
        assert len(report.main_issues) >= 1
        assert "未发现明显模板债务问题" in report.main_issues

    def test_from_score_result_medium_debt(self):
        """测试从中债务评分结果创建报告"""
        report = DebtReport.from_score_result(MEDIUM_DEBT_RESULT)

        assert report.debt_level == "中"
        assert report.debt_score == 45.0

    def test_to_dict(self):
        """测试转换为字典"""
        report = DebtReport.from_score_result(HIGH_DEBT_RESULT)
        report_dict = report.to_dict()

        assert isinstance(report_dict, dict)
        assert report_dict["record_id"] == "EMR20260301001"
        assert report_dict["debt_score"] == 72.5
        assert "main_issues" in report_dict
        assert "recommendations" in report_dict

    def test_debt_level_boundaries(self):
        """测试债务等级边界"""
        # 高风险
        result = HIGH_DEBT_RESULT.copy()
        result["debt_score"] = 60.0
        assert DebtReport.from_score_result(result).debt_level == "高"

        # 中风险
        result["debt_score"] = 40.0
        assert DebtReport.from_score_result(result).debt_level == "中"

        # 低风险
        result["debt_score"] = 20.0
        assert DebtReport.from_score_result(result).debt_level == "低"

        # 正常
        result["debt_score"] = 19.9
        assert DebtReport.from_score_result(result).debt_level == "正常"


class TestGenerateRecommendations:
    """测试改进建议生成"""

    def test_high_debt_recommendations(self):
        """测试高债务的建议"""
        dimensions = {"tcr": 50, "temporal": 50, "completeness_inversion": 50}
        recs = generate_recommendations(65, dimensions)

        assert len(recs) >= 2
        assert any("专项整顿" in r for r in recs)

    def test_low_debt_recommendations(self):
        """测试低债务的建议"""
        dimensions = {"tcr": 10, "temporal": 10, "completeness_inversion": 10}
        recs = generate_recommendations(15, dimensions)

        assert len(recs) >= 1
        assert any("保持" in r or "良好" in r for r in recs)

    def test_tcr_high_recommendations(self):
        """测试TCR过高时的建议"""
        dimensions = {"tcr": 40, "temporal": 10, "completeness_inversion": 10}
        recs = generate_recommendations(30, dimensions)

        assert any("模板" in r or "个性化" in r for r in recs)


class TestGenerateSummaryReport:
    """测试文本摘要报告生成"""

    def test_single_report_format(self):
        """测试单份报告格式"""
        report = generate_summary_report(HIGH_DEBT_RESULT)

        assert "病历模板债务分析报告" in report
        assert "EMR20260301001" in report
        assert "消化内科" in report
        assert "张主任" in report
        assert "72.50" in report
        assert "高风险" in report

    def test_report_contains_sections(self):
        """测试报告包含各部分"""
        report = generate_summary_report(HIGH_DEBT_RESULT)

        assert "病历信息" in report
        assert "综合评估" in report
        assert "主要问题" in report
        assert "改进建议" in report
        assert "报告生成时间" in report

    def test_low_debt_report(self):
        """测试低债务病历报告"""
        report = generate_summary_report(LOW_DEBT_RESULT)

        assert "18.30" in report
        assert "正常" in report


class TestGenerateJsonReport:
    """测试JSON报告生成"""

    def test_json_format(self):
        """测试JSON格式"""
        json_report = generate_json_report(HIGH_DEBT_RESULT)
        data = json.loads(json_report)

        assert data["record_id"] == "EMR20260301001"
        assert data["debt_score"] == 72.5
        assert data["debt_level"] == "高"

    def test_json_structure(self):
        """测试JSON结构"""
        json_report = generate_json_report(HIGH_DEBT_RESULT)
        data = json.loads(json_report)

        required_fields = [
            "record_id", "department", "doctor", "debt_score",
            "debt_level", "tcr", "temporal_score",
            "completeness_inversion_score", "main_issues",
            "recommendations", "generated_at"
        ]
        for field in required_fields:
            assert field in data

    def test_json_valid_utf8(self):
        """测试JSON为有效UTF-8"""
        json_report = generate_json_report(HIGH_DEBT_RESULT)
        # 不应抛出异常
        json.loads(json_report)


class TestGenerateCorpusReports:
    """测试语料库汇总报告"""

    def test_corpus_summary_report(self):
        """测试语料库文本报告"""
        report = generate_corpus_summary_report(CORPUS_RESULT)

        assert "病历模板债务分析汇总报告" in report
        assert "15" in report  # 病历总数
        assert "42.50" in report  # 平均评分
        assert "科室债务排行榜" in report
        assert "医生债务排行榜" in report

    def test_corpus_json_report(self):
        """测试语料库JSON报告"""
        json_report = generate_corpus_json_report(CORPUS_RESULT)
        data = json.loads(json_report)

        assert "global_stats" in data
        assert "debt_distribution" in data
        assert "dept_ranking" in data
        assert "doctor_ranking" in data

    def test_corpus_json_simplifies_records(self):
        """测试JSON报告简化记录"""
        json_report = generate_corpus_json_report(CORPUS_RESULT)
        data = json.loads(json_report)

        # all_records 应该被简化
        for record in data["all_records"]:
            assert "record_id" in record
            assert "debt_score" in record
            assert "department" in record
            # 不应包含完整的 ngram_details 等
            assert "ngram_details" not in record


class TestGenerateCharts:
    """测试图表生成"""

    def setup_method(self):
        """创建临时目录"""
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        """清理临时目录"""
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_comparison_chart(self):
        """测试对比图表生成"""
        output_path = os.path.join(self.temp_dir, "comparison.png")
        result = generate_comparison_chart(HIGH_DEBT_RESULT, LOW_DEBT_RESULT, output_path)

        assert result is True
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0

    def test_dept_ranking_chart(self):
        """测试科室排行榜图表"""
        output_path = os.path.join(self.temp_dir, "dept_ranking.png")
        result = generate_dept_ranking_chart(CORPUS_RESULT["dept_ranking"], output_path)

        assert result is True
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0

    def test_dept_ranking_top_n(self):
        """测试只显示前N名"""
        output_path = os.path.join(self.temp_dir, "dept_ranking_top3.png")
        result = generate_dept_ranking_chart(CORPUS_RESULT["dept_ranking"], output_path, top_n=3)

        assert result is True

    def test_temporal_heatmap(self):
        """测试时间分布热力图"""
        temporal_data = {
            "消化内科": [HIGH_DEBT_RESULT],
            "呼吸科": [LOW_DEBT_RESULT]
        }
        output_path = os.path.join(self.temp_dir, "temporal_heatmap.png")
        result = generate_temporal_heatmap(temporal_data, output_path)

        assert result is True
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0

    def test_distribution_chart(self):
        """测试分布直方图"""
        scores = [75.0, 68.5, 55.0, 45.0, 38.0, 25.0, 18.3, 15.0]
        output_path = os.path.join(self.temp_dir, "distribution.png")
        result = generate_distribution_chart(scores, output_path)

        assert result is True
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0

    def test_trend_chart(self):
        """测试趋势折线图"""
        trend_data = [
            {"period": "2024-01", "avg_debt_score": 45.0, "avg_tcr": 25.0},
            {"period": "2024-02", "avg_debt_score": 48.0, "avg_tcr": 27.0},
            {"period": "2024-03", "avg_debt_score": 42.5, "avg_tcr": 25.5}
        ]
        output_path = os.path.join(self.temp_dir, "trend.png")
        result = generate_trend_chart(trend_data, output_path)

        assert result is True
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0

    def test_chart_creates_directory(self):
        """测试图表自动创建目录"""
        output_path = os.path.join(self.temp_dir, "subdir", "chart.png")
        result = generate_comparison_chart(HIGH_DEBT_RESULT, LOW_DEBT_RESULT, output_path)

        assert result is True
        assert os.path.exists(output_path)

    def test_empty_temporal_data(self):
        """测试空时间数据"""
        output_path = os.path.join(self.temp_dir, "empty_heatmap.png")
        result = generate_temporal_heatmap({}, output_path)

        assert result is False


class TestReportGenerator:
    """测试 ReportGenerator 类"""

    def setup_method(self):
        """创建临时目录和 ReportGenerator 实例"""
        self.temp_dir = tempfile.mkdtemp()
        self.generator = ReportGenerator(output_dir=self.temp_dir)

    def teardown_method(self):
        """清理临时目录"""
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_init_creates_directory(self):
        """测试初始化时创建目录"""
        new_dir = os.path.join(self.temp_dir, "new_output")
        generator = ReportGenerator(output_dir=new_dir)

        assert os.path.exists(new_dir)

    def test_generate_single_report_text(self):
        """测试生成单份文本报告"""
        report = self.generator.generate_single_report(HIGH_DEBT_RESULT, format="text")

        assert isinstance(report, str)
        assert "病历模板债务分析报告" in report

    def test_generate_single_report_json(self):
        """测试生成单份JSON报告"""
        report = self.generator.generate_single_report(HIGH_DEBT_RESULT, format="json")

        assert isinstance(report, str)
        data = json.loads(report)
        assert data["record_id"] == "EMR20260301001"

    def test_generate_corpus_reports(self):
        """测试生成语料库报告"""
        output_files = self.generator.generate_corpus_reports(CORPUS_RESULT, formats=["text", "json"])

        assert "text" in output_files
        assert "json" in output_files
        assert os.path.exists(output_files["text"])
        assert os.path.exists(output_files["json"])

    def test_generate_comparison_charts(self):
        """测试生成对比图表"""
        path = self.generator.generate_comparison_charts(HIGH_DEBT_RESULT, LOW_DEBT_RESULT)

        assert path != ""
        assert os.path.exists(path)

    def test_generate_dept_ranking_charts(self):
        """测试生成科室排行榜图表"""
        path = self.generator.generate_dept_ranking_charts(CORPUS_RESULT["dept_ranking"])

        assert path != ""
        assert os.path.exists(path)

    def test_generate_all_charts(self):
        """测试生成所有图表"""
        output_files = self.generator.generate_all_charts(CORPUS_RESULT)

        assert "comparison" in output_files
        assert "dept_ranking" in output_files
        assert "distribution" in output_files


class TestEdgeCases:
    """测试边界情况"""

    def test_missing_fields(self):
        """测试缺少字段的情况"""
        incomplete_result = {
            "record_id": "TEST001"
            # 缺少其他字段
        }
        report = DebtReport.from_score_result(incomplete_result)

        assert report.record_id == "TEST001"
        assert report.department == "未知"
        assert report.doctor == "未知"
        assert report.debt_score == 0

    def test_empty_dimensions(self):
        """测试空维度"""
        empty_dim_result = {
            "record_id": "TEST002",
            "dimensions": {}
        }
        report = DebtReport.from_score_result(empty_dim_result)

        assert report.debt_level == "正常"
        assert len(report.main_issues) >= 1

    def test_zero_scores(self):
        """测试零分情况"""
        zero_result = {
            "record_id": "TEST003",
            "debt_score": 0,
            "dimensions": {
                "tcr": 0,
                "temporal": 0,
                "completeness_inversion": 0
            }
        }
        report = DebtReport.from_score_result(zero_result)

        assert report.debt_level == "正常"
        assert len(report.main_issues) >= 1

    def test_perfect_scores(self):
        """测试满分情况"""
        perfect_result = {
            "record_id": "TEST004",
            "debt_score": 100,
            "dimensions": {
                "tcr": 100,
                "temporal": 100,
                "completeness_inversion": 100
            }
        }
        report = DebtReport.from_score_result(perfect_result)

        assert report.debt_level == "高"
        assert len(report.main_issues) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
