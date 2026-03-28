# 各维度定义与计算公式

本文档详细说明模板债务评分的五个维度的定义、数据来源和计算公式。

---

## 维度一：TCR（Template Coverage Rate，模板覆盖率）

### 定义

TCR 表示病历文本中被模板短语覆盖的词语占全文总词语的比例。

### 公式

```
TCR = 模板短语词数 / 文档总词数
```

### 计算步骤

1. **文本预处理**：对病历各章节内容进行中文分词（jieba）
2. **N-gram 提取**：提取 2-5 gram 组合
3. **模板短语判定**：
   - 统计每个 N-gram 在全部病历中的出现文档频率
   - 频率 ≥70% 的 N-gram 判定为模板短语候选
   - 出现文档数 ≥5 的 N-gram 确定为模板短语
4. **覆盖率计算**：统计文档中属于模板短语的词数

### 阈值配置

| 参数 | 默认值 | 说明 |
|------|--------|------|
| n_range | 2-5 | N-gram 范围 |
| template_threshold | 0.7 | 文档频率阈值 |
| min_template_count | 5 | 最小出现文档数 |

### 示例

```
文档内容：「患者因腹痛入院，神志清，精神可，饮食正常」
分词结果：["患者", "因", "腹痛", "入院", "，", "神志", "清", "，", "精神", "可", "，", "饮食", "正常"]
模板短语：「神志清」「精神可」「饮食正常」
模板词数：6
总词数：14
TCR = 6/14 ≈ 0.43 (43%)
```

---

## 维度二：Temporal（时间分布异常度）

### 定义

检测病历各章节书写时间是否符合正常临床工作流程。时间异常表现为章节书写时间高度集中、违背时间逻辑等现象。

### 评分构成

```
Temporal_Score = concentrated_score × 0.4 + duration_score × 0.3 + dispersion_score × 0.3
```

### 2.1 集中填写得分（concentrated_score）

**定义**：章节间时间差过小的比例

**公式**：
```
concentrated_ratio = 时间差 ≤ threshold 的章节对数 / 总章节对数
concentrated_score = concentrated_ratio × 100
```

**阈值**：默认 5 分钟（即 5 分钟内完成的章节对视为「集中填写」）

### 2.2 书写时长得分（duration_score）

**定义**：病历总书写时长是否合理

**公式**：
```
if 总时长 < 30分钟:
    duration_score = 100 × (30 - 总时长) / 30
elif 总时长 > 480分钟:
    duration_score = 100 × (总时长 - 480) / 480
else:
    duration_score = 0
```

**正常范围**：30 分钟 - 8 小时

### 2.3 时间离散度得分（dispersion_score）

**定义**：各章节间时间差的离散程度

**公式**：
```
time_gaps = [所有章节对的时间差列表]
mean_gap = sum(time_gaps) / len(time_gaps)
std_gap = sqrt(sum((gap - mean_gap)²) / len(time_gaps))

# 标准差越大表示书写时间越分散，分数越低
dispersion_score = 100 / (1 + std_gap / 60)  # 60分钟为参考离散度
```

---

## 维度三：Completeness（章节完整性倒挂）

### 定义

检测模板章节（体格检查、既往史等）完整性极高，而自述章节（现病史、诊疗计划等）完整性极低的不正常现象。

### 章节分类

**模板型章节**（TEMPLATE_TYPE_SECTIONS）：
- 体格检查
- 既往史
- 家族史
- 过敏史
- 个人史

**自述型章节**（NARRATIVE_TYPE_SECTIONS）：
- 主诉
- 现病史
- 诊疗计划
- 病程记录
- 出院小结

### 章节完整性计算

```
章节完整性 = min(100, 内容密度 / 基准字数 × 100)

基准字数：
- 主诉：≥20字
- 现病史：≥100字
- 体格检查：≥150字
- 诊疗计划：≥50字
```

### 倒挂判定

```
template_avg = 模板型章节平均完整性
narrative_avg = 自述型章节平均完整性

if template_avg ≥ 90% and narrative_avg < 30%:
    inversion_score = 100
else:
    inversion_score = 0
```

### 额外指标

| 指标 | 说明 |
|------|------|
| overall_completeness | 所有章节的平均完整性 |
| missing_sections | 缺失的章节列表 |
| template_avg | 模板型章节平均完整性 |
| narrative_avg | 自述型章节平均完整性 |

---

## 维度四：N-gram（模板短语数量）

### 定义

统计文档中出现的模板短语种类数，反映模板化程度。

### 公式

```
total_template_ngrams = sum(template_ngrams.values())
Ngram_Score = min(100, total_template_ngrams × 2)
```

### 说明

- 模板短语判定标准同 TCR 维度
- 乘以 2 是简单线性映射，确保 50 个模板短语即达满分
- 上限 100 分，防止极端情况超出范围

---

## 维度五：Medical Term（医学术语分析）

### 定义

区分病历中的真实临床术语和模板套话术语，计算模板术语占比。

### 术语分类

| 类别 | 示例 |
|------|------|
| 疾病（DISEASE） | 肺炎、冠心病、糖尿病 |
| 药物（DRUG） | 阿司匹林、二甲双胍、青霉素 |
| 检查（EXAMINATION） | 血常规、心电图、CT |
| 症状（SYMPTOM） | 腹痛、发热、咳嗽 |

### 模板术语判定

满足以下任一条件判定为模板术语：
1. 在语料库中出现频率 ≥10 次
2. 属于常见检查套话模式（如「肝肾功能正常」「血尿常规正常」）

### 公式

```
total_terms = 识别出的所有医学术语数
template_terms = 判定为模板的术语数
template_term_ratio = template_terms / total_terms

Medical_Term_Score = template_term_ratio × 100
```

### 额外指标

| 指标 | 说明 |
|------|------|
| term_density | 每千字的医学术语数 |
| disease_terms | 疾病术语列表 |
| drug_terms | 药物术语列表 |
| exam_terms | 检查术语列表 |
| symptom_terms | 症状术语列表 |
| dept_specificity | 科室特色度（术语与科室常规的匹配程度） |

---

## 综合评分整合

### 维度分数获取顺序

1. **语料库级别分析**（fit 阶段）：
   - N-gram 模板短语识别
   - 医学术语词典构建
   - 科室术语频率表

2. **文档级别分析**（transform 阶段）：
   - 时间异常评分
   - 章节完整性评分
   - 单文档 TCR 计算

### 加权整合

```python
debt_score = (
    weights["tcr"] × tcr_score +
    weights["temporal"] × temporal_score +
    weights["completeness"] × completeness_score +
    weights["ngram"] × ngram_score +
    weights["medical_term"] × medical_term_score
)

# 限制范围
debt_score = min(100, max(0, debt_score))
```

### 默认权重

```python
DEFAULT_WEIGHTS = {
    "tcr": 0.25,           # 模板覆盖率
    "temporal": 0.25,      # 时间异常
    "completeness": 0.20,  # 完整性倒挂
    "ngram": 0.10,         # 模板短语数
    "medical_term": 0.20   # 术语比例
}
```