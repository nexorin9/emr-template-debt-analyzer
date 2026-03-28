"""
数据加载模块：从 data/ 目录批量读取 JSON 病历文件
"""
import os
import json
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

import pandas as pd

from .logger import get_data_logger

# 获取日志器
logger = get_data_logger()


def standardize_schema(raw_record: Dict[str, Any]) -> Dict[str, Any]:
    """
    统一不同格式的字段名，将各种可能的字段名映射到标准字段名。

    Args:
        raw_record: 原始病历记录

    Returns:
        标准化后的病历记录
    """
    # 字段名映射表（兼容多种命名方式）
    field_mapping = {
        # 病历号
        "病历号": "record_id",
        "病历号": "record_id",
        "门诊号": "record_id",
        "住院号": "record_id",
        "emr_id": "record_id",
        "id": "record_id",
        # 科室
        "科室": "department",
        "科室名称": "department",
        "dept": "department",
        "department_name": "department",
        # 医生
        "医生": "doctor",
        "医生姓名": "doctor",
        "attending_physician": "doctor",
        # 患者信息
        "患者姓名": "patient_name",
        "姓名": "patient_name",
        "name": "patient_name",
        "性别": "gender",
        "性别": "gender",
        "age": "age",
        "年龄": "age",
        # 时间
        "入院时间": "admission_time",
        "入院时间": "admission_time",
        "admission_time": "admission_time",
        # 章节
        "章节": "sections",
        "sections": "sections",
        "chapters": "sections",
        # 模板债务
        "模板债务等级": "debt_level",
        "债务等级": "debt_level",
        "template_debt_level": "debt_level",
        # 备注
        "备注": "note",
        "note": "note",
    }

    standardized = {}

    for key, value in raw_record.items():
        # 映射到标准字段名
        std_key = field_mapping.get(key, key)
        standardized[std_key] = value

    # 确保sections内部字段也标准化
    if "sections" in standardized and isinstance(standardized["sections"], dict):
        sections = standardized["sections"]
        std_sections = {}
        for section_name, section_data in sections.items():
            if isinstance(section_data, dict):
                std_section = {}
                for k, v in section_data.items():
                    # 映射内部字段
                    if k in ["内容", "content", "text"]:
                        std_section["content"] = v
                    elif k in ["书写时间", "write_time", "timestamp", "time"]:
                        std_section["write_time"] = v
                    else:
                        std_section[k] = v
                std_sections[section_name] = std_section
            else:
                std_sections[section_name] = section_data
        standardized["sections"] = std_sections

    return standardized


def load_emr_files(data_dir: str) -> pd.DataFrame:
    """
    递归读取 JSON 病历文件，返回标准化 DataFrame。

    Args:
        data_dir: 病历数据目录路径

    Returns:
        包含所有病历记录的 DataFrame

    Raises:
        FileNotFoundError: 数据目录不存在
        ValueError: 无效的 JSON 文件
    """
    data_path = Path(data_dir)

    if not data_path.exists():
        raise FileNotFoundError(f"数据目录不存在: {data_dir}")

    if not data_path.is_dir():
        raise NotADirectoryError(f"路径不是目录: {data_dir}")

    records = []
    json_files = list(data_path.rglob("*.json"))

    if not json_files:
        raise ValueError(f"目录中未找到 JSON 文件: {data_dir}")

    for json_file in json_files:
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                raw_record = json.load(f)
                # 标准化字段名
                standardized = standardize_schema(raw_record)
                # 添加文件来源
                standardized["source_file"] = str(json_file.relative_to(data_path.parent))
                records.append(standardized)
                logger.debug(f"成功加载病历文件: {json_file.name}")
        except json.JSONDecodeError as e:
            logger.warning(f"文件 {json_file} 解析失败（JSON格式错误）: {e}")
            continue
        except UnicodeDecodeError as e:
            logger.warning(f"文件 {json_file} 读取失败（编码错误）: {e}")
            continue
        except PermissionError as e:
            logger.warning(f"文件 {json_file} 读取失败（权限不足）: {e}")
            continue
        except OSError as e:
            logger.warning(f"文件 {json_file} 读取失败（系统错误）: {e}")
            continue
        except Exception as e:
            logger.warning(f"文件 {json_file} 读取失败: {e}")
            continue

    if not records:
        raise ValueError(f"未能成功加载任何病历记录")

    df = pd.DataFrame(records)
    return df


def filter_by_dept(df: pd.DataFrame, dept: str) -> pd.DataFrame:
    """
    按科室过滤病历记录。

    Args:
        df: 病历 DataFrame
        dept: 科室名称（支持模糊匹配）

    Returns:
        过滤后的 DataFrame
    """
    if "department" not in df.columns:
        raise ValueError("DataFrame 中没有 'department' 列")

    # 模糊匹配
    mask = df["department"].str.contains(dept, na=False, case=False)
    return df[mask].copy()


def filter_by_doctor(df: pd.DataFrame, doctor: str) -> pd.DataFrame:
    """
    按医生过滤病历记录。

    Args:
        df: 病历 DataFrame
        doctor: 医生姓名（支持模糊匹配）

    Returns:
        过滤后的 DataFrame
    """
    if "doctor" not in df.columns:
        raise ValueError("DataFrame 中没有 'doctor' 列")

    # 模糊匹配
    mask = df["doctor"].str.contains(doctor, na=False, case=False)
    return df[mask].copy()


def filter_by_timerange(
    df: pd.DataFrame,
    start: Optional[str] = None,
    end: Optional[str] = None
) -> pd.DataFrame:
    """
    按时间范围过滤病历记录。

    Args:
        df: 病历 DataFrame
        start: 开始时间（ISO 格式字符串）
        end: 结束时间（ISO 格式字符串）

    Returns:
        过滤后的 DataFrame
    """
    if "admission_time" not in df.columns:
        raise ValueError("DataFrame 中没有 'admission_time' 列")

    result = df.copy()

    # 转换时间列为 datetime
    result["admission_time_dt"] = pd.to_datetime(result["admission_time"], errors="coerce")

    if start:
        start_dt = pd.to_datetime(start)
        result = result[result["admission_time_dt"] >= start_dt]

    if end:
        end_dt = pd.to_datetime(end)
        result = result[result["admission_time_dt"] <= end_dt]

    # 删除临时列
    result = result.drop(columns=["admission_time_dt"])

    return result


def get_all_departments(df: pd.DataFrame) -> List[str]:
    """
    获取 DataFrame 中所有科室列表。

    Args:
        df: 病历 DataFrame

    Returns:
        科室列表
    """
    if "department" not in df.columns:
        return []
    return df["department"].dropna().unique().tolist()


def get_all_doctors(df: pd.DataFrame) -> List[str]:
    """
    获取 DataFrame 中所有医生列表。

    Args:
        df: 病历 DataFrame

    Returns:
        医生列表
    """
    if "doctor" not in df.columns:
        return []
    return df["doctor"].dropna().unique().tolist()


def get_record_count_by_dept(df: pd.DataFrame) -> Dict[str, int]:
    """
    获取各科室病历数量统计。

    Args:
        df: 病历 DataFrame

    Returns:
        科室名称 -> 数量的字典
    """
    if "department" not in df.columns:
        return {}
    return df["department"].value_counts().to_dict()
