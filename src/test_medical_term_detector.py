"""
医学术语检测器单元测试
"""

import pytest
import sys
import os

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.medical_term_detector import (
    MedicalTermDetector,
    extract_medical_terms,
    build_term_frequency_table,
    identify_template_terms,
    analyze_corpus_medical_terms,
    DISEASE_DICT,
    DRUG_DICT,
    EXAMINATION_DICT,
    SYMPTOM_DICT
)


class TestMedicalTermDetector:
    """MedicalTermDetector 类的测试用例"""

    def test_init_default(self):
        """测试默认初始化"""
        detector = MedicalTermDetector()
        assert detector.template_threshold == 0.8
        assert detector.min_term_length == 2
        assert len(detector.disease_terms) > 0
        assert len(detector.drug_terms) > 0
        assert len(detector.exam_terms) > 0

    def test_init_custom_terms(self):
        """测试自定义术语"""
        custom_diseases = {"新冠肺炎", "新冠感染"}
        detector = MedicalTermDetector(custom_disease_terms=custom_diseases)
        assert "新冠肺炎" in detector.disease_terms
        assert "新冠感染" in detector.disease_terms

    def test_extract_medical_terms_diseases(self):
        """测试提取疾病术语"""
        detector = MedicalTermDetector()
        text = "患者诊断为胃溃疡和十二指肠溃疡"
        result = detector.extract_medical_terms(text)
        assert "胃溃疡" in result["diseases"]
        assert "十二指肠溃疡" in result["diseases"]

    def test_extract_medical_terms_drugs(self):
        """测试提取药物术语"""
        detector = MedicalTermDetector()
        text = "给予泮托拉唑40mg静滴抑酸护胃"
        result = detector.extract_medical_terms(text)
        assert "泮托拉唑" in result["drugs"]

    def test_extract_medical_terms_examinations(self):
        """测试提取检查术语"""
        detector = MedicalTermDetector()
        text = "完善血常规、肝功能、肾功能、心电图检查"
        result = detector.extract_medical_terms(text)
        assert "血常规" in result["examinations"]
        assert "肝功能" in result["examinations"]
        assert "肾功能" in result["examinations"]
        assert "心电图" in result["examinations"]

    def test_extract_medical_terms_symptoms(self):
        """测试提取症状术语"""
        detector = MedicalTermDetector()
        text = "患者有腹痛、腹胀、恶心呕吐症状"
        result = detector.extract_medical_terms(text)
        assert "腹痛" in result["symptoms"]
        assert "腹胀" in result["symptoms"]
        assert "恶心" in result["symptoms"] or "呕吐" in result["symptoms"]

    def test_extract_medical_terms_empty(self):
        """测试空文本"""
        detector = MedicalTermDetector()
        result = detector.extract_medical_terms("")
        assert result["diseases"] == []
        assert result["drugs"] == []
        assert result["examinations"] == []

    def test_extract_medical_terms_no_medical_terms(self):
        """测试无医学术语的文本"""
        detector = MedicalTermDetector()
        text = "这是一个普通的句子，不包含任何医学术语"
        result = detector.extract_medical_terms(text)
        assert result["diseases"] == []
        assert result["drugs"] == []
        assert result["examinations"] == []

    def test_extract_all_terms(self):
        """测试提取所有术语"""
        detector = MedicalTermDetector()
        text = "诊断胃溃疡，给予泮托拉唑治疗"
        result = detector.extract_all_terms(text)
        assert "胃溃疡" in result
        assert "泮托拉唑" in result

    def test_identify_template_terms(self):
        """测试模板术语识别"""
        detector = MedicalTermDetector()
        terms = ["血常规", "尿常规", "胃溃疡", "泮托拉唑"]
        corpus_freq = {
            "血常规": 15,
            "尿常规": 12,
            "胃溃疡": 3,
            "泮托拉唑": 2
        }
        result = detector.identify_template_terms(terms, corpus_freq)
        assert "血常规" in result["template_terms"]
        assert "尿常规" in result["template_terms"]
        assert "胃溃疡" in result["real_terms"]
        assert "泮托拉唑" in result["real_terms"]

    def test_identify_template_terms_empty(self):
        """测试空列表"""
        detector = MedicalTermDetector()
        result = detector.identify_template_terms([], {})
        assert result["template_terms"] == []
        assert result["real_terms"] == []
        assert result["template_ratio"] == 0.0

    def test_is_template_pattern(self):
        """测试模板术语模式判断"""
        detector = MedicalTermDetector()
        assert detector._is_template_pattern("血常规") is True
        assert detector._is_template_pattern("尿常规") is True
        assert detector._is_template_pattern("胃癌") is False

    def test_get_top_template_terms(self):
        """测试获取高频模板术语"""
        detector = MedicalTermDetector()
        detector._term_corpus_freq = {
            "血常规": 100,
            "胃溃疡": 50,
            "泮托拉唑": 30,
            "心电图": 80
        }
        top = detector.get_top_template_terms(3)
        assert top[0] == ("血常规", 100)
        assert top[1] == ("心电图", 80)
        assert top[2] == ("胃溃疡", 50)

    def test_calculate_dept_specificity(self):
        """测试科室特色度计算"""
        detector = MedicalTermDetector()
        detector._dept_term_freq["消化内科"]["胃溃疡"] = 10
        detector._dept_term_freq["消化内科"]["心电图"] = 5

        terms_dict = {
            "diseases": ["胃溃疡", "胃癌"],
            "drugs": [],
            "examinations": [],
            "symptoms": []
        }

        specificity = detector._calculate_dept_specificity("消化内科", terms_dict)
        assert specificity == 50.0  # 2个术语中只有1个匹配

    def test_get_dept_term_stats(self):
        """测试获取科室术语统计"""
        detector = MedicalTermDetector()
        detector._dept_term_freq["心内科"] = {
            "心电图": 20,
            "心肌酶谱": 15,
            "心绞痛": 10
        }

        stats = detector.get_dept_term_stats("心内科")
        assert stats["dept"] == "心内科"
        assert stats["unique_terms"] == 3
        assert ("心电图", 20) in stats["top_terms"]


class TestConvenienceFunctions:
    """便捷函数测试"""

    def test_extract_medical_terms_function(self):
        """测试 extract_medical_terms 函数"""
        text = "诊断胃溃疡，给予泮托拉唑治疗"
        result = extract_medical_terms(text)
        assert "胃溃疡" in result["diseases"]
        assert "泮托拉唑" in result["drugs"]

    def test_identify_template_terms_function(self):
        """测试 identify_template_terms 函数"""
        terms = ["血常规", "胃溃疡"]
        corpus_freq = {"血常规": 15, "胃溃疡": 2}
        result = identify_template_terms(terms, corpus_freq)
        assert "血常规" in result["template_terms"]


class TestMedicalDictionaries:
    """医学词典测试"""

    def test_disease_dict_not_empty(self):
        """测试疾病词典非空"""
        assert len(DISEASE_DICT) > 50

    def test_drug_dict_not_empty(self):
        """测试药物词典非空"""
        assert len(DRUG_DICT) > 30

    def test_examination_dict_not_empty(self):
        """测试检查词典非空"""
        assert len(EXAMINATION_DICT) > 30

    def test_symptom_dict_not_empty(self):
        """测试症状词典非空"""
        assert len(SYMPTOM_DICT) > 30

    def test_common_diseases_present(self):
        """测试常见疾病在词典中"""
        common_diseases = ["高血压", "糖尿病", "肺炎", "胃溃疡", "冠心病"]
        for disease in common_diseases:
            assert disease in DISEASE_DICT, f"{disease} should be in DISEASE_DICT"

    def test_common_drugs_present(self):
        """测试常见药物在词典中"""
        common_drugs = ["阿莫西林", "泮托拉唑", "二甲双胍", "胰岛素"]
        for drug in common_drugs:
            assert drug in DRUG_DICT, f"{drug} should be in DRUG_DICT"

    def test_common_exams_present(self):
        """测试常见检查在词典中"""
        common_exams = ["血常规", "尿常规", "心电图", "胃镜", "CT"]
        for exam in common_exams:
            assert exam in EXAMINATION_DICT, f"{exam} should be in EXAMINATION_DICT"


class TestIntegration:
    """集成测试"""

    def test_full_pipeline_with_mock_data(self):
        """测试完整流程（使用模拟数据）"""
        import pandas as pd

        # 创建模拟病历数据
        mock_records = pd.DataFrame([
            {
                "病历号": "TEST001",
                "科室": "消化内科",
                "章节": {
                    "主诉": {"内容": "反复腹痛伴黑便1月余。", "书写时间": "2026-03-15T08:35:00"},
                    "现病史": {"内容": "患者诊断为胃溃疡，给予泮托拉唑治疗。", "书写时间": "2026-03-15T08:36:00"},
                    "体格检查": {"内容": "腹部平软，血常规正常。", "书写时间": "2026-03-15T08:38:00"},
                }
            },
            {
                "病历号": "TEST002",
                "科室": "心内科",
                "章节": {
                    "主诉": {"内容": "胸闷心悸3天。", "书写时间": "2026-03-15T08:35:00"},
                    "现病史": {"内容": "患者有高血压病史，心电图提示心律失常。", "书写时间": "2026-03-15T08:36:00"},
                    "体格检查": {"内容": "血压偏高，血常规正常。", "书写时间": "2026-03-15T08:38:00"},
                }
            }
        ])

        # 测试 fit_transform
        detector = MedicalTermDetector()
        results = detector.fit_transform(mock_records)

        assert len(results) == 2
        assert results[0]["department"] == "消化内科"
        assert results[1]["department"] == "心内科"
        assert results[0]["term_count"] > 0

        # 测试 analyze_corpus_medical_terms
        corpus_result = analyze_corpus_medical_terms(mock_records)
        assert "global_stats" in corpus_result
        assert "dept_stats" in corpus_result
        assert corpus_result["global_stats"]["total_unique_terms"] > 0

    def test_build_term_frequency_table(self):
        """测试构建术语频率表"""
        import pandas as pd

        mock_records = pd.DataFrame([
            {
                "病历号": "TEST001",
                "科室": "消化内科",
                "章节": {
                    "主诉": {"内容": "胃溃疡诊断。", "书写时间": "2026-03-15T08:35:00"},
                }
            },
            {
                "病历号": "TEST002",
                "科室": "消化内科",
                "章节": {
                    "主诉": {"内容": "胃溃疡复查。", "书写时间": "2026-03-15T08:35:00"},
                }
            }
        ])

        table = build_term_frequency_table(mock_records)
        assert "corpus_freq" in table
        assert "doc_freq" in table
        assert table["corpus_freq"]["胃溃疡"] == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])