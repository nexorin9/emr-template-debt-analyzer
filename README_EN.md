# EMR Template Debt Analyzer

EMR Template Debt Analyzer - Quantifying the "dilution effect" of pre-filled template content on genuine clinical information in electronic medical records

## Project Overview

This tool analyzes template phrase coverage, temporal distribution anomalies, and section completeness inversions in EMR text. It generates "de-templatized counterfactual medical records" as examples and outputs template debt rankings at the department/physician level.

### Core Features

- **Template Phrase Detection**: Uses N-gram analysis to identify high-frequency template phrases in medical records
- **Temporal Distribution Analysis**: Detects abnormal writing time distributions across record sections to identify suspected backfilling/templated date-filling behaviors
- **Section Completeness Analysis**: Detects completeness inversion between templated and self-documented sections
- **Comprehensive Debt Scoring**: Integrates multi-dimensional analysis results to calculate a comprehensive "Template Debt Index"
- **Counterfactual Medical Record Generation**: Uses LLM to generate de-templatized example records
- **Multi-dimensional Rankings**: Department, physician, and hospital-wide debt rankings

## Tech Stack

- Python 3.11+
- NLP: jieba (Chinese word segmentation), NLTK
- Data Processing: pandas, scipy
- Visualization: matplotlib, seaborn, ECharts
- Web Service: FastAPI, uvicorn
- CLI: Click
- LLM: OpenAI / Anthropic compatible interfaces

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### CLI Batch Analysis

```bash
# Analyze medical records directory
python -m src.cli analyze --data-dir data/ --output-dir output/

# Analyze and generate batch department reports
python -m src.cli analyze --data-dir data/ --output-dir output/ --batch-reports

# Analyze and export CSV rankings
python -m src.cli analyze --data-dir data/ --output-dir output/ --csv-ranking

# Analyze with batch reports and CSV rankings
python -m src.cli analyze --data-dir data/ --output-dir output/ --batch-reports --csv-ranking

# Filter by department
python -m src.cli analyze -d data/ -D 消化内科 -o output/ -f json

# Generate counterfactual medical record
python -m src.cli counterfactual --input data/sample_record.json --output output/counterfactual.txt

# Generate report
python -m src.cli report --input output/summary.json --format markdown --output output/report.md

# Export rankings
python -m src.cli export-ranking -d data/ -o output/ -f csv

# Batch generate department reports (standalone command)
python -m src.cli batch-reports -d data/ -o output/dept_reports/
```

### Web Service

```bash
# Start API service
uvicorn src.web_api:app --host 0.0.0.0 --port 8000

# Or use CLI
python -m src.cli serve --port 8000
```

Access http://localhost:8000 to view the web interface.

### Docker Deployment

#### Quick Start

```bash
# Build and start web service
docker-compose up -d web

# Check service status
docker-compose ps

# View logs
docker-compose logs -f web
```

#### Start with Mock LLM Service (for testing/demo)

```bash
# Start complete service with Mock LLM
docker-compose --profile mock up -d

# Access Mock LLM service at http://localhost:5000
```

#### Manual Docker Operations

```bash
# Build image
docker build -t emr-template-debt-analyzer .

# Run container
docker run -d -p 8000:8000 \
  -v $(pwd)/data:/app/data:ro \
  -v $(pwd)/output:/app/output \
  emr-template-debt-analyzer
```

#### Configure LLM API

**Method 1: Environment Variables**

```bash
# Create .env file
cat > .env << EOF
OPENAI_API_KEY=your_api_key_here
ANTHROPIC_API_KEY=your_api_key_here
LLM_PROVIDER=openai
EOF

# Start service (auto-loads .env)
docker-compose up -d
```

**Method 2: docker-compose Environment Variables**

```bash
# Edit web service environment section in docker-compose.yml
# Add:
# - OPENAI_API_KEY=your-key
# - ANTHROPIC_API_KEY=your-key
# - LLM_PROVIDER=openai

docker-compose up -d
```

#### Access Services

- Web Interface: http://localhost:8000
- API Documentation: http://localhost:8000/docs
- Mock LLM (optional): http://localhost:5000

#### Stop Services

```bash
docker-compose down
```

### API Endpoints

After starting the service, visit http://localhost:8000/docs for interactive API documentation.

| Endpoint | Method | Description |
|------|------|------|
| `/health` | GET | Health check |
| `/analyze` | POST | Analyze single medical record |
| `/report` | POST | Generate formatted report |
| `/counterfactual` | POST | Generate de-templatized counterfactual record |
| `/dept-ranking` | GET | Get department debt rankings |
| `/corpus-ranking` | GET | Get full corpus analysis results |

#### Example Requests

```bash
# Health check
curl http://localhost:8000/health

# Analyze medical record
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"record": {"sections": {"主诉": {"内容": "患者因腹痛入院"}}}}'

# Get department rankings
curl http://localhost:8000/dept-ranking
```

### Python API

```python
from src.data_loader import load_emr_files
from src.debt_scorer import TemplateDebtScore

# Load data
records = load_emr_files("data/")

# Calculate debt scores
scorer = TemplateDebtScore()
scores = scorer.rank_by_debt(records)
```

## Project Structure

```
emr-template-debt-analyzer/
├── src/
│   ├── __init__.py
│   ├── data_loader.py      # Data loading
│   ├── preprocessor.py     # Text preprocessing
│   ├── ngram_detector.py   # N-gram template detection
│   ├── temporal_analyzer.py # Temporal analysis
│   ├── section_completeness.py  # Section completeness
│   ├── debt_scorer.py      # Debt scoring
│   ├── counterfactual_generator.py # Counterfactual generation
│   ├── report_generator.py # Report generation
│   ├── cli.py              # CLI entry point
│   ├── web_api.py          # Web API
│   └── config.py           # Configuration management
├── data/                   # Sample data
├── templates/              # Web templates
├── static/                 # Static resources
├── docs/                   # Documentation
└── requirements.txt
```

## Configuration

### Environment Variables

Create a `.env` file:

```env
OPENAI_API_KEY=your_api_key_here
ANTHROPIC_API_KEY=your_api_key_here
```

### Configuration File

Edit `config.yaml` to adjust scoring weights, thresholds, and other parameters.

## Scoring Algorithm

The Template Debt Index (0-100) is calculated from five weighted dimensions:

1. **N-gram Template Coverage Ratio (TCR)**: Proportion of template phrases in the full text
2. **Temporal Distribution Anomaly**: Concentration of section writing times
3. **Section Completeness Inversion**: Completeness difference between templated and self-documented sections
4. **N-gram Template Phrase Count**: Number of high-frequency template phrase types
5. **Medical Terminology Density**: Ratio of genuine clinical terms to template terms

See documentation:

- [Scoring Algorithm Details](docs/scoring_algorithm.md) - Comprehensive scoring formula and weight rationale
- [Dimension Definitions and Formulas](docs/debt_dimension_explanation.md) - Detailed definitions and calculations for the five dimensions
- [CLI User Guide](docs/cli_user_guide.md) - Complete guide for command-line tools
- [API Specification](docs/api_spec.md) - Web API endpoint documentation and examples

## Use Cases

- Hospital IT Department: Monitor department/physician medical record quality
- Medical Administration: Medical record quality control and review support
- Grade Review Preparation: Self-assessment and improvement reference
- Clinical Teaching: Identify excellent records vs. templated records

## Disclaimer

This tool is for auxiliary reference only. Final judgments should be made after manual review. Generated "counterfactual medical records" are for demonstration purposes only and should not be used for actual clinical practice.

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
