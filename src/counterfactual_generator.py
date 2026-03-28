"""
LLM反事实病历生成器
将模板化病历转换为去模板化版本（反事实病历）
支持 OpenAI 兼容接口和 Anthropic 接口，可配置
无 API key 时使用基于规则的降级策略
"""

import os
import json
import re
import time
import asyncio
from typing import Dict, List, Any, Optional, Tuple, Union
from dataclasses import dataclass

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False

from .config import get_config
from .logger import get_counterfactual_logger, Loggers

# 获取日志器
logger = get_counterfactual_logger()


# 批量生成的最大记录数（单次 LLM 调用）
BATCH_SIZE_LIMIT = 10


@dataclass
class CounterfactualResult:
    """反事实生成结果"""
    original_record: Dict[str, Any]
    counterfactual_text: str
    detected_template_phrases: List[str]
    method: str  # "llm" or "rule_based"
    model: Optional[str] = None
    success: bool = True
    error: Optional[str] = None
    token_usage: Optional[int] = None


class LLMClient:
    """
    LLM API 客户端
    支持 OpenAI 兼容接口和 Anthropic 接口
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_type: str = "openai",  # "openai" or "anthropic"
        base_url: Optional[str] = None,
        model: str = "gpt-4o-mini",
        max_tokens: int = 4096,
        temperature: float = 0.3
    ):
        """
        初始化 LLM 客户端。

        Args:
            api_key: API 密钥，若为 None 则从环境变量读取
            api_type: API 类型，"openai" 或 "anthropic"
            base_url: OpenAI 兼容接口的 base URL（可选）
            model: 模型名称
            max_tokens: 最大生成 token 数
            temperature: 生成温度
        """
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
        self.api_type = api_type.lower()
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL")
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature

        self._client = None
        self._init_client()

    def _init_client(self) -> None:
        """初始化底层客户端"""
        if not self.api_key:
            return

        if self.api_type == "anthropic" and ANTHROPIC_AVAILABLE:
            self._client = anthropic.Anthropic(api_key=self.api_key)
        elif self.api_type == "openai" and OPENAI_AVAILABLE:
            if self.base_url:
                self._client = openai.OpenAI(api_key=self.api_key, base_url=self.base_url)
            else:
                self._client = openai.OpenAI(api_key=self.api_key)
        else:
            self._client = None

    def is_available(self) -> bool:
        """检查客户端是否可用（有 API key 且库可用）"""
        if not self.api_key:
            return False
        if self.api_type == "anthropic" and not ANTHROPIC_AVAILABLE:
            return False
        if self.api_type == "openai" and not OPENAI_AVAILABLE:
            return False
        return self._client is not None

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Optional[int]]:
        """
        调用 LLM 生成文本。

        Args:
            prompt: 用户提示
            system_prompt: 系统提示（可选）

        Returns:
            (生成的文本, 使用的 token 数)
        """
        if not self.is_available():
            raise RuntimeError("LLM 客户端不可用，请检查 API key 和依赖库")

        if self.api_type == "anthropic":
            return self._generate_anthropic(prompt, system_prompt)
        else:
            return self._generate_openai(prompt, system_prompt)

    def _generate_openai(
        self,
        prompt: str,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Optional[int]]:
        """调用 OpenAI 兼容接口"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                timeout=60.0  # 60秒超时
            )

            text = response.choices[0].message.content
            usage = response.usage.total_tokens if response.usage else None
            logger.debug(f"OpenAI API 调用成功，使用 {usage} tokens")
            return text, usage
        except openai.APITimeoutError as e:
            logger.error(f"OpenAI API 调用超时: {e}")
            raise TimeoutError(f"LLM API 调用超时: {e}") from e
        except openai.RateLimitError as e:
            logger.warning(f"OpenAI API 触发限流: {e}")
            raise RuntimeError(f"API 调用触发限流，请稍后重试: {e}") from e
        except openai.APIError as e:
            logger.error(f"OpenAI API 错误: {e}")
            raise RuntimeError(f"LLM API 调用失败: {e}") from e
        except Exception as e:
            logger.error(f"OpenAI API 调用失败（未知错误）: {e}")
            raise RuntimeError(f"LLM API 调用失败: {e}") from e

    def _generate_anthropic(
        self,
        prompt: str,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Optional[int]]:
        """调用 Anthropic 接口"""
        kwargs = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": [{"role": "user", "content": prompt}]
        }
        if system_prompt:
            kwargs["system"] = system_prompt

        try:
            response = self._client.messages.create(**kwargs)

            text = response.content[0].text
            usage = response.usage.input_tokens + response.usage.output_tokens if hasattr(response.usage, 'input_tokens') else None
            logger.debug(f"Anthropic API 调用成功，使用 {usage} tokens")
            return text, usage
        except anthropic.APIError as e:
            logger.error(f"Anthropic API 错误: {e}")
            raise RuntimeError(f"LLM API 调用失败: {e}") from e
        except Exception as e:
            logger.error(f"Anthropic API 调用失败（未知错误）: {e}")
            raise RuntimeError(f"LLM API 调用失败: {e}") from e

    async def generate_async(
        self,
        prompt: str,
        system_prompt: Optional[str] = None
    ) -> Tuple[str, Optional[int]]:
        """
        异步调用 LLM 生成文本。

        Args:
            prompt: 用户提示
            system_prompt: 系统提示（可选）

        Returns:
            (生成的文本, 使用的 token 数)
        """
        if not self.is_available():
            raise RuntimeError("LLM 客户端不可用，请检查 API key 和依赖库")

        # 使用线程池执行同步调用
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: self.generate(prompt, system_prompt)
        )

    async def generate_batch_async(
        self,
        prompts: List[str],
        system_prompt: Optional[str] = None
    ) -> List[Tuple[str, Optional[int]]]:
        """
        批量异步调用 LLM 生成文本。

        Args:
            prompts: 用户提示列表
            system_prompt: 系统提示（可选）

        Returns:
            [(生成的文本, token数), ...]
        """
        if not self.is_available():
            raise RuntimeError("LLM 客户端不可用，请检查 API key 和依赖库")

        if len(prompts) > BATCH_SIZE_LIMIT:
            logger.warning(f"批量大小 {len(prompts)} 超过限制 {BATCH_SIZE_LIMIT}，将分批处理")
            results = []
            for i in range(0, len(prompts), BATCH_SIZE_LIMIT):
                batch = prompts[i:i + BATCH_SIZE_LIMIT]
                batch_results = await self.generate_batch_async(batch, system_prompt)
                results.extend(batch_results)
                # 批量间延迟
                if i + BATCH_SIZE_LIMIT < len(prompts):
                    await asyncio.sleep(self.rate_limit_delay if hasattr(self, 'rate_limit_delay') else 1.0)
            return results

        # 使用信号量控制并发
        semaphore = asyncio.Semaphore(3)  # 最多3个并发请求

        async def call_with_semaphore(prompt: str) -> Tuple[str, Optional[int]]:
            async with semaphore:
                return await self.generate_async(prompt, system_prompt)

        tasks = [call_with_semaphore(p) for p in prompts]
        return await asyncio.gather(*tasks)


def detect_template_phrases_in_text(
    text: str,
    phrases: Union[List[str], List[Tuple[str, ...]]],
    min_phrase_len: int = 2
) -> List[Tuple[str, int]]:
    """
    识别文本中的模板短语。

    Args:
        text: 输入文本
        phrases: 模板短语列表（字符串列表或 n-gram 元组列表）
        min_phrase_len: 最小短语长度（字符或词数）

    Returns:
        (短语, 出现次数) 元组列表
    """
    if not text or not phrases:
        return []

    detected = []
    text_lower = text.lower()

    for phrase in phrases:
        if isinstance(phrase, tuple):
            # n-gram 元组，转换为字符串
            phrase_str = "".join(phrase)
        else:
            phrase_str = phrase

        if len(phrase_str) < min_phrase_len:
            continue

        # 简单计数（考虑重叠）
        count = 0
        start = 0
        while True:
            pos = text_lower.find(phrase_str, start)
            if pos == -1:
                break
            count += 1
            start = pos + 1

        if count > 0:
            detected.append((phrase_str, count))

    # 按出现次数降序排序
    detected.sort(key=lambda x: x[1], reverse=True)
    return detected


def rule_based_counterfactual(
    text: str,
    template_phrases: List[str],
    placeholder: str = "[此处为临床信息]"
) -> str:
    """
    基于规则的降级生成：用占位符替换模板短语。

    策略：
    1. 长模板短语优先替换
    2. 重复出现的模板短语整体替换为单个占位符
    3. 保留文本结构和标点

    Args:
        text: 原始文本
        template_phrases: 模板短语列表
        placeholder: 替换占位符

    Returns:
        去模板化文本
    """
    if not text:
        return text

    result = text

    # 按长度降序排列模板短语，避免短短语先替换导致长短语无法匹配
    sorted_phrases = sorted(template_phrases, key=len, reverse=True)

    for phrase in sorted_phrases:
        if not phrase or len(phrase) < 2:
            continue

        # 用正则精确替换（保留边界）
        pattern = re.escape(phrase)
        # 替换为：前面加占位符（如果前面不是空白或标点）
        result = re.sub(pattern, placeholder, result, flags=re.IGNORECASE)

    # 清理连续占位符
    placeholder_pattern = re.escape(placeholder)
    result = re.sub(f"({placeholder_pattern}\\s*)+", placeholder + " ", result)

    return result.strip()


def generate_fallback_counterfactual(record: Dict[str, Any]) -> CounterfactualResult:
    """
    无 API 时使用基于规则的降级策略生成反事实病历。

    Args:
        record: 原始病历记录

    Returns:
        CounterfactualResult 对象
    """
    # 预定义常见模板短语库
    common_template_phrases = [
        # 体格检查通用套话
        "神志清", "精神可", "面色正常", "营养中等", "自动体位", "查体合作",
        "全身皮肤黏膜无黄染", "无皮疹", "浅表淋巴结未及肿大",
        "颈软", "气管居中", "甲状腺无肿大",
        "胸廓无畸形", "双肺呼吸音粗", "未闻及干湿啰音",
        "心率", "律齐", "各瓣膜区未闻及病理性杂音",
        "腹部平软", "无压痛", "无反跳痛", "肝脾肋下未及",
        "腹部移动性浊音阴性", "肠鸣音正常",
        "四肢活动自如", "神经系统查体阴性",
        # 既往史通用套话
        "既往体健", "否认高血压", "否认糖尿病", "否认冠心病",
        "否认肝炎", "否认结核", "否认传染病史",
        "否认手术史", "否认外伤史", "否认食物药物过敏史",
        # 入院常规
        "予告病重", "完善相关检查", "密切观察病情变化",
        "必要时随时", "请上级医师指导",
        # 诊疗计划套话
        "消化内科护理常规", "二级护理", "半流质饮食",
        "补液支持对症治疗", "监测", "完善术前检查",
        # 病程记录套话
        "患者老年男性", "因", "入院", "入院后",
        # 时间相关
        "无明显诱因", "呈间歇性发作", "无呕血", "无发热",
        "无恶心呕吐", "无腹泻便秘交替", "曾于外院",
        # 体检套话
        "营养中等", "自动体位", "查体合作",
        # 检查结果描述
        "肝肾功能正常", "血常规正常",
    ]

    # 提取文本内容
    full_text = _extract_record_text(record)

    # 检测模板短语
    detected = detect_template_phrases_in_text(full_text, common_template_phrases)
    detected_phrase_list = [p[0] for p in detected]

    # 基于规则生成反事实
    counterfactual_text = rule_based_counterfactual(full_text, detected_phrase_list)

    # 重建带结构的反事实
    counterfactual_structured = _rebuild_structured_text(record, counterfactual_text)

    return CounterfactualResult(
        original_record=record,
        counterfactual_text=counterfactual_structured,
        detected_template_phrases=detected_phrase_list,
        method="rule_based",
        success=True
    )


def _extract_record_text(record: Dict[str, Any]) -> str:
    """从病历记录中提取完整文本"""
    texts = []

    # 处理章节
    chapters = record.get("章节", record.get("sections", {}))
    if isinstance(chapters, dict):
        for chapter_name, chapter_data in chapters.items():
            if isinstance(chapter_data, dict):
                content = chapter_data.get("内容", chapter_data.get("content", chapter_data.get("text", "")))
            else:
                content = str(chapter_data)
            if content:
                texts.append(f"{chapter_name}：{content}")

    # 处理顶级文本字段
    text_fields = ["content", "主诉", "现病史", "既往史", "体格检查", "辅助检查", "诊断", "诊疗计划", "病程记录"]
    for field in text_fields:
        if field in record and field not in (chapters or {}):
            content = record.get(field, "")
            if content and isinstance(content, str):
                texts.append(content)

    return "\n".join(texts)


def _rebuild_structured_text(record: Dict[str, Any], processed_text: str) -> str:
    """将处理后的文本重建为结构化格式"""
    lines = []
    lines.append(f"【去模板化反事实病历】")
    lines.append(f"原始病历号：{record.get('病历号', record.get('record_id', '未知'))}")
    lines.append(f"科室：{record.get('科室', record.get('department', '未知'))}")
    lines.append(f"医生：{record.get('医生', record.get('doctor', '未知'))}")
    lines.append("")

    # 提取原始章节
    chapters = record.get("章节", record.get("sections", {}))
    if isinstance(chapters, dict):
        for chapter_name, chapter_data in chapters.items():
            if isinstance(chapter_data, dict):
                content = chapter_data.get("内容", chapter_data.get("content", ""))
            else:
                content = str(chapter_data)

            if content:
                # 提取该章节的处理后内容（简化处理）
                chapter_placeholder = f"[{chapter_name}临床信息]"
                if chapter_placeholder in processed_text or _contains_template_pattern(content):
                    lines.append(f"【{chapter_name}】")
                    lines.append(f"  {chapter_placeholder}（原始内容疑似模板填充，已替换为占位）")
                else:
                    lines.append(f"【{chapter_name}】")
                    lines.append(f"  {content[:200]}...")
    else:
        lines.append(processed_text[:500])

    lines.append("")
    lines.append("【说明】本反事实病历中，疑似模板填充的章节内容已被 [临床信息] 占位符替换，提示此处需要医生填写真实临床信息。")

    return "\n".join(lines)


def _contains_template_pattern(text: str) -> bool:
    """简单判断文本是否包含模板特征"""
    if not text:
        return False

    template_indicators = [
        "既往体健", "否认", "无", "未及", "未闻及", "正常",
        "查体合作", "自动体位", "精神可", "神志清",
        "必要时", "密切观察", "完善", "补液支持"
    ]

    count = sum(1 for indicator in template_indicators if indicator in text)
    return count >= 3


SYSTEM_PROMPT = """你是一位专业的医疗文书质控专家，擅长识别电子病历中的模板填充内容。

你的任务是将模板化病历转换为「去模板化反事实病历」——即指出哪些内容是模板填充的，哪些是真实的临床信息。

转换原则：
1. 识别并标注病历中的模板套话（如"既往体健"、"否认高血压、糖尿病"、"神志清，精神可"等）
2. 对于疑似模板填充的章节，用"[此处为真实临床信息]"占位符替换
3. 保留真实的个性化临床信息（如具体症状、检验结果、诊断等）
4. 在反事实病历末尾添加「模板债务提示」，说明哪些内容疑似模板填充

输出格式：
- 保持原有病历结构
- 用【疑似模板填充】标记模板内容
- 用【真实临床信息】标记真实内容
- 最后附上模板债务分析说明

请严格按照医疗文书规范，不要编造任何临床信息。"""

USER_PROMPT_TEMPLATE = """请分析以下病历，识别模板填充内容，生成去模板化反事实病历：

病历号：{record_id}
科室：{department}
医生：{doctor}

{content}

请生成去模板化反事实病历："""


def generate_counterfactual(
    template_record: Dict[str, Any],
    api_key: Optional[str] = None,
    api_type: str = "openai",
    model: str = "gpt-4o-mini",
    use_fallback: bool = True
) -> CounterfactualResult:
    """
    将模板化病历转换为去模板化版本。

    Args:
        template_record: 原始病历记录
        api_key: API 密钥（可选）
        api_type: API 类型，"openai" 或 "anthropic"
        model: 使用的模型
        use_fallback: 当 LLM 不可用时是否使用降级策略

    Returns:
        CounterfactualResult 对象
    """
    # 提取文本内容
    full_text = _extract_record_text(template_record)

    # 构建 prompt
    record_id = template_record.get("病历号", template_record.get("record_id", "未知"))
    department = template_record.get("科室", template_record.get("department", "未知"))
    doctor = template_record.get("医生", template_record.get("doctor", "未知"))

    user_prompt = USER_PROMPT_TEMPLATE.format(
        record_id=record_id,
        department=department,
        doctor=doctor,
        content=full_text
    )

    # 尝试使用 LLM
    if api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"):
        try:
            client = LLMClient(
                api_key=api_key,
                api_type=api_type,
                model=model
            )

            if client.is_available():
                logger.info(f"开始生成反事实病历（病历号: {record_id}），使用模型: {model}")
                counterfactual_text, usage = client.generate(
                    prompt=user_prompt,
                    system_prompt=SYSTEM_PROMPT
                )
                logger.info(f"反事实病历生成成功（病历号: {record_id}），使用 {usage} tokens")

                return CounterfactualResult(
                    original_record=template_record,
                    counterfactual_text=counterfactual_text,
                    detected_template_phrases=[],  # LLM 自动分析
                    method="llm",
                    model=model,
                    success=True,
                    token_usage=usage
                )
        except TimeoutError as e:
            logger.error(f"LLM API 调用超时（病历号: {record_id}）: {e}")
            if not use_fallback:
                return CounterfactualResult(
                    original_record=template_record,
                    counterfactual_text="",
                    detected_template_phrases=[],
                    method="llm",
                    success=False,
                    error=f"API 调用超时: {e}"
                )
        except RuntimeError as e:
            logger.error(f"LLM API 调用失败（病历号: {record_id}）: {e}")
            if not use_fallback:
                return CounterfactualResult(
                    original_record=template_record,
                    counterfactual_text="",
                    detected_template_phrases=[],
                    method="llm",
                    success=False,
                    error=str(e)
                )
        except Exception as e:
            logger.error(f"LLM 调用异常（病历号: {record_id}）: {e}")
            if not use_fallback:
                return CounterfactualResult(
                    original_record=template_record,
                    counterfactual_text="",
                    detected_template_phrases=[],
                    method="llm",
                    success=False,
                    error=str(e)
                )

    # 降级策略
    if use_fallback:
        return generate_fallback_counterfactual(template_record)

    return CounterfactualResult(
        original_record=template_record,
        counterfactual_text="",
        detected_template_phrases=[],
        method="none",
        success=False,
        error="API key 不可用且 use_fallback=False"
    )


class CounterfactualGenerator:
    """
    反事实病历生成器类

    支持批量生成和增量生成
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_type: Optional[str] = None,
        model: Optional[str] = None,
        use_fallback: Optional[bool] = None,
        rate_limit_delay: Optional[float] = None
    ):
        """
        初始化生成器。

        Args:
            api_key: API 密钥（默认从环境变量或配置读取）
            api_type: API 类型（默认从配置读取）
            model: 模型名称（默认从配置读取）
            use_fallback: 是否使用降级策略（默认从配置读取）
            rate_limit_delay: API 调用间隔（秒，默认从配置读取）
        """
        # 从 Config 获取默认值
        config = get_config()
        llm_config = config.get_llm_config()

        self.api_key = api_key or llm_config.api_key
        self.api_type = api_type or llm_config.api_type
        self.model = model or llm_config.model
        self.use_fallback = use_fallback if use_fallback is not None else llm_config.use_fallback
        self.rate_limit_delay = rate_limit_delay if rate_limit_delay is not None else llm_config.rate_limit_delay

        self._llm_client = None
        if self.api_key:
            try:
                self._llm_client = LLMClient(
                    api_key=self.api_key,
                    api_type=self.api_type,
                    model=self.model
                )
            except Exception:
                pass

    def generate_one(
        self,
        record: Dict[str, Any]
    ) -> CounterfactualResult:
        """
        生成单份反事实病历。

        Args:
            record: 原始病历记录

        Returns:
            CounterfactualResult
        """
        return generate_counterfactual(
            template_record=record,
            api_key=self.api_key,
            api_type=self.api_type,
            model=self.model,
            use_fallback=self.use_fallback
        )

    def generate_batch(
        self,
        records: List[Dict[str, Any]],
        progress_callback=None
    ) -> List[CounterfactualResult]:
        """
        批量生成反事实病历。

        Args:
            records: 原始病历记录列表
            progress_callback: 进度回调函数 (current, total) -> None

        Returns:
            CounterfactualResult 列表
        """
        results = []
        total = len(records)

        for i, record in enumerate(records):
            result = self.generate_one(record)
            results.append(result)

            if progress_callback:
                progress_callback(i + 1, total)

            # 速率限制
            if i < total - 1 and self.rate_limit_delay > 0:
                time.sleep(self.rate_limit_delay)

        return results

    async def generate_batch_async(
        self,
        records: List[Dict[str, Any]],
        progress_callback=None
    ) -> List[CounterfactualResult]:
        """
        异步批量生成反事实病历。

        Args:
            records: 原始病历记录列表
            progress_callback: 进度回调函数 (current, total) -> None

        Returns:
            CounterfactualResult 列表
        """
        if not self.is_llm_available():
            # LLM 不可用，降级到串行处理
            logger.warning("LLM 不可用，降级到串行处理")
            return self.generate_batch(records, progress_callback)

        results = []
        total = len(records)

        # 提取文本构建批量 prompt
        prompts = []
        for record in records:
            full_text = _extract_record_text(record)
            record_id = record.get("病历号", record.get("record_id", "未知"))
            department = record.get("科室", record.get("department", "未知"))
            doctor = record.get("医生", record.get("doctor", "未知"))

            user_prompt = USER_PROMPT_TEMPLATE.format(
                record_id=record_id,
                department=department,
                doctor=doctor,
                content=full_text
            )
            prompts.append(user_prompt)

        # 批量异步调用 LLM
        try:
            llm_responses = await self._llm_client.generate_batch_async(
                prompts,
                system_prompt=SYSTEM_PROMPT
            )

            for i, (text, usage) in enumerate(llm_responses):
                results.append(CounterfactualResult(
                    original_record=records[i],
                    counterfactual_text=text,
                    detected_template_phrases=[],
                    method="llm",
                    model=self.model,
                    success=True,
                    token_usage=usage
                ))

                if progress_callback:
                    progress_callback(i + 1, total)

        except Exception as e:
            logger.error(f"批量 LLM 调用失败: {e}，降级到规则方法")
            # 降级到规则方法
            for i, record in enumerate(records):
                result = generate_fallback_counterfactual(record)
                results.append(result)
                if progress_callback:
                    progress_callback(i + 1, total)

        return results

    def generate_batch_optimized(
        self,
        records: List[Dict[str, Any]],
        progress_callback=None
    ) -> List[CounterfactualResult]:
        """
        优化的批量生成（自动选择并行或串行）。

        Args:
            records: 原始病历记录列表
            progress_callback: 进度回调函数 (current, total) -> None

        Returns:
            CounterfactualResult 列表
        """
        if len(records) < 5 or not self.is_llm_available():
            # 小批量或 LLM 不可用，使用串行
            return self.generate_batch(records, progress_callback)

        # 大批量且 LLM 可用，使用异步批量
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(
                    self.generate_batch_async(records, progress_callback)
                )
            finally:
                loop.close()
        except Exception as e:
            logger.error(f"异步批量生成失败: {e}，降级到串行处理")
            return self.generate_batch(records, progress_callback)

    def is_llm_available(self) -> bool:
        """检查 LLM 是否可用"""
        if self._llm_client is None:
            return False
        return self._llm_client.is_available()
