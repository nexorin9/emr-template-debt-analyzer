"""
中文病历文本分词与预处理模块
使用 jieba 分词，对病历文本进行中文分词、停用词过滤、特殊字符清理
"""

import re
import os
from typing import List, Set, Optional

try:
    import jieba
    JIEBA_AVAILABLE = True
except ImportError:
    JIEBA_AVAILABLE = False


# 默认中文停用词表
DEFAULT_STOPWORDS = {
    # 标点符号
    '，', '。', '！', '？', '、', '；', '：', '"', '"', ''', ''', '（', '）',
    '【', '】', '[', ']', '{', '}', '《', '》', '〈', '〉', '「', '」',
    # 助词
    '的', '了', '着', '是', '在', '有', '和', '与', '或', '及', '等',
    '把', '被', '让', '给', '向', '对', '为', '以', '及', '于', '从',
    # 虚词
    '这', '那', '这个', '那个', '这些', '那些', '某', '某些', '各', '每',
    # 常见动词
    '进行', '予以', '给予', '做', '作', '为', '成为', '属于',
    # 副词
    '也', '都', '还', '又', '很', '非常', '特别', '十分', '较', '比较',
    # 量词
    '个', '次', '下', '种', '例', '份', '位', '条', '件', '张', '片',
    # 数字相关
    '一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '百', '千',
    '第一', '第二', '第三', '①', '②', '③', '④', '⑤', '⑥', '⑦', '⑧', '⑨', '⑩',
    # 其他常见无意义词
    '不', '没', '无', '非', '如', '若', '但', '但是', '然而', '因此', '所以',
    '可以', '能够', '会', '能', '应', '应该', '必须', '需', '需要',
    '来', '去', '出', '入', '上', '下', '前', '后', '左', '右', '内', '外',
    '中', '间', '之间', '当中',
    # 病历常见模板词
    '患者', '病人', '病史', '诉', '称', '余', '未见', '未及', '未闻',
    '必要时', '随时', '定期', '继续', '目前', '今日', '当前', '现',
    '一般情况', '精神状态', '饮食睡眠', '二便',
}

# 特殊字符正则
SPECIAL_CHAR_PATTERN = re.compile(r'[^\u4e00-\u9fa5a-zA-Z0-9\s]')
# 多余空白字符正则
WHITESPACE_PATTERN = re.compile(r'\s+')


class ChineseTokenizer:
    """中文分词器封装类"""

    def __init__(self, stopwords: Optional[Set[str]] = None, custom_dict_path: Optional[str] = None):
        """
        初始化中文分词器

        Args:
            stopwords: 停用词集合，如果为 None 则使用默认停用词
            custom_dict_path: 自定义词典路径（可选）
        """
        self.stopwords = stopwords if stopwords is not None else DEFAULT_STOPWORDS.copy()

        if JIEBA_AVAILABLE:
            # 加载自定义词典（如果提供）
            if custom_dict_path and os.path.exists(custom_dict_path):
                jieba.load_userdict(custom_dict_path)
        else:
            # 如果 jieba 不可用，使用简单的字符级分词
            pass

    def tokenize(self, text: str) -> List[str]:
        """
        对文本进行分词

        Args:
            text: 输入文本

        Returns:
            分词后的词语列表
        """
        if not text or not isinstance(text, str):
            return []

        if JIEBA_AVAILABLE:
            # 使用 jieba 分词
            words = list(jieba.cut(text))
        else:
            # 降级：简单的字符级分词（仅用于无 jieba 的环境）
            words = list(text)

        # 过滤空白词
        words = [w.strip() for w in words if w.strip()]
        return words

    def tokenize_with_pos(self, text: str) -> List[tuple]:
        """
        对文本进行分词并标注词性

        Args:
            text: 输入文本

        Returns:
            (词语, 词性) 元组列表
        """
        if not text or not isinstance(text, str):
            return []

        if JIEBA_AVAILABLE:
            words = list(jieba.posseg.cut(text))
            return [(w.word, w.flag) for w in words]
        else:
            # 降级方案
            return [(c, 'x') for c in text if c.strip()]

    def filter_stopwords(self, words: List[str]) -> List[str]:
        """
        过滤停用词

        Args:
            words: 词语列表

        Returns:
            过滤后的词语列表
        """
        return [w for w in words if w not in self.stopwords and len(w.strip()) > 0]

    def add_stopwords(self, words: List[str]) -> None:
        """
        添加停用词

        Args:
            words: 要添加的停用词列表
        """
        self.stopwords.update(words)

    def remove_stopwords(self, words: List[str]) -> List[str]:
        """
        移除指定词语（从停用词表中）

        Args:
            words: 要移除的停用词列表
        """
        self.stopwords.difference_update(words)


def load_stopwords(stopwords_path: Optional[str] = None) -> Set[str]:
    """
    加载停用词表

    Args:
        stopwords_path: 停用词文件路径，每行一个停用词

    Returns:
        停用词集合
    """
    stopwords = DEFAULT_STOPWORDS.copy()

    if stopwords_path and os.path.exists(stopwords_path):
        try:
            with open(stopwords_path, 'r', encoding='utf-8') as f:
                for line in f:
                    word = line.strip()
                    if word and not word.startswith('#'):
                        stopwords.add(word)
        except Exception as e:
            print(f"警告：加载停用词文件失败: {e}")

    return stopwords


def clean_special_chars(text: str) -> str:
    """
    清理特殊字符

    Args:
        text: 输入文本

    Returns:
        清理后的文本
    """
    if not text:
        return ""

    # 替换特殊字符为空格（保留中文、数字、字母）
    cleaned = SPECIAL_CHAR_PATTERN.sub(' ', text)
    # 合并多余空白
    cleaned = WHITESPACE_PATTERN.sub(' ', cleaned)
    return cleaned.strip()


def preprocess_text(text: str, stopwords: Optional[Set[str]] = None,
                   remove_stopwords: bool = True) -> List[str]:
    """
    对文本进行预处理：分词 + 去停用词 + 清理特殊字符

    Args:
        text: 输入文本
        stopwords: 停用词集合，None 则使用默认停用词
        remove_stopwords: 是否移除停用词

    Returns:
        预处理后的词语列表
    """
    if not text:
        return []

    # 清理特殊字符
    cleaned_text = clean_special_chars(text)

    # 分词
    tokenizer = ChineseTokenizer(stopwords=stopwords)
    words = tokenizer.tokenize(cleaned_text)

    # 去停用词
    if remove_stopwords:
        words = tokenizer.filter_stopwords(words)

    return words


def preprocess_records(records: List[dict], text_field: str = 'content',
                       stopwords: Optional[Set[str]] = None,
                       remove_stopwords: bool = True) -> List[List[str]]:
    """
    批量预处理病历记录

    Args:
        records: 病历记录列表，每条记录为 dict
        text_field: 文本字段名（默认为 'content'）
        stopwords: 停用词集合
        remove_stopwords: 是否移除停用词

    Returns:
        预处理后的词语列表（每个记录对应一个列表）
    """
    results = []

    for record in records:
        # 支持多种可能的文本字段名
        text = record.get(text_field, '')
        if not text:
            # 尝试从 sections 中提取
            sections = record.get('sections', {})
            if isinstance(sections, dict):
                text = ' '.join(str(v) for v in sections.values() if v)

        processed = preprocess_text(text, stopwords=stopwords, remove_stopwords=remove_stopwords)
        results.append(processed)

    return results


def preprocess_record_full(record: dict, stopwords: Optional[Set[str]] = None) -> dict:
    """
    对单条病历记录进行完整预处理

    处理所有章节，返回处理后的记录

    Args:
        record: 病历记录
        stopwords: 停用词集合

    Returns:
        预处理后的病历记录（包含 original_texts 和 processed_texts）
    """
    result = record.copy()
    tokenizer = ChineseTokenizer(stopwords=stopwords)

    original_texts = {}
    processed_texts = {}

    # 处理主文本字段
    for field in ['content', 'chief_complaint', 'history_of_present_illness',
                  'past_history', 'physical_examination', 'auxiliary_examination',
                  'diagnosis', 'treatment_plan', 'course_record']:
        text = record.get(field, '')
        if text:
            original_texts[field] = text
            cleaned = clean_special_chars(text)
            words = tokenizer.tokenize(cleaned)
            words = tokenizer.filter_stopwords(words)
            processed_texts[field] = words

    # 处理章节
    sections = record.get('sections', {})
    if isinstance(sections, dict):
        for section_name, section_content in sections.items():
            if isinstance(section_content, dict):
                text = section_content.get('content', section_content.get('text', ''))
            else:
                text = str(section_content)
            if text:
                original_texts[f'section_{section_name}'] = text
                cleaned = clean_special_chars(text)
                words = tokenizer.tokenize(cleaned)
                words = tokenizer.filter_stopwords(words)
                processed_texts[f'section_{section_name}'] = words

    result['original_texts'] = original_texts
    result['processed_texts'] = processed_texts

    return result


# 便捷函数：全局默认预处理器
_default_tokenizer = None


def get_default_tokenizer() -> ChineseTokenizer:
    """获取全局默认分词器（延迟初始化）"""
    global _default_tokenizer
    if _default_tokenizer is None:
        _default_tokenizer = ChineseTokenizer()
    return _default_tokenizer


def quick_preprocess(text: str) -> List[str]:
    """
    快速预处理（使用默认停用词）

    Args:
        text: 输入文本

    Returns:
        预处理后的词语列表
    """
    tokenizer = get_default_tokenizer()
    cleaned = clean_special_chars(text)
    words = tokenizer.tokenize(cleaned)
    words = tokenizer.filter_stopwords(words)
    return words