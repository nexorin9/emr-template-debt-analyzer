"""
单元测试：数据加载模块
"""
import json
import os
import tempfile
from pathlib import Path
from datetime import datetime

import pytest
import pandas as pd

from src.data_loader import (
    standardize_schema,
    load_emr_files,
    filter_by_dept,
    filter_by_doctor,
    filter_by_timerange,
    get_all_departments,
    get_all_doctors,
    get_record_count_by_dept,
)


class TestStandardizeSchema:
    """测试 standardize_schema 函数"""

    def test_basic_field_mapping(self):
        """测试基本字段映射"""
        record = {
            "病历号": "EMR001",
            "科室": "消化内科",
            "医生": "张主任",
        }
        result = standardize_schema(record)
        assert result["record_id"] == "EMR001"
        assert result["department"] == "消化内科"
        assert result["doctor"] == "张主任"

    def test_sections_standardization(self):
        """测试章节内容标准化"""
        record = {
            "章节": {
                "主诉": {
                    "内容": "腹痛",
                    "书写时间": "2026-03-15T08:35:00"
                }
            }
        }
        result = standardize_schema(record)
        assert result["sections"]["主诉"]["content"] == "腹痛"
        assert result["sections"]["主诉"]["write_time"] == "2026-03-15T08:35:00"

    def test_english_field_mapping(self):
        """测试英文字段映射"""
        record = {
            "id": "EMR001",
            "dept": "消化内科",
            "doctor": "张主任"
        }
        result = standardize_schema(record)
        assert result["record_id"] == "EMR001"
        assert result["department"] == "消化内科"
        assert result["doctor"] == "张主任"


class TestLoadEmrFiles:
    """测试 load_emr_files 函数"""

    def test_load_valid_directory(self):
        """测试加载有效目录"""
        # 使用项目自带的 data 目录
        data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
        df = load_emr_files(data_dir)

        assert isinstance(df, pd.DataFrame)
        assert len(df) > 0
        assert "record_id" in df.columns
        assert "department" in df.columns

    def test_load_nonexistent_directory(self):
        """测试加载不存在的目录"""
        with pytest.raises(FileNotFoundError):
            load_emr_files("/nonexistent/path")

    def test_load_empty_directory(self):
        """测试加载空目录"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建一个空目录
            empty_dir = os.path.join(tmpdir, "empty")
            os.makedirs(empty_dir)
            with pytest.raises(ValueError, match="未找到 JSON 文件"):
                load_emr_files(empty_dir)


class TestFilterByDept:
    """测试 filter_by_dept 函数"""

    @pytest.fixture
    def sample_df(self):
        """创建测试用 DataFrame"""
        data = {
            "record_id": ["EMR001", "EMR002", "EMR003"],
            "department": ["消化内科", "心内科", "消化内科"],
        }
        return pd.DataFrame(data)

    def test_filter_by_dept_exact_match(self, sample_df):
        """测试精确匹配"""
        result = filter_by_dept(sample_df, "消化内科")
        assert len(result) == 2

    def test_filter_by_dept_partial_match(self, sample_df):
        """测试部分匹配"""
        result = filter_by_dept(sample_df, "消化")
        assert len(result) == 2

    def test_filter_by_dept_no_case_issue(self, sample_df):
        """测试中文科室名不需要大小写转换（中文无大小写）"""
        # 中文名称匹配不受 case=False 影响
        result = filter_by_dept(sample_df, "消化内科")
        assert len(result) == 2

    def test_filter_by_dept_no_match(self, sample_df):
        """测试无匹配"""
        result = filter_by_dept(sample_df, "神经内科")
        assert len(result) == 0

    def test_filter_by_dept_missing_column(self):
        """测试缺少科室列"""
        df = pd.DataFrame({"record_id": ["EMR001"]})
        with pytest.raises(ValueError, match="没有 'department' 列"):
            filter_by_dept(df, "消化内科")


class TestFilterByDoctor:
    """测试 filter_by_doctor 函数"""

    @pytest.fixture
    def sample_df(self):
        """创建测试用 DataFrame"""
        data = {
            "record_id": ["EMR001", "EMR002", "EMR003"],
            "doctor": ["张主任", "李主任", "张主任"],
        }
        return pd.DataFrame(data)

    def test_filter_by_doctor_exact_match(self, sample_df):
        """测试精确匹配"""
        result = filter_by_doctor(sample_df, "张主任")
        assert len(result) == 2

    def test_filter_by_doctor_partial_match(self, sample_df):
        """测试部分匹配"""
        result = filter_by_doctor(sample_df, "张")
        assert len(result) == 2


class TestFilterByTimerange:
    """测试 filter_by_timerange 函数"""

    @pytest.fixture
    def sample_df(self):
        """创建测试用 DataFrame"""
        data = {
            "record_id": ["EMR001", "EMR002", "EMR003"],
            "admission_time": [
                "2026-03-01T08:00:00",
                "2026-03-15T08:00:00",
                "2026-03-20T08:00:00",
            ],
        }
        return pd.DataFrame(data)

    def test_filter_by_start_time(self, sample_df):
        """测试开始时间过滤"""
        result = filter_by_timerange(sample_df, start="2026-03-10")
        assert len(result) == 2

    def test_filter_by_end_time(self, sample_df):
        """测试结束时间过滤"""
        result = filter_by_timerange(sample_df, end="2026-03-16")
        assert len(result) == 2

    def test_filter_by_time_range(self, sample_df):
        """测试时间范围过滤"""
        result = filter_by_timerange(
            sample_df,
            start="2026-03-10",
            end="2026-03-16"
        )
        assert len(result) == 1

    def test_filter_by_no_time_range(self, sample_df):
        """测试不过滤"""
        result = filter_by_timerange(sample_df)
        assert len(result) == 3


class TestHelperFunctions:
    """测试辅助函数"""

    @pytest.fixture
    def sample_df(self):
        """创建测试用 DataFrame"""
        data = {
            "record_id": ["EMR001", "EMR002", "EMR003", "EMR004"],
            "department": ["消化内科", "心内科", "消化内科", "呼吸科"],
            "doctor": ["张主任", "李主任", "王主任", "赵主任"],
        }
        return pd.DataFrame(data)

    def test_get_all_departments(self, sample_df):
        """测试获取所有科室"""
        depts = get_all_departments(sample_df)
        assert len(depts) == 3
        assert "消化内科" in depts
        assert "心内科" in depts
        assert "呼吸科" in depts

    def test_get_all_doctors(self, sample_df):
        """测试获取所有医生"""
        doctors = get_all_doctors(sample_df)
        assert len(doctors) == 4

    def test_get_record_count_by_dept(self, sample_df):
        """测试科室病历统计"""
        counts = get_record_count_by_dept(sample_df)
        assert counts["消化内科"] == 2
        assert counts["心内科"] == 1
        assert counts["呼吸科"] == 1
