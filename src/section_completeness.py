"""
章节完整性倒挂检测器
检测病历章节完整性「倒挂」现象（模板章节100%完整 vs 自述章节<30%），
识别哪些临床信息被系统性忽略
"""

from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict
import pandas as pd

from .config import get_config


# 标准病历章节列表（按预期完整性从高到低）
STANDARD_SECTIONS = [
    "主诉",
    "现病史",
    "既往史",
    "体格检查",
    "辅助检查",
    "诊断",
    "诊疗计划",
    "病程记录",
    "出院小结",
    "手术记录",
    "麻醉记录",
    "抢救记录",
    "会诊记录",
    "死亡讨论",
]

# 模板型章节（通常模板化程度高，预期完整性高）
TEMPLATE_TYPE_SECTIONS = {
    "体格检查",
    "辅助检查",
    "诊疗计划",
}

# 自述型章节（通常需要个体化描述，模板化程度低）
NARRATIVE_TYPE_SECTIONS = {
    "主诉",
    "现病史",
    "既往史",
    "诊断",
    "病程记录",
    "出院小结",
    "手术记录",
    "抢救记录",
    "死亡讨论",
}

# 章节字数基准（用于计算完整性）
# 模板型章节基准较低，自述型章节基准较高
COMPLETENESS_BASELINES = {
    # 模板型章节
    "体格检查": 150,  # 通常是格式化检查项列表
    "辅助检查": 100,  # 检查结果列表
    "诊疗计划": 150,  # 医嘱计划列表
    # 自述型章节
    "主诉": 20,  # 简短精炼
    "现病史": 200,  # 需要详细描述发病过程
    "既往史": 100,  # 需要个体化描述
    "诊断": 50,  # 诊断内容
    "病程记录": 150,  # 需要记录病情变化
    "出院小结": 200,  # 需要总结
    "手术记录": 200,  # 需要描述手术过程
    "麻醉记录": 100,
    "抢救记录": 150,
    "会诊记录": 100,
    "死亡讨论": 200,
}


def get_all_section_names(record: Dict[str, Any]) -> List[str]:
    """
    获取病历中所有实际存在的章节名称。

    Args:
        record: 病历记录字典

    Returns:
        章节名称列表
    """
    sections = record.get("章节", record.get("sections", {}))
    if isinstance(sections, dict):
        return list(sections.keys())
    return []


def classify_section_type(section_name: str) -> str:
    """
    判断章节类型（模板型 vs 自述型）。

    Args:
        section_name: 章节名称

    Returns:
        'template': 模板型章节
        'narrative': 自述型章节
        'unknown': 未知类型（未在预定义列表中）
    """
    if section_name in TEMPLATE_TYPE_SECTIONS:
        return "template"
    elif section_name in NARRATIVE_TYPE_SECTIONS:
        return "narrative"
    else:
        return "unknown"


def calculate_section_completeness(record: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    计算病历各章节的完整性指标。

    Args:
        record: 病历记录字典

    Returns:
        章节完整性字典，键为章节名，值为包含各项指标的字典
    """
    sections = record.get("章节", record.get("sections", {}))
    if not isinstance(sections, dict):
        return {}

    completeness = {}

    for section_name, section_data in sections.items():
        if not isinstance(section_data, dict):
            continue

        # 获取内容
        content = section_data.get("内容", section_data.get("content", ""))
        content_str = str(content) if content else ""

        # 计算字数
        char_count = len(content_str)

        # 计算内容密度（去除空白后的字数）
        content_no_space = content_str.replace(" ", "").replace("\n", "").replace("\r", "")
        content_density = len(content_no_space)

        # 获取章节类型
        section_type = classify_section_type(section_name)

        # 获取基准字数
        baseline = COMPLETENESS_BASELINES.get(section_name, 100)

        # 计算完整性得分（0-100）
        # 完整性 = min(100, 实际字数 / 基准字数 * 100)
        completeness_score = min(100, (content_density / baseline) * 100) if baseline > 0 else 0

        # 检测章节是否存在
        section_exists = content_density > 0

        completeness[section_name] = {
            "char_count": char_count,
            "content_density": content_density,
            "section_type": section_type,
            "baseline": baseline,
            "completeness_score": round(completeness_score, 2),
            "section_exists": section_exists,
            "content_preview": content_str[:50] + "..." if len(content_str) > 50 else content_str
        }

    return completeness


def detect_completeness_inversion(
    completeness: Dict[str, Dict[str, Any]],
    template_threshold: float = 100.0,
    narrative_threshold: float = 30.0
) -> Dict[str, Any]:
    """
    检测「完整性倒挂」现象。

    倒挂定义：模板型章节完整性接近100%（完整），而自述型章节完整性<30%（不完整）

    Args:
        completeness: calculate_section_completeness 返回的完整性字典
        template_threshold: 模板型章节完整性阈值（默认100%）
        narrative_threshold: 自述型章节完整性阈值（默认30%）

    Returns:
        包含倒挂检测结果的字典
    """
    if not completeness:
        return {
            "has_inversion": False,
            "inversion_score": 0,
            "template_sections": {},
            "narrative_sections": {},
            "inverted_sections": [],
            "summary": "无章节数据"
        }

    template_sections = {}
    narrative_sections = {}
    unknown_sections = {}

    # 按类型分组
    for section_name, metrics in completeness.items():
        section_type = metrics["section_type"]
        if section_type == "template":
            template_sections[section_name] = metrics
        elif section_type == "narrative":
            narrative_sections[section_name] = metrics
        else:
            unknown_sections[section_name] = metrics

    # 计算各类章节的平均完整性
    template_avg = 0
    if template_sections:
        template_scores = [s["completeness_score"] for s in template_sections.values()]
        template_avg = sum(template_scores) / len(template_scores)

    narrative_avg = 0
    if narrative_sections:
        narrative_scores = [s["completeness_score"] for s in narrative_sections.values()]
        narrative_avg = sum(narrative_scores) / len(narrative_scores)

    # 检测倒挂
    # 倒挂条件：模板型章节平均完整性高（>=threshold的90%）AND 自述型章节平均完整性低
    # 使用平均值来判断，这样更稳健
    template_complete = template_avg >= template_threshold * 0.9 if template_sections else False

    narrative_incomplete = narrative_avg < narrative_threshold if narrative_sections else False

    has_inversion = template_complete and narrative_incomplete

    # 计算倒挂得分（0-100）
    if has_inversion:
        # 倒挂得分 = 模板完整度 * (1 - 自述完整度/100)
        inversion_score = template_avg * (1 - narrative_avg / 100)
        inversion_score = min(100, max(0, inversion_score))
    else:
        inversion_score = 0

    # 找出倒挂的具体章节
    inverted_narrative_sections = [
        section_name for section_name, metrics in narrative_sections.items()
        if metrics["completeness_score"] < narrative_threshold
    ]

    return {
        "has_inversion": has_inversion,
        "inversion_score": round(inversion_score, 2),
        "template_sections": template_sections,
        "narrative_sections": narrative_sections,
        "unknown_sections": unknown_sections,
        "template_avg_completeness": round(template_avg, 2),
        "narrative_avg_completeness": round(narrative_avg, 2),
        "template_complete": template_complete,
        "narrative_incomplete": narrative_incomplete,
        "inverted_sections": inverted_narrative_sections,
        "threshold_template": template_threshold,
        "threshold_narrative": narrative_threshold
    }


def calculate_record_completeness_metrics(record: Dict[str, Any]) -> Dict[str, Any]:
    """
    计算单份病历的完整章节完整性指标（整合函数）。

    Args:
        record: 病历记录字典

    Returns:
        包含所有完整性分析结果的字典
    """
    record_id = record.get("病历号", record.get("record_id", "unknown"))
    department = record.get("科室", record.get("department", "unknown"))
    doctor = record.get("医生", record.get("doctor", "unknown"))

    # 计算各章节完整性
    completeness = calculate_section_completeness(record)

    # 检测倒挂
    inversion = detect_completeness_inversion(completeness)

    # 计算总体完整性得分
    all_scores = [c["completeness_score"] for c in completeness.values()]
    overall_score = sum(all_scores) / len(all_scores) if all_scores else 0

    # 缺失章节检测
    present_sections = set(completeness.keys())
    standard_sections_set = set(STANDARD_SECTIONS)
    missing_sections = standard_sections_set - present_sections

    return {
        "record_id": record_id,
        "department": department,
        "doctor": doctor,
        "overall_completeness": round(overall_score, 2),
        "section_count": len(completeness),
        "completeness": completeness,
        "inversion": inversion,
        "missing_sections": list(missing_sections),
        "missing_section_count": len(missing_sections)
    }


def output_completeness_report(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    生成完整性倒挂报告（支持单份或多份病历）。

    Args:
        records: 病历记录列表

    Returns:
        包含完整报告的字典
    """
    if not records:
        return {
            "total_records": 0,
            "report": "无病历数据"
        }

    # 分析每份病历
    record_results = []
    inversion_records = []

    for record in records:
        result = calculate_record_completeness_metrics(record)
        record_results.append(result)
        if result["inversion"]["has_inversion"]:
            inversion_records.append(result)

    # 按科室分组统计
    dept_stats = defaultdict(lambda: {
        "total": 0,
        "inversion_count": 0,
        "avg_completeness": 0,
        "inversion_rate": 0
    })

    for result in record_results:
        dept = result["department"]
        dept_stats[dept]["total"] += 1
        if result["inversion"]["has_inversion"]:
            dept_stats[dept]["inversion_count"] += 1
        dept_stats[dept]["avg_completeness"] += result["overall_completeness"]

    # 计算各科室倒挂率和平均完整性
    for dept, stats in dept_stats.items():
        if stats["total"] > 0:
            stats["avg_completeness"] = round(stats["avg_completeness"] / stats["total"], 2)
            stats["inversion_rate"] = round(stats["inversion_count"] / stats["total"] * 100, 2)

    # 全局统计
    total_records = len(record_results)
    total_inversions = len(inversion_records)
    global_inversion_rate = round(total_inversions / total_records * 100, 2) if total_records > 0 else 0

    # 倒挂章节频次统计
    section_inversion_freq = defaultdict(int)
    for record in inversion_records:
        for section in record["inversion"]["inverted_sections"]:
            section_inversion_freq[section] += 1

    return {
        "total_records": total_records,
        "inversion_records_count": total_inversions,
        "global_inversion_rate": global_inversion_rate,
        "dept_stats": dict(dept_stats),
        "section_inversion_freq": dict(section_inversion_freq),
        "record_results": record_results,
        "inversion_records": inversion_records,
        "summary": {
            "高倒挂风险科室": [
                dept for dept, stats in dept_stats.items()
                if stats["inversion_rate"] > 50
            ],
            "最常见倒挂章节": sorted(
                section_inversion_freq.items(),
                key=lambda x: x[1],
                reverse=True
            )[:3]
        }
    }


def analyze_corpus_completeness(records: pd.DataFrame) -> Dict[str, Any]:
    """
    分析整个病历语料库的章节完整性。

    Args:
        records: 病历 DataFrame

    Returns:
        语料库完整性分析报告
    """
    # 转换为字典列表
    records_list = records.to_dict("records")
    return output_completeness_report(records_list)


class SectionCompletenessAnalyzer:
    """
    章节完整性分析器类

    用于检测病历章节完整性的「倒挂」现象
    """

    def __init__(
        self,
        template_threshold: Optional[float] = None,
        narrative_threshold: Optional[float] = None
    ):
        """
        初始化分析器。

        Args:
            template_threshold: 模板型章节完整性阈值（默认从配置读取）
            narrative_threshold: 自述型章节完整性阈值（默认从配置读取）
        """
        config = get_config()
        self.template_threshold = (
            template_threshold
            if template_threshold is not None
            else config.get_template_section_threshold()
        )
        self.narrative_threshold = (
            narrative_threshold
            if narrative_threshold is not None
            else config.get_narrative_threshold()
        )

    def analyze(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        分析单份病历的章节完整性。

        Args:
            record: 病历记录字典

        Returns:
            分析结果字典
        """
        return calculate_record_completeness_metrics(record)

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

    def generate_report(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        生成完整性倒挂报告。

        Args:
            records: 病历记录列表

        Returns:
            报告字典
        """
        return output_completeness_report(records)