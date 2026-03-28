"""
统一日志配置模块
为整个项目提供一致的日志记录功能

支持：
- 可配置日志级别（DEBUG, INFO, WARNING, ERROR, CRITICAL）
- 多输出目标（控制台、文件）
- 结构化日志格式
- 模块级别日志器
"""

import os
import sys
import logging
from pathlib import Path
from typing import Optional
from datetime import datetime


# 日志级别映射
LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}

# 默认日志格式
DEFAULT_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 默认日志级别
DEFAULT_LEVEL = "INFO"


class LoggerManager:
    """
    日志管理器
    统一管理项目所有模块的日志配置
    """

    _instance: Optional["LoggerManager"] = None
    _initialized: bool = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not self._initialized:
            self._loggers: dict = {}
            self._root_handler: Optional[logging.Handler] = None
            self._file_handler: Optional[logging.Handler] = None
            self._current_level: str = DEFAULT_LEVEL
            self._initialized = True

    def setup(
        self,
        level: str = DEFAULT_LEVEL,
        log_file: Optional[str] = None,
        log_format: Optional[str] = None,
        date_format: Optional[str] = None
    ) -> None:
        """
        配置全局日志设置。

        Args:
            level: 日志级别（DEBUG, INFO, WARNING, ERROR, CRITICAL）
            log_file: 日志文件路径（可选）
            log_format: 日志格式字符串（可选）
            date_format: 日期格式字符串（可选）
        """
        self._current_level = level.upper() if isinstance(level, str) else DEFAULT_LEVEL
        log_level = LOG_LEVELS.get(self._current_level, logging.INFO)

        fmt = log_format or DEFAULT_FORMAT
        date_fmt = date_format or DEFAULT_DATE_FORMAT
        formatter = logging.Formatter(fmt, datefmt=date_fmt)

        # 配置根日志器
        root_logger = logging.getLogger()
        root_logger.setLevel(log_level)

        # 清除现有处理器
        if root_logger.handlers:
            root_logger.handlers.clear()

        # 添加控制台处理器
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(log_level)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)
        self._root_handler = console_handler

        # 添加文件处理器（如果指定）
        if log_file:
            self._setup_file_handler(log_file, log_level, formatter)

        # 标记所有已创建的日志器使用新配置
        for logger in self._loggers.values():
            logger.setLevel(log_level)

    def _setup_file_handler(
        self,
        log_file: str,
        level: int,
        formatter: logging.Formatter
    ) -> None:
        """
        设置文件日志处理器。

        Args:
            log_file: 日志文件路径
            level: 日志级别
            formatter: 日志格式化器
        """
        # 创建日志目录
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        # 创建文件处理器
        file_handler = logging.FileHandler(log_file, encoding="utf-8", mode="a")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)

        root_logger = logging.getLogger()
        root_logger.addHandler(file_handler)
        self._file_handler = file_handler

    def get_logger(self, name: str) -> logging.Logger:
        """
        获取指定名称的日志器。

        Args:
            name: 日志器名称（通常使用模块名）

        Returns:
            配置好的日志器实例
        """
        if name in self._loggers:
            return self._loggers[name]

        logger = logging.getLogger(name)
        log_level = LOG_LEVELS.get(self._current_level, logging.INFO)
        logger.setLevel(log_level)
        self._loggers[name] = logger

        return logger

    def set_level(self, level: str) -> None:
        """
        动态调整日志级别。

        Args:
            level: 新的日志级别
        """
        self._current_level = level.upper() if isinstance(level, str) else DEFAULT_LEVEL
        log_level = LOG_LEVELS.get(self._current_level, logging.INFO)

        # 更新根日志器
        root_logger = logging.getLogger()
        root_logger.setLevel(log_level)

        if self._root_handler:
            self._root_handler.setLevel(log_level)

        if self._file_handler:
            self._file_handler.setLevel(log_level)

        # 更新所有已创建的日志器
        for logger in self._loggers.values():
            logger.setLevel(log_level)

    def get_level(self) -> str:
        """获取当前日志级别"""
        return self._current_level


# 全局日志管理器实例
_logger_manager = LoggerManager()


def setup_logging(
    level: str = DEFAULT_LEVEL,
    log_file: Optional[str] = None,
    log_format: Optional[str] = None,
    date_format: Optional[str] = None
) -> None:
    """
    设置全局日志配置（便捷函数）。

    Args:
        level: 日志级别
        log_file: 日志文件路径
        log_format: 日志格式
        date_format: 日期格式
    """
    _logger_manager.setup(level, log_file, log_format, date_format)


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志器（便捷函数）。

    Args:
        name: 日志器名称

    Returns:
        日志器实例
    """
    return _logger_manager.get_logger(name)


def set_log_level(level: str) -> None:
    """
    动态调整日志级别（便捷函数）。

    Args:
        level: 新的日志级别
    """
    _logger_manager.set_level(level)


def get_log_level() -> str:
    """获取当前日志级别（便捷函数）"""
    return _logger_manager.get_level()


# 预定义的日志器名称常量
class Loggers:
    """预定义的日志器名称"""
    DATA_LOADER = "emr_template_debt.data_loader"
    PREPROCESSOR = "emr_template_debt.preprocessor"
    NGRAM_DETECTOR = "emr_template_debt.ngram_detector"
    TEMPORAL_ANALYZER = "emr_template_debt.temporal_analyzer"
    SECTION_COMPLETENESS = "emr_template_debt.section_completeness"
    DEBT_SCORER = "emr_template_debt.debt_scorer"
    COUNTERFACTUAL = "emr_template_debt.counterfactual"
    REPORT_GENERATOR = "emr_template_debt.report_generator"
    CLI = "emr_template_debt.cli"
    WEB_API = "emr_template_debt.web_api"
    MEDICAL_TERM = "emr_template_debt.medical_term_detector"
    CACHE = "emr_template_debt.cache"


def get_data_logger() -> logging.Logger:
    """获取数据加载模块专用日志器"""
    return get_logger(Loggers.DATA_LOADER)


def get_api_logger() -> logging.Logger:
    """获取 API 模块专用日志器"""
    return get_logger(Loggers.WEB_API)


def get_counterfactual_logger() -> logging.Logger:
    """获取反事实生成模块专用日志器"""
    return get_logger(Loggers.COUNTERFACTUAL)


def get_cli_logger() -> logging.Logger:
    """获取 CLI 模块专用日志器"""
    return get_logger(Loggers.CLI)


def get_cache_logger() -> logging.Logger:
    """获取缓存模块专用日志器"""
    return get_logger(Loggers.CACHE)
