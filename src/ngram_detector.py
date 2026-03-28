"""
N-gram 模板短语提取器
从病历语料中提取高频 N-gram（2-gram到5-gram），识别模板特征短语，
计算文档级别的模板短语覆盖率 TCR（Template Coverage Rate）
"""

from typing import List, Dict, Set, Tuple, Optional
from collections import Counter
import pandas as pd

from .preprocessor import preprocess_text, ChineseTokenizer, clean_special_chars
from .config import get_config


def extract_ngrams(text: str, n: int, stopwords: Optional[set] = None) -> List[Tuple[str, ...]]:
    """
    从文本中提取 n-gram。

    Args:
        text: 输入文本
        n: n-gram 的 n 值（2-5）
        stopwords: 停用词集合，如果为 None 则使用默认停用词

    Returns:
        n-gram 元组列表

    Raises:
        ValueError: n 不在 2-5 范围内
    """
    if n < 2 or n > 5:
        raise ValueError(f"n 必须介于 2-5 之间，当前值: {n}")

    if not text:
        return []

    # 预处理文本
    words = preprocess_text(text, stopwords=stopwords, remove_stopwords=True)

    if len(words) < n:
        return []

    # 提取 n-gram
    ngrams = []
    for i in range(len(words) - n + 1):
        ngram = tuple(words[i:i + n])
        ngrams.append(ngram)

    return ngrams


def build_corpus_ngrams(
    records: pd.DataFrame,
    n_range: Tuple[int, int] = (2, 5),
    stopwords: Optional[set] = None
) -> Dict[int, Counter]:
    """
    从全部病历构建全局 N-gram 频率表。

    Args:
        records: 病历 DataFrame
        n_range: n 的范围，默认 (2, 5) 表示 2-gram 到 5-gram
        stopwords: 停用词集合

    Returns:
        字典，键为 n 值，值为该 n-gram 的 Counter 对象（词频统计）
    """
    if n_range[0] < 2 or n_range[1] > 5:
        raise ValueError("n_range 必须在 2-5 范围内")

    # 初始化 Counter 字典
    corpus_ngrams: Dict[int, Counter] = {n: Counter() for n in range(n_range[0], n_range[1] + 1)}

    # 遍历每条病历
    for _, record in records.iterrows():
        # 提取文本内容
        text = _extract_full_text(record)
        if not text:
            continue

        # 对每个 n 值提取 n-gram
        for n in range(n_range[0], n_range[1] + 1):
            ngrams = extract_ngrams(text, n, stopwords=stopwords)
            corpus_ngrams[n].update(ngrams)

    return corpus_ngrams


def _extract_full_text(record: pd.Series) -> str:
    """
    从病历记录中提取完整文本内容。

    Args:
        record: 病历记录 Series

    Returns:
        拼接后的完整文本
    """
    texts = []

    # 处理 sections
    sections = record.get('sections', {})
    if isinstance(sections, dict):
        for section_name, section_data in sections.items():
            if isinstance(section_data, dict):
                content = section_data.get('content', section_data.get('text', ''))
            else:
                content = str(section_data)
            if content:
                texts.append(content)

    # 处理其他可能的文本字段
    text_fields = ['content', 'chief_complaint', 'history_of_present_illness',
                   'past_history', 'physical_examination', 'auxiliary_examination',
                   'diagnosis', 'treatment_plan', 'course_record']
    for field in text_fields:
        if field in record and field != 'sections':
            content = record.get(field, '')
            if content:
                texts.append(str(content))

    return ' '.join(texts)


def detect_template_phrases(
    ngram_freq: Dict[int, Counter],
    threshold: float = 0.7,
    min_count: int = 5,
    doc_count: Optional[int] = None
) -> Dict[int, Set[Tuple[str, ...]]]:
    """
    识别高频模板短语。

    当一个 n-gram 在 corpus 中出现的文档比例超过 threshold 时，
    视为模板候选短语。

    Args:
        ngram_freq: N-gram 频率表（键为 n 值，值为 Counter）
        threshold: 出现频率阈值（默认 0.7，即 70%）
        min_count: 最小出现次数（低于此值不视为模板）
        doc_count: 总文档数（用于计算文档频率），如果为 None 则使用原始频率

    Returns:
        字典，键为 n 值，值为模板短语集合
    """
    if threshold <= 0 or threshold > 1:
        raise ValueError(f"threshold 必须在 0-1 之间，当前值: {threshold}")

    template_phrases: Dict[int, Set[Tuple[str, ...]]] = {}

    for n, counter in ngram_freq.items():
        templates = set()

        # 如果没有提供 doc_count，使用简单频率阈值
        if doc_count is None:
            # 基于语料库总频率判断
            total_docs_estimate = sum(counter.values()) // n
            if total_docs_estimate < min_count:
                total_docs_estimate = min_count

            for ngram, count in counter.items():
                # 频率 = 出现次数 / 总文档数
                freq = count / total_docs_estimate if total_docs_estimate > 0 else 0
                if freq >= threshold and count >= min_count:
                    templates.add(ngram)
        else:
            # 基于文档频率判断
            for ngram, count in counter.items():
                doc_freq = count / doc_count if doc_count > 0 else 0
                if doc_freq >= threshold and count >= min_count:
                    templates.add(ngram)

        template_phrases[n] = templates

    return template_phrases


def calculate_tcr(
    doc_ngrams: Dict[int, List[Tuple[str, ...]]],
    template_phrases: Dict[int, Set[Tuple[str, ...]]]
) -> float:
    """
    计算文档模板覆盖率 TCR（Template Coverage Rate）。

    TCR = 模板短语词数 / 总词数（仅计算 n-gram 范围内的词）

    Args:
        doc_ngrams: 文档的 N-gram 列表（键为 n 值）
        template_phrases: 模板短语集合（键为 n 值）

    Returns:
        TCR 值，范围 0-1
    """
    total_ngrams = 0
    template_ngrams = 0

    for n, ngrams in doc_ngrams.items():
        templates = template_phrases.get(n, set())
        total_ngrams += len(ngrams)
        # 统计模板短语数量
        template_count = sum(1 for ng in ngrams if ng in templates)
        template_ngrams += template_count

    if total_ngrams == 0:
        return 0.0

    tcr = template_ngrams / total_ngrams
    return min(tcr, 1.0)  # 限制在 0-1 范围内


def analyze_document_ngrams(
    record: pd.Series,
    template_phrases: Dict[int, Set[Tuple[str, ...]]],
    n_range: Tuple[int, int] = (2, 5),
    stopwords: Optional[set] = None
) -> Dict:
    """
    分析单个病历文档的 N-gram 特征。

    Args:
        record: 病历记录 Series
        template_phrases: 模板短语集合
        n_range: n 的范围
        stopwords: 停用词集合

    Returns:
        包含分析结果的字典
    """
    # 提取文本
    text = _extract_full_text(record)

    if not text:
        return {
            'record_id': record.get('record_id', 'unknown'),
            'department': record.get('department', 'unknown'),
            'doctor': record.get('doctor', 'unknown'),
            'tcr': 0.0,
            'total_ngrams': {},
            'template_ngrams': {},
            'template_coverage': {}
        }

    # 提取文档的 n-gram
    doc_ngrams: Dict[int, List[Tuple[str, ...]]] = {}
    for n in range(n_range[0], n_range[1] + 1):
        doc_ngrams[n] = extract_ngrams(text, n, stopwords=stopwords)

    # 计算 TCR
    tcr = calculate_tcr(doc_ngrams, template_phrases)

    # 统计各 n 值的详情
    total_ngrams = {}
    template_ngrams = {}
    template_coverage = {}

    for n, ngrams in doc_ngrams.items():
        templates = template_phrases.get(n, set())
        total_ngrams[n] = len(ngrams)
        template_count = sum(1 for ng in ngrams if ng in templates)
        template_ngrams[n] = template_count
        template_coverage[n] = template_count / len(ngrams) if len(ngrams) > 0 else 0.0

    return {
        'record_id': record.get('record_id', 'unknown'),
        'department': record.get('department', 'unknown'),
        'doctor': record.get('doctor', 'unknown'),
        'tcr': tcr,
        'total_ngrams': total_ngrams,
        'template_ngrams': template_ngrams,
        'template_coverage': template_coverage
    }


def analyze_corpus_ngrams(
    records: pd.DataFrame,
    n_range: Tuple[int, int] = (2, 5),
    template_threshold: float = 0.7,
    stopwords: Optional[set] = None
) -> Dict:
    """
    分析整个语料库的 N-gram 特征。

    Args:
        records: 病历 DataFrame
        n_range: n 的范围
        template_threshold: 模板检测阈值
        stopwords: 停用词集合

    Returns:
        包含完整分析结果的字典
    """
    # 构建语料库 N-gram 频率表
    corpus_ngrams = build_corpus_ngrams(records, n_range, stopwords)

    # 检测模板短语
    doc_count = len(records)
    template_phrases = detect_template_phrases(corpus_ngrams, threshold=template_threshold, doc_count=doc_count)

    # 分析每个文档
    doc_results = []
    for _, record in records.iterrows():
        result = analyze_document_ngrams(record, template_phrases, n_range, stopwords)
        doc_results.append(result)

    # 汇总统计
    total_tcr = sum(r['tcr'] for r in doc_results) / len(doc_results) if doc_results else 0.0

    # 各 n-gram 级别的模板短语数量
    template_counts = {n: len(templates) for n, templates in template_phrases.items()}

    # 计算科室级别的 TCR 均值
    dept_tcr = {}
    for result in doc_results:
        dept = result['department']
        if dept not in dept_tcr:
            dept_tcr[dept] = []
        dept_tcr[dept].append(result['tcr'])

    dept_avg_tcr = {
        dept: sum(tcrs) / len(tcrs)
        for dept, tcrs in dept_tcr.items()
    }

    return {
        'corpus_ngrams': corpus_ngrams,
        'template_phrases': template_phrases,
        'template_counts': template_counts,
        'doc_count': doc_count,
        'avg_tcr': total_tcr,
        'doc_results': doc_results,
        'dept_avg_tcr': dept_avg_tcr,
        'n_range': n_range,
        'template_threshold': template_threshold
    }


class NgramDetector:
    """
    N-gram 模板检测器类

    用于检测病历中的模板短语并计算模板覆盖率
    """

    def __init__(
        self,
        n_range: Optional[Tuple[int, int]] = None,
        template_threshold: Optional[float] = None,
        min_template_count: Optional[int] = None,
        stopwords: Optional[set] = None
    ):
        """
        初始化 N-gram 检测器。

        Args:
            n_range: n 的范围（默认从配置读取）
            template_threshold: 模板检测阈值（默认从配置读取）
            min_template_count: 最小模板出现次数（默认从配置读取）
            stopwords: 停用词集合
        """
        config = get_config()
        self.n_range = n_range or config.get_ngram_range()
        self.template_threshold = template_threshold if template_threshold is not None else config.get_ngram_threshold()
        self.min_template_count = min_template_count if min_template_count is not None else config.get_min_template_count()
        self.stopwords = stopwords

        self.corpus_ngrams: Optional[Dict[int, Counter]] = None
        self.template_phrases: Optional[Dict[int, Set[Tuple[str, ...]]]] = None
        self.is_fitted = False

    def fit(self, records: pd.DataFrame) -> 'NgramDetector':
        """
        在病历语料库上拟合模型，提取模板短语。

        Args:
            records: 病历 DataFrame

        Returns:
            self
        """
        # 构建语料库 N-gram 频率表
        self.corpus_ngrams = build_corpus_ngrams(
            records, self.n_range, self.stopwords
        )

        # 检测模板短语
        doc_count = len(records)
        self.template_phrases = detect_template_phrases(
            self.corpus_ngrams,
            threshold=self.template_threshold,
            min_count=self.min_template_count,
            doc_count=doc_count
        )

        self.is_fitted = True
        return self

    def transform(self, records: pd.DataFrame) -> List[Dict]:
        """
        转换病历记录，计算每条的 TCR。

        Args:
            records: 病历 DataFrame

        Returns:
            分析结果列表
        """
        if not self.is_fitted:
            raise RuntimeError("必须先调用 fit() 方法")

        results = []
        for _, record in records.iterrows():
            result = analyze_document_ngrams(
                record, self.template_phrases, self.n_range, self.stopwords
            )
            results.append(result)

        return results

    def fit_transform(self, records: pd.DataFrame) -> List[Dict]:
        """
        拟合并转换病历记录。

        Args:
            records: 病历 DataFrame

        Returns:
            分析结果列表
        """
        self.fit(records)
        return self.transform(records)

    def get_template_phrases_by_n(self, n: int) -> Set[Tuple[str, ...]]:
        """
        获取指定 n 值的模板短语。

        Args:
            n: n-gram 的 n 值

        Returns:
            模板短语集合
        """
        if not self.is_fitted or self.template_phrases is None:
            raise RuntimeError("必须先调用 fit() 方法")

        return self.template_phrases.get(n, set())

    def get_top_template_phrases(self, n: int, top_k: int = 20) -> List[Tuple[Tuple[str, ...], int]]:
        """
        获取指定 n 值的高频模板短语。

        Args:
            n: n-gram 的 n 值
            top_k: 返回前 k 个

        Returns:
            (n-gram, 频率) 元组列表
        """
        if not self.is_fitted or self.corpus_ngrams is None:
            raise RuntimeError("必须先调用 fit() 方法")

        counter = self.corpus_ngrams.get(n, Counter())
        templates = self.template_phrases.get(n, set())

        # 筛选模板短语并排序
        template_counts = [(ng, counter[ng]) for ng in templates]
        template_counts.sort(key=lambda x: x[1], reverse=True)

        return template_counts[:top_k]
