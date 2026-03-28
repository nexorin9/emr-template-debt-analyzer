# Web API 接口文档

## 概述

病历模板债务量化器提供 RESTful API 接口，支持病历分析、报告生成、反事实病历生成等功能。

## 基础信息

| 项目 | 值 |
|------|-----|
| Base URL | `http://localhost:8000` |
| 文档页面 | `http://localhost:8000/docs` |
| OpenAPI JSON | `http://localhost:8000/openapi.json` |

## 认证

API 默认无需认证。如需使用 LLM 功能，请在请求头中携带 API key：

```
Authorization: Bearer <your_api_key>
```

或直接在请求体中提供。

---

## 健康检查

### GET /health

检查服务健康状态。

**响应示例**：

```json
{
  "status": "healthy",
  "version": "0.1.0",
  "service": "EMR Template Debt Analyzer API"
}
```

---

## 病历分析

### POST /analyze

分析单份病历，返回债务评分和详细维度分析。

**请求体**：

```json
{
  "record": {
    "record_id": "emr_001",
    "department": "消化内科",
    "doctor": "张三",
    "timestamp": "2026-03-29T10:00:00",
    "sections": {
      "主诉": {
        "内容": "患者因腹痛入院",
        "书写时间": "2026-03-29T09:00:00"
      },
      "现病史": {
        "内容": "患者3天前无明显诱因出现腹痛...",
        "书写时间": "2026-03-29T09:05:00"
      },
      "体格检查": {
        "内容": "神志清，精神可，饮食正常...",
        "书写时间": "2026-03-29T09:06:00"
      }
    }
  },
  "parallel": true
}
```

**响应示例**：

```json
{
  "record_id": "emr_001",
  "department": "消化内科",
  "doctor": "张三",
  "debt_score": 45.67,
  "debt_level": "中风险",
  "dimensions": {
    "tcr": 12.5,
    "temporal": 38.2,
    "completeness_inversion": 85.0,
    "completeness_overall": 72.3,
    "template_term_ratio": 45.0,
    "term_density": 8.5
  },
  "main_issues": [
    "模板章节与自述章节存在明显完整性倒挂",
    "体格检查部分模板化程度较高",
    "部分章节书写时间过于集中"
  ],
  "suggestions": [
    "建议丰富现病史描述，增加个体化信息",
    "注意各章节书写时间的合理分布"
  ],
  "analyzed_at": "2026-03-29T10:30:00"
}
```

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| record | object | 是 | 病历数据对象 |
| record.record_id | string | 是 | 病历唯一标识 |
| record.department | string | 否 | 科室名称 |
| record.doctor | string | 否 | 医生姓名 |
| record.sections | object | 是 | 章节内容，键为章节名，值为对象 |
| record.sections.*.内容 | string | 是 | 章节文本内容 |
| record.sections.*.书写时间 | string | 否 | 章节书写时间（ISO格式） |
| parallel | boolean | 否 | 是否使用并行分析（默认true） |

---

## 报告生成

### POST /report

根据分析结果生成格式化报告。

**请求体**：

```json
{
  "analysis_result": {
    "record_id": "emr_001",
    "debt_score": 45.67,
    "dimensions": {
      "tcr": 12.5,
      "temporal": 38.2
    }
  },
  "format": "text"
}
```

**响应示例**（format: text）：

```
======================================
    病历模板债务分析报告
======================================

病历编号：emr_001
综合评分：45.67（中风险）

各维度得分：
  - TCR（模板覆盖率）：12.5%
  - 时间异常度：38.2
  - 完整性倒挂：85.0
  - 术语模板比例：45.0%

主要问题：
  1. 模板章节与自述章节存在明显完整性倒挂
  2. 体格检查部分模板化程度较高

改进建议：
  1. 建议丰富现病史描述，增加个体化信息
  2. 注意各章节书写时间的合理分布
```

**format 可选值**：`text` | `json` | `markdown`

---

## 反事实病历生成

### POST /counterfactual

生成去模板化反事实病历。

**请求体**：

```json
{
  "record": {
    "record_id": "emr_001",
    "sections": {
      "主诉": {"内容": "患者因腹痛入院"},
      "体格检查": {"内容": "神志清，精神可，饮食正常，大小便正常"}
    }
  },
  "api_key": "sk-xxx",
  "model": "gpt-4o-mini",
  "use_batch": false
}
```

**响应示例**：

```json
{
  "original_record_id": "emr_001",
  "counterfactual": "【主诉】\n患者因腹痛入院。\n\n【体格检查】\n[此处为临床信息]\n\n注：以上为去模板化示例，仅供参考。",
  "template_phrases_detected": [
    "神志清",
    "精神可",
    "饮食正常",
    "大小便正常"
  ],
  "method": "rule_based",
  "generated_at": "2026-03-29T10:35:00"
}
```

**字段说明**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| record | object | 是 | 原始病历对象 |
| api_key | string | 否 | LLM API密钥（不提供则使用降级策略） |
| model | string | 否 | LLM模型（默认gpt-4o-mini） |
| use_batch | boolean | 否 | 是否使用批量调用优化 |

---

## 科室排行榜

### GET /dept-ranking

获取科室债务排行榜。

**查询参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| format | string | 返回格式：json（默认）或 text |

**响应示例**：

```json
{
  "rankings": [
    {
      "rank": 1,
      "department": "骨科",
      "record_count": 3,
      "avg_debt_score": 58.32,
      "max_debt_score": 72.15,
      "min_debt_score": 45.21,
      "avg_tcr": 16.98,
      "avg_temporal_score": 52.3,
      "avg_completeness_inversion": 78.5
    },
    {
      "rank": 2,
      "department": "消化内科",
      "record_count": 3,
      "avg_debt_score": 52.18,
      "max_debt_score": 65.40,
      "min_debt_score": 41.20,
      "avg_tcr": 11.53,
      "avg_temporal_score": 48.7,
      "avg_completeness_inversion": 72.3
    }
  ],
  "generated_at": "2026-03-29T10:40:00"
}
```

---

## 语料库分析

### GET /corpus-ranking

获取语料库完整分析结果。

**查询参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| format | string | 返回格式：json（默认）或 text |

**响应示例**（简化）：

```json
{
  "global_stats": {
    "total_records": 15,
    "avg_debt_score": 42.35,
    "max_debt_score": 72.15,
    "min_debt_score": 18.20
  },
  "debt_distribution": {
    "高风险 (>=60)": 3,
    "中风险 (40-60)": 7,
    "低风险 (20-40)": 4,
    "正常 (<20)": 1
  },
  "dept_ranking": [...],
  "doctor_ranking": [...],
  "generated_at": "2026-03-29T10:45:00"
}
```

---

## 可视化数据

### GET /trend-data

获取债务趋势数据（用于折线图）。

**响应示例**：

```json
{
  "trend_data": [
    {
      "department": "消化内科",
      "records": [
        {"record_index": 0, "debt_score": 52.3},
        {"record_index": 1, "debt_score": 48.7},
        {"record_index": 2, "debt_score": 55.1}
      ]
    }
  ]
}
```

---

### GET /heatmap-data

获取科室债务热力图数据。

**响应示例**：

```json
{
  "heatmap_data": [
    {
      "department": "消化内科",
      "scores": [52.3, 48.7, 55.1, 51.2, 49.8]
    }
  ]
}
```

---

### GET /doctor-scatter-data

获取医生债务散点图数据。

**响应示例**：

```json
{
  "scatter_data": [
    {
      "doctor": "张三",
      "department": "消化内科",
      "tcr": 12.5,
      "temporal_score": 38.2,
      "debt_score": 52.3
    }
  ]
}
```

---

## 历史记录

### GET /history

获取历史分析记录列表。

**查询参数**：

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| department | string | - | 按科室过滤 |
| page | int | 1 | 页码 |
| page_size | int | 10 | 每页数量 |
| include_expired | boolean | false | 包含已过期记录 |

**响应示例**：

```json
{
  "total": 25,
  "page": 1,
  "page_size": 10,
  "records": [
    {
      "result_id": "1a659f963ad0fe8e",
      "record_id": "emr_001",
      "department": "消化内科",
      "doctor": "张三",
      "debt_score": 52.3,
      "created_at": "2026-03-29T10:30:00",
      "expire_at": "2026-04-05T10:30:00"
    }
  ]
}
```

---

### GET /history/{result_id}

获取指定历史分析的详细信息。

**路径参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| result_id | string | 分析结果ID |

**响应示例**：

```json
{
  "result_id": "1a659f963ad0fe8e",
  "record_id": "emr_001",
  "department": "消化内科",
  "doctor": "张三",
  "debt_score": 52.3,
  "dimensions": {...},
  "analysis_result": {...},
  "created_at": "2026-03-29T10:30:00",
  "expire_at": "2026-04-05T10:30:00"
}
```

---

## 缓存管理

### GET /cache/stats

获取缓存统计信息。

**响应示例**：

```json
{
  "total": 15,
  "active": 12,
  "expired": 3,
  "cache_dir": "output/analysis_cache"
}
```

---

### DELETE /cache/clear

清理缓存。

**查询参数**：

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| include_expired | boolean | true | 是否清理过期缓存 |

**响应示例**：

```json
{
  "message": "缓存清理成功",
  "deleted_count": 3
}
```

---

## 错误响应

所有错误响应遵循以下格式：

```json
{
  "error": "ErrorType",
  "message": "错误描述信息",
  "details": {},
  "timestamp": "2026-03-29T10:50:00"
}
```

**常见错误类型**：

| error | HTTP状态码 | 说明 |
|-------|------------|------|
| ValidationError | 400 | 请求参数验证失败 |
| FileNotFoundError | 404 | 请求的资源不存在 |
| APIError | 500 | API调用失败 |
| TimeoutError | 504 | 请求超时 |

---

## 速率限制

API 默认无速率限制。如使用 LLM API，请注意：
- OpenAI API：遵守账户配额限制
- Anthropic API：遵守 RPM 限制

建议在批量调用时使用 `use_batch: true` 参数启用请求合并优化。

---

## SDK 示例

### Python

```python
import requests

BASE_URL = "http://localhost:8000"

# 健康检查
resp = requests.get(f"{BASE_URL}/health")
print(resp.json())

# 分析病历
resp = requests.post(f"{BASE_URL}/analyze", json={
    "record": {
        "record_id": "emr_001",
        "sections": {
            "主诉": {"内容": "患者因腹痛入院"}
        }
    }
})
print(resp.json())

# 获取科室排行榜
resp = requests.get(f"{BASE_URL}/dept-ranking")
print(resp.json())
```

### curl

```bash
# 健康检查
curl http://localhost:8000/health

# 分析病历
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"record": {"record_id": "emr_001", "sections": {"主诉": {"内容": "患者因腹痛入院"}}}}'

# 获取科室排行榜
curl http://localhost:8000/dept-ranking
```