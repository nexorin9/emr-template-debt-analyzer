"""
医学术语识别与模板术语区分模块

从病历文本中自动识别疾病名、药物名、检查项目等医学术语，
用于区分「模板填充内容」和「真实临床信息」

模板术语特征：
- 在科室/全院范围内出现频率极高
- 通常是固定搭配、套话
- 与具体患者病情无关

真实术语特征：
- 频率相对较低
- 与具体患者病情相关
- 具有个体差异性
"""

import re
from typing import Dict, List, Set, Tuple, Optional, Any
from collections import defaultdict
import pandas as pd


# ============ 内置医学术语词典 ============

# 疾病诊断术语（按科室分类）
DISEASE_DICT = {
    # 消化系统
    "胃溃疡", "十二指肠溃疡", "消化性溃疡", "胃炎", "肠炎", "结肠炎", "胃息肉", "胃癌",
    "食管癌", "肝癌", "胆囊炎", "胆结石", "胰腺炎", "阑尾炎", "腹膜炎", "肠梗阻",
    "消化道出血", "上消化道出血", "下消化道出血", "黑便", "呕血",
    # 心血管系统
    "高血压", "冠心病", "心绞痛", "心肌梗死", "心律失常", "房颤", "室颤", "心力衰竭",
    "心肌炎", "心包炎", "肺心病", "肺动脉高压", "主动脉夹层", "动脉粥样硬化",
    # 呼吸系统
    "肺炎", "支气管炎", "慢阻肺", "COPD", "哮喘", "肺结核", "肺癌", "肺气肿",
    "胸腔积液", "气胸", "肺不张", "呼吸衰竭", "ARDS",
    # 内分泌系统
    "糖尿病", "甲亢", "甲减", "甲状腺炎", "甲状腺结节", "肾上腺功能减退", "库欣综合征",
    # 神经系统
    "脑梗死", "脑出血", "脑卒中", "偏头痛", "癫痫", "帕金森", "阿尔茨海默病", "脑炎",
    # 泌尿系统
    "肾炎", "肾结石", "尿路感染", "膀胱炎", "前列腺增生", "前列腺癌", "肾功能不全",
    # 骨骼系统
    "骨折", "骨质疏松", "关节炎", "腰椎间盘突出", "颈椎病", "股骨头坏死",
    # 血液系统
    "贫血", "白血病", "淋巴瘤", "血小板减少", "凝血功能障碍",
    # 其他
    "感染", "发热", "休克", "中毒", "过敏反应"
}

# 药物名称词典
DRUG_DICT = {
    # 消化系统药物
    "泮托拉唑", "奥美拉唑", "兰索拉唑", "埃索美拉唑", "雷贝拉唑", "H2受体拮抗剂",
    "阿莫西林", "克拉霉素", "甲硝唑", "替硝唑", "左氧氟沙星", "氧氟沙星",
    "硫糖铝", "铝碳酸镁", "蒙脱石散", "肠道益生菌",
    # 心血管系统药物
    "硝酸甘油", "单硝酸异山梨酯", "美托洛尔", "比索洛尔", "卡托普利", "依那普利",
    "贝那普利", "厄贝沙坦", "缬沙坦", "坎地沙坦", "氨氯地平", "硝苯地平",
    "地尔硫卓", "维拉帕米", "呋塞米", "螺内酯", "氢氯噻嗪", "他汀类",
    "阿托伐他汀", "瑞舒伐他汀", "辛伐他汀", "氯吡格雷", "替格瑞洛", "华法林",
    # 呼吸系统药物
    "头孢曲松", "头孢呋辛", "头孢氨苄", "阿奇霉素", "红霉素", "青霉素",
    "氨茶碱", "沙丁胺醇", "布地奈德", "氟替卡松", "孟鲁司特", "复方甘草片",
    # 内分泌系统药物
    "二甲双胍", "格列本脲", "格列齐特", "格列美脲", "阿卡波糖", "西格列汀",
    "胰岛素", "诺和灵", "优泌林", "左甲状腺素钠", "甲巯咪唑", "丙硫氧嘧啶",
    # 神经系统药物
    "甘露醇", "地塞米松", "甲泼尼龙", "苯巴比妥", "丙戊酸钠", "卡马西平",
    "左旋多巴", "溴隐亭", "多奈哌齐", "美金刚",
    # 止痛/麻醉
    "吗啡", "芬太尼", "哌替啶", "曲马多", "布洛芬", "对乙酰氨基酚", "塞来昔布",
    # 抗生素（通用）
    "头孢", "青霉素", "庆大霉素", "阿米卡星", "万古霉素", "替考拉宁",
    # 静脉输液
    "葡萄糖", "氯化钠", "生理盐水", "乳酸钠林格", "羟乙基淀粉"
}

# 检查/检验项目词典
EXAMINATION_DICT = {
    # 血液检验
    "血常规", "尿常规", "大便常规", "肝功能", "肾功能", "电解质", "血糖", "血脂",
    "凝血功能", "血型", "交叉配血", "血沉", "C反应蛋白", "CRP", "降钙素原", "PCT",
    "心肌酶谱", "肌钙蛋白", "肌红蛋白", "BNP", "NT-proBNP",
    # 生化检验
    "ALT", "AST", "GGT", "ALP", "TBIL", "DBIL", "ALB", "GLB", "BUN", "Cr", "UA",
    "K", "Na", "Cl", "Ca", "Mg", "P",
    # 免疫/肿瘤标志物
    "AFP", "CEA", "CA199", "CA125", "CA153", "PSA", "fPSA", "NSE", "CYFRA211",
    # 微生物检验
    "细菌培养", "药敏试验", "真菌培养", "病毒检测", "支原体培养", "衣原体检测",
    # 影像学检查
    "X线", "胸片", "腹部平片", "CT", "MRI", "B超", "彩超", "超声", "心电图", "ECG",
    "动态心电图", "Holter", "脑电图", "肌电图", "肺功能",
    # 内镜检查
    "胃镜", "肠镜", "结肠镜", "十二指肠镜", "ERCP", "胶囊内镜",
    # 其他检查
    "心电图", "动态血压", "骨密度", "PET-CT", "SPECT"
}

# 症状/体征词典
SYMPTOM_DICT = {
    # 一般症状
    "发热", "发热待查", "乏力", "消瘦", "体重下降", "食欲减退", "食欲不振",
    "盗汗", "潮热", "寒战", "四肢无力", "头痛", "头晕", "眩晕",
    # 消化系统症状
    "腹痛", "腹胀", "腹泻", "便秘", "恶心", "呕吐", "呕血", "黑便", "血便",
    "黄疸", "肝区疼痛", "脾区疼痛", "腹部包块", "腹水", "腹膜炎",
    # 心血管系统症状
    "胸痛", "胸闷", "心悸", "气短", "呼吸困难", "端坐呼吸", "夜间阵发性呼吸困难",
    "下肢水肿", "泡沫尿", "晕厥", "心源性休克",
    # 呼吸系统症状
    "咳嗽", "咳痰", "咯血", "喘息", "哮鸣音", "湿啰音", "干啰音",
    # 神经系统症状
    "意识障碍", "昏迷", "嗜睡", "谵妄", "抽搐", "偏瘫", "截瘫", "失语",
    # 其他
    "皮疹", "出血点", "瘀斑", "淋巴结肿大"
}

# 科室常用检查套话（识别为模板短语）
DEPT_TEMPLATE_PHRASES = {
    "消化内科": ["胃镜", "肠镜", "腹部彩超", "肝功能", "血常规", "凝血功能"],
    "心内科": ["心电图", "动态心电图", "心肌酶谱", "BNP", "冠脉CTA", "心脏彩超"],
    "呼吸科": ["胸部CT", "肺功能", "血气分析", "痰培养", "胸片"],
    "内分泌科": ["血糖", "糖化血红蛋白", "甲状腺功能", "血脂", "胰岛素"],
    "骨科": ["X线", "CT", "MRI", "骨密度", "类风湿因子", "血沉"]
}


# ============ 术语检测器 ============

class MedicalTermDetector:
    """
    医学术语检测器类

    用于从病历文本中识别医学术语，并区分模板术语和真实术语
    """

    def __init__(
        self,
        custom_disease_terms: Optional[Set[str]] = None,
        custom_drug_terms: Optional[Set[str]] = None,
        custom_exam_terms: Optional[Set[str]] = None,
        custom_symptom_terms: Optional[Set[str]] = None,
        template_threshold: float = 0.8,
        min_term_length: int = 2
    ):
        """
        初始化医学术语检测器

        Args:
            custom_disease_terms: 自定义疾病术语集
            custom_drug_terms: 自定义药物术语集
            custom_exam_terms: 自定义检查术语集
            custom_symptom_terms: 自定义症状术语集
            template_threshold: 模板术语判定阈值（术语出现频率超过此值视为模板）
            min_term_length: 最小术语长度
        """
        # 合并内置和自定义术语
        self.disease_terms = DISEASE_DICT.copy()
        if custom_disease_terms:
            self.disease_terms.update(custom_disease_terms)

        self.drug_terms = DRUG_DICT.copy()
        if custom_drug_terms:
            self.drug_terms.update(custom_drug_terms)

        self.exam_terms = EXAMINATION_DICT.copy()
        if custom_exam_terms:
            self.exam_terms.update(custom_exam_terms)

        self.symptom_terms = SYMPTOM_DICT.copy()
        if custom_symptom_terms:
            self.symptom_terms.update(custom_symptom_terms)

        self.template_threshold = template_threshold
        self.min_term_length = min_term_length

        # 构建术语正则模式
        self._build_regex_patterns()

        # 术语统计
        self._term_doc_freq: Dict[str, int] = defaultdict(int)  # 文档频率
        self._term_corpus_freq: Dict[str, int] = defaultdict(int)  # 语料库频率
        self._dept_term_freq: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))  # 科室频率
        self._is_fitted = False

    def _build_regex_patterns(self):
        """构建术语匹配的正则表达式模式"""
        # 术语模式：精确匹配
        all_terms = (
            list(self.disease_terms) +
            list(self.drug_terms) +
            list(self.exam_terms) +
            list(self.symptom_terms)
        )

        # 按长度降序排列，避免短词优先匹配导致长词无法匹配
        all_terms.sort(key=len, reverse=True)

        # 构建术语正则（考虑中英文、数字、括号等）
        term_patterns = []
        for term in all_terms:
            if len(term) >= self.min_term_length:
                # 转义特殊字符
                escaped = re.escape(term)
                term_patterns.append(escaped)

        # 合并为一个大的正则表达式
        if term_patterns:
            self.term_pattern = re.compile('|'.join(term_patterns))
        else:
            self.term_pattern = re.compile(r'(?!x)x')  # 不匹配任何内容

        # 单位匹配模式
        self.unit_pattern = re.compile(
            r'(\d+\.?\d*)\s*(mg|ml|g|kg|mmHg|μg|mol|L|次|分|个|例|天|岁|年|月)'
        )

    def extract_medical_terms(self, text: str) -> Dict[str, List[str]]:
        """
        从文本中提取医学术语

        Args:
            text: 输入文本

        Returns:
            分类术语字典，包含 keys: diseases, drugs, examinations, symptoms
        """
        if not text or not isinstance(text, str):
            return {"diseases": [], "drugs": [], "examinations": [], "symptoms": []}

        # 术语匹配
        found_terms = self.term_pattern.findall(text)

        # 分类
        diseases = [t for t in found_terms if t in self.disease_terms]
        drugs = [t for t in found_terms if t in self.drug_terms]
        examinations = [t for t in found_terms if t in self.exam_terms]
        symptoms = [t for t in found_terms if t in self.symptom_terms]

        return {
            "diseases": list(set(diseases)),
            "drugs": list(set(drugs)),
            "examinations": list(set(examinations)),
            "symptoms": list(set(symptoms))
        }

    def extract_all_terms(self, text: str) -> List[str]:
        """
        提取所有医学术语（不去重）

        Args:
            text: 输入文本

        Returns:
            术语列表（可能重复）
        """
        if not text or not isinstance(text, str):
            return []

        found = self.term_pattern.findall(text)
        return found

    def fit(self, records: pd.DataFrame) -> 'MedicalTermDetector':
        """
        在病历语料库上拟合模型，统计术语频率

        Args:
            records: 病历 DataFrame

        Returns:
            self
        """
        self._term_doc_freq.clear()
        self._term_corpus_freq.clear()
        self._dept_term_freq.clear()

        total_docs = len(records)

        for _, record in records.iterrows():
            record_dict = record.to_dict()
            dept = record_dict.get("科室", record_dict.get("department", "未知"))

            # 提取章节内容
            sections = record_dict.get("章节", record_dict.get("sections", {}))
            if isinstance(sections, dict):
                texts = []
                for section in sections.values():
                    if isinstance(section, dict):
                        content = section.get("内容", section.get("content", ""))
                    else:
                        content = str(section)
                    texts.append(content)
            else:
                texts = [str(sections)] if sections else []

            full_text = " ".join(texts)

            # 提取术语
            terms = self.extract_all_terms(full_text)
            unique_terms = set(terms)

            # 更新文档频率
            for term in unique_terms:
                self._term_doc_freq[term] += 1

            # 更新语料库频率
            for term in terms:
                self._term_corpus_freq[term] += 1

            # 更新科室频率
            for term in unique_terms:
                self._dept_term_freq[dept][term] += 1

        self._is_fitted = True
        return self

    def transform(self, records: pd.DataFrame) -> List[Dict[str, Any]]:
        """
        分析每份病历的术语特征

        Args:
            records: 病历 DataFrame

        Returns:
            每份病历的术语分析结果
        """
        if not self._is_fitted:
            raise RuntimeError("必须先调用 fit() 方法")

        results = []

        for _, record in records.iterrows():
            record_dict = record.to_dict()
            dept = record_dict.get("科室", record_dict.get("department", "未知"))

            # 提取章节内容
            sections = record_dict.get("章节", record_dict.get("sections", {}))
            if isinstance(sections, dict):
                texts = []
                for section in sections.values():
                    if isinstance(section, dict):
                        content = section.get("内容", section.get("content", ""))
                    else:
                        content = str(section)
                    texts.append(content)
            else:
                texts = [str(sections)] if sections else []

            full_text = " ".join(texts)

            # 提取术语
            terms_dict = self.extract_medical_terms(full_text)
            all_terms = self.extract_all_terms(full_text)

            # 计算术语密度
            term_density = len(all_terms) / len(full_text) * 1000 if full_text else 0

            # 识别模板术语
            template_terms_info = self.identify_template_terms(
                list(set(all_terms)),
                self._term_corpus_freq
            )

            # 科室术语特色度
            dept_specificity = self._calculate_dept_specificity(dept, terms_dict)

            results.append({
                "record_id": record_dict.get("病历号", record_dict.get("record_id", "")),
                "department": dept,
                "terms": terms_dict,
                "term_count": len(all_terms),
                "unique_term_count": len(set(all_terms)),
                "term_density": round(term_density, 2),
                "template_terms": template_terms_info["template_terms"],
                "template_term_ratio": template_terms_info["template_ratio"],
                "dept_specificity": dept_specificity
            })

        return results

    def fit_transform(self, records: pd.DataFrame) -> List[Dict[str, Any]]:
        """拟合并转换"""
        self.fit(records)
        return self.transform(records)

    def identify_template_terms(
        self,
        terms: List[str],
        corpus_freq: Dict[str, int]
    ) -> Dict[str, Any]:
        """
        区分高频模板术语和低频真实术语

        Args:
            terms: 术语列表
            corpus_freq: 语料库频率字典

        Returns:
            包含 template_terms, real_terms, template_ratio 的字典
        """
        if not terms:
            return {
                "template_terms": [],
                "real_terms": [],
                "template_ratio": 0.0
            }

        total_terms = len(terms)
        template_terms = []
        real_terms = []

        for term in terms:
            freq = corpus_freq.get(term, 0)
            # 在全院范围内频率超过阈值的视为模板术语
            # 考虑到科室差异，也会考虑术语在科室内的普遍性
            if freq >= 10:  # 绝对频率阈值
                template_terms.append(term)
            elif self._is_template_pattern(term):
                template_terms.append(term)
            else:
                real_terms.append(term)

        template_ratio = len(template_terms) / total_terms if total_terms > 0 else 0

        return {
            "template_terms": list(set(template_terms)),
            "real_terms": list(set(real_terms)),
            "template_ratio": round(template_ratio, 2)
        }

    def _is_template_pattern(self, term: str) -> bool:
        """
        判断术语是否符合模板术语模式

        模板术语特征：
        - 过于通用（如"血常规"几乎所有科室都会开）
        - 与具体病情无关的套话
        """
        # 过度通用的检查项目
        universal_exams = {"血常规", "尿常规", "大便常规", "肝功能", "肾功能",
                          "电解质", "血糖", "血脂", "心电图", "胸片"}

        if term in universal_exams:
            return True

        return False

    def _calculate_dept_specificity(
        self,
        dept: str,
        terms_dict: Dict[str, List[str]]
    ) -> float:
        """
        计算科室术语特色度（该病历术语与科室常规的匹配程度）

        Returns:
            特色度评分 0-100，越高表示术语越符合科室特色
        """
        if dept not in self._dept_term_freq:
            return 50.0  # 默认中等特色度

        # 获取科室Top频率术语
        dept_terms = self._dept_term_freq[dept]
        if not dept_terms:
            return 50.0

        # 检查当前病历中多少术语出现在科室高频术语中
        all_terms = (
            terms_dict.get("diseases", []) +
            terms_dict.get("drugs", []) +
            terms_dict.get("examinations", []) +
            terms_dict.get("symptoms", [])
        )

        if not all_terms:
            return 0.0

        matched = sum(1 for t in all_terms if t in dept_terms)
        return round(matched / len(all_terms) * 100, 2)

    def get_term_frequency_table(self) -> Dict[str, Dict[str, Any]]:
        """
        获取术语频率表

        Returns:
            包含全局频率和科室频率的字典
        """
        return {
            "corpus_freq": dict(self._term_corpus_freq),
            "doc_freq": dict(self._term_doc_freq),
            "dept_freq": {dept: dict(freqs) for dept, freqs in self._dept_term_freq.items()}
        }

    def get_top_template_terms(self, top_n: int = 20) -> List[Tuple[str, int]]:
        """
        获取高频模板术语排行

        Args:
            top_n: 返回前N个

        Returns:
            (术语, 频率) 元组列表
        """
        sorted_terms = sorted(
            self._term_corpus_freq.items(),
            key=lambda x: x[1],
            reverse=True
        )
        return sorted_terms[:top_n]

    def get_dept_term_stats(self, dept: str) -> Dict[str, Any]:
        """
        获取指定科室的术语统计

        Args:
            dept: 科室名称

        Returns:
            科室术语统计信息
        """
        if dept not in self._dept_term_freq:
            return {
                "dept": dept,
                "total_terms": 0,
                "unique_terms": 0,
                "top_terms": []
            }

        dept_terms = self._dept_term_freq[dept]
        sorted_terms = sorted(dept_terms.items(), key=lambda x: x[1], reverse=True)

        return {
            "dept": dept,
            "total_terms": sum(dept_terms.values()),
            "unique_terms": len(dept_terms),
            "top_terms": sorted_terms[:10]
        }


def extract_medical_terms(text: str) -> Dict[str, List[str]]:
    """
    便捷函数：从文本中提取医学术语

    Args:
        text: 输入文本

    Returns:
        分类术语字典
    """
    detector = MedicalTermDetector()
    return detector.extract_medical_terms(text)


def build_term_frequency_table(records: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """
    构建术语频率表

    Args:
        records: 病历 DataFrame

    Returns:
        术语频率表
    """
    detector = MedicalTermDetector()
    detector.fit(records)
    return detector.get_term_frequency_table()


def identify_template_terms(
    terms: List[str],
    corpus_freq: Dict[str, int]
) -> Dict[str, Any]:
    """
    区分模板术语和真实术语

    Args:
        terms: 术语列表
        corpus_freq: 语料库频率

    Returns:
        区分结果
    """
    detector = MedicalTermDetector()
    return detector.identify_template_terms(terms, corpus_freq)


def analyze_corpus_medical_terms(records: pd.DataFrame) -> Dict[str, Any]:
    """
    分析整个语料库的医学术语特征

    Args:
        records: 病历 DataFrame

    Returns:
        包含全局统计和各科室分析的字典
    """
    detector = MedicalTermDetector()
    detector.fit(records)

    # 全局统计
    top_template = detector.get_top_template_terms(30)

    # 科室统计
    depts = set()
    for _, record in records.iterrows():
        record_dict = record.to_dict()
        depts.add(record_dict.get("科室", record_dict.get("department", "未知")))

    dept_stats = {}
    for dept in depts:
        dept_stats[dept] = detector.get_dept_term_stats(dept)

    # 术语分析结果
    term_analysis = detector.transform(records)

    # 计算全局术语密度
    total_terms = sum(r["term_count"] for r in term_analysis)
    total_text_len = 0
    for _, record in records.iterrows():
        record_dict = record.to_dict()
        sections = record_dict.get("章节", record_dict.get("sections", {}))
        if isinstance(sections, dict):
            for section in sections.values():
                if isinstance(section, dict):
                    content = section.get("内容", section.get("content", ""))
                else:
                    content = str(section)
                total_text_len += len(content)

    avg_term_density = (total_terms / total_text_len * 1000) if total_text_len > 0 else 0

    return {
        "global_stats": {
            "total_unique_terms": len(detector._term_corpus_freq),
            "total_term_occurrences": sum(detector._term_corpus_freq.values()),
            "avg_term_density": round(avg_term_density, 2),
            "top_template_terms": top_template
        },
        "dept_stats": dept_stats,
        "per_record_analysis": term_analysis
    }