"""
时间分布异常分析器单元测试
"""

import pytest
from datetime import datetime, timedelta
from src.temporal_analyzer import (
    parse_timestamps,
    calculate_time_gaps,
    detect_concentrated_writing,
    temporal_anomaly_score,
    analyze_department_temporal,
    analyze_corpus_temporal,
    TemporalAnalyzer
)


class TestParseTimestamps:
    """测试 parse_timestamps 函数"""

    def test_parse_normal_record(self):
        """测试正常病历时间戳解析"""
        record = {
            "病历号": "EMR001",
            "入院时间": "2026-03-15T08:30:00",
            "章节": {
                "主诉": {"内容": "test", "书写时间": "2026-03-15T08:35:00"},
                "现病史": {"内容": "test", "书写时间": "2026-03-15T08:40:00"},
                "体格检查": {"内容": "test", "书写时间": "2026-03-15T09:00:00"}
            }
        }

        timestamps = parse_timestamps(record)

        assert len(timestamps) == 4  # 入院时间 + 3个章节
        assert "入院时间" in timestamps
        assert "主诉" in timestamps
        assert "现病史" in timestamps
        assert "体格检查" in timestamps
        assert timestamps["主诉"] == datetime(2026, 3, 15, 8, 35, 0)

    def test_parse_empty_record(self):
        """测试空病历"""
        record = {}
        timestamps = parse_timestamps(record)
        assert len(timestamps) == 0

    def test_parse_missing_sections(self):
        """测试缺少章节的情况"""
        record = {
            "入院时间": "2026-03-15T08:30:00"
        }
        timestamps = parse_timestamps(record)
        assert len(timestamps) == 1
        assert "入院时间" in timestamps


class TestCalculateTimeGaps:
    """测试 calculate_time_gaps 函数"""

    def test_normal_gaps(self):
        """测试正常时间差计算"""
        timestamps = {
            "入院时间": datetime(2026, 3, 15, 8, 30),
            "主诉": datetime(2026, 3, 15, 8, 35),
            "现病史": datetime(2026, 3, 15, 8, 50),
            "体格检查": datetime(2026, 3, 15, 9, 0)
        }

        gaps = calculate_time_gaps(timestamps)

        assert len(gaps) == 3
        # 入院时间 -> 主诉
        assert gaps[0][0] == "入院时间"
        assert gaps[0][1] == "主诉"
        assert gaps[0][2] == timedelta(minutes=5)
        # 主诉 -> 现病史
        assert gaps[1][2] == timedelta(minutes=15)

    def test_empty_timestamps(self):
        """测试空时间戳"""
        gaps = calculate_time_gaps({})
        assert len(gaps) == 0

    def test_single_timestamp(self):
        """测试单个时间戳"""
        timestamps = {"主诉": datetime(2026, 3, 15, 8, 35)}
        gaps = calculate_time_gaps(timestamps)
        assert len(gaps) == 0


class TestDetectConcentratedWriting:
    """测试 detect_concentrated_writing 函数"""

    def test_detect_concentrated(self):
        """测试检测集中填写"""
        gaps = [
            ("入院时间", "主诉", timedelta(minutes=1)),
            ("主诉", "现病史", timedelta(minutes=2)),
            ("现病史", "体格检查", timedelta(minutes=3))
        ]

        result = detect_concentrated_writing(gaps, threshold_minutes=5.0)

        assert result["is_concentrated"] is True
        assert result["concentrated_count"] == 3
        assert result["total_gaps"] == 3
        assert result["concentration_rate"] == 1.0

    def test_detect_normal(self):
        """测试正常书写模式"""
        gaps = [
            ("入院时间", "主诉", timedelta(minutes=10)),
            ("主诉", "现病史", timedelta(minutes=30)),
            ("现病史", "体格检查", timedelta(minutes=20))
        ]

        result = detect_concentrated_writing(gaps, threshold_minutes=5.0)

        assert result["is_concentrated"] is False
        assert result["concentrated_count"] == 0
        assert result["concentration_rate"] == 0.0

    def test_detect_mixed(self):
        """测试混合模式"""
        gaps = [
            ("入院时间", "主诉", timedelta(minutes=1)),
            ("主诉", "现病史", timedelta(minutes=20)),
            ("现病史", "体格检查", timedelta(minutes=1))
        ]

        result = detect_concentrated_writing(gaps, threshold_minutes=5.0)

        assert result["is_concentrated"] is True
        assert result["concentrated_count"] == 2
        assert result["concentration_rate"] == 2/3


class TestTemporalAnomalyScore:
    """测试 temporal_anomaly_score 函数"""

    def test_normal_record(self):
        """测试正常病历评分"""
        record = {
            "病历号": "EMR001",
            "科室": "消化内科",
            "医生": "张主任",
            "入院时间": "2026-03-15T08:30:00",
            "章节": {
                "主诉": {"内容": "test", "书写时间": "2026-03-15T08:35:00"},
                "现病史": {"内容": "test", "书写时间": "2026-03-15T09:00:00"},
                "体格检查": {"内容": "test", "书写时间": "2026-03-15T09:30:00"},
                "诊断": {"内容": "test", "书写时间": "2026-03-15T10:00:00"}
            }
        }

        result = temporal_anomaly_score(record)

        assert result["record_id"] == "EMR001"
        assert result["department"] == "消化内科"
        assert result["doctor"] == "张主任"
        assert 0 <= result["anomaly_score"] <= 100
        assert result["score_level"] in ["正常", "可疑", "较异常", "高度异常", "极度异常"]

    def test_concentrated_record(self):
        """测试集中填写病历（高异常）"""
        record = {
            "病历号": "EMR002",
            "科室": "骨科",
            "医生": "李医生",
            "入院时间": "2026-03-15T08:30:00",
            "章节": {
                "主诉": {"内容": "test", "书写时间": "2026-03-15T08:31:00"},
                "现病史": {"内容": "test", "书写时间": "2026-03-15T08:32:00"},
                "既往史": {"内容": "test", "书写时间": "2026-03-15T08:33:00"},
                "体格检查": {"内容": "test", "书写时间": "2026-03-15T08:34:00"},
                "辅助检查": {"内容": "test", "书写时间": "2026-03-15T08:35:00"},
                "诊断": {"内容": "test", "书写时间": "2026-03-15T08:36:00"},
                "诊疗计划": {"内容": "test", "书写时间": "2026-03-15T08:37:00"}
            }
        }

        result = temporal_anomaly_score(record)

        assert result["anomaly_score"] > 60  # 应该被识别为高度异常
        assert result["score_level"] in ["高度异常", "极度异常"]

    def test_empty_record(self):
        """测试空病历"""
        record = {}
        result = temporal_anomaly_score(record)
        assert result["anomaly_score"] == 0
        assert result["warning"] == "时间戳不足，无法分析"


class TestAnalyzeDepartmentTemporal:
    """测试 analyze_department_temporal 函数"""

    def test_single_record(self):
        """测试单条记录"""
        import pandas as pd

        record = {
            "病历号": "EMR001",
            "科室": "消化内科",
            "医生": "张主任",
            "入院时间": "2026-03-15T08:30:00",
            "章节": {
                "主诉": {"内容": "test", "书写时间": "2026-03-15T08:35:00"},
                "现病史": {"内容": "test", "书写时间": "2026-03-15T09:00:00"}
            }
        }

        df = pd.DataFrame([record])
        result = analyze_department_temporal(df)

        assert result["department"] == "消化内科"
        assert result["record_count"] == 1
        assert "avg_anomaly_score" in result

    def test_multiple_records(self):
        """测试多条记录"""
        import pandas as pd

        records = [
            {
                "病历号": "EMR001",
                "科室": "消化内科",
                "医生": "张主任",
                "入院时间": "2026-03-15T08:30:00",
                "章节": {
                    "主诉": {"内容": "test", "书写时间": "2026-03-15T08:31:00"},
                    "现病史": {"内容": "test", "书写时间": "2026-03-15T08:32:00"}
                }
            },
            {
                "病历号": "EMR002",
                "科室": "消化内科",
                "医生": "王医生",
                "入院时间": "2026-03-15T10:00:00",
                "章节": {
                    "主诉": {"内容": "test", "书写时间": "2026-03-15T10:05:00"},
                    "现病史": {"内容": "test", "书写时间": "2026-03-15T11:00:00"}
                }
            }
        ]

        df = pd.DataFrame(records)
        result = analyze_department_temporal(df)

        assert result["department"] == "消化内科"
        assert result["record_count"] == 2
        assert len(result["scores"]) == 2


class TestTemporalAnalyzer:
    """测试 TemporalAnalyzer 类"""

    def test_analyze(self):
        """测试单条分析"""
        analyzer = TemporalAnalyzer()

        record = {
            "病历号": "EMR001",
            "科室": "消化内科",
            "入院时间": "2026-03-15T08:30:00",
            "章节": {
                "主诉": {"内容": "test", "书写时间": "2026-03-15T08:35:00"},
                "现病史": {"内容": "test", "书写时间": "2026-03-15T09:00:00"}
            }
        }

        result = analyzer.analyze(record)

        assert result["record_id"] == "EMR001"
        assert 0 <= result["anomaly_score"] <= 100

    def test_analyze_dataframe(self):
        """测试批量分析"""
        import pandas as pd

        analyzer = TemporalAnalyzer()

        records = [
            {
                "病历号": "EMR001",
                "科室": "消化内科",
                "入院时间": "2026-03-15T08:30:00",
                "章节": {
                    "主诉": {"内容": "test", "书写时间": "2026-03-15T08:35:00"}
                }
            },
            {
                "病历号": "EMR002",
                "科室": "心内科",
                "入院时间": "2026-03-15T09:00:00",
                "章节": {
                    "主诉": {"内容": "test", "书写时间": "2026-03-15T09:05:00"}
                }
            }
        ]

        df = pd.DataFrame(records)
        results = analyzer.analyze_dataframe(df)

        assert len(results) == 2

    def test_analyze_corpus(self):
        """测试语料库分析"""
        import pandas as pd

        analyzer = TemporalAnalyzer()

        records = [
            {
                "病历号": "EMR001",
                "科室": "消化内科",
                "入院时间": "2026-03-15T08:30:00",
                "章节": {
                    "主诉": {"内容": "test", "书写时间": "2026-03-15T08:31:00"},
                    "现病史": {"内容": "test", "书写时间": "2026-03-15T08:32:00"}
                }
            },
            {
                "病历号": "EMR002",
                "科室": "心内科",
                "入院时间": "2026-03-15T09:00:00",
                "章节": {
                    "主诉": {"内容": "test", "书写时间": "2026-03-15T10:00:00"},
                    "现病史": {"内容": "test", "书写时间": "2026-03-15T11:00:00"}
                }
            }
        ]

        df = pd.DataFrame(records)
        result = analyzer.analyze_corpus(df)

        assert result["total_records"] == 2
        assert result["total_departments"] == 2
        assert "global_avg_anomaly_score" in result
        assert "dept_results" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])