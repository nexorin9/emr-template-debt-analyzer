# CLI 详细使用手册

## 概述

病历模板债务量化器提供完整的命令行界面，支持批量分析、报告生成、反事实病历生成等功能。

## 快速开始

```bash
# 进入项目目录
cd emr-template-debt-analyzer

# 分析病历目录
python -m src.cli analyze --data-dir data/

# 查看帮助
python -m src.cli --help
```

## 命令总览

| 命令 | 说明 |
|------|------|
| `analyze` | 分析病历目录，生成债务评分和排行榜 |
| `report` | 根据分析结果生成报告 |
| `counterfactual` | 生成去模板化反事实病历 |
| `export-ranking` | 导出排行榜数据 |
| `batch-reports` | 批量生成科室报告 |

---

## analyze 命令

### 功能

分析指定目录下的所有病历文件，生成债务评分、科室/医生排行榜、图表等输出。

### 基本用法

```bash
python -m src.cli analyze --data-dir <目录> --output-dir <输出目录>
```

### 参数

| 参数 | 简写 | 类型 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--data-dir` | `-d` | 路径 | required | 病历数据目录 |
| `--output-dir` | `-o` | 路径 | output/ | 输出目录 |
| `--dept` | `-D` | 字符串 | - | 按科室过滤（模糊匹配） |
| `--doctor` | `-d` | 字符串 | - | 按医生过滤 |
| `--format` | `-f` | text/json/both | both | 输出格式 |
| `--verbose` | `-v` | 布尔 | False | 详细输出 |
| `--parallel` | - | 布尔 | True | 启用多进程并行 |
| `--workers` | `-w` | 整数 | CPU核心数 | 并行进程数 |
| `--batch-reports` | - | 布尔 | False | 生成批量科室报告 |
| `--csv-ranking` | - | 布尔 | False | 导出CSV排行榜 |
| `--log-level` | `-l` | DEBUG/INFO/WARNING/ERROR | INFO | 日志级别 |

### 示例

```bash
# 基本分析
python -m src.cli analyze --data-dir data/

# 指定输出目录
python -m src.cli analyze -d data/ -o output/

# 过滤科室
python -m src.cli analyze -d data/ -D 消化内科

# 输出JSON格式
python -m src.cli analyze -d data/ -f json

# 启用详细输出
python -m src.cli analyze -d data/ -v

# 禁用多进程（串行处理）
python -m src.cli analyze -d data/ --no-parallel

# 指定并行进程数
python -m src.cli analyze -d data/ --workers 4

# 生成批量科室报告
python -m src.cli analyze -d data/ --batch-reports

# 导出CSV排行榜
python -m src.cli analyze -d data/ --csv-ranking

# 组合使用
python -m src.cli analyze -d data/ -o output/ --batch-reports --csv-ranking -v
```

### 输出文件

分析完成后，输出目录会生成以下文件：

```
output/
├── corpus_report.txt          # 文本格式汇总报告
├── corpus_report.json         # JSON格式完整结果
├── dept_ranking.png           # 科室债务排行榜图表
├── debt_distribution.png      # 债务评分分布图
├── comparison.png             # 高低债务对比图
├── dept_ranking.csv           # 科室排行榜CSV（需 --csv-ranking）
├── doctor_ranking.csv         # 医生排行榜CSV（需 --csv-ranking）
└── dept_reports/              # 批量科室报告目录（需 --batch-reports）
    ├── 消化内科_report.txt
    ├── 心内科_report.txt
    └── ...
```

---

## report 命令

### 功能

根据已有的分析结果（JSON格式）生成格式化报告。

### 基本用法

```bash
python -m src.cli report --input <输入文件> --format <格式> --output <输出文件>
```

### 参数

| 参数 | 简写 | 类型 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--input` | `-i` | 路径 | required | 分析结果JSON文件 |
| `--format` | `-f` | text/json/markdown | text | 报告格式 |
| `--output` | `-o` | 路径 | required | 输出文件路径 |
| `--verbose` | `-v` | 布尔 | False | 详细输出 |

### 示例

```bash
# 生成文本报告
python -m src.cli report -i output/corpus_report.json -f text -o output/report.txt

# 生成Markdown报告
python -m src.cli report -i output/corpus_report.json -f markdown -o output/report.md

# 生成JSON报告
python -m src.cli report -i output/corpus_report.json -f json -o output/report.json
```

---

## counterfactual 命令

### 功能

生成去模板化反事实病历。可使用 LLM API（需配置 API key）或基于规则的降级方法。

### 基本用法

```bash
python -m src.cli counterfactual --input <病历文件> --output <输出文件>
```

### 参数

| 参数 | 简写 | 类型 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--input` | `-i` | 路径 | required | 病历JSON文件 |
| `--output` | `-o` | 路径 | required | 输出文件路径 |
| `--api-key` | - | 字符串 | 环境变量 | API密钥 |
| `--model` | `-m` | 字符串 | gpt-4o-mini | LLM模型名称 |
| `--api-type` | `-t` | openai/anthropic | openai | API类型 |
| `--verbose` | `-v` | 布尔 | False | 详细输出 |

### 示例

```bash
# 使用降级策略（无API key）
python -m src.cli counterfactual -i data/emr_gao_001.json -o output/counterfactual.txt

# 使用OpenAI API
python -m src.cli counterfactual -i data/emr_gao_001.json -o output/cf.txt --api-key $OPENAI_API_KEY

# 使用Anthropic API
python -m src.cli counterfactual -i data/emr_gao_001.json -o output/cf.txt --api-type anthropic
```

### 降级策略说明

当无法调用 LLM API 时，系统使用基于规则的降级方法：
1. 检测文本中的模板短语（体格检查套话、否认语等）
2. 将模板短语替换为 `[此处为临床信息]` 占位符
3. 输出去模板化版本

---

## export-ranking 命令

### 功能

导出科室/医生债务排行榜为 CSV 或 JSON 格式。

### 基本用法

```bash
python -m src.cli export-ranking --data-dir <目录> --output-dir <目录> --format <格式>
```

### 参数

| 参数 | 简写 | 类型 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--data-dir` | `-d` | 路径 | required | 病历数据目录 |
| `--output-dir` | `-o` | 路径 | output/ | 输出目录 |
| `--format` | `-f` | csv/json/both | csv | 导出格式 |
| `--verbose` | `-v` | 布尔 | False | 详细输出 |

### 示例

```bash
# 导出CSV格式
python -m src.cli export-ranking -d data/ -f csv

# 导出JSON格式
python -m src.cli export-ranking -d data/ -f json

# 导出两种格式
python -m src.cli export-ranking -d data/ -f both
```

### 输出文件

```
output/
├── dept_ranking.csv      # 科室排行榜
├── doctor_ranking.csv    # 医生排行榜
├── dept_ranking.json     # 科室排行榜完整JSON
└── doctor_ranking.json   # 医生排行榜完整JSON
```

---

## batch-reports 命令

### 功能

为每个科室单独生成报告（text、json、markdown 三种格式）。

### 基本用法

```bash
python -m src.cli batch-reports --data-dir <目录> --output-dir <目录>
```

### 参数

| 参数 | 简写 | 类型 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--data-dir` | `-d` | 路径 | required | 病历数据目录 |
| `--output-dir` | `-o` | 路径 | output/dept_reports/ | 输出目录 |
| `--verbose` | `-v` | 布尔 | False | 详细输出 |

### 示例

```bash
# 生成批量科室报告
python -m src.cli batch-reports -d data/

# 指定输出目录
python -m src.cli batch-reports -d data/ -o output/dept_reports/
```

### 输出结构

```
output/dept_reports/
├── 消化内科/
│   ├── report.txt
│   ├── report.json
│   └── report.md
├── 心内科/
│   ├── report.txt
│   ├── report.json
│   └── report.md
└── ...
```

---

## serve 命令

### 功能

启动 Web API 服务。

### 基本用法

```bash
python -m src.cli serve --port <端口>
```

### 参数

| 参数 | 简写 | 类型 | 默认值 | 说明 |
|------|------|------|--------|------|
| `--host` | `-h` | 字符串 | 0.0.0.0 | 主机地址 |
| `--port` | `-p` | 整数 | 8000 | 端口号 |
| `--reload` | - | 布尔 | False | 启用热重载 |
| `--log-level` | `-l` | 字符串 | INFO | 日志级别 |

### 示例

```bash
# 默认启动
python -m src.cli serve

# 指定端口
python -m src.cli serve --port 8080

# 启用热重载（开发模式）
python -m src.cli serve --reload

# 指定日志级别
python -m src.cli serve --log-level DEBUG
```

---

## 全局参数

以下参数适用于所有命令：

| 参数 | 简写 | 类型 | 说明 |
|------|------|------|------|
| `--help` | `-h` | - | 显示帮助信息 |
| `--version` | `-v` | - | 显示版本信息 |
| `--log-level` | `-l` | DEBUG/INFO/WARNING/ERROR | 日志级别 |

---

## 常见问题

### Q: 如何查看详细调试信息？

使用 `--verbose` 或 `--log-level DEBUG`：

```bash
python -m src.cli analyze -d data/ -v --log-level DEBUG
```

### Q: 多进程分析失败怎么办？

使用 `--no-parallel` 禁用多进程：

```bash
python -m src.cli analyze -d data/ --no-parallel
```

### Q: 如何只分析单个科室？

使用 `--dept` 参数（支持模糊匹配）：

```bash
python -m src.cli analyze -d data/ --dept 消化内科
```

### Q: LLM API 调用失败怎么办？

系统会自动降级到基于规则的生成方法，无需额外操作。如需强制使用降级方法，可不设置 API key。

### Q: 输出文件过多怎么办？

使用 `--format json` 只输出 JSON 格式，或使用 `--no-batch-reports` 禁用批量报告：

```bash
python -m src.cli analyze -d data/ -f json --no-batch-reports
```