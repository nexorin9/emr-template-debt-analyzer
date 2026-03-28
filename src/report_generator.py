"""
报告生成器
生成多格式报告（JSON摘要、文本摘要、对比可视化图）
CLI 和 Web 共用同一报告引擎
"""

import json
import os
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
import matplotlib
matplotlib.use('Agg')  # 使用非交互式后端
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import numpy as np

# 尝试设置中文字体
try:
    # Windows 尝试黑体
    plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial']
    # 尝试找到系统中可用的中文字体
    font_list = [f.name for f in fm.fontManager.ttflist]
    chinese_fonts = [f for f in font_list if 'Hei' in f or 'Song' in f or 'Yuan' in f or 'Kai' in f or 'Microsoft' in f]
    if chinese_fonts:
        plt.rcParams['font.sans-serif'] = [chinese_fonts[0]] + plt.rcParams['font.sans-serif']
except Exception:
    pass

plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题


@dataclass
class DebtReport:
    """
    债务报告数据结构

    Attributes:
        record_id: 病历号
        department: 科室
        doctor: 医生
        debt_score: 综合债务评分 (0-100)
        debt_level: 债务等级（高/中/低/正常）
        tcr: 模板覆盖率 (0-100)
        temporal_score: 时间异常得分 (0-100)
        completeness_inversion_score: 章节完整性倒挂得分 (0-100)
        main_issues: 主要问题列表
        recommendations: 改进建议列表
        generated_at: 报告生成时间
    """
    record_id: str
    department: str
    doctor: str
    debt_score: float
    debt_level: str
    tcr: float
    temporal_score: float
    completeness_inversion_score: float
    main_issues: List[str]
    recommendations: List[str]
    generated_at: str

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return asdict(self)

    @staticmethod
    def from_score_result(result: Dict[str, Any]) -> 'DebtReport':
        """
        从评分结果创建报告

        Args:
            result: 评分结果字典

        Returns:
            DebtReport 实例
        """
        from datetime import datetime

        debt_score = result.get("debt_score", 0)

        # 确定债务等级
        if debt_score >= 60:
            debt_level = "高"
        elif debt_score >= 40:
            debt_level = "中"
        elif debt_score >= 20:
            debt_level = "低"
        else:
            debt_level = "正常"

        # 提取主要问题
        main_issues = []
        dimensions = result.get("dimensions", {})

        if dimensions.get("tcr", 0) >= 50:
            main_issues.append(f"模板覆盖率过高 ({dimensions.get('tcr', 0):.1f}%)")

        if dimensions.get("temporal", 0) >= 50:
            main_issues.append(f"存在时间分布异常 (得分: {dimensions.get('temporal', 0):.1f})")

        if dimensions.get("completeness_inversion", 0) >= 50:
            main_issues.append(f"章节完整性存在倒挂 (得分: {dimensions.get('completeness_inversion', 0):.1f})")

        if not main_issues:
            main_issues.append("未发现明显模板债务问题")

        # 生成改进建议
        recommendations = generate_recommendations(debt_score, dimensions)

        return DebtReport(
            record_id=result.get("record_id", "未知"),
            department=result.get("department", "未知"),
            doctor=result.get("doctor", "未知"),
            debt_score=debt_score,
            debt_level=debt_level,
            tcr=dimensions.get("tcr", 0),
            temporal_score=dimensions.get("temporal", 0),
            completeness_inversion_score=dimensions.get("completeness_inversion", 0),
            main_issues=main_issues,
            recommendations=recommendations,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )


def generate_recommendations(debt_score: float, dimensions: Dict[str, float]) -> List[str]:
    """
    根据债务评分生成改进建议

    Args:
        debt_score: 综合债务评分
        dimensions: 各维度评分

    Returns:
        改进建议列表
    """
    recommendations = []

    if debt_score >= 60:
        recommendations.append("建议对病历书写进行专项整顿，减少模板依赖")
        recommendations.append("建议科室组织病历质控培训，强调个性化书写")

    if dimensions.get("tcr", 0) >= 30:
        recommendations.append("注意减少固定模板短语的使用，增加个性化描述")

    if dimensions.get("temporal", 0) >= 40:
        recommendations.append("建议按照实际诊疗时间如实填写病历章节")

    if dimensions.get("completeness_inversion", 0) >= 30:
        recommendations.append("注意完善自述型章节（如主诉、现病史）的书写")

    if not recommendations:
        recommendations.append("继续保持当前良好的病历书写习惯")

    return recommendations


def generate_summary_report(score_result: Dict[str, Any]) -> str:
    """
    生成文本摘要报告

    Args:
        score_result: 评分结果

    Returns:
        格式化的文本报告
    """
    report = DebtReport.from_score_result(score_result)

    lines = [
        "=" * 60,
        "病历模板债务分析报告",
        "=" * 60,
        f"",
        f"病历信息",
        f"  病历号: {report.record_id}",
        f"  科室: {report.department}",
        f"  医生: {report.doctor}",
        f"",
        f"综合评估",
        f"  债务评分: {report.debt_score:.2f}/100 ({report.debt_level}风险)",
        f"  模板覆盖率(TCR): {report.tcr:.2f}%",
        f"  时间异常得分: {report.temporal_score:.2f}/100",
        f"  完整性倒挂得分: {report.completeness_inversion_score:.2f}/100",
        f"",
        f"主要问题",
    ]

    for issue in report.main_issues:
        lines.append(f"  - {issue}")

    lines.extend([
        f"",
        f"改进建议",
    ])

    for rec in report.recommendations:
        lines.append(f"  - {rec}")

    lines.extend([
        f"",
        f"报告生成时间: {report.generated_at}",
        "=" * 60,
    ])

    return "\n".join(lines)


def generate_corpus_summary_report(corpus_result: Dict[str, Any]) -> str:
    """
    生成语料库汇总文本报告

    Args:
        corpus_result: 语料库分析结果

    Returns:
        格式化的文本报告
    """
    global_stats = corpus_result.get("global_stats", {})
    debt_distribution = corpus_result.get("debt_distribution", {})
    dept_ranking = corpus_result.get("dept_ranking", [])
    doctor_ranking = corpus_result.get("doctor_ranking", [])

    lines = [
        "=" * 60,
        "病历模板债务分析汇总报告",
        "=" * 60,
        f"",
        f"总体统计",
        f"  病历总数: {global_stats.get('total_records', 0)}",
        f"  平均债务评分: {global_stats.get('avg_debt_score', 0):.2f}/100",
        f"  最高债务评分: {global_stats.get('max_debt_score', 0):.2f}/100",
        f"  最低债务评分: {global_stats.get('min_debt_score', 0):.2f}/100",
        f"",
        f"各维度均值",
        f"  平均模板覆盖率(TCR): {global_stats.get('avg_tcr', 0):.2f}%",
        f"  平均时间异常得分: {global_stats.get('avg_temporal_score', 0):.2f}/100",
        f"  平均完整性倒挂得分: {global_stats.get('avg_completeness_inversion', 0):.2f}/100",
        f"",
        f"债务分布",
        f"  高风险 (>=60): {debt_distribution.get('高风险 (>=60)', 0)} 份",
        f"  中风险 (40-60): {debt_distribution.get('中风险 (40-60)', 0)} 份",
        f"  低风险 (20-40): {debt_distribution.get('低风险 (20-40)', 0)} 份",
        f"  正常 (<20): {debt_distribution.get('正常 (<20)', 0)} 份",
    ]

    # 科室排行榜
    if dept_ranking:
        lines.extend([
            f"",
            f"科室债务排行榜（TOP 5）",
            f"  {'排名':<4} {'科室':<12} {'均分':<8} {'记录数':<8} {'TCR均值':<8} {'时间异常':<8}",
            f"  {'-'*48}"
        ])
        for dept in dept_ranking[:5]:
            lines.append(
                f"  {dept.get('rank', '-'):<4} "
                f"{dept.get('department', '未知'):<12} "
                f"{dept.get('avg_debt_score', 0):.2f}    "
                f"{dept.get('record_count', 0):<8} "
                f"{dept.get('avg_tcr', 0):.2f}%   "
                f"{dept.get('avg_temporal_score', 0):.2f}"
            )

    # 医生排行榜
    if doctor_ranking:
        lines.extend([
            f"",
            f"医生债务排行榜（TOP 5）",
            f"  {'排名':<4} {'医生':<8} {'科室':<12} {'均分':<8} {'记录数':<8}",
            f"  {'-'*44}"
        ])
        for doctor in doctor_ranking[:5]:
            lines.append(
                f"  {doctor.get('rank', '-'):<4} "
                f"{doctor.get('doctor', '未知'):<8} "
                f"{doctor.get('department', '未知'):<12} "
                f"{doctor.get('avg_debt_score', 0):.2f}    "
                f"{doctor.get('record_count', 0):<8}"
            )

    lines.append("=" * 60)

    return "\n".join(lines)


def generate_json_report(score_result: Dict[str, Any]) -> str:
    """
    生成结构化 JSON 报告

    Args:
        score_result: 评分结果

    Returns:
        JSON 格式的报告字符串
    """
    report = DebtReport.from_score_result(score_result)
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)


def generate_corpus_json_report(corpus_result: Dict[str, Any]) -> str:
    """
    生成语料库汇总 JSON 报告

    Args:
        corpus_result: 语料库分析结果

    Returns:
        JSON 格式的报告字符串
    """
    # 深拷贝以避免修改原始数据
    import copy
    result = copy.deepcopy(corpus_result)

    # 简化记录列表（只保留摘要信息）
    if "all_records" in result:
        simplified_records = []
        for record in result["all_records"]:
            simplified_records.append({
                "record_id": record.get("record_id", ""),
                "department": record.get("department", ""),
                "doctor": record.get("doctor", ""),
                "debt_score": record.get("debt_score", 0),
                "debt_level": "高" if record.get("debt_score", 0) >= 60 else
                             "中" if record.get("debt_score", 0) >= 40 else
                             "低" if record.get("debt_score", 0) >= 20 else "正常",
                "dimensions": record.get("dimensions", {})
            })
        result["all_records"] = simplified_records

    # 简化排行榜中的完整记录
    if "dept_ranking" in result:
        for dept in result["dept_ranking"]:
            if "records" in dept:
                dept["record_count"] = len(dept["records"])
                dept["records"] = [
                    {"record_id": r.get("record_id", ""), "debt_score": r.get("debt_score", 0)}
                    for r in dept["records"]
                ]

    if "doctor_ranking" in result:
        for doctor in result["doctor_ranking"]:
            if "records" in doctor:
                doctor["record_count"] = len(doctor["records"])
                doctor["records"] = [
                    {"record_id": r.get("record_id", ""), "debt_score": r.get("debt_score", 0)}
                    for r in doctor["records"]
                ]

    return json.dumps(result, ensure_ascii=False, indent=2)


def generate_comparison_chart(
    high_debt_record: Dict[str, Any],
    low_debt_record: Dict[str, Any],
    output_path: str
) -> bool:
    """
    生成模板债务对比柱状图（高债务 vs 低债务病历）

    Args:
        high_debt_record: 高债务病历评分结果
        low_debt_record: 低债务病历评分结果
        output_path: 输出图片路径

    Returns:
        是否生成成功
    """
    try:
        fig, ax = plt.subplots(figsize=(10, 6))

        # 提取数据
        high_dims = high_debt_record.get("dimensions", {})
        low_dims = low_debt_record.get("dimensions", {})

        categories = ['TCR\n(模板覆盖率)', '时间异常', '完整性倒挂']
        high_values = [
            high_dims.get("tcr", 0),
            high_dims.get("temporal", 0),
            high_dims.get("completeness_inversion", 0)
        ]
        low_values = [
            low_dims.get("tcr", 0),
            low_dims.get("temporal", 0),
            low_dims.get("completeness_inversion", 0)
        ]

        x = np.arange(len(categories))
        width = 0.35

        bars1 = ax.bar(x - width/2, high_values, width, label=f'高债务 ({high_debt_record.get("debt_score", 0):.1f})', color='#e74c3c')
        bars2 = ax.bar(x + width/2, low_values, width, label=f'低债务 ({low_debt_record.get("debt_score", 0):.1f})', color='#27ae60')

        ax.set_xlabel('评估维度', fontsize=12)
        ax.set_ylabel('得分', fontsize=12)
        ax.set_title('模板债务对比分析', fontsize=14, fontweight='bold')
        ax.set_xticks(x)
        ax.set_xticklabels(categories)
        ax.legend()
        ax.set_ylim(0, 100)

        # 添加数值标签
        for bar in bars1:
            height = bar.get_height()
            ax.annotate(f'{height:.1f}',
                       xy=(bar.get_x() + bar.get_width() / 2, height),
                       xytext=(0, 3),
                       textcoords="offset points",
                       ha='center', va='bottom', fontsize=9)

        for bar in bars2:
            height = bar.get_height()
            ax.annotate(f'{height:.1f}',
                       xy=(bar.get_x() + bar.get_width() / 2, height),
                       xytext=(0, 3),
                       textcoords="offset points",
                       ha='center', va='bottom', fontsize=9)

        plt.tight_layout()

        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()

        return True

    except Exception as e:
        print(f"生成对比图表失败: {e}")
        return False


def generate_dept_ranking_chart(
    ranking_data: List[Dict[str, Any]],
    output_path: str,
    top_n: int = 10
) -> bool:
    """
    生成科室债务排行榜柱状图

    Args:
        ranking_data: 科室排行榜数据
        output_path: 输出图片路径
        top_n: 显示前 N 名

    Returns:
        是否生成成功
    """
    try:
        fig, ax = plt.subplots(figsize=(12, 6))

        # 取前 N 名
        top_depts = ranking_data[:top_n]

        departments = [d.get("department", "未知")[:8] for d in top_depts]  # 限制长度
        scores = [d.get("avg_debt_score", 0) for d in top_depts]

        # 根据评分设置颜色
        colors = []
        for score in scores:
            if score >= 60:
                colors.append('#e74c3c')  # 高风险-红
            elif score >= 40:
                colors.append('#f39c12')  # 中风险-橙
            elif score >= 20:
                colors.append('#3498db')  # 低风险-蓝
            else:
                colors.append('#27ae60')  # 正常-绿

        bars = ax.barh(range(len(departments)), scores, color=colors)

        ax.set_yticks(range(len(departments)))
        ax.set_yticklabels(departments)
        ax.set_xlabel('平均债务评分', fontsize=12)
        ax.set_title('科室模板债务排行榜', fontsize=14, fontweight='bold')
        ax.set_xlim(0, 100)

        # 添加数值标签和排名
        for i, (bar, score) in enumerate(zip(bars, scores)):
            rank = top_depts[i].get("rank", i + 1)
            ax.text(score + 1, i, f'#{rank} {score:.1f}', va='center', fontsize=9)

        # 添加图例
        from matplotlib.patches import Patch
        legend_elements = [
            Patch(facecolor='#e74c3c', label='高风险 (>=60)'),
            Patch(facecolor='#f39c12', label='中风险 (40-60)'),
            Patch(facecolor='#3498db', label='低风险 (20-40)'),
            Patch(facecolor='#27ae60', label='正常 (<20)')
        ]
        ax.legend(handles=legend_elements, loc='lower right')

        plt.tight_layout()

        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()

        return True

    except Exception as e:
        print(f"生成科室排行图表失败: {e}")
        return False


def generate_temporal_heatmap(
    temporal_data: Dict[str, List[Dict[str, Any]]],
    output_path: str,
    title: str = "时间分布热力图"
) -> bool:
    """
    生成时间分布热力图

    Args:
        temporal_data: 时间分布数据，格式为 {科室: [记录列表]}
        output_path: 输出图片路径
        title: 图表标题

    Returns:
        是否生成成功
    """
    try:
        # 准备数据矩阵
        departments = sorted(temporal_data.keys())

        if not departments:
            return False

        # 构建数据矩阵（每份病历的时间异常得分）
        data_matrix = []
        max_records = 0

        for dept in departments:
            records = temporal_data[dept]
            dept_scores = []
            for record in records:
                # 尝试从不同位置获取时间异常得分
                temporal_details = record.get("temporal_details", {})
                score = temporal_details.get("anomaly_score", record.get("dimensions", {}).get("temporal", 0))
                dept_scores.append(score)
            data_matrix.append(dept_scores)
            max_records = max(max_records, len(dept_scores))

        # 填充矩阵（不足的用 None 填充）
        for i, row in enumerate(data_matrix):
            if len(row) < max_records:
                row.extend([None] * (max_records - len(row)))

        # 转换为 numpy 数组
        data_array = np.array(data_matrix, dtype=float)

        # 绘制热力图
        fig, ax = plt.subplots(figsize=(max(8, max_records * 0.8), max(6, len(departments) * 0.6)))

        # 使用 imshow 绘制热力图
        # 将 None 替换为 nan 以便正确处理
        data_array = np.where(data_array == 0, np.nan, data_array)

        im = ax.imshow(data_array, cmap='RdYlGn_r', aspect='auto', vmin=0, vmax=100)

        # 设置坐标轴
        ax.set_yticks(range(len(departments)))
        ax.set_yticklabels(departments)
        ax.set_xlabel('病历序号（按时间排列）', fontsize=12)
        ax.set_ylabel('科室', fontsize=12)
        ax.set_title(title, fontsize=14, fontweight='bold')

        # 添加颜色条
        cbar = plt.colorbar(im, ax=ax)
        cbar.set_label('时间异常得分', fontsize=10)

        # 在每个单元格中添加数值
        for i in range(len(departments)):
            for j in range(len(data_matrix[i])):
                if not np.isnan(data_matrix[i][j]):
                    ax.text(j, i, f'{data_matrix[i][j]:.0f}',
                           ha='center', va='center', fontsize=8,
                           color='white' if data_matrix[i][j] > 50 else 'black')

        plt.tight_layout()

        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()

        return True

    except Exception as e:
        print(f"生成时间热力图失败: {e}")
        return False


def generate_distribution_chart(
    debt_scores: List[float],
    output_path: str,
    title: str = "债务评分分布"
) -> bool:
    """
    生成债务评分分布直方图

    Args:
        debt_scores: 债务评分列表
        output_path: 输出图片路径
        title: 图表标题

    Returns:
        是否生成成功
    """
    try:
        fig, ax = plt.subplots(figsize=(10, 6))

        # 绘制直方图
        n, bins, patches = ax.hist(debt_scores, bins=10, edgecolor='white', alpha=0.7)

        # 根据评分范围设置颜色
        for i, patch in enumerate(patches):
            bin_center = (bins[i] + bins[i+1]) / 2
            if bin_center >= 60:
                patch.set_facecolor('#e74c3c')
            elif bin_center >= 40:
                patch.set_facecolor('#f39c12')
            elif bin_center >= 20:
                patch.set_facecolor('#3498db')
            else:
                patch.set_facecolor('#27ae60')

        ax.set_xlabel('债务评分', fontsize=12)
        ax.set_ylabel('病历数量', fontsize=12)
        ax.set_title(title, fontsize=14, fontweight='bold')
        ax.set_xlim(0, 100)

        # 添加均值线
        mean_score = sum(debt_scores) / len(debt_scores) if debt_scores else 0
        ax.axvline(mean_score, color='#2c3e50', linestyle='--', linewidth=2, label=f'均值: {mean_score:.1f}')
        ax.legend()

        plt.tight_layout()

        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()

        return True

    except Exception as e:
        print(f"生成分布图表失败: {e}")
        return False


def generate_trend_chart(
    trend_data: List[Dict[str, Any]],
    output_path: str,
    title: str = "债务趋势分析"
) -> bool:
    """
    生成债务趋势折线图

    Args:
        trend_data: 趋势数据列表
        output_path: 输出图片路径
        title: 图表标题

    Returns:
        是否生成成功
    """
    try:
        fig, ax = plt.subplots(figsize=(10, 6))

        periods = [d.get("period", f"P{i+1}") for i, d in enumerate(trend_data)]
        scores = [d.get("avg_debt_score", 0) for d in trend_data]
        tcr_values = [d.get("avg_tcr", 0) for d in trend_data]

        x = range(len(periods))

        # 绘制双轴折线图
        color1 = '#3498db'
        ax.set_xlabel('时期', fontsize=12)
        ax.set_ylabel('平均债务评分', color=color1, fontsize=12)
        line1 = ax.plot(x, scores, color=color1, marker='o', linewidth=2, label='平均债务评分')
        ax.tick_params(axis='y', labelcolor=color1)
        ax.set_ylim(0, 100)

        # 创建第二个 Y 轴
        ax2 = ax.twinx()
        color2 = '#e74c3c'
        ax2.set_ylabel('平均TCR (%)', color=color2, fontsize=12)
        line2 = ax2.plot(x, tcr_values, color=color2, marker='s', linewidth=2, linestyle='--', label='平均TCR')
        ax2.tick_params(axis='y', labelcolor=color2)
        ax2.set_ylim(0, 100)

        ax.set_xticks(x)
        ax.set_xticklabels(periods, rotation=45 if len(periods) > 5 else 0)

        # 合并图例
        lines1, labels1 = ax.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax.legend(lines1 + lines2, labels1 + labels2, loc='upper right')

        ax.set_title(title, fontsize=14, fontweight='bold')

        plt.tight_layout()

        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)
        plt.savefig(output_path, dpi=150, bbox_inches='tight')
        plt.close()

        return True

    except Exception as e:
        print(f"生成趋势图表失败: {e}")
        return False


class ReportGenerator:
    """
    报告生成器类
    封装完整的报告生成流程
    """

    def __init__(self, output_dir: str = "output"):
        """
        初始化报告生成器

        Args:
            output_dir: 输出目录
        """
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def generate_single_report(
        self,
        score_result: Dict[str, Any],
        format: str = "text"
    ) -> str:
        """
        生成单份病历报告

        Args:
            score_result: 评分结果
            format: 报告格式（text/json）

        Returns:
            报告内容或文件路径
        """
        if format == "json":
            return generate_json_report(score_result)
        else:
            return generate_summary_report(score_result)

    def generate_corpus_reports(
        self,
        corpus_result: Dict[str, Any],
        formats: List[str] = None
    ) -> Dict[str, str]:
        """
        生成语料库汇总报告

        Args:
            corpus_result: 语料库分析结果
            formats: 报告格式列表（text/json）

        Returns:
            格式到文件路径的映射
        """
        formats = formats or ["text", "json"]
        output_files = {}

        if "text" in formats:
            text_report = generate_corpus_summary_report(corpus_result)
            text_path = os.path.join(self.output_dir, "corpus_report.txt")
            with open(text_path, 'w', encoding='utf-8') as f:
                f.write(text_report)
            output_files["text"] = text_path

        if "json" in formats:
            json_report = generate_corpus_json_report(corpus_result)
            json_path = os.path.join(self.output_dir, "corpus_report.json")
            with open(json_path, 'w', encoding='utf-8') as f:
                f.write(json_report)
            output_files["json"] = json_path

        return output_files

    def generate_comparison_charts(
        self,
        high_debt_record: Dict[str, Any],
        low_debt_record: Dict[str, Any]
    ) -> str:
        """
        生成对比图表

        Args:
            high_debt_record: 高债务病历
            low_debt_record: 低债务病历

        Returns:
            图表文件路径
        """
        output_path = os.path.join(self.output_dir, "comparison_chart.png")
        if generate_comparison_chart(high_debt_record, low_debt_record, output_path):
            return output_path
        return ""

    def generate_dept_ranking_charts(
        self,
        ranking_data: List[Dict[str, Any]]
    ) -> str:
        """
        生成科室排行榜图表

        Args:
            ranking_data: 科室排行榜数据

        Returns:
            图表文件路径
        """
        output_path = os.path.join(self.output_dir, "dept_ranking_chart.png")
        if generate_dept_ranking_chart(ranking_data, output_path):
            return output_path
        return ""

    def generate_temporal_heatmaps(
        self,
        temporal_data: Dict[str, List[Dict[str, Any]]]
    ) -> str:
        """
        生成时间分布热力图

        Args:
            temporal_data: 时间分布数据

        Returns:
            图表文件路径
        """
        output_path = os.path.join(self.output_dir, "temporal_heatmap.png")
        if generate_temporal_heatmap(temporal_data, output_path):
            return output_path
        return ""

    def generate_all_charts(
        self,
        corpus_result: Dict[str, Any]
    ) -> Dict[str, str]:
        """
        生成所有图表

        Args:
            corpus_result: 语料库分析结果

        Returns:
            图表类型到文件路径的映射
        """
        output_files = {}

        # 对比图表
        top_debt = corpus_result.get("top_debt_records", [])
        low_debt = corpus_result.get("low_debt_records", [])
        if len(top_debt) > 0 and len(low_debt) > 0:
            path = self.generate_comparison_charts(top_debt[0], low_debt[0])
            if path:
                output_files["comparison"] = path

        # 科室排行榜图表
        dept_ranking = corpus_result.get("dept_ranking", [])
        if dept_ranking:
            path = self.generate_dept_ranking_charts(dept_ranking)
            if path:
                output_files["dept_ranking"] = path

        # 债务分布图
        all_records = corpus_result.get("all_records", [])
        if all_records:
            scores = [r.get("debt_score", 0) for r in all_records]
            dist_path = os.path.join(self.output_dir, "debt_distribution.png")
            if generate_distribution_chart(scores, dist_path):
                output_files["distribution"] = dist_path

        return output_files
