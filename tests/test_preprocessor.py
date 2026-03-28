"""
preprocessor.py 单元测试
"""

import pytest
import os
import sys

# 添加项目根目录到 path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.preprocessor import (
    ChineseTokenizer,
    load_stopwords,
    clean_special_chars,
    preprocess_text,
    preprocess_records,
    preprocess_record_full,
    quick_preprocess,
    DEFAULT_STOPWORDS,
)


class TestChineseTokenizer:
    """ChineseTokenizer 类测试"""

    def test_tokenize_basic(self):
        """测试基本分词功能"""
        tokenizer = ChineseTokenizer()
        text = "患者男性，65岁，因腹痛入院"
        words = tokenizer.tokenize(text)
        assert len(words) > 0
        assert "患者" in words or "男性" in words or "65" in words or "腹痛" in words

    def test_tokenize_empty(self):
        """测试空文本"""
        tokenizer = ChineseTokenizer()
        assert tokenizer.tokenize("") == []
        assert tokenizer.tokenize(None) == []
        assert tokenizer.tokenize("   ") == []

    def test_tokenize_with_custom_stopwords(self):
        """测试自定义停用词（tokenize本身不过滤停用词，需要手动调用filter_stopwords）"""
        custom_stopwords = {"患者", "男性"}
        tokenizer = ChineseTokenizer(stopwords=custom_stopwords)
        words = tokenizer.tokenize("患者男性65岁")
        # tokenize 返回所有词（包括停用词），停用词过滤需要调用 filter_stopwords
        assert "患者" in words  # tokenize 不过滤
        assert "男性" in words  # tokenize 不过滤
        filtered = tokenizer.filter_stopwords(words)
        # 过滤后停用词应被移除
        assert "患者" not in filtered
        assert "男性" not in filtered

    def test_filter_stopwords(self):
        """测试停用词过滤"""
        tokenizer = ChineseTokenizer()
        words = ["患者", "男性", "65", "岁", "的", "和"]
        filtered = tokenizer.filter_stopwords(words)
        # "患者"在DEFAULT_STOPWORDS中，应被过滤
        # "男性"不在DEFAULT_STOPWORDS中，应保留
        assert "的" in DEFAULT_STOPWORDS
        assert "和" in DEFAULT_STOPWORDS
        assert "患者" not in filtered  # "患者"是默认停用词，应被过滤
        assert "男性" in filtered  # "男性"不是停用词，应保留
        assert "65" in filtered  # 数字应保留
        assert "岁" in filtered  # "岁"不是停用词，应保留

    def test_add_stopwords(self):
        """测试添加停用词"""
        tokenizer = ChineseTokenizer()
        initial_size = len(tokenizer.stopwords)
        tokenizer.add_stopwords(["测试词1", "测试词2"])
        assert len(tokenizer.stopwords) == initial_size + 2
        assert "测试词1" in tokenizer.stopwords
        assert "测试词2" in tokenizer.stopwords

    def test_remove_stopwords(self):
        """测试移除停用词"""
        custom = {"测试词1", "测试词2"}
        tokenizer = ChineseTokenizer(stopwords=custom)
        tokenizer.remove_stopwords(["测试词1"])
        assert "测试词1" not in tokenizer.stopwords
        assert "测试词2" in tokenizer.stopwords

    def test_tokenize_english(self):
        """测试英文分词"""
        tokenizer = ChineseTokenizer()
        text = "blood pressure is normal"
        words = tokenizer.tokenize(text)
        # jieba 对英文按字符/词分
        assert len(words) > 0

    def test_tokenize_numbers(self):
        """测试数字处理"""
        tokenizer = ChineseTokenizer()
        text = "体温36.5度，心率80次/分"
        words = tokenizer.tokenize(text)
        assert len(words) > 0


class TestCleanSpecialChars:
    """特殊字符清理测试"""

    def test_clean_basic(self):
        """测试基本清理"""
        text = "患者姓名：张三，【测试】"
        cleaned = clean_special_chars(text)
        assert "【" not in cleaned
        assert "】" not in cleaned
        assert "张" in cleaned or "三" in cleaned

    def test_clean_whitespace(self):
        """测试空白字符合并"""
        text = "患者    男性   65岁"
        cleaned = clean_special_chars(text)
        assert "    " not in cleaned
        assert cleaned == "患者 男性 65岁"

    def test_clean_empty(self):
        """测试空输入"""
        assert clean_special_chars("") == ""
        assert clean_special_chars(None) == ""

    def test_clean_chinese_chars(self):
        """测试保留中文字符"""
        text = "这是一个中文测试句子"
        cleaned = clean_special_chars(text)
        assert cleaned == text


class TestLoadStopwords:
    """停用词加载测试"""

    def test_default_stopwords(self):
        """测试默认停用词"""
        stopwords = load_stopwords()
        assert len(stopwords) > 0
        assert "的" in stopwords
        assert "了" in stopwords
        assert "，" in stopwords

    def test_load_from_file(self):
        """测试从文件加载停用词"""
        # 创建临时停用词文件
        temp_file = "temp_test_stopwords.txt"
        with open(temp_file, 'w', encoding='utf-8') as f:
            f.write("测试停用词1\n")
            f.write("测试停用词2\n")
            f.write("# 这是注释\n")

        stopwords = load_stopwords(temp_file)
        assert "测试停用词1" in stopwords
        assert "测试停用词2" in stopwords
        assert "#" not in str(stopwords)  # 注释不应被加载

        # 清理
        os.remove(temp_file)

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件（应使用默认停用词）"""
        stopwords = load_stopwords("nonexistent_file.txt")
        assert "的" in stopwords  # 默认停用词仍应存在


class TestPreprocessText:
    """文本预处理测试"""

    def test_preprocess_basic(self):
        """测试基本预处理"""
        text = "患者男性，65岁，因腹痛入院。"
        result = preprocess_text(text)
        assert isinstance(result, list)
        assert len(result) > 0
        # 标点符号应被移除
        for word in result:
            assert "，" not in word
            assert "。" not in word

    def test_preprocess_with_custom_stopwords(self):
        """测试自定义停用词预处理"""
        custom = {"患者", "男性"}
        result = preprocess_text("患者男性65岁", stopwords=custom, remove_stopwords=True)
        assert "患者" not in result
        assert "男性" not in result

    def test_preprocess_no_remove_stopwords(self):
        """测试不移除停用词"""
        result = preprocess_text("患者的", stopwords=None, remove_stopwords=False)
        assert "的" in result

    def test_preprocess_empty(self):
        """测试空文本预处理"""
        assert preprocess_text("") == []
        assert preprocess_text("   ") == []
        assert preprocess_text(None) == []


class TestPreprocessRecords:
    """批量记录预处理测试"""

    def test_preprocess_records_basic(self):
        """测试批量预处理基本功能"""
        records = [
            {"content": "患者男性，65岁。"},
            {"content": "患者女性，58岁。"},
        ]
        results = preprocess_records(records, text_field="content")
        assert len(results) == 2
        assert all(isinstance(r, list) for r in results)

    def test_preprocess_records_sections(self):
        """测试从章节提取文本"""
        records = [
            {
                "sections": {
                    "主诉": "腹痛3天",
                    "现病史": "患者3天前开始腹痛",
                }
            }
        ]
        results = preprocess_records(records, text_field="content")
        assert len(results) == 1
        # 应该合并两个章节的内容
        assert len(results[0]) > 0

    def test_preprocess_records_empty(self):
        """测试空记录列表"""
        results = preprocess_records([])
        assert results == []


class TestPreprocessRecordFull:
    """完整记录预处理测试"""

    def test_preprocess_record_full(self):
        """测试完整记录预处理"""
        record = {
            "record_id": "EMR001",
            "content": "患者男性，65岁",
            "sections": {
                "主诉": {"content": "腹痛3天"},
                "现病史": {"content": "患者3天前开始腹痛"},
            }
        }
        result = preprocess_record_full(record)
        assert "original_texts" in result
        assert "processed_texts" in result
        assert "content" in result["original_texts"]  # 主文本字段
        assert "section_主诉" in result["original_texts"]  # sections 存储为 section_xxx
        assert "section_主诉" in result["processed_texts"]


class TestQuickPreprocess:
    """快速预处理测试"""

    def test_quick_preprocess(self):
        """测试快速预处理函数"""
        result = quick_preprocess("患者男性，65岁，因腹痛入院。")
        assert isinstance(result, list)
        assert len(result) > 0
        # 标点符号应被清理
        for word in result:
            assert "，" not in word
            assert "。" not in word

    def test_quick_preprocess_empty(self):
        """测试空文本"""
        assert quick_preprocess("") == []
        assert quick_preprocess(None) == []


if __name__ == "__main__":
    pytest.main([__file__, "-v"])