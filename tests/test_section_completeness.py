"""
单元测试：章节完整性倒挂检测器
"""

import pytest
from src.section_completeness import (
    get_all_section_names,
    classify_section_type,
    calculate_section_completeness,
    detect_completeness_inversion,
    calculate_record_completeness_metrics,
    output_completeness_report,
    analyze_corpus_completeness,
    TEMPLATE_TYPE_SECTIONS,
    NARRATIVE_TYPE_SECTIONS,
    STANDARD_SECTIONS,
    SectionCompletenessAnalyzer,
)


# 测试数据：正常病历（无倒挂）
NORMAL_RECORD = {
    "病历号": "EMR20260301001",
    "科室": "呼吸科",
    "医生": "李医生",
    "章节": {
        "主诉": {
            "内容": "反复咳嗽咳痰3月余，加重1周。",
            "书写时间": "2026-03-15T08:00:00"
        },
        "现病史": {
            "内容": "患者3月前开始出现咳嗽咳痰，痰白色粘稠，量约10-20ml/日，不易咳出，无发热胸痛，无咯血。曾于外院诊断为支气管炎，间断服用止咳化痰药物，症状可缓解但易反复。1周前受凉后症状加重，痰量增多，黄色粘稠，伴有活动后气促。入院后完善相关检查。",
            "书写时间": "2026-03-15T08:30:00"
        },
        "既往史": {
            "内容": "既往有慢性支气管炎病史5年，否认高血压糖尿病冠心病史，否认哮喘肺结核病史，否认手术外伤史，否认食物药物过敏史。",
            "书写时间": "2026-03-15T08:45:00"
        },
        "体格检查": {
            "内容": "T36.8℃ P82次/分 R20次/分 BP125/78mmHg。神志清，慢性病容，口唇轻度紫绀。胸廓呈桶状，叩诊过清音，双肺呼吸音低，可闻及散在干啰音。心率82次/分，律齐。腹部无异常。双下肢无水肿。",
            "书写时间": "2026-03-15T09:00:00"
        },
        "辅助检查": {
            "内容": "血常规：WBC8.5×10^9/L，N65%。胸片：双肺纹理增粗，桶状胸。肺功能：混合性通气功能障碍。",
            "书写时间": "2026-03-15T10:00:00"
        },
        "诊断": {
            "内容": "1. 慢性支气管炎急性发作\n2. 慢性阻塞性肺疾病",
            "书写时间": "2026-03-15T11:00:00"
        },
        "诊疗计划": {
            "内容": "1. 呼吸科护理常规，二级护理。\n2. 止咳化痰：氨溴索30mg 静推 tid。\n3. 平喘：沙丁胺醇雾化吸入。\n4. 必要时抗感染治疗。",
            "书写时间": "2026-03-15T11:30:00"
        }
    }
}


# 测试数据：高模板债务病历（有倒挂）
# 模板型章节完整（>=90%），自述型章节缺失/过简（<30%）
HIGH_DEBT_RECORD = {
    "病历号": "EMR20260301002",
    "科室": "消化内科",
    "医生": "张主任",
    "章节": {
        "主诉": {
            "内容": "腹痛。",  # 自述型：过于简短（约4字，基准20，得分20%）
            "书写时间": "2026-03-15T08:00:00"
        },
        "现病史": {
            "内容": "患者诉腹痛。",  # 自述型：过于简短（约6字，基准200，得分3%）
            "书写时间": "2026-03-15T08:01:00"
        },
        "既往史": {
            "内容": "体健。否认高血压、糖尿病、冠心病病史，否认肝炎、结核等传染病史，否认手术史、外伤史，否认食物药物过敏史。",  # 标准模板套话（约52字，基准100，得分52%）
            "书写时间": "2026-03-15T08:02:00"
        },
        "体格检查": {
            "内容": "T36.5℃ P78次/分 R18次/分 BP128/82mmHg。神志清，精神可，面色正常，营养中等，自动体位，查体合作。全身皮肤黏膜无黄染、无皮疹。浅表淋巴结未及肿大。颈软，气管居中，甲状腺无肿大。胸廓无畸形，双肺呼吸音粗，未闻及干湿啰音。心率78次/分，律齐，各瓣膜区未闻及病理性杂音。腹部平软，无压痛，无反跳痛，肝脾肋下未及，Murphy征阴性，腹部移动性浊音阴性，肠鸣音正常。四肢活动自如，神经系统查体阴性。",  # 模板型：完整（约206字，基准150，得分100%）
            "书写时间": "2026-03-15T08:03:00"
        },
        "辅助检查": {
            "内容": "血常规：WBC6.5×10^9/L，N65%，Hb120g/L，PLT210×10^9/L。肝肾功能正常，ALT25U/L，AST23U/L，Cr85μmol/L，BUN5.2mmol/L。心电图：窦性心律，正常心电图。腹部B超：肝胆胰脾未见明显异常。胸部X片：双肺纹理增粗。",  # 模板型：完整（约130字，基准100，得分100%）
            "书写时间": "2026-03-15T08:04:00"
        },
        "诊断": {
            "内容": "腹痛待查。",  # 自述型：过于简短（约5字，基准50，得分10%）
            "书写时间": "2026-03-15T08:05:00"
        },
        "诊疗计划": {
            "内容": "1. 消化内科护理常规，二级护理，半流质饮食，予告病重。\n2. 抑酸护胃：注射用泮托拉唑40mg 静滴 q12h。\n3. 解痉止痛：间苯三酚80mg 静滴 bid。\n4. 补液支持对症治疗，维持水电解质平衡。\n5. 完善腹部CT/胃肠镜检查，明确病因。\n6. 密切观察病情变化，腹痛情况及腹部体征。\n7. 必要时随时请上级医师指导诊疗。",  # 模板型：完整（约170字，基准150，得分100%）
            "书写时间": "2026-03-15T08:06:00"
        }
    }
}


# 测试数据：部分章节缺失的病历
PARTIAL_RECORD = {
    "病历号": "EMR20260301003",
    "科室": "心内科",
    "医生": "王医生",
    "章节": {
        "主诉": {
            "内容": "胸闷心悸3天。",
            "书写时间": "2026-03-15T08:00:00"
        },
        "体格检查": {
            "内容": "T36.5℃ P85次/分 R18次/分 BP130/80mmHg。神志清，心率85次/分，律齐，各瓣膜区未闻及杂音。双肺呼吸音清。腹部无异常。",
            "书写时间": "2026-03-15T08:10:00"
        }
        # 缺失：现病史、既往史、辅助检查、诊断、诊疗计划
    }
}


class TestClassifySectionType:
    """测试章节类型分类"""

    def test_template_sections(self):
        """测试模板型章节分类"""
        assert classify_section_type("体格检查") == "template"
        assert classify_section_type("辅助检查") == "template"
        assert classify_section_type("诊疗计划") == "template"

    def test_narrative_sections(self):
        """测试自述型章节分类"""
        assert classify_section_type("主诉") == "narrative"
        assert classify_section_type("现病史") == "narrative"
        assert classify_section_type("既往史") == "narrative"
        assert classify_section_type("诊断") == "narrative"
        assert classify_section_type("病程记录") == "narrative"

    def test_unknown_sections(self):
        """测试未知类型章节"""
        assert classify_section_type("其他") == "unknown"
        assert classify_section_type("备注") == "unknown"


class TestGetAllSectionNames:
    """测试获取章节名称列表"""

    def test_get_sections(self):
        """测试正常获取"""
        sections = get_all_section_names(NORMAL_RECORD)
        assert len(sections) == 7
        assert "主诉" in sections
        assert "现病史" in sections

    def test_empty_sections(self):
        """测试空章节"""
        record = {"病历号": "001", "章节": {}}
        sections = get_all_section_names(record)
        assert sections == []

    def test_no_sections(self):
        """测试无章节字段"""
        record = {"病历号": "001"}
        sections = get_all_section_names(record)
        assert sections == []


class TestCalculateSectionCompleteness:
    """测试章节完整性计算"""

    def test_normal_record_completeness(self):
        """测试正常病历的章节完整性"""
        completeness = calculate_section_completeness(NORMAL_RECORD)

        assert len(completeness) == 7

        # 主诉：约15字（去除标点），基准20，得分75%
        assert completeness["主诉"]["section_type"] == "narrative"
        assert completeness["主诉"]["completeness_score"] == 75.0

        # 现病史：约119字，基准200，约59.5%
        assert completeness["现病史"]["section_type"] == "narrative"
        assert 50 <= completeness["现病史"]["completeness_score"] <= 70

        # 体格检查：约99字，基准150，约66%
        assert completeness["体格检查"]["section_type"] == "template"
        assert 60 <= completeness["体格检查"]["completeness_score"] <= 70

    def test_high_debt_record_completeness(self):
        """测试高模板债务病历的章节完整性"""
        completeness = calculate_section_completeness(HIGH_DEBT_RECORD)

        # 主诉："腹痛。" 3字符（去除标点），基准20，得分15%
        assert completeness["主诉"]["completeness_score"] == 15.0

        # 现病史："患者诉腹痛。" 6字符，基准200，得分3%
        assert completeness["现病史"]["completeness_score"] < 10

        # 体格检查：约206字，基准150，得分100%
        assert completeness["体格检查"]["completeness_score"] == 100.0

        # 辅助检查：约138字，基准100，得分100%
        assert completeness["辅助检查"]["completeness_score"] == 100.0

        # 诊疗计划：约151字，基准150，得分100%
        assert completeness["诊疗计划"]["completeness_score"] == 100.0

    def test_partial_record_completeness(self):
        """测试部分章节病历"""
        completeness = calculate_section_completeness(PARTIAL_RECORD)

        assert len(completeness) == 2
        assert "主诉" in completeness
        assert "体格检查" in completeness
        assert "现病史" not in completeness


class TestDetectCompletenessInversion:
    """测试倒挂检测"""

    def test_normal_record_no_inversion(self):
        """测试正常病历无倒挂"""
        completeness = calculate_section_completeness(NORMAL_RECORD)
        inversion = detect_completeness_inversion(completeness)

        assert inversion["has_inversion"] == False
        assert inversion["inversion_score"] == 0

    def test_high_debt_record_has_inversion(self):
        """测试高模板债务病历有倒挂"""
        completeness = calculate_section_completeness(HIGH_DEBT_RECORD)
        inversion = detect_completeness_inversion(completeness)

        assert inversion["has_inversion"] == True
        assert inversion["inversion_score"] > 0
        # narrative sections with low completeness: 主诉(15%), 现病史(3%), 诊断(10%)
        assert len(inversion["inverted_sections"]) > 0

    def test_inversion_threshold(self):
        """测试倒挂阈值"""
        completeness = calculate_section_completeness(HIGH_DEBT_RECORD)

        # 使用宽松阈值，应该检测到倒挂
        inversion = detect_completeness_inversion(
            completeness,
            template_threshold=100.0,
            narrative_threshold=30.0
        )
        assert inversion["has_inversion"] == True

    def test_empty_completeness(self):
        """测试空完整性数据"""
        inversion = detect_completeness_inversion({})
        assert inversion["has_inversion"] == False


class TestCalculateRecordCompletenessMetrics:
    """测试单份病历完整性指标计算"""

    def test_normal_record_metrics(self):
        """测试正常病历指标"""
        result = calculate_record_completeness_metrics(NORMAL_RECORD)

        assert result["record_id"] == "EMR20260301001"
        assert result["department"] == "呼吸科"
        assert result["doctor"] == "李医生"
        assert result["overall_completeness"] > 0
        assert result["missing_section_count"] > 0  # 有一些章节缺失

    def test_high_debt_record_metrics(self):
        """测试高债务病历指标"""
        result = calculate_record_completeness_metrics(HIGH_DEBT_RECORD)

        assert result["record_id"] == "EMR20260301002"
        assert result["inversion"]["has_inversion"] == True
        assert result["inversion"]["inversion_score"] > 50

    def test_partial_record_metrics(self):
        """测试部分章节病历指标"""
        result = calculate_record_completeness_metrics(PARTIAL_RECORD)

        assert result["missing_section_count"] >= 5  # 缺失多个标准章节


class TestOutputCompletenessReport:
    """测试完整性报告生成"""

    def test_single_record_report(self):
        """测试单份病历报告"""
        report = output_completeness_report([NORMAL_RECORD])

        assert report["total_records"] == 1
        assert report["global_inversion_rate"] == 0

    def test_multi_record_report(self):
        """测试多份病历报告"""
        records = [NORMAL_RECORD, HIGH_DEBT_RECORD, PARTIAL_RECORD]
        report = output_completeness_report(records)

        assert report["total_records"] == 3
        assert report["inversion_records_count"] == 1  # 只有一份有倒挂

    def test_dept_stats(self):
        """测试科室统计"""
        records = [NORMAL_RECORD, HIGH_DEBT_RECORD]
        report = output_completeness_report(records)

        assert "呼吸科" in report["dept_stats"]
        assert "消化内科" in report["dept_stats"]
        assert report["dept_stats"]["消化内科"]["inversion_rate"] == 100.0

    def test_empty_records(self):
        """测试空病历列表"""
        report = output_completeness_report([])
        assert report["total_records"] == 0


class TestSectionCompletenessAnalyzer:
    """测试章节完整性分析器类"""

    def test_analyzer_init(self):
        """测试分析器初始化（默认值来自配置）"""
        from src.config import get_config
        config = get_config()

        analyzer = SectionCompletenessAnalyzer()
        # 默认值从 config 读取
        assert analyzer.template_threshold == config.get_template_section_threshold()
        assert analyzer.narrative_threshold == config.get_narrative_threshold()

        analyzer_custom = SectionCompletenessAnalyzer(
            template_threshold=90.0,
            narrative_threshold=25.0
        )
        assert analyzer_custom.template_threshold == 90.0
        assert analyzer_custom.narrative_threshold == 25.0

    def test_analyze_method(self):
        """测试analyze方法"""
        analyzer = SectionCompletenessAnalyzer()
        result = analyzer.analyze(NORMAL_RECORD)

        assert result["record_id"] == "EMR20260301001"
        assert "inversion" in result

    def test_generate_report_method(self):
        """测试generate_report方法"""
        analyzer = SectionCompletenessAnalyzer()
        report = analyzer.generate_report([NORMAL_RECORD, HIGH_DEBT_RECORD])

        assert report["total_records"] == 2
        assert report["inversion_records_count"] == 1


class TestStandardSections:
    """测试标准章节定义"""

    def test_standard_sections_exist(self):
        """测试标准章节列表存在"""
        assert len(STANDARD_SECTIONS) > 0
        assert "主诉" in STANDARD_SECTIONS
        assert "现病史" in STANDARD_SECTIONS
        assert "体格检查" in STANDARD_SECTIONS

    def test_section_types_partition(self):
        """测试章节类型划分完整性"""
        all_sections = TEMPLATE_TYPE_SECTIONS | NARRATIVE_TYPE_SECTIONS
        # 模板型和自述型应覆盖大部分标准章节
        overlap = TEMPLATE_TYPE_SECTIONS & NARRATIVE_TYPE_SECTIONS
        assert len(overlap) == 0  # 不应有重叠


if __name__ == "__main__":
    pytest.main([__file__, "-v"])