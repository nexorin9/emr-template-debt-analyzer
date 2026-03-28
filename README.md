# 病历模板债务量化器

EMR Template Debt Analyzer - 量化电子病历中预填充模板内容对真实临床信息的「稀释效应」

## 项目简介

本工具分析电子病历文本的模板词覆盖率、时间分布异常、章节完整性倒挂，生成「去模板化反事实病历」示例，输出科室/医生维度的模板债务排行榜。

### 核心功能

- **模板短语检测**：使用 N-gram 分析识别病历中的高频模板短语
- **时间分布分析**：检测病历章节书写时间分布异常，识别疑似后补/模板倒填行为
- **章节完整性分析**：检测模板章节与自述章节的完整性倒挂现象
- **综合债务评分**：整合多维度分析结果，计算综合「模板债务指数」
- **反事实病历生成**：使用 LLM 生成去模板化版本病历示例
- **多维度排行榜**：科室、医生、全院多层级债务排行榜

## 技术栈

- Python 3.11+
- NLP：jieba（中文分词）、NLTK
- 数据处理：pandas、scipy
- 可视化：matplotlib、seaborn、ECharts
- Web 服务：FastAPI、uvicorn
- CLI：Click
- LLM：OpenAI / Anthropic 兼容接口

## 安装

```bash
pip install -r requirements.txt
```

## 使用方法

### CLI 批量分析

```bash
# 分析病历目录
python -m src.cli analyze --data-dir data/ --output-dir output/

# 分析并生成批量科室报告
python -m src.cli analyze --data-dir data/ --output-dir output/ --batch-reports

# 分析并导出 CSV 排行榜
python -m src.cli analyze --data-dir data/ --output-dir output/ --csv-ranking

# 分析并生成批量报告 + CSV 排行榜
python -m src.cli analyze --data-dir data/ --output-dir output/ --batch-reports --csv-ranking

# 按科室过滤分析
python -m src.cli analyze -d data/ -D 消化内科 -o output/ -f json

# 生成反事实病历
python -m src.cli counterfactual --input data/sample_record.json --output output/counterfactual.txt

# 生成报告
python -m src.cli report --input output/summary.json --format markdown --output output/report.md

# 导出排行榜
python -m src.cli export-ranking -d data/ -o output/ -f csv

# 批量生成科室报告（独立命令）
python -m src.cli batch-reports -d data/ -o output/dept_reports/
```

### Web 服务

```bash
# 启动 API 服务
uvicorn src.web_api:app --host 0.0.0.0 --port 8000

# 或使用 CLI
python -m src.cli serve --port 8000
```

访问 http://localhost:8000 查看 Web 界面。

### Docker 部署

#### 快速启动

```bash
# 构建并启动 Web 服务
docker-compose up -d web

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f web
```

#### 带 Mock LLM 服务启动（用于测试/演示）

```bash
# 启动包含 Mock LLM 的完整服务
docker-compose --profile mock up -d

# 访问 Mock LLM 服务 http://localhost:5000
```

#### 手动 Docker 操作

```bash
# 构建镜像
docker build -t emr-template-debt-analyzer .

# 运行容器
docker run -d -p 8000:8000 \
  -v $(pwd)/data:/app/data:ro \
  -v $(pwd)/output:/app/output \
  emr-template-debt-analyzer
```

#### 配置 LLM API

**方式一：环境变量**

```bash
# 创建 .env 文件
cat > .env << EOF
OPENAI_API_KEY=your_api_key_here
ANTHROPIC_API_KEY=your_api_key_here
LLM_PROVIDER=openai
EOF

# 启动服务（会自动加载 .env）
docker-compose up -d
```

**方式二：docker-compose 环境变量**

```bash
# 编辑 docker-compose.yml 中的 web 服务 environment 区
# 添加：
# - OPENAI_API_KEY=your-key
# - ANTHROPIC_API_KEY=your-key
# - LLM_PROVIDER=openai

docker-compose up -d
```

#### 访问服务

- Web 界面：http://localhost:8000
- API 文档：http://localhost:8000/docs
- Mock LLM（可选）：http://localhost:5000

#### 停止服务

```bash
docker-compose down
```

### API 端点

启动服务后，访问 http://localhost:8000/docs 查看交互式 API 文档。

| 端点 | 方法 | 描述 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/analyze` | POST | 分析单份病历 |
| `/report` | POST | 生成格式化报告 |
| `/counterfactual` | POST | 生成去模板化反事实病历 |
| `/dept-ranking` | GET | 获取科室债务排行榜 |
| `/corpus-ranking` | GET | 获取语料库完整分析结果 |

#### 示例请求

```bash
# 健康检查
curl http://localhost:8000/health

# 分析病历
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"record": {"sections": {"主诉": {"内容": "患者因腹痛入院"}}}}

# 获取科室排行榜
curl http://localhost:8000/dept-ranking
```

### Python API

```python
from src.data_loader import load_emr_files
from src.debt_scorer import TemplateDebtScore

# 加载数据
records = load_emr_files("data/")

# 计算债务评分
scorer = TemplateDebtScore()
scores = scorer.rank_by_debt(records)
```

## 项目结构

```
emr-template-debt-analyzer/
├── src/
│   ├── __init__.py
│   ├── data_loader.py      # 数据加载
│   ├── preprocessor.py     # 文本预处理
│   ├── ngram_detector.py   # N-gram 模板检测
│   ├── temporal_analyzer.py # 时间分析
│   ├── section_completeness.py  # 章节完整性
│   ├── debt_scorer.py      # 债务评分
│   ├── counterfactual_generator.py # 反事实生成
│   ├── report_generator.py # 报告生成
│   ├── cli.py              # CLI 入口
│   ├── web_api.py          # Web API
│   └── config.py           # 配置管理
├── data/                   # 示例数据
├── templates/              # Web 模板
├── static/                 # 静态资源
├── docs/                   # 文档
└── requirements.txt
```

## 配置

### 环境变量

创建 `.env` 文件：

```env
OPENAI_API_KEY=your_api_key_here
ANTHROPIC_API_KEY=your_api_key_here
```

### 配置文件

编辑 `config.yaml` 调整评分权重、阈值等参数。

## 评分算法

模板债务指数（0-100）由以下五个维度加权计算：

1. **N-gram 模板覆盖率（TCR）**：模板短语在全文中的占比
2. **时间分布异常度**：章节书写时间的集中程度
3. **章节完整性倒挂度**：模板章节与自述章节的完整性差异
4. **N-gram 模板短语数量**：高频模板短语的种类数
5. **医学术语密度**：真实临床术语与模板术语的比例

详见以下文档：

- [评分算法详解](docs/scoring_algorithm.md) - 综合评分公式与权重设定依据
- [各维度定义与计算公式](docs/debt_dimension_explanation.md) - 五个维度的详细定义和计算方法
- [CLI 使用手册](docs/cli_user_guide.md) - 命令行工具完整使用指南
- [API 接口文档](docs/api_spec.md) - Web API 端点说明与示例

## 适用场景

- 医院信息科：监控科室/医生病历质量
- 医务管理部门：病历质控与评审支持
- 等级评审准备：自评与整改参考
- 临床教学：识别优秀病历与模板化病历

## 免责声明

本工具仅供辅助参考，最终判断应由人工复核做出。生成的「反事实病历」仅作为示例，不能用于实际临床。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |