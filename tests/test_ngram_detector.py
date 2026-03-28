"""
N-gram 检测器单元测试
"""

import pytest
from collections import Counter
from src.ngram_detector import (
    extract_ngrams,
    build_corpus_ngrams,
    detect_template_phrases,
    calculate_tcr,
    analyze_document_ngrams,
    analyze_corpus_ngrams,
    NgramDetector
)


class TestExtractNgrams:
    """测试 extract_ngrams 函数"""

    def test_extract_bigram_basic(self):
        """测试基本 bigram 提取"""
        text = "患者男性58岁反复腹痛"
        result = extract_ngrams(text, 2)
        expected = [
            ("患者", "男性"),
            ("男性", "58岁"),
            ("58岁", "反复"),
            ("反复", "腹痛")
        ]
        assert len(result) >= 4  # 分词结果可能有差异

    def test_extract_trigram(self):
        """测试 trigram 提取"""
        text = "患者男性58岁反复腹痛伴黑便"
        result = extract_ngrams(text, 3)
        assert len(result) >= 3

    def test_extract_4gram(self):
        """测试 4-gram 提取"""
        text = "患者男性58岁反复腹痛伴黑便1月余"
        result = extract_ngrams(text, 4)
        assert len(result) >= 2

    def test_extract_5gram(self):
        """测试 5-gram 提取"""
        text = "患者男性58岁反复腹痛伴黑便1月余入院"
        result = extract_ngrams(text, 5)
        assert len(result) >= 1

    def test_empty_text(self):
        """测试空文本"""
        result = extract_ngrams("", 2)
        assert result == []

    def test_short_text(self):
        """测试文本长度小于 n"""
        result = extract_ngrams("患者", 3)
        assert result == []

    def test_invalid_n(self):
        """测试无效的 n 值"""
        with pytest.raises(ValueError):
            extract_ngrams("患者男性58岁", 1)
        with pytest.raises(ValueError):
            extract_ngrams("患者男性58岁", 6)


class TestBuildCorpusNgrams:
    """测试 build_corpus_ngrams 函数"""

    def test_build_ngrams_from_dataframe(self):
        """测试从 DataFrame 构建 N-gram 频率表"""
        import pandas as pd

        data = [
            {
                'record_id': 'EMR001',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '反复腹痛1月余'},
                    '现病史': {'content': '患者1月前出现上腹部隐痛'}
                }
            },
            {
                'record_id': 'EMR002',
                'department': '心内科',
                'sections': {
                    '主诉': {'content': '胸闷气短3天'},
                    '现病史': {'content': '患者3天前出现胸闷症状'}
                }
            }
        ]
        df = pd.DataFrame(data)

        result = build_corpus_ngrams(df, (2, 3))

        assert 2 in result
        assert 3 in result
        assert isinstance(result[2], Counter)
        assert isinstance(result[3], Counter)

    def test_n_range_validation(self):
        """测试 n_range 范围验证"""
        import pandas as pd

        df = pd.DataFrame([
            {'record_id': 'EMR001', 'sections': {'主诉': {'content': '测试文本'}}}
        ])

        with pytest.raises(ValueError):
            build_corpus_ngrams(df, (1, 5))  # n 不能小于 2

        with pytest.raises(ValueError):
            build_corpus_ngrams(df, (2, 6))  # n 不能大于 5


class TestDetectTemplatePhrases:
    """测试 detect_template_phrases 函数"""

    def test_detect_template_with_threshold(self):
        """测试模板短语检测"""
        # 模拟频率表：2-gram 中 ("患者", "男性") 出现 100 次，总文档约 100 篇
        ngram_freq = {
            2: Counter({
                ("患者", "男性"): 100,
                ("腹痛", "伴"): 10
            })
        }

        result = detect_template_phrases(ngram_freq, threshold=0.7, doc_count=100)

        assert 2 in result
        assert ("患者", "男性") in result[2]

    def test_min_count_filter(self):
        """测试最小出现次数过滤"""
        ngram_freq = {
            2: Counter({
                ("罕见", "词汇"): 3,  # 出现次数少于 min_count
                ("常见", "模板"): 50
            })
        }

        result = detect_template_phrases(
            ngram_freq,
            threshold=0.1,
            min_count=5,
            doc_count=100
        )

        assert ("罕见", "词汇") not in result[2]
        assert ("常见", "模板") in result[2]

    def test_invalid_threshold(self):
        """测试无效阈值"""
        ngram_freq = {2: Counter({("患者", "男性"): 10})}

        with pytest.raises(ValueError):
            detect_template_phrases(ngram_freq, threshold=1.5)


class TestCalculateTCR:
    """测试 calculate_tcr 函数"""

    def test_calculate_tcr_basic(self):
        """测试基本 TCR 计算"""
        doc_ngrams = {
            2: [("患者", "男性"), ("男性", "58岁"), ("患者", "男性"), ("58岁", "腹痛")]
        }
        template_phrases = {
            2: {("患者", "男性")}  # 1 个模板短语但出现2次
        }

        tcr = calculate_tcr(doc_ngrams, template_phrases)

        # 4 个 n-gram，"患者男性"出现2次
        assert abs(tcr - 0.5) < 0.01

    def test_calculate_tcr_all_template(self):
        """测试全部是模板的情况"""
        doc_ngrams = {
            2: [("患者", "男性"), ("男性", "58岁")]
        }
        template_phrases = {
            2: {("患者", "男性"), ("男性", "58岁")}
        }

        tcr = calculate_tcr(doc_ngrams, template_phrases)
        assert tcr == 1.0

    def test_calculate_tcr_no_template(self):
        """测试没有模板的情况"""
        doc_ngrams = {
            2: [("罕见", "词汇"), ("特殊", "腹痛")]
        }
        template_phrases = {
            2: {("患者", "男性")}
        }

        tcr = calculate_tcr(doc_ngrams, template_phrases)
        assert tcr == 0.0

    def test_calculate_tcr_empty(self):
        """测试空文档"""
        doc_ngrams = {2: []}
        template_phrases = {2: {("患者", "男性")}}

        tcr = calculate_tcr(doc_ngrams, template_phrases)
        assert tcr == 0.0


class TestAnalyzeDocumentNgrams:
    """测试 analyze_document_ngrams 函数"""

    def test_analyze_document(self):
        """测试文档分析"""
        import pandas as pd

        record = pd.Series({
            'record_id': 'EMR001',
            'department': '消化内科',
            'doctor': '张主任',
            'sections': {
                '主诉': {'content': '反复腹痛1月余'},
                '现病史': {'content': '患者1月前出现上腹部隐痛'}
            }
        })

        template_phrases = {
            2: {("患者", "1月前")},
            3: set()
        }

        result = analyze_document_ngrams(record, template_phrases, (2, 3))

        assert result['record_id'] == 'EMR001'
        assert result['department'] == '消化内科'
        assert result['doctor'] == '张主任'
        assert 'tcr' in result
        assert 'total_ngrams' in result
        assert 2 in result['total_ngrams']


class TestNgramDetector:
    """测试 NgramDetector 类"""

    def test_ngram_detector_init(self):
        """测试初始化"""
        detector = NgramDetector(n_range=(2, 4), template_threshold=0.8)

        assert detector.n_range == (2, 4)
        assert detector.template_threshold == 0.8
        assert not detector.is_fitted

    def test_ngram_detector_fit(self):
        """测试 fit 方法"""
        import pandas as pd

        data = [
            {
                'record_id': 'EMR001',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '反复腹痛1月余伴黑便'},
                    '现病史': {'content': '患者1月前出现上腹部隐痛伴黑便'}
                }
            },
            {
                'record_id': 'EMR002',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '腹胀2周'},
                    '现病史': {'content': '患者2周前开始腹胀'}
                }
            }
        ]
        df = pd.DataFrame(data)

        detector = NgramDetector(n_range=(2, 3))
        detector.fit(df)

        assert detector.is_fitted
        assert detector.corpus_ngrams is not None
        assert detector.template_phrases is not None

    def test_ngram_detector_transform(self):
        """测试 transform 方法"""
        import pandas as pd

        data = [
            {
                'record_id': 'EMR001',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '反复腹痛1月余'},
                    '现病史': {'content': '患者1月前出现上腹部隐痛'}
                }
            }
        ]
        df = pd.DataFrame(data)

        detector = NgramDetector(n_range=(2, 3))
        detector.fit(df)
        results = detector.transform(df)

        assert len(results) == 1
        assert 'tcr' in results[0]
        assert 'record_id' in results[0]

    def test_ngram_detector_fit_transform(self):
        """测试 fit_transform 方法"""
        import pandas as pd

        data = [
            {
                'record_id': 'EMR001',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '反复腹痛1月余'},
                    '现病史': {'content': '患者1月前出现上腹部隐痛'}
                }
            }
        ]
        df = pd.DataFrame(data)

        detector = NgramDetector(n_range=(2, 3))
        results = detector.fit_transform(df)

        assert detector.is_fitted
        assert len(results) == 1

    def test_get_template_phrases_by_n(self):
        """测试获取特定 n 值的模板短语"""
        import pandas as pd

        data = [
            {
                'record_id': 'EMR001',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '反复腹痛1月余反复腹痛'}
                }
            }
        ]
        df = pd.DataFrame(data)

        detector = NgramDetector(n_range=(2, 3), template_threshold=0.5)
        detector.fit(df)

        phrases = detector.get_template_phrases_by_n(2)
        assert isinstance(phrases, set)

    def test_get_top_template_phrases(self):
        """测试获取高频模板短语"""
        import pandas as pd

        data = [
            {
                'record_id': 'EMR001',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '反复腹痛1月余'},
                    '现病史': {'content': '患者1月前出现上腹部隐痛'}
                }
            },
            {
                'record_id': 'EMR002',
                'department': '消化内科',
                'sections': {
                    '主诉': {'content': '腹胀2周'},
                    '现病史': {'content': '患者2周前开始腹胀'}
                }
            },
            {
                'record_id': 'EMR003',
                'department': '心内科',
                'sections': {
                    '主诉': {'content': '胸闷3天'},
                    '现病史': {'content': '患者3天前出现胸闷'}
                }
            }
        ]
        df = pd.DataFrame(data)

        detector = NgramDetector(n_range=(2, 3), template_threshold=0.3)
        detector.fit(df)

        top_phrases = detector.get_top_template_phrases(2, top_k=5)
        assert len(top_phrases) <= 5
        assert all(isinstance(p, tuple) for p in top_phrases)


class TestIntegration:
    """集成测试"""

    def test_full_analysis_pipeline(self):
        """测试完整分析流程"""
        import pandas as pd

        # 创建测试数据
        data = []
        for i in range(5):
            data.append({
                'record_id': f'EMR{i:03d}',
                'department': '消化内科' if i < 3 else '心内科',
                'sections': {
                    '主诉': {'content': f'症状描述{i}'},
                    '现病史': {'content': f'病史详情{i}，患者1月前出现症状'}
                }
            })

        df = pd.DataFrame(data)

        # 使用检测器进行分析
        detector = NgramDetector(n_range=(2, 3), template_threshold=0.4)
        corpus_result = analyze_corpus_ngrams(df, n_range=(2, 3), template_threshold=0.4)

        assert 'corpus_ngrams' in corpus_result
        assert 'template_phrases' in corpus_result
        assert 'doc_results' in corpus_result
        assert 'avg_tcr' in corpus_result
        assert len(corpus_result['doc_results']) == 5


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
