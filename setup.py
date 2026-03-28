"""
病历模板债务量化器 - 安装配置
"""

from setuptools import setup, find_packages

setup(
    name="emr-template-debt-analyzer",
    version="0.1.0",
    description="EMR Template Debt Analyzer - 病历模板债务量化器",
    long_description=open("README.md", "r", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    author="EMR Template Debt Analyzer Team",
    python_requires=">=3.11",
    packages=find_packages(),
    install_requires=[
        "jieba>=0.42.1",
        "nltk>=3.8.1",
        "pandas>=2.0.0",
        "scipy>=1.10.0",
        "matplotlib>=3.7.0",
        "seaborn>=0.12.0",
        "fastapi>=0.104.0",
        "uvicorn>=0.24.0",
        "pydantic>=2.0.0",
        "click>=8.1.0",
        "openai>=1.0.0",
        "anthropic>=0.8.0",
        "httpx>=0.25.0",
        "python-dotenv>=1.0.0",
        "pyyaml>=6.0.1",
        "tqdm>=4.66.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-asyncio>=0.21.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "emr-template-debt=src.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Healthcare Industry",
        "Topic :: Scientific/Engineering :: Medical Science Apps.",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
)