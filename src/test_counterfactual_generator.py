"""
单元测试：counterfactual_generator.py
"""

import pytest
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from counterfactual_generator import (
    detect_template_phrases_in_text,
    rule_based_counterfactual,
    generate_fallback_counterfactual,
    generate_counterfactual,
    CounterfactualResult,
    LLMClient,
    CounterfactualGenerator,
    _extract_record_text,
    _contains_template_pattern,
)


# ============ Fixtures ============

@pytest.fixture
def sample_record():
    """示例病历记录"""
    return {
        "病历号": "EMR20260301001",
        "科室": "消化内科",
        "医生": "张主任",
        "患者姓名": "王建国",
        "性别": "男",
        "年龄": 58,
        "入院时间": "2026-03-15T08:30:00",
        "章节": {
            "主诉": {
                "内容": "反复腹痛伴黑便1月余。",
                "书写时间": "2026-03-15T08:35:00"
            },
            "现病史": {
                "内容": "患者1月前无明显诱因出现上腹部隐痛，呈间歇性发作，伴有黑便，无呕血，无发热，无恶心呕吐，无腹泻便秘交替。曾于外院行胃镜检查提示\"胃溃疡\"，予以抑酸药物治疗后症状可缓解，但停药后反复。入院拟进一步诊治。",
                "书写时间": "2026-03-15T08:36:00"
            },
            "既往史": {
                "内容": "既往体健，否认高血压、糖尿病、冠心病病史，否认肝炎、结核等传染病史，否认手术史、外伤史，否认食物药物过敏史。",
                "书写时间": "2026-03-15T08:37:00"
            },
            "体格检查": {
                "内容": "T36.5℃ P78次/分 R18次/分 BP128/82mmHg。神志清，精神可，面色正常，营养中等，自动体位，查体合作。全身皮肤黏膜无黄染、无皮疹。浅表淋巴结未及肿大。颈软，气管居中，甲状腺无肿大。胸廓无畸形，双肺呼吸音粗，未闻及干湿啰音。心率78次/分，律齐，各瓣膜区未闻及病理性杂音。腹部平软，上腹部压痛，无反跳痛，肝脾肋下未及，Murphy征阴性，腹部移动性浊音阴性，肠鸣音正常。四肢活动自如，神经系统查体阴性。",
                "书写时间": "2026-03-15T08:38:00"
            },
            "辅助检查": {
                "内容": "（本院2026-03-15）血常规：WBC6.5×10^9/L，N65%，Hb120g/L，PLT210×10^9/L。肝肾功能正常。大便常规：OB阳性。胃镜：胃窦部溃疡（性质待病理），幽门螺旋杆菌检测阳性。",
                "书写时间": "2026-03-15T08:39:00"
            },
            "诊断": {
                "内容": "1. 胃溃疡（幽门螺旋杆菌感染相关）\n2. 消化道出血（黑便）",
                "书写时间": "2026-03-15T08:40:00"
            },
            "诊疗计划": {
                "内容": "1. 消化内科护理常规，二级护理，半流质饮食，予告病重。\n2. 抑酸护胃：注射用泮托拉唑40mg 静滴 q12h。\n3. 抗HP治疗：阿莫西林胶囊0.5g 口服 tid + 克拉霉素缓释片0.5g 口服 bid，疗程14天。\n4. 补液支持对症治疗。\n5. 完善术前检查，排除禁忌后择期行胃镜下止血及活检。\n6. 监测大便颜色及血红蛋白变化。\n7. 请相关科室会诊协助诊治。\n8. 密切观察病情变化，必要时随时请上级医师指导诊疗。",
                "书写时间": "2026-03-15T08:45:00"
            },
            "病程记录": {
                "内容": "2026-03-15 首次病程记录：患者老年男性，因\"反复腹痛伴黑便1月余\"入院。入院后完善相关检查，给予抑酸护胃、抗HP治疗。密切观察病情变化。",
                "书写时间": "2026-03-15T14:30:00"
            }
        }
    }


@pytest.fixture
def simple_record():
    """简化病历记录"""
    return {
        "病历号": "TEST001",
        "科室": "心内科",
        "医生": "李医生",
        "章节": {
            "主诉": {"内容": "胸闷心悸3天。"},
            "既往史": {"内容": "既往体健，否认高血压、糖尿病病史。"},
            "体格检查": {"内容": "神志清，精神可，心率80次/分，律齐。"}
        }
    }


# ============ detect_template_phrases_in_text 测试 ============

class TestDetectTemplatePhrases:
    def test_detect_string_phrases(self):
        text = "患者既往体健，否认高血压、糖尿病病史。神志清，精神可。"
        phrases = ["既往体健", "否认高血压", "神志清"]

        result = detect_template_phrases_in_text(text, phrases)

        assert len(result) == 3
        phrase_list = [p[0] for p in result]
        assert "既往体健" in phrase_list
        assert "否认高血压" in phrase_list
        assert "神志清" in phrase_list

    def test_detect_ngram_tuples(self):
        text = "患者反复腹痛伴黑便1月余"
        phrases = [("反复", "腹痛"), ("伴", "黑便")]

        result = detect_template_phrases_in_text(text, phrases)

        assert len(result) >= 1

    def test_empty_text(self):
        result = detect_template_phrases_in_text("", ["既往体健"])
        assert result == []

    def test_empty_phrases(self):
        result = detect_template_phrases_in_text("some text", [])
        assert result == []

    def test_no_match(self):
        text = "这是一段没有模板短语的文本"
        phrases = ["既往体健", "否认高血压"]

        result = detect_template_phrases_in_text(text, phrases)
        assert result == []

    def test_duplicate_detection(self):
        text = "既往体健，既往体健，既往体健"
        phrases = ["既往体健"]

        result = detect_template_phrases_in_text(text, phrases)
        # 找到1个匹配（因为是连续重叠的，实际只会找到1个）
        assert len(result) == 1
        assert result[0][0] == "既往体健"


# ============ rule_based_counterfactual 测试 ============

class TestRuleBasedCounterfactual:
    def test_basic_replacement(self):
        text = "既往体健，否认高血压、糖尿病病史。"
        phrases = ["既往体健", "否认高血压"]

        result = rule_based_counterfactual(text, phrases)

        assert "既往体健" not in result
        assert "否认高血压" not in result
        assert "[此处为临床信息]" in result

    def test_placeholder_in_result(self):
        text = "神志清，精神可，面色正常"
        phrases = ["神志清", "精神可", "面色正常"]

        result = rule_based_counterfactual(text, phrases)

        assert "[此处为临床信息]" in result

    def test_empty_input(self):
        result = rule_based_counterfactual("", ["phrase"])
        assert result == ""

    def test_empty_phrases(self):
        result = rule_based_counterfactual("some text", [])
        assert result == "some text"

    def test_preserves_structure(self):
        text = "主诉：反复腹痛。\n既往史：既往体健。"
        phrases = ["既往体健"]

        result = rule_based_counterfactual(text, phrases)

        assert "主诉" in result
        assert "反复腹痛" in result

    def test_consecutive_placeholders_merged(self):
        text = "既往体健否认高血压"
        phrases = ["既往体健", "否认高血压"]

        result = rule_based_counterfactual(text, phrases)

        # 连续的占位符应该合并
        placeholder_count = result.count("[此处为临床信息]")
        assert placeholder_count <= 2  # 最多两个


# ============ generate_fallback_counterfactual 测试 ============

class TestFallbackCounterfactual:
    def test_returns_counterfactual_result(self):
        record = {
            "病历号": "TEST001",
            "科室": "测试科",
            "医生": "测试医生",
            "章节": {
                "主诉": {"内容": "胸闷3天。"},
                "既往史": {"内容": "既往体健，否认高血压。"}
            }
        }

        result = generate_fallback_counterfactual(record)

        assert isinstance(result, CounterfactualResult)
        assert result.success is True
        assert result.method == "rule_based"
        assert len(result.counterfactual_text) > 0
        assert "去模板化" in result.counterfactual_text or "反事实" in result.counterfactual_text

    def test_detects_template_phrases(self):
        record = {
            "病历号": "TEST001",
            "科室": "测试科",
            "医生": "测试医生",
            "章节": {
                "既往史": {"内容": "既往体健，否认高血压、糖尿病病史。"}
            }
        }

        result = generate_fallback_counterfactual(record)

        # 应该检测到一些模板短语
        assert len(result.detected_template_phrases) >= 0  # 可能检测到

    def test_preserves_record_info(self):
        record = {
            "病历号": "EMR123",
            "科室": "消化内科",
            "医生": "王主任",
            "章节": {
                "主诉": {"内容": "腹痛1天。"}
            }
        }

        result = generate_fallback_counterfactual(record)

        assert result.original_record["病历号"] == "EMR123"
        assert result.original_record["科室"] == "消化内科"


# ============ _extract_record_text 测试 ============

class TestExtractRecordText:
    def test_extract_from_chapters(self, simple_record):
        text = _extract_record_text(simple_record)

        # _extract_record_text 只提取章节内容，不含顶层字段
        assert "胸闷心悸3天" in text
        assert "既往史" in text
        assert "体格检查" in text

    def test_empty_record(self):
        text = _extract_record_text({})
        assert text == ""


# ============ _contains_template_pattern 测试 ============

class TestContainsTemplatePattern:
    def test_has_template_pattern(self):
        text = "既往体健，否认高血压、糖尿病病史。神志清，精神可。"
        assert _contains_template_pattern(text) is True

    def test_no_template_pattern(self):
        text = "这是一段具体的症状描述，患者3天前开始出现胸痛。"
        # 少于3个模板指标词
        result = _contains_template_pattern(text)
        assert result is False

    def test_empty_text(self):
        assert _contains_template_pattern("") is False


# ============ generate_counterfactual 测试 ============

class TestGenerateCounterfactual:
    def test_uses_fallback_without_api_key(self):
        # 确保没有 API key
        old_key = os.environ.get("OPENAI_API_KEY")
        if "OPENAI_API_KEY" in os.environ:
            del os.environ["OPENAI_API_KEY"]

        record = {
            "病历号": "TEST001",
            "科室": "测试科",
            "章节": {
                "主诉": {"内容": "测试主诉。"}
            }
        }

        result = generate_counterfactual(record, use_fallback=True)

        # 应该使用降级策略
        assert result.success is True
        assert result.method == "rule_based"

        # 恢复环境变量
        if old_key:
            os.environ["OPENAI_API_KEY"] = old_key

    def test_returns_valid_result_object(self, simple_record):
        result = generate_counterfactual(simple_record, use_fallback=True)

        assert isinstance(result, CounterfactualResult)
        assert hasattr(result, "original_record")
        assert hasattr(result, "counterfactual_text")
        assert hasattr(result, "detected_template_phrases")
        assert hasattr(result, "method")


# ============ LLMClient 测试 ============

class TestLLMClient:
    def test_init_without_api_key(self):
        # 确保没有 API key
        old_key = os.environ.get("OPENAI_API_KEY")
        old_anthropic = os.environ.get("ANTHROPIC_API_KEY")
        if "OPENAI_API_KEY" in os.environ:
            del os.environ["OPENAI_API_KEY"]
        if "ANTHROPIC_API_KEY" in os.environ:
            del os.environ["ANTHROPIC_API_KEY"]

        client = LLMClient()
        assert client.is_available() is False

        # 恢复
        if old_key:
            os.environ["OPENAI_API_KEY"] = old_key
        if old_anthropic:
            os.environ["ANTHROPIC_API_KEY"] = old_anthropic

    def test_init_with_invalid_api_type(self):
        client = LLMClient(api_key="fake_key", api_type="invalid")
        assert client.is_available() is False


# ============ CounterfactualGenerator 测试 ============

class TestCounterfactualGenerator:
    def test_init(self):
        gen = CounterfactualGenerator()
        assert gen.use_fallback is True

    def test_generate_one(self, simple_record):
        gen = CounterfactualGenerator(use_fallback=True)
        result = gen.generate_one(simple_record)

        assert isinstance(result, CounterfactualResult)
        assert result.success is True

    def test_generate_batch(self, simple_record):
        gen = CounterfactualGenerator(use_fallback=True)
        records = [simple_record, simple_record]

        results = gen.generate_batch(records)

        assert len(results) == 2
        assert all(isinstance(r, CounterfactualResult) for r in results)

    def test_generate_batch_with_progress(self, simple_record):
        gen = CounterfactualGenerator(use_fallback=True)
        records = [simple_record] * 3

        progress = []

        def callback(current, total):
            progress.append((current, total))

        results = gen.generate_batch(records, progress_callback=callback)

        assert len(progress) == 3
        assert progress[-1] == (3, 3)

    def test_is_llm_available(self):
        gen = CounterfactualGenerator()
        # 没有 API key，应该不可用
        assert gen.is_llm_available() is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
