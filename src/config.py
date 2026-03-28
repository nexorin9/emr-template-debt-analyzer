"""
配置管理模块
统一管理所有配置项，支持 config.yaml 配置文件和 .env 环境变量
"""

import os
import copy
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass

try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False

try:
    from dotenv import load_dotenv, find_dotenv
    DOTENV_AVAILABLE = True
except ImportError:
    DOTENV_AVAILABLE = False


# 默认配置值
DEFAULT_CONFIG = {
    # N-gram 配置
    "ngram": {
        "n_range_min": 2,
        "n_range_max": 5,
        "template_threshold": 0.7,
        "min_template_count": 5
    },
    # 时间异常分析配置
    "temporal": {
        "concentration_threshold_minutes": 5.0,
        "gap_threshold_minutes": 30.0
    },
    # 章节完整性配置
    "completeness": {
        "narrative_threshold": 30.0,
        "template_threshold": 80.0
    },
    # 评分权重
    "scoring_weights": {
        "tcr": 0.25,
        "temporal": 0.25,
        "completeness": 0.20,
        "ngram": 0.10,
        "medical_term": 0.20
    },
    # LLM 配置
    "llm": {
        "api_type": "openai",
        "model": "gpt-4o-mini",
        "max_tokens": 4096,
        "temperature": 0.3,
        "rate_limit_delay": 1.0,
        "use_fallback": True,
        "base_url": None
    },
    # 数据配置
    "data": {
        "default_data_dir": "data",
        "default_output_dir": "output",
        "cache_dir": "output/analysis_cache",
        "cache_expire_days": 7
    },
    # 预处理器配置
    "preprocessor": {
        "stopwords_path": None,
        "custom_dict_path": None
    },
    # 日志配置
    "logging": {
        "level": "INFO",
        "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    },
    # Web API 配置
    "web_api": {
        "host": "0.0.0.0",
        "port": 8000,
        "reload": False
    }
}


@dataclass
class LLMConfig:
    """LLM 配置数据类"""
    api_type: str
    model: str
    max_tokens: int
    temperature: float
    rate_limit_delay: float
    use_fallback: bool
    base_url: Optional[str]
    api_key: Optional[str]


class Config:
    """
    配置管理类
    从 config.yaml 加载配置，从 .env 加载敏感配置
    """

    _instance: Optional['Config'] = None
    _config: Dict[str, Any] = {}
    _env_loaded: bool = False

    def __new__(cls, *args, **kwargs):
        """单例模式"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, config_path: Optional[str] = None, env_path: Optional[str] = None):
        """
        初始化配置

        Args:
            config_path: config.yaml 文件路径，默认从项目根目录查找
            env_path: .env 文件路径，默认从项目根目录查找
        """
        if self._initialized:
            return

        # 加载 .env 环境变量
        self._load_env(env_path)

        # 加载 config.yaml 配置
        self._load_config(config_path)

        self._initialized = True

    def _load_env(self, env_path: Optional[str] = None) -> None:
        """从 .env 加载环境变量"""
        if not DOTENV_AVAILABLE:
            return

        if env_path:
            load_dotenv(env_path, override=True)
        else:
            # 尝试在项目根目录查找 .env
            project_root = self._find_project_root()
            env_file = project_root / ".env"
            if env_file.exists():
                load_dotenv(env_file, override=True)
            else:
                # 尝试使用 dotenv 的自动查找
                found = find_dotenv()
                if found:
                    load_dotenv(found, override=True)

        self._env_loaded = True

    def _find_project_root(self) -> Path:
        """查找项目根目录"""
        # 假设 config.py 在 src/ 目录下
        src_dir = Path(__file__).parent
        project_root = src_dir.parent
        return project_root

    def _load_config(self, config_path: Optional[str] = None) -> None:
        """从 config.yaml 加载配置"""
        self._config = copy.deepcopy(DEFAULT_CONFIG)

        if not YAML_AVAILABLE:
            return

        if config_path:
            config_file = Path(config_path)
        else:
            project_root = self._find_project_root()
            config_file = project_root / "config.yaml"

        if config_file.exists():
            try:
                with open(config_file, "r", encoding="utf-8") as f:
                    user_config = yaml.safe_load(f)
                    if user_config:
                        self._merge_config(self._config, user_config)
            except Exception as e:
                print(f"警告：加载配置文件失败: {e}")

    def _merge_config(self, base: Dict, updates: Dict) -> None:
        """递归合并配置字典"""
        for key, value in updates.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._merge_config(base[key], value)
            else:
                base[key] = value

    def reload(self, config_path: Optional[str] = None) -> None:
        """重新加载配置"""
        self._config = copy.deepcopy(DEFAULT_CONFIG)
        self._load_env()
        self._load_config(config_path)

    # ============== N-gram 配置 ==============

    def get_ngram_threshold(self) -> float:
        """获取 N-gram 模板检测阈值"""
        return self._config.get("ngram", {}).get("template_threshold", 0.7)

    def get_ngram_range(self) -> Tuple[int, int]:
        """获取 N-gram 范围 (min, max)"""
        ngram = self._config.get("ngram", {})
        return (
            ngram.get("n_range_min", 2),
            ngram.get("n_range_max", 5)
        )

    def get_min_template_count(self) -> int:
        """获取最小模板出现次数"""
        return self._config.get("ngram", {}).get("min_template_count", 5)

    # ============== 时间异常配置 ==============

    def get_temporal_threshold(self) -> float:
        """获取时间异常检测阈值（分钟）"""
        return self._config.get("temporal", {}).get("concentration_threshold_minutes", 5.0)

    def get_temporal_gap_threshold(self) -> float:
        """获取章节间时间差阈值（分钟）"""
        return self._config.get("temporal", {}).get("gap_threshold_minutes", 30.0)

    # ============== 章节完整性配置 ==============

    def get_narrative_threshold(self) -> float:
        """获取自述型章节完整性阈值"""
        return self._config.get("completeness", {}).get("narrative_threshold", 30.0)

    def get_template_section_threshold(self) -> float:
        """获取模板型章节完整性阈值"""
        return self._config.get("completeness", {}).get("template_threshold", 80.0)

    # ============== 评分权重配置 ==============

    def get_scoring_weights(self) -> Dict[str, float]:
        """获取评分权重配置"""
        return copy.deepcopy(self._config.get("scoring_weights", DEFAULT_CONFIG["scoring_weights"]))

    def get_weight(self, dimension: str) -> float:
        """获取指定维度的权重"""
        weights = self.get_scoring_weights()
        return weights.get(dimension, 0.0)

    # ============== LLM 配置 ==============

    def get_llm_config(self) -> LLMConfig:
        """获取完整的 LLM 配置"""
        llm = self._config.get("llm", {})

        # 优先从环境变量获取 API key
        api_type = llm.get("api_type", "openai")
        if api_type == "anthropic":
            api_key = os.environ.get("ANTHROPIC_API_KEY")
        else:
            api_key = os.environ.get("OPENAI_API_KEY")

        return LLMConfig(
            api_type=api_type,
            model=llm.get("model", "gpt-4o-mini"),
            max_tokens=llm.get("max_tokens", 4096),
            temperature=llm.get("temperature", 0.3),
            rate_limit_delay=llm.get("rate_limit_delay", 1.0),
            use_fallback=llm.get("use_fallback", True),
            base_url=llm.get("base_url") or os.environ.get("OPENAI_BASE_URL"),
            api_key=api_key
        )

    def get_llm_api_type(self) -> str:
        """获取 LLM API 类型"""
        return self._config.get("llm", {}).get("api_type", "openai")

    def get_llm_model(self) -> str:
        """获取 LLM 模型名称"""
        # 优先环境变量
        model_env = os.environ.get("DEFAULT_MODEL")
        if model_env:
            return model_env
        return self._config.get("llm", {}).get("model", "gpt-4o-mini")

    def get_llm_max_tokens(self) -> int:
        """获取 LLM 最大 token 数"""
        return self._config.get("llm", {}).get("max_tokens", 4096)

    def get_llm_temperature(self) -> float:
        """获取 LLM 温度参数"""
        return self._config.get("llm", {}).get("temperature", 0.3)

    def get_llm_rate_limit_delay(self) -> float:
        """获取 LLM API 调用间隔（秒）"""
        return self._config.get("llm", {}).get("rate_limit_delay", 1.0)

    def get_llm_use_fallback(self) -> bool:
        """获取是否使用降级策略"""
        # 优先环境变量
        use_fallback_env = os.environ.get("USE_FALLBACK")
        if use_fallback_env is not None:
            return use_fallback_env.lower() in ("true", "1", "yes")
        return self._config.get("llm", {}).get("use_fallback", True)

    # ============== 数据目录配置 ==============

    def get_data_dir(self) -> str:
        """获取默认数据目录"""
        return self._config.get("data", {}).get("default_data_dir", "data")

    def get_output_dir(self) -> str:
        """获取默认输出目录"""
        return self._config.get("data", {}).get("default_output_dir", "output")

    def get_cache_dir(self) -> str:
        """获取缓存目录"""
        return self._config.get("data", {}).get("cache_dir", "output/analysis_cache")

    def get_cache_expire_days(self) -> int:
        """获取缓存过期天数"""
        return self._config.get("data", {}).get("cache_expire_days", 7)

    # ============== 预处理器配置 ==============

    def get_stopwords_path(self) -> Optional[str]:
        """获取停用词表路径"""
        return self._config.get("preprocessor", {}).get("stopwords_path")

    def get_custom_dict_path(self) -> Optional[str]:
        """获取自定义词典路径"""
        return self._config.get("preprocessor", {}).get("custom_dict_path")

    # ============== 日志配置 ==============

    def get_log_level(self) -> str:
        """获取日志级别"""
        return self._config.get("logging", {}).get("level", "INFO")

    def get_log_format(self) -> str:
        """获取日志格式"""
        return self._config.get("logging", {}).get("format",
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s")

    # ============== Web API 配置 ==============

    def get_web_api_host(self) -> str:
        """获取 Web API 主机地址"""
        return self._config.get("web_api", {}).get("host", "0.0.0.0")

    def get_web_api_port(self) -> int:
        """获取 Web API 端口"""
        return self._config.get("web_api", {}).get("port", 8000)

    def get_web_api_reload(self) -> bool:
        """获取 Web API 热重载设置"""
        return self._config.get("web_api", {}).get("reload", False)

    # ============== 通用配置访问 ==============

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置值，支持点号分隔的路径

        Args:
            key: 配置键，如 "ngram.template_threshold"
            default: 默认值

        Returns:
            配置值
        """
        keys = key.split(".")
        value = self._config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
            if value is None:
                return default
        return value

    def get_all(self) -> Dict[str, Any]:
        """获取完整配置副本"""
        return copy.deepcopy(self._config)


# 全局配置实例（延迟初始化）
_config_instance: Optional[Config] = None


def get_config(config_path: Optional[str] = None, env_path: Optional[str] = None) -> Config:
    """
    获取全局配置实例

    Args:
        config_path: config.yaml 文件路径
        env_path: .env 文件路径

    Returns:
        Config 实例
    """
    global _config_instance
    if _config_instance is None:
        _config_instance = Config(config_path, env_path)
    return _config_instance


def load_env_config(env_path: Optional[str] = None) -> None:
    """
    显式加载 .env 环境变量配置

    Args:
        env_path: .env 文件路径
    """
    config = get_config()
    config._load_env(env_path)


def reset_config() -> None:
    """重置配置实例（用于测试）"""
    global _config_instance
    _config_instance = None
    Config._instance = None


# 便捷访问函数

def get_ngram_threshold() -> float:
    """获取 N-gram 模板检测阈值"""
    return get_config().get_ngram_threshold()


def get_scoring_weights() -> Dict[str, float]:
    """获取评分权重配置"""
    return get_config().get_scoring_weights()


def get_llm_config() -> LLMConfig:
    """获取 LLM 配置"""
    return get_config().get_llm_config()


def get_temporal_threshold() -> float:
    """获取时间异常检测阈值"""
    return get_config().get_temporal_threshold()


def get_narrative_threshold() -> float:
    """获取自述型章节完整性阈值"""
    return get_config().get_narrative_threshold()