"""
批量报告生成模块
支持生成 CSV 排行榜、Markdown 汇总报告、科室独立报告
"""

import os
import csv
from typing import Dict, List, Any, Optional


def generate_csv_ranking(
    records: List[Dict[str, Any]],
    output_path: str,
    ranking_type: str = "records"
) -> bool:
    """
    生成债务评分排行榜 CSV 文件

    Args:
        records: 记录列表（可以是单条记录或排行榜条目）
        output_path: 输出文件路径
        ranking_type: 排行榜类型 ("records", "dept", "doctor")

    Returns:
        是否生成成功
    """
    if not records:
        return False

    try:
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)

        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)

            if ranking_type == "dept":
                # 科室排行榜格式
                writer.writerow(["排名", "科室", "均分", "最高", "最低", "记录数", "TCR均值", "时间异常均值", "完整性倒挂均值"])
                for record in records:
                    writer.writerow([
                        record.get("rank", ""),
                        record.get("department", ""),
                        f"{record.get('avg_debt_score', 0):.2f}",
                        f"{record.get('max_debt_score', 0):.2f}",
                        f"{record.get('min_debt_score', 0):.2f}",
                        record.get("record_count", 0),
                        f"{record.get('avg_tcr', 0):.2f}",
                        f"{record.get('avg_temporal_score', 0):.2f}",
                        f"{record.get('avg_completeness_inversion', 0):.2f}"
                    ])
            elif ranking_type == "doctor":
                # 医生排行榜格式
                writer.writerow(["排名", "医生", "科室", "均分", "最高", "最低", "记录数", "TCR均值", "时间异常均值", "完整性倒挂均值"])
                for record in records:
                    writer.writerow([
                        record.get("rank", ""),
                        record.get("doctor", ""),
                        record.get("department", ""),
                        f"{record.get('avg_debt_score', 0):.2f}",
                        f"{record.get('max_debt_score', 0):.2f}",
                        f"{record.get('min_debt_score', 0):.2f}",
                        record.get("record_count", 0),
                        f"{record.get('avg_tcr', 0):.2f}",
                        f"{record.get('avg_temporal_score', 0):.2f}",
                        f"{record.get('avg_completeness_inversion', 0):.2f}"
                    ])
            else:
                # 单条记录格式
                writer.writerow(["病历号", "科室", "医生", "债务评分", "债务等级", "TCR", "时间异常", "完整性倒挂"])
                for record in records:
                    debt_score = record.get("debt_score", 0)
                    if debt_score >= 60:
                        level = "高风险"
                    elif debt_score >= 40:
                        level = "中风险"
                    elif debt_score >= 20:
                        level = "低风险"
                    else:
                        level = "正常"

                    dims = record.get("dimensions", {})
                    writer.writerow([
                        record.get("record_id", ""),
                        record.get("department", ""),
                        record.get("doctor", ""),
                        f"{debt_score:.2f}",
                        level,
                        f"{dims.get('tcr', 0):.2f}",
                        f"{dims.get('temporal', 0):.2f}",
                        f"{dims.get('completeness_inversion', 0):.2f}"
                    ])

        return True

    except Exception as e:
        print(f"生成 CSV 排行榜失败: {e}")
        return False


def generate_markdown_summary(
    corpus_result: Dict[str, Any],
    output_path: str,
    include_details: bool = True
) -> bool:
    """
    生成 Markdown 格式的汇总报告

    Args:
        corpus_result: 语料库分析结果
        output_path: 输出文件路径
        include_details: 是否包含详细排行榜

    Returns:
        是否生成成功
    """
    try:
        global_stats = corpus_result.get("global_stats", {})
        debt_distribution = corpus_result.get("debt_distribution", {})
        dept_ranking = corpus_result.get("dept_ranking", [])
        doctor_ranking = corpus_result.get("doctor_ranking", [])

        lines = [
            "# 病历模板债务分析汇总报告",
            "",
            "## 总体统计",
            "",
            f"- **病历总数**: {global_stats.get('total_records', 0)}",
            f"- **平均债务评分**: {global_stats.get('avg_debt_score', 0):.2f}/100",
            f"- **最高债务评分**: {global_stats.get('max_debt_score', 0):.2f}/100",
            f"- **最低债务评分**: {global_stats.get('min_debt_score', 0):.2f}/100",
            "",
            "## 各维度均值",
            "",
            f"- **平均 TCR**: {global_stats.get('avg_tcr', 0):.2f}%",
            f"- **平均时间异常得分**: {global_stats.get('avg_temporal_score', 0):.2f}/100",
            f"- **平均完整性倒挂得分**: {global_stats.get('avg_completeness_inversion', 0):.2f}/100",
            "",
            "## 债务分布",
            "",
            f"- 高风险 (≥60): {debt_distribution.get('高风险 (>=60)', 0)} 份",
            f"- 中风险 (40-60): {debt_distribution.get('中风险 (40-60)', 0)} 份",
            f"- 低风险 (20-40): {debt_distribution.get('低风险 (20-40)', 0)} 份",
            f"- 正常 (<20): {debt_distribution.get('正常 (<20)', 0)} 份",
        ]

        # 科室排行榜
        if dept_ranking and include_details:
            lines.extend([
                "",
                "## 科室债务排行榜",
                "",
                "| 排名 | 科室 | 均分 | 记录数 | TCR均值 | 时间异常 |",
                "|------|------|------|--------|---------|---------|"
            ])
            for dept in dept_ranking[:10]:
                lines.append(
                    f"| {dept.get('rank', '-')} | {dept.get('department', '未知')} | "
                    f"{dept.get('avg_debt_score', 0):.2f} | {dept.get('record_count', 0)} | "
                    f"{dept.get('avg_tcr', 0):.2f}% | {dept.get('avg_temporal_score', 0):.2f} |"
                )

        # 医生排行榜
        if doctor_ranking and include_details:
            lines.extend([
                "",
                "## 医生债务排行榜",
                "",
                "| 排名 | 医生 | 科室 | 均分 | 记录数 |",
                "|------|------|------|------|--------|"
            ])
            for doctor in doctor_ranking[:10]:
                lines.append(
                    f"| {doctor.get('rank', '-')} | {doctor.get('doctor', '未知')} | "
                    f"{doctor.get('department', '未知')} | {doctor.get('avg_debt_score', 0):.2f} | "
                    f"{doctor.get('record_count', 0)} |"
                )

        lines.append("")
        lines.append("---")
        lines.append("*本报告由病历模板债务量化器自动生成*")

        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        return True

    except Exception as e:
        print(f"生成 Markdown 汇总报告失败: {e}")
        return False


def generate_all_dept_reports(
    dept_records: Dict[str, List[Dict[str, Any]]],
    output_dir: str,
    formats: List[str] = None
) -> Dict[str, List[str]]:
    """
    为每个科室生成独立报告

    Args:
        dept_records: 科室到记录列表的映射
        output_dir: 输出目录
        formats: 报告格式列表 (text/json/markdown)

    Returns:
        科室名到生成文件路径列表的映射
    """
    formats = formats or ["text", "markdown"]
    import json

    os.makedirs(output_dir, exist_ok=True)
    output_files = {}

    for dept, records in dept_records.items():
        if not records:
            continue

        # 清理科室名称用于文件名
        safe_dept_name = dept.replace("/", "_").replace("\\", "_").replace(" ", "_")

        dept_output_dir = os.path.join(output_dir, safe_dept_name)
        os.makedirs(dept_output_dir, exist_ok=True)

        dept_files = []

        # 计算该科室的统计数据
        scores = [r.get("debt_score", 0) for r in records]
        avg_score = sum(scores) / len(scores) if scores else 0
        max_score = max(scores) if scores else 0
        min_score = min(scores) if scores else 0

        # 生成文本报告
        if "text" in formats:
            text_report = _generate_dept_text_report(dept, records, avg_score, max_score, min_score)
            text_path = os.path.join(dept_output_dir, f"{safe_dept_name}_report.txt")
            with open(text_path, "w", encoding="utf-8") as f:
                f.write(text_report)
            dept_files.append(text_path)

        # 生成 JSON 报告
        if "json" in formats:
            json_data = {
                "department": dept,
                "record_count": len(records),
                "avg_debt_score": avg_score,
                "max_debt_score": max_score,
                "min_debt_score": min_score,
                "records": records
            }
            json_path = os.path.join(dept_output_dir, f"{safe_dept_name}_data.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(json_data, f, ensure_ascii=False, indent=2)
            dept_files.append(json_path)

        # 生成 Markdown 报告
        if "markdown" in formats:
            md_content = _generate_dept_markdown_report(dept, records, avg_score, max_score, min_score)
            md_path = os.path.join(dept_output_dir, f"{safe_dept_name}_report.md")
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(md_content)
            dept_files.append(md_path)

        output_files[dept] = dept_files

    return output_files


def _generate_dept_text_report(
    dept: str,
    records: List[Dict[str, Any]],
    avg_score: float,
    max_score: float,
    min_score: float
) -> str:
    """生成科室文本报告"""
    lines = [
        "=" * 60,
        f"科室债务分析报告 - {dept}",
        "=" * 60,
        "",
        f"病历总数: {len(records)}",
        f"平均债务评分: {avg_score:.2f}/100",
        f"最高债务评分: {max_score:.2f}/100",
        f"最低债务评分: {min_score:.2f}/100",
        "",
        "债务分布:",
    ]

    # 计算债务分布
    high = sum(1 for r in records if r.get("debt_score", 0) >= 60)
    medium = sum(1 for r in records if 40 <= r.get("debt_score", 0) < 60)
    low = sum(1 for r in records if 20 <= r.get("debt_score", 0) < 40)
    normal = sum(1 for r in records if r.get("debt_score", 0) < 20)

    lines.extend([
        f"  高风险 (≥60): {high} 份",
        f"  中风险 (40-60): {medium} 份",
        f"  低风险 (20-40): {low} 份",
        f"  正常 (<20): {normal} 份",
    ])

    # 高风险病历列表
    high_risk = [r for r in records if r.get("debt_score", 0) >= 60]
    if high_risk:
        lines.extend(["", "高风险病历 (债务评分≥60):"])
        for r in high_risk[:5]:
            lines.append(f"  - {r.get('record_id', '未知')}: {r.get('debt_score', 0):.2f}")

    lines.append("=" * 60)
    return "\n".join(lines)


def _generate_dept_markdown_report(
    dept: str,
    records: List[Dict[str, Any]],
    avg_score: float,
    max_score: float,
    min_score: float
) -> str:
    """生成科室 Markdown 报告"""
    high = sum(1 for r in records if r.get("debt_score", 0) >= 60)
    medium = sum(1 for r in records if 40 <= r.get("debt_score", 0) < 60)
    low = sum(1 for r in records if 20 <= r.get("debt_score", 0) < 40)
    normal = sum(1 for r in records if r.get("debt_score", 0) < 20)

    lines = [
        f"# {dept} 病历模板债务分析报告",
        "",
        "## 基本统计",
        "",
        f"- **病历总数**: {len(records)}",
        f"- **平均债务评分**: {avg_score:.2f}/100",
        f"- **最高债务评分**: {max_score:.2f}/100",
        f"- **最低债务评分**: {min_score:.2f}/100",
        "",
        "## 债务分布",
        "",
        f"- 高风险 (≥60): {high} 份",
        f"- 中风险 (40-60): {medium} 份",
        f"- 低风险 (20-40): {low} 份",
        f"- 正常 (<20): {normal} 份",
    ]

    # 高风险病历列表
    high_risk = [r for r in records if r.get("debt_score", 0) >= 60]
    if high_risk:
        lines.extend(["", "## 高风险病历", ""])
        lines.append("| 病历号 | 医生 | 债务评分 |")
        lines.append("|--------|------|---------|")
        for r in high_risk[:10]:
            lines.append(f"| {r.get('record_id', '未知')} | {r.get('doctor', '未知')} | {r.get('debt_score', 0):.2f} |")

    lines.extend(["", "---", "*本报告由病历模板债务量化器自动生成*"])
    return "\n".join(lines)


def group_records_by_department(
    records: List[Dict[str, Any]]
) -> Dict[str, List[Dict[str, Any]]]:
    """
    将记录按科室分组

    Args:
        records: 记录列表

    Returns:
        科室到记录列表的映射
    """
    dept_records = {}
    for record in records:
        dept = record.get("department", "未知")
        if dept not in dept_records:
            dept_records[dept] = []
        dept_records[dept].append(record)
    return dept_records
