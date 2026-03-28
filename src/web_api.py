"""
Web API 服务
使用 FastAPI 框架提供病历模板债务分析的 REST API 端点

端点：
- GET /health - 健康检查
- POST /analyze - 单份病历分析
- POST /report - 报告生成
- POST /counterfactual - 反事实病历生成
- GET /dept-ranking - 科室债务排行榜
- GET /corpus-ranking - 语料库完整分析（科室+医生排行榜）
"""

import os
import sys
import traceback
from typing import Optional, List, Dict, Any
from pathlib import Path
from datetime import datetime

# 添加 src 目录到路径以便导入模块
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI, HTTPException, Query, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
import os

from .data_loader import load_emr_files, filter_by_dept
from .debt_scorer import TemplateDebtScore, analyze_corpus_debt, generate_dept_ranking, generate_doctor_ranking
from .report_generator import (
    DebtReport,
    generate_summary_report,
    generate_json_report,
    generate_corpus_summary_report,
    generate_corpus_json_report,
    ReportGenerator
)
from .counterfactual_generator import CounterfactualGenerator, CounterfactualResult
from .cache import AnalysisCache, save_analysis_result, get_analysis_result, list_cached_results, clear_expired_cache, clear_all_cache, get_cache_stats
from .logger import setup_logging, get_api_logger, set_log_level
from .config import get_config
import asyncio
from concurrent.futures import ProcessPoolExecutor

# 初始化日志
logger = get_api_logger()
setup_logging(level="INFO")


class APIError(Exception):
    """API 自定义异常"""
    def __init__(self, message: str, status_code: int = 500, details: Optional[str] = None):
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(self.message)


class GlobalExceptionMiddleware(BaseHTTPMiddleware):
    """全局异常处理中间件"""

    async def dispatch(self, request: Request, call_next):
        """处理所有请求的异常"""
        try:
            response = await call_next(request)
            return response
        except HTTPException:
            # HTTPException 直接重新抛出，由 FastAPI 处理
            raise
        except APIError as e:
            # API 自定义异常
            logger.error(f"API 错误: {e.message}, 详情: {e.details}")
            return JSONResponse(
                status_code=e.status_code,
                content={
                    "error": "APIError",
                    "message": e.message,
                    "details": e.details,
                    "timestamp": datetime.now().isoformat()
                }
            )
        except TimeoutError as e:
            # 超时异常
            logger.error(f"请求超时: {request.url.path}")
            return JSONResponse(
                status_code=504,
                content={
                    "error": "TimeoutError",
                    "message": "请求处理超时",
                    "details": str(e),
                    "timestamp": datetime.now().isoformat()
                }
            )
        except PermissionError as e:
            # 权限异常
            logger.error(f"权限不足: {request.url.path}")
            return JSONResponse(
                status_code=403,
                content={
                    "error": "PermissionError",
                    "message": "权限不足",
                    "details": str(e),
                    "timestamp": datetime.now().isoformat()
                }
            )
        except FileNotFoundError as e:
            # 文件未找到
            logger.error(f"文件未找到: {request.url.path}")
            return JSONResponse(
                status_code=404,
                content={
                    "error": "FileNotFoundError",
                    "message": "请求的资源不存在",
                    "details": str(e),
                    "timestamp": datetime.now().isoformat()
                }
            )
        except Exception as e:
            # 其他未处理异常
            logger.exception(f"未处理的异常: {request.url.path}, 错误: {e}")
            return JSONResponse(
                status_code=500,
                content={
                    "error": "InternalServerError",
                    "message": "服务器内部错误",
                    "details": str(e) if logger.level <= 10 else "请查看服务器日志",
                    "timestamp": datetime.now().isoformat()
                }
            )


# ============== Pydantic 请求/响应模型 ==============

class EMRRecord(BaseModel):
    """单份病历记录模型"""
    record_id: Optional[str] = Field(None, description="病历号")
    department: Optional[str] = Field(None, description="科室")
    doctor: Optional[str] = Field(None, description="医生")
    patient_name: Optional[str] = Field(None, description="患者姓名")
    gender: Optional[str] = Field(None, description="性别")
    age: Optional[int] = Field(None, description="年龄")
    sections: Dict[str, Any] = Field(..., description="病历章节内容")
    admission_time: Optional[str] = Field(None, description="入院时间")
    timestamp: Optional[str] = Field(None, description="时间戳")
    debt_level: Optional[str] = Field(None, description="模板债务等级")
    note: Optional[str] = Field(None, description="备注")


class AnalyzeRequest(BaseModel):
    """病历分析请求"""
    record: EMRRecord = Field(..., description="单份病历记录")
    data_dir: Optional[str] = Field(None, description="可选：附加病历数据目录路径，用于语料库分析")
    parallel: bool = Field(True, description="是否使用并行处理（默认 True）")


class AnalyzeResponse(BaseModel):
    """病历分析响应"""
    record_id: str
    department: str
    doctor: str
    debt_score: float
    debt_level: str
    dimensions: Dict[str, Any]
    main_issues: List[str]
    recommendations: List[str]


class ReportRequest(BaseModel):
    """报告生成请求"""
    analysis_result: Dict[str, Any] = Field(..., description="分析结果")
    format: str = Field("text", description="报告格式：text/json/markdown")


class ReportResponse(BaseModel):
    """报告生成响应"""
    format: str
    content: str
    debt_level: str


class CounterfactualRequest(BaseModel):
    """反事实生成请求"""
    record: EMRRecord = Field(..., description="病历记录")
    api_key: Optional[str] = Field(None, description="LLM API密钥")
    model: Optional[str] = Field("gpt-4o-mini", description="LLM模型")
    api_type: Optional[str] = Field("openai", description="API类型：openai/anthropic")
    use_batch: bool = Field(False, description="是否使用批量优化（默认 False）")


class CounterfactualResponse(BaseModel):
    """反事实生成响应"""
    record_id: str
    counterfactual_text: str
    detected_template_phrases: List[str]
    method: str
    success: bool
    error: Optional[str] = None


class DeptRankingResponse(BaseModel):
    """科室排行榜响应"""
    ranking: List[Dict[str, Any]]
    total_records: int


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str
    version: str
    service: str


# ============== FastAPI 应用 ==============

app = FastAPI(
    title="EMR Template Debt Analyzer API",
    description="病历模板债务量化器 - REST API 服务",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 添加全局异常处理中间件
app.add_middleware(GlobalExceptionMiddleware)

# 添加 CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============== 静态文件和模板配置 ==============

# 获取项目根目录
BASE_DIR = Path(__file__).parent.parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

# 挂载静态文件
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# 配置 Jinja2 模板
templates = Jinja2Templates(directory=str(TEMPLATES_DIR)) if TEMPLATES_DIR.exists() else None


# ============== 全局状态 ==============

# 全局评分引擎缓存
_debt_scorer: Optional[TemplateDebtScore] = None
_corpus_data: Optional[Dict[str, Any]] = None

# 全局缓存管理器
_cache: Optional[AnalysisCache] = None


def get_cache() -> AnalysisCache:
    """获取或初始化全局缓存管理器"""
    global _cache

    if _cache is None:
        config = get_config()
        cache_dir = config.get_cache_dir()
        expire_days = config.get_cache_expire_days()
        _cache = AnalysisCache(cache_dir=cache_dir, expire_days=expire_days)
        logger.info(f"缓存管理器初始化完成: {cache_dir}, 过期天数: {expire_days}")

    return _cache


def get_debt_scorer() -> TemplateDebtScore:
    """获取或初始化全局评分引擎"""
    global _debt_scorer, _corpus_data

    if _debt_scorer is None:
        # 尝试加载 data 目录的病历数据进行初始化
        data_dir = Path(__file__).parent.parent / "data"
        if data_dir.exists():
            try:
                records_df = load_emr_files(str(data_dir))
                if records_df is not None and len(records_df) > 0:
                    _debt_scorer = TemplateDebtScore()
                    _debt_scorer.fit(records_df)
                    _corpus_data = analyze_corpus_debt(records_df)
                    logger.info(f"评分引擎初始化完成，加载 {len(records_df)} 份病历")
            except Exception as e:
                logger.error(f"初始化评分引擎失败: {e}")

    if _debt_scorer is None:
        # 返回一个新的未拟合的引擎
        _debt_scorer = TemplateDebtScore()
        logger.info("使用未拟合的评分引擎")

    return _debt_scorer


def get_corpus_data() -> Optional[Dict[str, Any]]:
    """获取语料库分析数据"""
    global _corpus_data

    if _corpus_data is None:
        # 尝试重新加载
        get_debt_scorer()

    return _corpus_data


# ============== API 端点 ==============

@app.get("/health", response_model=HealthResponse, tags=["系统"])
async def health_check():
    """
    健康检查端点

    返回服务状态和版本信息
    """
    return HealthResponse(
        status="healthy",
        version="0.1.0",
        service="EMR Template Debt Analyzer API"
    )


@app.get("/", tags=["前端"])
async def serve_index(request: Request):
    """
    主页

    返回 Web 界面
    """
    if templates:
        return templates.TemplateResponse("index.html", {"request": request})
    return HTMLResponse("<h1>EMR Template Debt Analyzer</h1><p>请访问 <a href='/docs'>API 文档</a></p>")


@app.get("/result", tags=["前端"])
async def serve_result(request: Request):
    """
    结果页

    返回结果展示页面
    """
    if templates:
        return templates.TemplateResponse("result.html", {"request": request})
    return HTMLResponse("<h1>结果页面</h1>")


@app.post("/analyze", response_model=AnalyzeResponse, tags=["分析"])
async def analyze_emr(request: AnalyzeRequest):
    """
    分析单份病历

    接收单份病历 JSON，返回模板债务分析结果

    - **record**: 病历记录（包含 sections 章节内容）
    - **data_dir**: 可选，附加病历数据目录路径（用于语料库分析）
    - **parallel**: 是否使用并行处理（默认 True）
    """
    logger.info(f"收到分析请求: {request.record.record_id or request.record.department or '未知'}")
    try:
        # 转换请求为字典
        record_dict = request.record.model_dump()

        # 确保 sections 字段存在
        if "sections" not in record_dict or not record_dict["sections"]:
            raise HTTPException(status_code=400, detail="病历记录缺少 sections 章节内容")

        # 使用全局评分引擎或创建新的
        scorer = get_debt_scorer()

        # 如果提供了 data_dir 且全局引擎未拟合，则使用附加数据进行拟合
        if request.data_dir and not scorer.ngram_detector:
            try:
                records_df = load_emr_files(request.data_dir)
                if records_df is not None and len(records_df) > 0:
                    scorer.fit(records_df)
                    logger.info(f"使用附加数据拟合评分引擎: {len(records_df)} 份病历")
            except Exception as e:
                logger.warning(f"加载附加数据失败: {e}")

        # 准备单条记录 DataFrame
        import pandas as pd
        record_df = pd.DataFrame([record_dict])

        # 计算评分（使用并行参数）
        try:
            results = scorer.transform(record_df, parallel=request.parallel)
            if results:
                result = results[0]
            else:
                raise HTTPException(status_code=500, detail="分析失败：未能生成结果")
        except RuntimeError:
            # 引擎未拟合，先拟合再分析
            # 尝试从 data 目录加载数据
            data_dir = Path(__file__).parent.parent / "data"
            if data_dir.exists():
                records_df = load_emr_files(str(data_dir))
                if records_df is not None and len(records_df) > 0:
                    scorer.fit(records_df)
                    results = scorer.transform(record_df, parallel=request.parallel)
                    result = results[0] if results else None
                else:
                    raise HTTPException(status_code=400, detail="分析失败：无可用病历数据")
            else:
                raise HTTPException(status_code=400, detail="分析失败：评分引擎未拟合且无可用数据")

        if result is None:
            raise HTTPException(status_code=500, detail="分析失败：结果为空")

        logger.info(f"分析完成: {result.get('record_id', '未知'), result.get('department', '未知')}, 债务评分: {result.get('debt_score', 0):.2f}")

        # 生成报告信息
        debt_score = result.get("debt_score", 0)
        if debt_score >= 60:
            debt_level = "高"
        elif debt_score >= 40:
            debt_level = "中"
        elif debt_score >= 20:
            debt_level = "低"
        else:
            debt_level = "正常"

        dimensions = result.get("dimensions", {})
        main_issues = []
        if dimensions.get("tcr", 0) >= 50:
            main_issues.append(f"模板覆盖率过高 ({dimensions.get('tcr', 0):.1f}%)")
        if dimensions.get("temporal", 0) >= 50:
            main_issues.append(f"存在时间分布异常 (得分: {dimensions.get('temporal', 0):.1f})")
        if dimensions.get("completeness_inversion", 0) >= 50:
            main_issues.append(f"章节完整性存在倒挂 (得分: {dimensions.get('completeness_inversion', 0):.1f})")
        if not main_issues:
            main_issues.append("未发现明显模板债务问题")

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

        # 构建响应
        response = AnalyzeResponse(
            record_id=result.get("record_id", "未知"),
            department=result.get("department", "未知"),
            doctor=result.get("doctor", "未知"),
            debt_score=debt_score,
            debt_level=debt_level,
            dimensions=dimensions,
            main_issues=main_issues,
            recommendations=recommendations
        )

        # 保存到缓存
        try:
            cache = get_cache()
            result_to_cache = {
                "record_id": result.get("record_id", "未知"),
                "department": result.get("department", "未知"),
                "doctor": result.get("doctor", "未知"),
                "debt_score": debt_score,
                "debt_level": debt_level,
                "dimensions": dimensions,
                "main_issues": main_issues,
                "recommendations": recommendations,
                "timestamp": datetime.now().isoformat()
            }
            result_id = cache.save(result_to_cache)
            logger.debug(f"分析结果已缓存: {result_id}")
        except Exception as cache_error:
            # 缓存失败不影响主流程
            logger.warning(f"缓存分析结果失败: {cache_error}")

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"分析失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")


@app.post("/report", response_model=ReportResponse, tags=["报告"])
async def generate_report(request: ReportRequest):
    """
    生成格式化报告

    接收分析结果，返回指定格式的报告

    - **analysis_result**: 病历分析结果
    - **format**: 报告格式（text/json/markdown）
    """
    try:
        format_type = request.format.lower()
        if format_type not in ["text", "json", "markdown"]:
            raise HTTPException(status_code=400, detail="format 必须为 text/json/markdown 之一")

        if format_type == "json":
            content = generate_json_report(request.analysis_result)
        elif format_type == "markdown":
            # markdown 格式暂用 text 格式
            content = generate_summary_report(request.analysis_result)
        else:
            content = generate_summary_report(request.analysis_result)

        # 获取债务等级
        debt_score = request.analysis_result.get("debt_score", 0)
        if debt_score >= 60:
            debt_level = "高"
        elif debt_score >= 40:
            debt_level = "中"
        elif debt_score >= 20:
            debt_level = "低"
        else:
            debt_level = "正常"

        return ReportResponse(
            format=format_type,
            content=content,
            debt_level=debt_level
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"报告生成失败: {str(e)}")


@app.post("/counterfactual", response_model=CounterfactualResponse, tags=["反事实生成"])
async def generate_counterfactual(request: CounterfactualRequest):
    """
    生成去模板化反事实病历

    调用 LLM API 将模板化病历转换为去模板化版本
    无 API key 时自动降级到基于规则的模板替换方法

    - **record**: 病历记录
    - **api_key**: LLM API 密钥（可选）
    - **model**: LLM 模型（默认 gpt-4o-mini）
    - **api_type**: API 类型（openai/anthropic）
    - **use_batch**: 是否使用批量优化（默认 False）
    """
    try:
        record_dict = request.record.model_dump()

        if "sections" not in record_dict or not record_dict["sections"]:
            raise HTTPException(status_code=400, detail="病历记录缺少 sections 章节内容")

        # 创建反事实生成器
        generator = CounterfactualGenerator(
            api_key=request.api_key,
            model=request.model,
            api_type=request.api_type
        )

        # 生成反事实病历（使用批量优化或单条生成）
        if request.use_batch:
            # use_batch 主要用于批量场景，单记录时仍调用 generate_one
            result = generator.generate_one(record_dict)
        else:
            result = generator.generate_one(record_dict)

        return CounterfactualResponse(
            record_id=record_dict.get("record_id", record_dict.get("病历号", "未知")),
            counterfactual_text=result.counterfactual_text,
            detected_template_phrases=result.detected_template_phrases,
            method=result.method,
            success=result.success,
            error=result.error
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"反事实生成失败: {str(e)}")


@app.get("/dept-ranking", response_model=DeptRankingResponse, tags=["排行榜"])
async def get_dept_ranking(
    data_dir: Optional[str] = Query(None, description="病历数据目录路径")
):
    """
    获取科室债务排行榜

    返回科室维度的债务评分排名

    - **data_dir**: 可选，病历数据目录路径（默认使用项目 data/ 目录）
    """
    try:
        # 确定数据目录
        if data_dir:
            dir_path = Path(data_dir)
        else:
            dir_path = Path(__file__).parent.parent / "data"

        if not dir_path.exists():
            raise HTTPException(status_code=404, detail=f"数据目录不存在: {dir_path}")

        # 加载数据
        records_df = load_emr_files(str(dir_path))
        if records_df is None or len(records_df) == 0:
            raise HTTPException(status_code=404, detail="未找到病历数据")

        # 分析语料库
        corpus_result = analyze_corpus_debt(records_df)
        dept_ranking = corpus_result.get("dept_ranking", [])

        # 简化返回数据（不包含完整记录列表）
        simplified_ranking = []
        for dept in dept_ranking:
            simplified_ranking.append({
                "rank": dept.get("rank", 0),
                "department": dept.get("department", "未知"),
                "record_count": dept.get("record_count", 0),
                "avg_debt_score": dept.get("avg_debt_score", 0),
                "max_debt_score": dept.get("max_debt_score", 0),
                "min_debt_score": dept.get("min_debt_score", 0),
                "avg_tcr": dept.get("avg_tcr", 0),
                "avg_temporal_score": dept.get("avg_temporal_score", 0),
                "avg_completeness_inversion": dept.get("avg_completeness_inversion", 0)
            })

        return DeptRankingResponse(
            ranking=simplified_ranking,
            total_records=corpus_result.get("global_stats", {}).get("total_records", 0)
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取排行榜失败: {str(e)}")


@app.get("/trend-data", tags=["可视化数据"])
async def get_trend_data(
    data_dir: Optional[str] = Query(None, description="病历数据目录路径")
):
    """
    获取债务趋势数据

    返回各科室债务指数随时间变化的数据，用于趋势图

    - **data_dir**: 可选，病历数据目录路径（默认使用项目 data/ 目录）
    """
    try:
        # 确定数据目录
        if data_dir:
            dir_path = Path(data_dir)
        else:
            dir_path = Path(__file__).parent.parent / "data"

        if not dir_path.exists():
            raise HTTPException(status_code=404, detail=f"数据目录不存在: {dir_path}")

        # 加载数据
        records_df = load_emr_files(str(dir_path))
        if records_df is None or len(records_df) == 0:
            raise HTTPException(status_code=404, detail="未找到病历数据")

        # 分析语料库
        corpus_result = analyze_corpus_debt(records_df)
        dept_ranking = corpus_result.get("dept_ranking", [])

        # 构建趋势数据
        trend_data = []
        for dept in dept_ranking:
            dept_name = dept.get("department", "未知")
            records = dept.get("records", [])

            # 按时间排序
            dept_records_sorted = sorted(
                records,
                key=lambda r: r.get("admission_time", r.get("timestamp", "")),
                reverse=True
            )

            # 取最近的几份病历作为趋势点
            for i, record in enumerate(dept_records_sorted[:5]):  # 最多5个点
                admission_time = record.get("admission_time", record.get("timestamp", ""))
                debt_score = record.get("debt_score", 0)

                trend_data.append({
                    "department": dept_name,
                    "time": admission_time,
                    "debt_score": debt_score,
                    "tcr": record.get("dimensions", {}).get("tcr", 0),
                    "temporal": record.get("dimensions", {}).get("temporal", 0),
                    "index": i + 1
                })

        return JSONResponse(content={
            "trend_data": trend_data,
            "departments": [d.get("department", "未知") for d in dept_ranking],
            "total_records": corpus_result.get("global_stats", {}).get("total_records", 0)
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取趋势数据失败: {str(e)}")


@app.get("/heatmap-data", tags=["可视化数据"])
async def get_heatmap_data(
    data_dir: Optional[str] = Query(None, description="病历数据目录路径")
):
    """
    获取热力图数据

    返回科室×时间段的债务指数矩阵

    - **data_dir**: 可选，病历数据目录路径（默认使用项目 data/ 目录）
    """
    try:
        # 确定数据目录
        if data_dir:
            dir_path = Path(data_dir)
        else:
            dir_path = Path(__file__).parent.parent / "data"

        if not dir_path.exists():
            raise HTTPException(status_code=404, detail=f"数据目录不存在: {dir_path}")

        # 加载数据
        records_df = load_emr_files(str(dir_path))
        if records_df is None or len(records_df) == 0:
            raise HTTPException(status_code=404, detail="未找到病历数据")

        # 分析语料库
        corpus_result = analyze_corpus_debt(records_df)
        dept_ranking = corpus_result.get("dept_ranking", [])

        # 构建热力图数据
        heatmap_data = []
        for dept in dept_ranking:
            dept_name = dept.get("department", "未知")
            records = dept.get("records", [])

            # 按时间排序
            dept_records_sorted = sorted(
                records,
                key=lambda r: r.get("admission_time", r.get("timestamp", "")),
                reverse=True
            )

            # 转换为科室×记录序号的矩阵
            for i, record in enumerate(dept_records_sorted):
                heatmap_data.append({
                    "department": dept_name,
                    "record_index": i + 1,
                    "debt_score": record.get("debt_score", 0),
                    "tcr": record.get("dimensions", {}).get("tcr", 0)
                })

        return JSONResponse(content={
            "heatmap_data": heatmap_data,
            "departments": [d.get("department", "未知") for d in dept_ranking],
            "max_records": max((len(d.get("records", [])) for d in dept_ranking), default=0)
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取热力图数据失败: {str(e)}")


@app.get("/doctor-scatter-data", tags=["可视化数据"])
async def get_doctor_scatter_data(
    data_dir: Optional[str] = Query(None, description="病历数据目录路径")
):
    """
    获取医生散点图数据

    返回医生维度的 TCR vs 时间异常得分散点数据

    - **data_dir**: 可选，病历数据目录路径（默认使用项目 data/ 目录）
    """
    try:
        # 确定数据目录
        if data_dir:
            dir_path = Path(data_dir)
        else:
            dir_path = Path(__file__).parent.parent / "data"

        if not dir_path.exists():
            raise HTTPException(status_code=404, detail=f"数据目录不存在: {dir_path}")

        # 加载数据
        records_df = load_emr_files(str(dir_path))
        if records_df is None or len(records_df) == 0:
            raise HTTPException(status_code=404, detail="未找到病历数据")

        # 分析语料库
        corpus_result = analyze_corpus_debt(records_df)
        doctor_ranking = corpus_result.get("doctor_ranking", [])

        # 构建散点数据
        scatter_data = []
        for doctor in doctor_ranking:
            doctor_name = doctor.get("doctor", "未知")
            department = doctor.get("department", "未知")
            records = doctor.get("records", [])

            for record in records:
                dimensions = record.get("dimensions", {})
                scatter_data.append({
                    "doctor": doctor_name,
                    "department": department,
                    "tcr": dimensions.get("tcr", 0),
                    "temporal": dimensions.get("temporal", 0),
                    "debt_score": record.get("debt_score", 0)
                })

        return JSONResponse(content={
            "scatter_data": scatter_data,
            "total_records": corpus_result.get("global_stats", {}).get("total_records", 0)
        })

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取散点图数据失败: {str(e)}")


@app.get("/corpus-ranking", tags=["排行榜"])
async def get_corpus_ranking(
    data_dir: Optional[str] = Query(None, description="病历数据目录路径"),
    format: str = Query("json", description="返回格式：json/text")
):
    """
    获取语料库完整分析结果

    返回科室和医生维度的债务评分排名，以及全局统计

    - **data_dir**: 可选，病历数据目录路径（默认使用项目 data/ 目录）
    - **format**: 返回格式（json/text）
    """
    try:
        # 确定数据目录
        if data_dir:
            dir_path = Path(data_dir)
        else:
            dir_path = Path(__file__).parent.parent / "data"

        if not dir_path.exists():
            raise HTTPException(status_code=404, detail=f"数据目录不存在: {dir_path}")

        # 加载数据
        records_df = load_emr_files(str(dir_path))
        if records_df is None or len(records_df) == 0:
            raise HTTPException(status_code=404, detail="未找到病历数据")

        # 分析语料库
        corpus_result = analyze_corpus_debt(records_df)

        if format.lower() == "text":
            report = generate_corpus_summary_report(corpus_result)
            return PlainTextResponse(content=report, media_type="text/plain; charset=utf-8")
        else:
            return JSONResponse(content=corpus_result, media_type="application/json; charset=utf-8")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取语料库分析失败: {str(e)}")


@app.get("/history", tags=["缓存"])
async def get_history(
    department: Optional[str] = Query(None, description="按科室过滤"),
    include_expired: bool = Query(False, description="是否包含已过期的缓存"),
    limit: int = Query(100, description="返回记录数量限制", ge=1, le=1000)
):
    """
    获取历史分析记录

    返回缓存的分析结果列表

    - **department**: 可选，按科室过滤
    - **include_expired**: 是否包含已过期的缓存（默认 False）
    - **limit**: 返回记录数量限制（默认 100，最大 1000）
    """
    try:
        cache = get_cache()
        history = cache.list(department=department, include_expired=include_expired)

        # 限制返回数量
        history = history[:limit]

        return JSONResponse(content={
            "history": history,
            "total": len(history),
            "department_filter": department,
            "include_expired": include_expired
        })

    except Exception as e:
        logger.error(f"获取历史记录失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取历史记录失败: {str(e)}")


@app.get("/history/{result_id}", tags=["缓存"])
async def get_history_detail(result_id: str):
    """
    获取指定历史分析的详细信息

    - **result_id**: 分析结果 ID
    """
    try:
        cache = get_cache()
        result = cache.get(result_id)

        if result is None:
            raise HTTPException(status_code=404, detail=f"未找到分析结果: {result_id}")

        return JSONResponse(content={
            "result": result,
            "result_id": result_id
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取历史详情失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取历史详情失败: {str(e)}")


@app.delete("/cache/clear", tags=["缓存"])
async def clear_cache(
    clear_expired_only: bool = Query(True, description="是否只清理过期缓存（默认 True）")
):
    """
    清理缓存

    - **clear_expired_only**: 是否只清理过期缓存（默认 True，全部清理时设为 False）
    """
    try:
        cache = get_cache()

        if clear_expired_only:
            cleared_count = cache.clear_expired()
            message = f"已清理 {cleared_count} 个过期缓存"
        else:
            cleared_count = cache.clear_all()
            message = f"已清理全部 {cleared_count} 个缓存"

        return JSONResponse(content={
            "success": True,
            "message": message,
            "cleared_count": cleared_count
        })

    except Exception as e:
        logger.error(f"清理缓存失败: {e}")
        raise HTTPException(status_code=500, detail=f"清理缓存失败: {str(e)}")


@app.get("/cache/stats", tags=["缓存"])
async def get_cache_stats():
    """
    获取缓存统计信息

    返回缓存的总数、过期数量、活动数量及磁盘占用
    """
    try:
        cache = get_cache()
        stats = cache.stats()

        return JSONResponse(content={
            "stats": stats,
            "cache_dir": cache.cache_dir,
            "expire_days": cache.expire_days
        })

    except Exception as e:
        logger.error(f"获取缓存统计失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取缓存统计失败: {str(e)}")


# ============== 启动配置 ==============

def run_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = False, log_level: str = "info"):
    """
    启动 API 服务器

    Args:
        host: 监听地址
        port: 监听端口
        reload: 是否热重载（调试模式）
        log_level: 日志级别
    """
    import uvicorn
    # 设置日志级别
    set_log_level(log_level.upper())
    logger.info(f"启动服务器，日志级别: {log_level}")
    uvicorn.run(
        "src.web_api:app",
        host=host,
        port=port,
        reload=reload,
        log_level=log_level.lower()
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="EMR Template Debt Analyzer Web API")
    parser.add_argument("--host", default="0.0.0.0", help="监听地址 (默认: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="监听端口 (默认: 8000)")
    parser.add_argument("--reload", action="store_true", help="启用热重载（调试模式）")
    parser.add_argument(
        "--log-level",
        "-l",
        type=str,
        default="info",
        choices=["debug", "info", "warning", "error", "critical"],
        help="日志级别 (默认: info)"
    )

    args = parser.parse_args()
    run_server(host=args.host, port=args.port, reload=args.reload, log_level=args.log_level)
