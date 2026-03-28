# 模板债务评分算法详解

## 概述

本工具采用多维度加权评分体系，量化电子病历中预填充模板内容对真实临床信息的「稀释效应」。综合评分范围为 0-100 分，分数越高表示模板化程度越严重。

## 评分公式

综合债务评分计算公式：

```
Debt_Score = w_tcr × TCR_Score
           + w_temporal × Temporal_Score
           + w_completeness × Completeness_Score
           + w_ngram × Ngram_Score
           + w_medical_term × Medical_Term_Score
```

其中权重配置（默认）为：

| 维度 | 权重 (w) | 说明 |
|------|----------|------|
| TCR（模板覆盖率） | 0.25 | N-gram 模板短语在全文中的占比 |
| Temporal（时间异常） | 0.25 | 章节书写时间的集中程度 |
| Completeness（完整性倒挂） | 0.20 | 模板章节与自述章节的完整性差异 |
| N-gram（模板短语数） | 0.10 | 高频模板短语的数量 |
| Medical Term（术语比例） | 0.20 | 模板术语与真实临床术语的比例 |

最终评分限制在 0-100 范围内。

## 各维度评分详解

### 1. TCR（模板覆盖率）维度

**定义**：模板短语词数 / 总词数

**计算方式**：
```python
tcr = template_word_count / total_word_count
TCR_Score = tcr × 100  # 转换为 0-100
```

**权重设定依据**：
- TCR 直接反映病历文本中被模板填充的比例
- 权重 0.25 是最重要的单一指标，与时间异常并列最高

**阈值说明**：
- TCR < 5%：正常范围
- TCR 5%-15%：轻度模板化
- TCR 15%-30%：中度模板化
- TCR > 30%：重度模板化

### 2. Temporal（时间异常）维度

**定义**：综合时间分布异常评分

**计算方式**：
```python
Temporal_Score = concentrated_score × 0.4 + duration_score × 0.3 + dispersion_score × 0.3
```

三个子维度的含义：
- **集中填写得分**（权重 0.4）：时间差 ≤5 分钟的章节对占比
- **书写时长得分**（权重 0.3）：总书写时长是否在合理范围
- **时间离散度得分**（权重 0.3）：各时间差的标准差

**权重设定依据**：
- 时间异常是判断模板化病历的重要依据
- 权重 0.25 与 TCR 并列最高

**阈值说明**：
- 异常得分 0-20：正常
- 异常得分 20-40：可疑
- 异常得分 40-60：较异常
- 异常得分 60-80：高度异常
- 异常得分 80-100：极度异常

### 3. Completeness（章节完整性倒挂）维度

**定义**：检测模板章节与自述章节的完整性差异

**计算方式**：
```python
# 章节分类
template_sections = ["体格检查", "既往史", "家族史", "过敏史"]
narrative_sections = ["主诉", "现病史", "诊疗计划", "病程记录"]

# 计算各类章节平均完整性
template_completeness = avg(template_sections_completeness)
narrative_completeness = avg(narrative_sections_completeness)

# 倒挂判定
if template_completeness >= 90% and narrative_completeness < 30%:
    inversion_score = 100
else:
    inversion_score = 0
```

**权重设定依据**：
- 完整性倒挂是模板化病历的典型特征
- 权重 0.20 反映其在整体评估中的重要性

### 4. N-gram（模板短语数量）维度

**定义**：高频模板短语的数量

**计算方式**：
```python
total_template_ngrams = sum(template_ngrams.values())
Ngram_Score = min(100, total_template_ngrams × 2)
```

**权重设定依据**：
- 模板短语数量反映模板化程度
- 权重 0.10 相对较低，因为 TCR 已反映比例信息

### 5. Medical Term（医学术语）维度

**定义**：模板术语占所有医学术语的比例

**计算方式**：
```python
template_term_ratio = template_term_count / total_term_count
Medical_Term_Score = template_term_ratio × 100
```

**权重设定依据**：
- 区分真实临床术语和模板套话
- 权重 0.20 反映术语分析的重要性

## 权重调整建议

### 场景一：严格质控模式
适用于等级评审、飞检准备等场景：
```yaml
scoring_weights:
  tcr: 0.30
  temporal: 0.30
  completeness: 0.25
  ngram: 0.05
  medical_term: 0.10
```

### 场景二：日常监控模式
适用于科室日常病历质量管理：
```yaml
scoring_weights:
  tcr: 0.20
  temporal: 0.20
  completeness: 0.25
  ngram: 0.15
  medical_term: 0.20
```

### 场景三：突出时间异常
适用于重点监控突击补写、后补病历等行为：
```yaml
scoring_weights:
  tcr: 0.15
  temporal: 0.40
  completeness: 0.20
  ngram: 0.10
  medical_term: 0.15
```

## 风险等级划分

| 等级 | 评分范围 | 建议措施 |
|------|----------|----------|
| 高风险 | ≥60 | 重点关注，建议人工复核 |
| 中风险 | 40-60 | 建议科室自查 |
| 低风险 | 20-40 | 保持常规监控 |
| 正常 | <20 | 无需特殊关注 |

## 配置文件位置

评分权重和阈值可通过以下文件调整：
- 配置文件：`config.yaml`
- 环境变量：`.env`（API keys 等敏感配置）

详见 [config.yaml.example](../config.yaml.example)。

## 算法更新历史

- v0.1.0（初始版本）：
  - 五维度加权评分体系
  - 支持自定义权重调整
  - 支持配置化阈值设定