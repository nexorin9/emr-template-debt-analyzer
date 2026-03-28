"""
CLI 主入口
使用 Click 框架实现命令行接口
支持 analyze、report、counterfactual 三个子命令
"""

import os
import sys
import json
import click
from pathlib import Path
from typing import Optional, List, Dict, Any

# 导入项目模块
from .data_loader import load_emr_files, filter_by_dept, filter_by_doctor, get_all_departments, get_all_doctors
from .debt_scorer import TemplateDebtScore, rank_by_debt, generate_dept_ranking, generate_doctor_ranking, analyze_corpus_debt
from .report_generator import (
    ReportGenerator,
    generate_summary_report,
    generate_corpus_summary_report,
    generate_json_report,
    generate_corpus_json_report,
    generate_comparison_chart,
    generate_dept_ranking_chart,
    generate_temporal_heatmap,
    generate_distribution_chart,
    generate_trend_chart
)
from .counterfactual_generator import CounterfactualGenerator
from .batch_report import (
    generate_csv_ranking,
    generate_markdown_summary,
    generate_all_dept_reports,
    group_records_by_department
)
from .logger import setup_logging, set_log_level, get_cli_logger, LOG_LEVELS

try:
    from tqdm import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False

# 初始化日志
logger = get_cli_logger()


@click.group()
@click.version_option(version="0.1.0")
@click.option(
    "--log-level",
    "-l",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], case_sensitive=False),
    default="INFO",
    help="日志级别"
)
@click.pass_context
def cli(ctx, log_level):
    """
    病历模板债务量化器（EMR Template Debt Analyzer）

    量化电子病历中预填充模板内容对真实临床信息的「稀释效应」，
    支持 CLI 批量分析和 Web API 服务。
    """
    # 设置日志级别
    setup_logging(level=log_level)
    # 将日志级别传递给子命令上下文
    ctx.ensure_object(dict)
    ctx.obj["log_level"] = log_level
    logger.info(f"CLI 启动，日志级别: {log_level}")



@cli.command()
@click.option(
    "--data-dir",
    "-d",
    type=click.Path(exists=True),
    default="data",
    help="病历数据目录路径"
)
@click.option(
    "--dept",
    "-D",
    help="按科室过滤（支持模糊匹配）"
)
@click.option(
    "--doctor",
    "-F",
    help="按医生过滤（支持模糊匹配）"
)
@click.option(
    "--output-dir",
    "-o",
    type=click.Path(),
    default="output",
    help="输出目录路径"
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json", "both"]),
    default="both",
    help="输出格式"
)
@click.option(
    "--parallel/--no-parallel",
    default=True,
    help="是否使用多进程并行（默认启用）"
)
@click.option(
    "--workers",
    "-w",
    type=int,
    default=None,
    help="最大并行进程数（默认使用 CPU 核心数）"
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="详细输出模式"
)
@click.option(
    "--batch-reports/--no-batch-reports",
    default=False,
    help="生成批量科室报告（每个科室独立报告）"
)
@click.option(
    "--csv-ranking/--no-csv-ranking",
    default=False,
    help="导出 CSV 格式排行榜"
)
def analyze(
    data_dir: str,
    dept: Optional[str],
    doctor: Optional[str],
    output_dir: str,
    format: str,
    parallel: bool,
    workers: Optional[int],
    verbose: bool,
    batch_reports: bool,
    csv_ranking: bool
):
    """
    分析病历目录，生成模板债务评分报告。

    示例：

        python -m src.cli analyze --data-dir data/ --output-dir output/

        python -m src.cli analyze -d data/ -D 消化内科 -o output/ -f json
    """
    logger.info(f"开始分析病历，数据目录: {data_dir}")

    if verbose:
        click.echo(f"[*] 开始分析病历...")
        click.echo(f"    数据目录: {data_dir}")
        click.echo(f"    输出目录: {output_dir}")
        if dept:
            click.echo(f"    科室过滤: {dept}")
        if doctor:
            click.echo(f"    医生过滤: {doctor}")

    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)

    try:
        # 加载数据
        logger.debug("加载病历数据...")
        if verbose:
            click.echo("[*] 加载病历数据...")
        df = load_emr_files(data_dir)
        logger.info(f"成功加载 {len(df)} 份病历")

        if verbose:
            click.echo(f"    共加载 {len(df)} 份病历")

        # 应用过滤器
        if dept:
            df = filter_by_dept(df, dept)
            logger.debug(f"科室过滤后剩余 {len(df)} 份病历")
            if verbose:
                click.echo(f"[*] 科室过滤后剩余 {len(df)} 份病历")

        if doctor:
            df = filter_by_doctor(df, doctor)
            logger.debug(f"医生过滤后剩余 {len(df)} 份病历")
            if verbose:
                click.echo(f"[*] 医生过滤后剩余 {len(df)} 份病历")

        if len(df) == 0:
            logger.warning("没有找到匹配的病历")
            click.echo("[!] 没有找到匹配的病历", err=True)
            sys.exit(1)

        # 定义进度回调函数
        def progress_callback(current, total):
            if TQDM_AVAILABLE and not verbose:
                # tqdm 进度条会在 verbose 模式下显示详细输出
                pass

        # 执行分析
        logger.debug("执行模板债务分析...")
        if verbose:
            click.echo(f"[*] 执行模板债务分析... (并行: {parallel}, 工作进程: {workers or '自动'})")

        # 创建进度条
        pbar = None
        if TQDM_AVAILABLE:
            pbar = tqdm(total=len(df), desc="分析进度", unit="病历", disable=not verbose)

        def pbar_callback(current, total):
            if pbar:
                pbar.update(1)

        corpus_result = analyze_corpus_debt(
            df,
            parallel=parallel,
            max_workers=workers,
            progress_callback=pbar_callback
        )

        if pbar:
            pbar.close()

        logger.info("病历分析完成")

        # 生成报告
        logger.debug("生成报告...")
        if verbose:
            click.echo("[*] 生成报告...")

        report_gen = ReportGenerator(output_dir=output_dir)
        output_files = {}

        if format in ["text", "both"]:
            # 生成文本报告
            text_report = generate_corpus_summary_report(corpus_result)
            text_path = os.path.join(output_dir, "corpus_report.txt")
            with open(text_path, "w", encoding="utf-8") as f:
                f.write(text_report)
            output_files["text"] = text_path
            click.echo(f"[+] 文本报告: {text_path}")

        if format in ["json", "both"]:
            # 生成 JSON 报告
            json_report = generate_corpus_json_report(corpus_result)
            json_path = os.path.join(output_dir, "corpus_report.json")
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(json_report)
            output_files["json"] = json_path
            click.echo(f"[+] JSON报告: {json_path}")

        # 生成图表
        logger.debug("生成可视化图表...")
        if verbose:
            click.echo("[*] 生成可视化图表...")

        # 科室债务排行榜图表
        dept_ranking = corpus_result.get("dept_ranking", [])
        if dept_ranking:
            dept_chart_path = os.path.join(output_dir, "dept_ranking.png")
            generate_dept_ranking_chart(dept_ranking, dept_chart_path)
            click.echo(f"[+] 科室排行榜图表: {dept_chart_path}")

        # 债务分布图
        all_records = corpus_result.get("all_records", [])
        if all_records:
            scores = [r.get("debt_score", 0) for r in all_records]
            dist_path = os.path.join(output_dir, "debt_distribution.png")
            generate_distribution_chart(scores, dist_path)
            click.echo(f"[+] 债务分布图表: {dist_path}")

        # 对比图表
        top_debt = corpus_result.get("top_debt_records", [])
        low_debt = corpus_result.get("low_debt_records", [])
        if len(top_debt) > 0 and len(low_debt) > 0:
            compare_path = os.path.join(output_dir, "comparison.png")
            generate_comparison_chart(top_debt[0], low_debt[0], compare_path)
            click.echo(f"[+] 高低债务对比图表: {compare_path}")

        # 生成批量科室报告
        if batch_reports:
            logger.debug("生成批量科室报告...")
            if verbose:
                click.echo("[*] 生成批量科室报告...")

            # 按科室分组
            dept_records = group_records_by_department(all_records)

            # 生成科室报告
            dept_report_dir = os.path.join(output_dir, "dept_reports")
            dept_output_files = generate_all_dept_reports(dept_records, dept_report_dir, formats=["text", "markdown", "json"])

            for dept_name, files in dept_output_files.items():
                logger.debug(f"科室 {dept_name} 报告已生成: {len(files)} 个文件")
            click.echo(f"[+] 批量科室报告已生成到: {dept_report_dir}/")

        # 导出 CSV 排行榜
        if csv_ranking:
            logger.debug("导出 CSV 排行榜...")
            if verbose:
                click.echo("[*] 导出 CSV 排行榜...")

            # 科室排行榜 CSV
            if dept_ranking:
                dept_csv_path = os.path.join(output_dir, "dept_ranking.csv")
                if generate_csv_ranking(dept_ranking, dept_csv_path, ranking_type="dept"):
                    click.echo(f"[+] 科室排行榜 CSV: {dept_csv_path}")

            # 医生排行榜 CSV
            doctor_ranking = corpus_result.get("doctor_ranking", [])
            if doctor_ranking:
                doctor_csv_path = os.path.join(output_dir, "doctor_ranking.csv")
                if generate_csv_ranking(doctor_ranking, doctor_csv_path, ranking_type="doctor"):
                    click.echo(f"[+] 医生排行榜 CSV: {doctor_csv_path}")

            # 全院记录排行榜 CSV
            if all_records:
                records_csv_path = os.path.join(output_dir, "records_ranking.csv")
                if generate_csv_ranking(all_records, records_csv_path, ranking_type="records"):
                    click.echo(f"[+] 病历排行榜 CSV: {records_csv_path}")

            # Markdown 汇总报告
            md_summary_path = os.path.join(output_dir, "summary_report.md")
            if generate_markdown_summary(corpus_result, md_summary_path):
                click.echo(f"[+] Markdown 汇总报告: {md_summary_path}")

        # 打印摘要
        global_stats = corpus_result.get("global_stats", {})
        click.echo("\n" + "=" * 50)
        click.echo("分析完成 - 摘要")
        click.echo("=" * 50)
        click.echo(f"  病历总数: {global_stats.get('total_records', 0)}")
        click.echo(f"  平均债务评分: {global_stats.get('avg_debt_score', 0):.2f}/100")
        click.echo(f"  最高债务评分: {global_stats.get('max_debt_score', 0):.2f}/100")
        click.echo(f"  债务分布: {corpus_result.get('debt_distribution', {})}")

        if dept_ranking:
            click.echo(f"\n科室债务排行榜 (TOP 3):")
            for i, dept in enumerate(dept_ranking[:3], 1):
                click.echo(f"  {i}. {dept['department']}: {dept['avg_debt_score']:.2f}")

        click.echo("=" * 50)
        logger.info("分析任务完成")

    except FileNotFoundError as e:
        logger.error(f"文件未找到: {e}")
        click.echo(f"[!] 错误: {e}", err=True)
        sys.exit(1)
    except PermissionError as e:
        logger.error(f"权限不足: {e}")
        click.echo(f"[!] 权限不足: {e}", err=True)
        sys.exit(1)
    except OSError as e:
        logger.error(f"系统错误: {e}")
        click.echo(f"[!] 系统错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.exception(f"分析失败: {e}")
        click.echo(f"[!] 分析失败: {e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command()
@click.option(
    "--input",
    "-i",
    "input_path",
    type=click.Path(exists=True),
    required=True,
    help="输入文件路径（JSON 分析结果或病历文件）"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="输出文件路径（不指定则输出到 stdout）"
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["text", "json", "markdown"]),
    default="text",
    help="输出格式"
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="详细输出模式"
)
def report(
    input_path: str,
    output: Optional[str],
    format: str,
    verbose: bool
):
    """
    从分析结果生成格式化报告。

    示例：

        python -m src.cli report -i output/corpus_report.json -f text -o output/report.txt

        python -m src.cli report -i output/corpus_report.json -f markdown -o output/report.md
    """
    logger.info(f"开始生成报告，输入文件: {input_path}")
    try:
        # 读取输入文件
        with open(input_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        logger.debug(f"成功读取输入文件: {input_path}")

        # 判断是单份病历报告还是语料库报告
        is_corpus = "global_stats" in data or "dept_ranking" in data

        if is_corpus:
            # 语料库汇总报告
            if format == "json":
                report_content = generate_corpus_json_report(data)
            elif format == "markdown":
                report_content = _generate_markdown_corpus_report(data)
            else:
                report_content = generate_corpus_summary_report(data)
        else:
            # 单份病历报告
            if format == "json":
                report_content = generate_json_report(data)
            elif format == "markdown":
                report_content = _generate_markdown_single_report(data)
            else:
                report_content = generate_summary_report(data)

        # 输出
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(report_content)
            logger.info(f"报告已保存: {output}")
            click.echo(f"[+] 报告已保存: {output}")
        else:
            click.echo(report_content)
        logger.info("报告生成完成")

    except json.JSONDecodeError as e:
        logger.error(f"JSON 解析失败: {e}")
        click.echo(f"[!] JSON 解析失败: {e}", err=True)
        sys.exit(1)
    except PermissionError as e:
        logger.error(f"写入文件权限不足: {e}")
        click.echo(f"[!] 写入文件权限不足: {e}", err=True)
        sys.exit(1)
    except OSError as e:
        logger.error(f"文件系统错误: {e}")
        click.echo(f"[!] 文件系统错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.exception(f"生成报告失败: {e}")
        click.echo(f"[!] 生成报告失败: {e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command()
@click.option(
    "--input",
    "-i",
    "input_path",
    type=click.Path(exists=True),
    required=True,
    help="输入病历文件路径（JSON 格式）"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="输出文件路径（不指定则输出到 stdout）"
)
@click.option(
    "--api-key",
    "-k",
    help="LLM API 密钥（不指定则使用环境变量）"
)
@click.option(
    "--model",
    "-m",
    default="gpt-4o-mini",
    help="LLM 模型名称"
)
@click.option(
    "--api-type",
    "-t",
    type=click.Choice(["openai", "anthropic"]),
    default="openai",
    help="API 类型"
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="详细输出模式"
)
def counterfactual(
    input_path: str,
    output: Optional[str],
    api_key: Optional[str],
    model: str,
    api_type: str,
    verbose: bool
):
    """
    生成去模板化反事实病历。

    示例：

        python -m src.cli counterfactual -i data/emr_gao_001.json -o output/counterfactual.txt

        python -m src.cli counterfactual -i data/emr_gao_001.json -k YOUR_API_KEY -m gpt-4o
    """
    logger.info(f"开始生成反事实病历，输入文件: {input_path}")
    try:
        if verbose:
            click.echo(f"[*] 读取病历文件: {input_path}")

        # 读取病历
        with open(input_path, "r", encoding="utf-8") as f:
            record = json.load(f)

        record_id = record.get("病历号", record.get("record_id", "未知"))
        logger.debug(f"成功读取病历，病历号: {record_id}")
        if verbose:
            click.echo(f"[*] 病历号: {record_id}")
            click.echo(f"[*] 使用模型: {model} ({api_type})")

        # 检查 API 密钥
        if not api_key:
            if api_type == "openai":
                api_key = os.environ.get("OPENAI_API_KEY")
            else:
                api_key = os.environ.get("ANTHROPIC_API_KEY")

        if not api_key:
            logger.info("未提供 API 密钥，将使用降级策略（基于规则）")
            click.echo("[*] 未提供 API 密钥，使用降级策略（基于规则）")

        # 生成反事实病历
        logger.debug("开始生成去模板化反事实病历...")
        if verbose:
            click.echo("[*] 生成去模板化反事实病历...")

        generator = CounterfactualGenerator(
            api_key=api_key,
            api_type=api_type,
            model=model,
            use_fallback=True
        )

        result = generator.generate_one(record)

        # 输出结果
        if result.success:
            logger.info(f"反事实病历生成成功，使用方法: {result.method}")
            if verbose:
                click.echo(f"[+] 生成成功 (方法: {result.method})")
                if result.detected_template_phrases:
                    click.echo(f"    检测到 {len(result.detected_template_phrases)} 个模板短语")

            output_content = result.counterfactual_text
        else:
            logger.error(f"反事实病历生成失败: {result.error}")
            click.echo(f"[!] 生成失败: {result.error}", err=True)
            output_content = f"生成失败: {result.error}"

        # 保存或输出
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(output_content)
            logger.info(f"反事实病历已保存: {output}")
            click.echo(f"[+] 反事实病历已保存: {output}")
        else:
            click.echo("\n" + output_content)

    except json.JSONDecodeError as e:
        logger.error(f"JSON 解析失败: {e}")
        click.echo(f"[!] JSON 解析失败: {e}", err=True)
        sys.exit(1)
    except PermissionError as e:
        logger.error(f"文件权限不足: {e}")
        click.echo(f"[!] 文件权限不足: {e}", err=True)
        sys.exit(1)
    except OSError as e:
        logger.error(f"文件系统错误: {e}")
        click.echo(f"[!] 文件系统错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.exception(f"生成反事实病历失败: {e}")
        click.echo(f"[!] 生成反事实病历失败: {e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command()
@click.option(
    "--data-dir",
    "-d",
    type=click.Path(exists=True),
    default="data",
    help="病历数据目录"
)
@click.option(
    "--output-dir",
    "-o",
    type=click.Path(),
    default="output",
    help="输出目录"
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["csv", "json", "both"]),
    default="both",
    help="导出格式"
)
def export_ranking(
    data_dir: str,
    output_dir: str,
    format: str
):
    """
    导出科室和医生债务排行榜。

    示例：

        python -m src.cli export-ranking -d data/ -o output/ -f csv
    """
    logger.info(f"开始导出排行榜，数据目录: {data_dir}")
    try:
        os.makedirs(output_dir, exist_ok=True)

        # 加载和分析数据
        df = load_emr_files(data_dir)
        corpus_result = analyze_corpus_debt(df)
        logger.debug("语料库分析完成")

        output_files = []

        if format in ["csv", "both"]:
            # 导出科室排行 CSV
            dept_ranking = corpus_result.get("dept_ranking", [])
            if dept_ranking:
                dept_csv_path = os.path.join(output_dir, "dept_ranking.csv")
                _export_dept_ranking_csv(dept_ranking, dept_csv_path)
                output_files.append(dept_csv_path)

            # 导出医生排行 CSV
            doctor_ranking = corpus_result.get("doctor_ranking", [])
            if doctor_ranking:
                doctor_csv_path = os.path.join(output_dir, "doctor_ranking.csv")
                _export_doctor_ranking_csv(doctor_ranking, doctor_csv_path)
                output_files.append(doctor_csv_path)

        if format in ["json", "both"]:
            # 导出完整 JSON
            json_path = os.path.join(output_dir, "ranking_export.json")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump({
                    "dept_ranking": corpus_result.get("dept_ranking", []),
                    "doctor_ranking": corpus_result.get("doctor_ranking", []),
                    "debt_distribution": corpus_result.get("debt_distribution", {})
                }, f, ensure_ascii=False, indent=2)
            output_files.append(json_path)

        for f in output_files:
            logger.info(f"已导出: {f}")
            click.echo(f"[+] 已导出: {f}")

        logger.info(f"导出完成，共导出 {len(output_files)} 个文件")

    except FileNotFoundError as e:
        logger.error(f"文件未找到: {e}")
        click.echo(f"[!] 文件未找到: {e}", err=True)
        sys.exit(1)
    except PermissionError as e:
        logger.error(f"权限不足: {e}")
        click.echo(f"[!] 权限不足: {e}", err=True)
        sys.exit(1)
    except OSError as e:
        logger.error(f"文件系统错误: {e}")
        click.echo(f"[!] 文件系统错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.exception(f"导出失败: {e}")
        click.echo(f"[!] 导出失败: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option(
    "--data-dir",
    "-d",
    type=click.Path(exists=True),
    default="data",
    help="病历数据目录"
)
@click.option(
    "--output-dir",
    "-o",
    type=click.Path(),
    default="output",
    help="输出目录"
)
def batch_reports(
    data_dir: str,
    output_dir: str
):
    """
    为每个科室生成单独的债务报告。

    示例：

        python -m src.cli batch-reports -d data/ -o output/dept_reports/
    """
    logger.info(f"开始生成批量科室报告，数据目录: {data_dir}")
    try:
        os.makedirs(output_dir, exist_ok=True)

        # 加载数据
        df = load_emr_files(data_dir)
        departments = get_all_departments(df)
        logger.info(f"找到 {len(departments)} 个科室")

        click.echo(f"[*] 找到 {len(departments)} 个科室，开始生成报告...")

        for dept in departments:
            # 按科室过滤
            dept_df = filter_by_dept(df, dept)

            if len(dept_df) == 0:
                logger.warning(f"科室 {dept} 无病历数据，跳过")
                continue

            # 分析
            corpus_result = analyze_corpus_debt(dept_df)

            # 生成报告
            report_gen = ReportGenerator(output_dir=output_dir)
            text_report = generate_corpus_summary_report(corpus_result)

            # 清理科室名称用于文件名
            safe_dept_name = dept.replace("/", "_").replace("\\", "_")

            # 保存
            dept_report_path = os.path.join(output_dir, f"{safe_dept_name}_report.txt")
            with open(dept_report_path, "w", encoding="utf-8") as f:
                f.write(text_report)

            logger.debug(f"科室 {dept} 报告已生成: {dept_report_path}")
            click.echo(f"  [+] {dept}: {dept_report_path}")

        click.echo(f"\n[*] 共生成 {len(departments)} 份科室报告")
        logger.info(f"批量报告生成完成")

    except FileNotFoundError as e:
        logger.error(f"文件未找到: {e}")
        click.echo(f"[!] 文件未找到: {e}", err=True)
        sys.exit(1)
    except PermissionError as e:
        logger.error(f"权限不足: {e}")
        click.echo(f"[!] 权限不足: {e}", err=True)
        sys.exit(1)
    except OSError as e:
        logger.error(f"文件系统错误: {e}")
        click.echo(f"[!] 文件系统错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.exception(f"生成批量报告失败: {e}")
        click.echo(f"[!] 生成批量报告失败: {e}", err=True)
        sys.exit(1)


# 辅助函数


def _generate_markdown_corpus_report(data: Dict[str, Any]) -> str:
    """生成 Markdown 格式的语料库报告"""
    global_stats = data.get("global_stats", {})
    debt_distribution = data.get("debt_distribution", {})
    dept_ranking = data.get("dept_ranking", [])
    doctor_ranking = data.get("doctor_ranking", [])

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
    if dept_ranking:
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
    if doctor_ranking:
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
    return "\n".join(lines)


def _generate_markdown_single_report(data: Dict[str, Any]) -> str:
    """生成 Markdown 格式的单份病历报告"""
    debt_score = data.get("debt_score", 0)
    dimensions = data.get("dimensions", {})

    if debt_score >= 60:
        level = "🔴 高风险"
    elif debt_score >= 40:
        level = "🟡 中风险"
    elif debt_score >= 20:
        level = "🔵 低风险"
    else:
        level = "🟢 正常"

    lines = [
        "# 病历模板债务分析报告",
        "",
        f"**病历号**: {data.get('record_id', '未知')}",
        f"**科室**: {data.get('department', '未知')}",
        f"**医生**: {data.get('doctor', '未知')}",
        "",
        "## 综合评估",
        "",
        f"| 指标 | 数值 |",
        f"|------|------|",
        f"| **债务评分** | {debt_score:.2f}/100 ({level}) |",
        f"| **TCR** | {dimensions.get('tcr', 0):.2f}% |",
        f"| **时间异常** | {dimensions.get('temporal', 0):.2f}/100 |",
        f"| **完整性倒挂** | {dimensions.get('completeness_inversion', 0):.2f}/100 |",
        ""
    ]

    return "\n".join(lines)


def _export_dept_ranking_csv(ranking: List[Dict], output_path: str):
    """导出科室排行榜为 CSV"""
    import csv

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["排名", "科室", "均分", "最高", "最低", "记录数", "TCR均值", "时间异常均值", "完整性倒挂均值"])

        for dept in ranking:
            writer.writerow([
                dept.get("rank", ""),
                dept.get("department", ""),
                dept.get("avg_debt_score", 0),
                dept.get("max_debt_score", 0),
                dept.get("min_debt_score", 0),
                dept.get("record_count", 0),
                dept.get("avg_tcr", 0),
                dept.get("avg_temporal_score", 0),
                dept.get("avg_completeness_inversion", 0)
            ])


def _export_doctor_ranking_csv(ranking: List[Dict], output_path: str):
    """导出医生排行榜为 CSV"""
    import csv

    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["排名", "医生", "科室", "均分", "最高", "最低", "记录数", "TCR均值", "时间异常均值", "完整性倒挂均值"])

        for doctor in ranking:
            writer.writerow([
                doctor.get("rank", ""),
                doctor.get("doctor", ""),
                doctor.get("department", ""),
                doctor.get("avg_debt_score", 0),
                doctor.get("max_debt_score", 0),
                doctor.get("min_debt_score", 0),
                doctor.get("record_count", 0),
                doctor.get("avg_tcr", 0),
                doctor.get("avg_temporal_score", 0),
                doctor.get("avg_completeness_inversion", 0)
            ])


def main():
    """CLI 入口点"""
    cli()


if __name__ == "__main__":
    main()