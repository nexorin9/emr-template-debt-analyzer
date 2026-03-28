/**
 * EMR Template Debt Analyzer - Frontend JavaScript
 * 病历模板债务量化器 - 前端逻辑
 */

// API 基础配置
const API_BASE = window.location.origin;

// 状态管理
const state = {
  currentResult: null,
  counterfactualResult: null,
  deptRanking: [],
  isLoading: false
};

// ========== 工具函数 ==========

/**
 * 显示加载状态
 */
function showLoading(text = '处理中...') {
  let overlay = document.querySelector('.loading-overlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.className = 'loading-overlay';
    overlay.innerHTML = `
      <div class="loading-spinner"></div>
      <div class="loading-text">${text}</div>
    `;
    document.body.appendChild(overlay);
  }
  const loadingText = overlay.querySelector('.loading-text');
  if (loadingText) loadingText.textContent = text;
  overlay.style.display = 'flex';
}

/**
 * 隐藏加载状态
 */
function hideLoading() {
  const overlay = document.querySelector('.loading-overlay');
  if (overlay) {
    overlay.style.display = 'none';
  }
}

/**
 * 显示错误提示
 */
function showError(message) {
  const errorDiv = document.createElement('div');
  errorDiv.className = 'alert alert-error';
  errorDiv.textContent = message;
  errorDiv.style.cssText = 'position: fixed; top: 20px; right: 20px; z-index: 1001; max-width: 400px;';
  document.body.appendChild(errorDiv);
  setTimeout(() => errorDiv.remove(), 5000);
}

/**
 * 显示成功提示
 */
function showSuccess(message) {
  const successDiv = document.createElement('div');
  successDiv.className = 'alert alert-success';
  successDiv.textContent = message;
  successDiv.style.cssText = 'position: fixed; top: 20px; right: 20px; z-index: 1001; max-width: 400px;';
  document.body.appendChild(successDiv);
  setTimeout(() => successDiv.remove(), 3000);
}

/**
 * 获取债务等级标签
 */
function getDebtLevel(score) {
  if (score >= 60) return '高';
  if (score >= 40) return '中';
  if (score >= 20) return '低';
  return '正常';
}

/**
 * 获取债务等级CSS类
 */
function getDebtLevelClass(score) {
  if (score >= 60) return 'high';
  if (score >= 40) return 'medium';
  if (score >= 20) return 'low';
  return 'normal';
}

/**
 * 格式化日期时间
 */
function formatDateTime(dateStr) {
  if (!dateStr) return '-';
  const d = new Date(dateStr);
  return d.toLocaleString('zh-CN');
}

// ========== API 调用函数 ==========

/**
 * 健康检查
 */
async function healthCheck() {
  try {
    const resp = await fetch(`${API_BASE}/health`);
    if (!resp.ok) throw new Error('API 服务不可用');
    const data = await resp.json();
    console.log('API 状态:', data);
    return true;
  } catch (e) {
    console.error('健康检查失败:', e);
    return false;
  }
}

/**
 * 分析病历
 */
async function analyzeEMR(record) {
  const resp = await fetch(`${API_BASE}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ record })
  });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: '分析失败' }));
    throw new Error(err.detail || '分析失败');
  }
  return resp.json();
}

/**
 * 获取科室排行榜
 */
async function getDeptRanking(dataDir = null) {
  const url = dataDir
    ? `${API_BASE}/dept-ranking?data_dir=${encodeURIComponent(dataDir)}`
    : `${API_BASE}/dept-ranking`;
  const resp = await fetch(url);
  if (!resp.ok) throw new Error('获取排行榜失败');
  return resp.json();
}

/**
 * 生成反事实病历
 */
async function generateCounterfactual(record, apiKey = null, model = 'gpt-4o-mini', apiType = 'openai') {
  const payload = { record, model, api_type: apiType };
  if (apiKey) payload.api_key = apiKey;

  const resp = await fetch(`${API_BASE}/counterfactual`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: '生成失败' }));
    throw new Error(err.detail || '生成失败');
  }
  return resp.json();
}

/**
 * 生成报告
 */
async function generateReport(analysisResult, format = 'text') {
  const resp = await fetch(`${API_BASE}/report`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ analysis_result: analysisResult, format })
  });
  if (!resp.ok) throw new Error('报告生成失败');
  return resp.json();
}

// ========== 病历输入处理 ==========

/**
 * 从文本解析病历
 */
function parseEMRFromText(text) {
  // 简单的文本解析，按章节标题分割
  const sections = {};
  const lines = text.split('\n');

  let currentSection = null;
  let currentContent = [];

  for (const line of lines) {
    const trimmed = line.trim();

    // 检测章节标题（常见格式：### 章节名 或 章节名：）
    const sectionMatch = trimmed.match(/^(#{1,6}\s*)?([^\s：:]+)[:：]?$/);
    if (sectionMatch && trimmed.length < 20) {
      // 保存之前的章节
      if (currentSection) {
        sections[currentSection] = {
          '内容': currentContent.join('\n').trim(),
          '书写时间': new Date().toISOString()
        };
      }
      currentSection = sectionMatch[2] || sectionMatch[1];
      currentContent = [];
    } else if (currentSection) {
      currentContent.push(trimmed);
    }
  }

  // 保存最后一个章节
  if (currentSection) {
    sections[currentSection] = {
      '内容': currentContent.join('\n').trim(),
      '书写时间': new Date().toISOString()
    };
  }

  // 如果没有解析到章节，把全部内容放入"主诉"
  if (Object.keys(sections).length === 0) {
    sections['内容'] = {
      '内容': text.trim(),
      '书写时间': new Date().toISOString()
    };
  }

  return {
    sections,
    '模板债务等级': '待评估'
  };
}

/**
 * 从文件读取病历JSON
 */
function readEMRFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = e => {
      try {
        const data = JSON.parse(e.target.result);
        resolve(data);
      } catch (err) {
        reject(new Error('JSON 解析失败'));
      }
    };
    reader.onerror = () => reject(new Error('文件读取失败'));
    reader.readAsText(file);
  });
}

// ========== 结果显示 ==========

/**
 * 显示分析结果
 */
function displayAnalysisResult(result) {
  state.currentResult = result;

  // 跳转到结果页面
  window.location.href = `${window.location.pathname}?view=result`;
}

/**
 * 渲染分析结果（单页应用模式）
 */
function renderAnalysisResult(result) {
  const container = document.getElementById('result-container');
  if (!container) return;

  const debtLevel = getDebtLevel(result.debt_score);
  const levelClass = getDebtLevelClass(result.debt_score);

  container.innerHTML = `
    <div class="score-cards">
      <div class="score-card">
        <div class="score-value ${levelClass}">${result.debt_score.toFixed(1)}</div>
        <div class="score-label">模板债务指数</div>
        <div class="score-bar">
          <div class="score-bar-fill ${levelClass}" style="width: ${result.debt_score}%"></div>
        </div>
      </div>
      <div class="score-card">
        <div class="score-value">${result.department}</div>
        <div class="score-label">科室</div>
      </div>
      <div class="score-card">
        <div class="score-value">${result.doctor}</div>
        <div class="score-label">医生</div>
      </div>
      <div class="score-card">
        <div class="score-value ${levelClass}">${debtLevel}</div>
        <div class="score-label">债务等级</div>
      </div>
    </div>

    <div class="dimensions-grid">
      ${renderDimensionCard('模板覆盖率 (TCR)', result.dimensions?.tcr, '%', levelClass)}
      ${renderDimensionCard('时间异常得分', result.dimensions?.temporal, '分', levelClass)}
      ${renderDimensionCard('完整性倒挂得分', result.dimensions?.completeness_inversion, '分', levelClass)}
      ${renderDimensionCard('N-gram 模板密度', result.dimensions?.ngram_density, '%', levelClass)}
    </div>

    <div class="issues-recommendations">
      <div class="card">
        <h3 class="card-title">主要问题</h3>
        <ul class="issues-list">
          ${result.main_issues?.map(issue => `<li>${issue}</li>`).join('') || '<li>未发现明显问题</li>'}
        </ul>
      </div>
      <div class="card">
        <h3 class="card-title">改进建议</h3>
        <ul class="recommendations-list">
          ${result.recommendations?.map(rec => `<li>${rec}</li>`).join('') || '<li>继续保持</li>'}
        </ul>
      </div>
    </div>
  `;
}

/**
 * 渲染维度卡片
 */
function renderDimensionCard(name, value, unit, levelClass) {
  if (value === undefined || value === null) value = 0;
  const percent = Math.min(100, Math.max(0, value));
  return `
    <div class="dimension-card">
      <div class="dimension-header">
        <span class="dimension-name">${name}</span>
        <span class="dimension-value ${levelClass}">${typeof value === 'number' ? value.toFixed(1) : value}${unit}</span>
      </div>
      <div class="dimension-bar">
        <div class="dimension-bar-fill ${levelClass}" style="width: ${percent}%"></div>
      </div>
    </div>
  `;
}

/**
 * 渲染科室排行榜
 */
function renderDeptRanking(ranking) {
  const tbody = document.getElementById('dept-ranking-body');
  if (!tbody) return;

  tbody.innerHTML = ranking.map((dept, i) => {
    const levelClass = getDebtLevelClass(dept.avg_debt_score);
    const rankClass = i < 3 ? 'top' : 'normal';
    return `
      <tr>
        <td><span class="rank-badge ${rankClass}">${dept.rank}</span></td>
        <td>${dept.department}</td>
        <td>${dept.record_count}</td>
        <td><span class="dimension-value ${levelClass}">${dept.avg_debt_score.toFixed(1)}</span></td>
        <td>${(dept.avg_tcr || 0).toFixed(1)}%</td>
        <td>${(dept.avg_temporal_score || 0).toFixed(1)}</td>
      </tr>
    `;
  }).join('');
}

/**
 * 渲染反事实对比
 */
function renderCounterfactualCompare(original, counterfactual) {
  const container = document.getElementById('counterfactual-container');
  if (!container) return;

  container.innerHTML = `
    <div class="counterfactual-compare">
      <div class="compare-card original">
        <h4>📄 原始病历</h4>
        <div class="compare-text">${original}</div>
      </div>
      <div class="compare-card counterfactual">
        <h4>✨ 去模板化版本</h4>
        <div class="compare-text">${counterfactual.counterfactual_text || counterfactual}</div>
      </div>
    </div>
    ${counterfactual.detected_template_phrases?.length > 0 ? `
      <div class="card mt-24">
        <h3 class="card-title">检测到的模板短语</h3>
        <div style="display: flex; flex-wrap: wrap; gap: 8px;">
          ${counterfactual.detected_template_phrases.map(p => `
            <span style="background: #fce8e6; color: #c5221f; padding: 4px 12px; border-radius: 16px; font-size: 13px;">${p}</span>
          `).join('')}
        </div>
      </div>
    ` : ''}
  `;
}

// ========== 事件处理 ==========

/**
 * 初始化表单事件
 */
function initFormEvents() {
  // 分析按钮
  const analyzeBtn = document.getElementById('analyze-btn');
  if (analyzeBtn) {
    analyzeBtn.addEventListener('click', handleAnalyze);
  }

  // 生成反事实按钮
  const counterfactualBtn = document.getElementById('counterfactual-btn');
  if (counterfactualBtn) {
    counterfactualBtn.addEventListener('click', handleCounterfactual);
  }

  // 文件上传
  const fileInput = document.getElementById('emr-file');
  if (fileInput) {
    fileInput.addEventListener('change', handleFileUpload);
  }

  // Tab 切换
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', e => {
      const tabId = e.target.dataset.tab;
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
      e.target.classList.add('active');
      document.getElementById(tabId)?.classList.add('active');
    });
  });
}

/**
 * 处理分析请求
 */
async function handleAnalyze() {
  const textArea = document.getElementById('emr-text');
  const fileInput = document.getElementById('emr-file');

  let record;

  if (fileInput.files.length > 0) {
    try {
      record = await readEMRFile(fileInput.files[0]);
    } catch (e) {
      showError('文件读取失败: ' + e.message);
      return;
    }
  } else if (textArea.value.trim()) {
    record = parseEMRFromText(textArea.value);
  } else {
    showError('请输入病历内容或上传文件');
    return;
  }

  showLoading('正在分析病历...');

  try {
    const result = await analyzeEMR(record);
    state.currentResult = result;
    hideLoading();
    showSuccess('分析完成！');
    renderAnalysisResult(result);
    // 切换到结果标签
    document.querySelector('[data-tab="result-tab"]')?.click();
  } catch (e) {
    hideLoading();
    showError(e.message);
  }
}

/**
 * 处理文件上传
 */
function handleFileUpload(e) {
  const file = e.target.files[0];
  if (!file) return;

  const status = document.getElementById('file-status');
  if (status) {
    status.textContent = `已选择: ${file.name}`;
  }
}

/**
 * 处理反事实生成
 */
async function handleCounterfactual() {
  if (!state.currentResult) {
    showError('请先进行病历分析');
    return;
  }

  const apiKeyInput = document.getElementById('api-key');
  const modelSelect = document.getElementById('model-select');
  const apiTypeSelect = document.getElementById('api-type');

  const apiKey = apiKeyInput?.value || null;
  const model = modelSelect?.value || 'gpt-4o-mini';
  const apiType = apiTypeSelect?.value || 'openai';

  showLoading('正在生成去模板化病历...');

  try {
    // 构建请求用的病历记录
    const record = {
      sections: state.currentResult.sections || {},
      record_id: state.currentResult.record_id,
      department: state.currentResult.department,
      doctor: state.currentResult.doctor
    };

    const result = await generateCounterfactual(record, apiKey, model, apiType);
    state.counterfactualResult = result;
    hideLoading();
    showSuccess('反事实病历生成完成！');

    // 渲染对比
    const originalText = JSON.stringify(record.sections, null, 2);
    renderCounterfactualCompare(originalText, result);

    // 切换到反事实标签
    document.querySelector('[data-tab="counterfactual-tab"]')?.click();
  } catch (e) {
    hideLoading();
    showError(e.message);
  }
}

/**
 * 加载科室排行榜
 */
async function loadDeptRanking() {
  try {
    const data = await getDeptRanking();
    state.deptRanking = data.ranking || [];
    renderDeptRanking(state.deptRanking);

    // 渲染图表
    if (typeof renderRankingChart === 'function') {
      renderRankingChart(state.deptRanking);
    }
  } catch (e) {
    console.error('加载排行榜失败:', e);
  }
}

// ========== 可视化仪表盘 ==========

// ECharts 实例
let trendChart = null;
let heatmapChart = null;
let scatterChart = null;

/**
 * 获取趋势数据
 */
async function getTrendData() {
  const resp = await fetch(`${API_BASE}/trend-data`);
  if (!resp.ok) throw new Error('获取趋势数据失败');
  return resp.json();
}

/**
 * 获取热力图数据
 */
async function getHeatmapData() {
  const resp = await fetch(`${API_BASE}/heatmap-data`);
  if (!resp.ok) throw new Error('获取热力图数据失败');
  return resp.json();
}

/**
 * 获取散点图数据
 */
async function getDoctorScatterData() {
  const resp = await fetch(`${API_BASE}/doctor-scatter-data`);
  if (!resp.ok) throw new Error('获取散点图数据失败');
  return resp.json();
}

/**
 * 渲染债务趋势图
 */
function renderTrendChart(trendData, departments) {
  const container = document.getElementById('trendChart');
  if (!container) return;

  if (!trendChart) {
    trendChart = echarts.init(container);
  }

  // 按科室分组
  const series = departments.map(dept => {
    const deptData = trendData
      .filter(d => d.department === dept)
      .sort((a, b) => b.index - a.index)
      .map(d => [d.index, d.debt_score]);

    return {
      name: dept,
      type: 'line',
      smooth: true,
      data: deptData,
      emphasis: {
        focus: 'series'
      }
    };
  });

  const option = {
    tooltip: {
      trigger: 'axis',
      formatter: function(params) {
        let result = `病历序号: ${params[0].value[0]}<br/>`;
        params.forEach(p => {
          result += `${p.marker} ${p.seriesName}: <strong>${p.value[1].toFixed(1)}</strong><br/>`;
        });
        return result;
      }
    },
    legend: {
      data: departments,
      bottom: 10,
      type: 'scroll'
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      top: '10%',
      containLabel: true
    },
    xAxis: {
      type: 'value',
      name: '病历序号',
      min: 1,
      max: 5
    },
    yAxis: {
      type: 'value',
      name: '债务指数',
      min: 0,
      max: 100
    },
    series: series
  };

  trendChart.setOption(option);
}

/**
 * 渲染科室热力图
 */
function renderHeatmapChart(heatmapData, departments, maxRecords) {
  const container = document.getElementById('heatmapChart');
  if (!container) return;

  if (!heatmapChart) {
    heatmapChart = echarts.init(container);
  }

  // 构建热力图数据
  const data = heatmapData.map(d => [
    d.record_index - 1,
    departments.indexOf(d.department),
    d.debt_score || 0
  ]);

  const option = {
    tooltip: {
      position: 'top',
      formatter: function(params) {
        return `${departments[params.value[1]]}<br/>病历 #${params.value[0] + 1}<br/>债务指数: <strong>${params.value[2].toFixed(1)}</strong>`;
      }
    },
    grid: {
      left: '3%',
      right: '10%',
      bottom: '15%',
      top: '10%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      data: Array.from({length: maxRecords}, (_, i) => `病历 ${i + 1}`),
      name: '病历序号',
      splitArea: { show: true }
    },
    yAxis: {
      type: 'category',
      data: departments,
      name: '科室',
      splitArea: { show: true }
    },
    visualMap: {
      min: 0,
      max: 100,
      calculable: true,
      orient: 'vertical',
      right: '2%',
      top: 'center',
      inRange: {
        color: ['#52c41a', '#faad14', '#f5222d']
      },
      formatter: function(value) {
        return value.toFixed(0);
      }
    },
    series: [{
      type: 'heatmap',
      data: data,
      label: {
        show: true,
        formatter: function(params) {
          return params.value[2].toFixed(0);
        }
      },
      emphasis: {
        itemStyle: {
          shadowBlur: 10,
          shadowColor: 'rgba(0, 0, 0, 0.5)'
        }
      }
    }]
  };

  heatmapChart.setOption(option);
}

/**
 * 渲染医生散点图
 */
function renderScatterChart(scatterData) {
  const container = document.getElementById('scatterChart');
  if (!container) return;

  if (!scatterChart) {
    scatterChart = echarts.init(container);
  }

  // 按科室分组
  const departments = [...new Set(scatterData.map(d => d.department))];
  const series = departments.map(dept => {
    const deptData = scatterData.filter(d => d.department === dept);
    return {
      name: dept,
      type: 'scatter',
      symbolSize: function(data) {
        return Math.max(8, Math.min(25, data[2] / 4));
      },
      data: deptData.map(d => [d.tcr, d.temporal, d.debt_score, d.doctor]),
      emphasis: {
        focus: 'self',
        label: {
          show: true,
          formatter: function(params) {
            return params.value[3];
          },
          position: 'top'
        }
      }
    };
  });

  const option = {
    tooltip: {
      trigger: 'item',
      formatter: function(params) {
        const data = params.value;
        return `<strong>${data[3]}</strong> (${params.seriesName})<br/>` +
               `TCR: <strong>${data[0].toFixed(1)}%</strong><br/>` +
               `时间异常: <strong>${data[1].toFixed(1)}</strong><br/>` +
               `债务指数: <strong>${data[2].toFixed(1)}</strong>`;
      }
    },
    legend: {
      data: departments,
      bottom: 10,
      type: 'scroll'
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      top: '10%',
      containLabel: true
    },
    xAxis: {
      type: 'value',
      name: '模板覆盖率 (TCR) %',
      min: 0,
      max: 50
    },
    yAxis: {
      type: 'value',
      name: '时间异常得分',
      min: 0,
      max: 100
    },
    series: series
  };

  scatterChart.setOption(option);
}

/**
 * 加载仪表盘数据
 */
async function loadDashboardData() {
  try {
    showLoading('加载可视化数据...');

    const [trendResp, heatmapResp, scatterResp] = await Promise.all([
      getTrendData(),
      getHeatmapData(),
      getDoctorScatterData()
    ]);

    hideLoading();

    // 渲染趋势图
    if (trendResp.trend_data && trendResp.trend_data.length > 0) {
      renderTrendChart(trendResp.trend_data, trendResp.departments);
    }

    // 渲染热力图
    if (heatmapResp.heatmap_data && heatmapResp.heatmap_data.length > 0) {
      renderHeatmapChart(heatmapResp.heatmap_data, heatmapResp.departments, heatmapResp.max_records);
    }

    // 渲染散点图
    if (scatterResp.scatter_data && scatterResp.scatter_data.length > 0) {
      renderScatterChart(scatterResp.scatter_data);
    }

  } catch (e) {
    hideLoading();
    console.error('加载仪表盘数据失败:', e);
    showError('加载可视化数据失败: ' + e.message);
  }
}

/**
 * 窗口调整时重绘图表
 */
function resizeCharts() {
  if (trendChart) trendChart.resize();
  if (heatmapChart) heatmapChart.resize();
  if (scatterChart) scatterChart.resize();
}

// ========== 初始化 ==========

/**
 * 页面加载完成后初始化
 */
document.addEventListener('DOMContentLoaded', async () => {
  // 检查 API 状态
  const apiOk = await healthCheck();
  if (!apiOk) {
    showError('无法连接到 API 服务，请确保服务器已启动');
  }

  // 初始化表单事件
  initFormEvents();

  // 检查URL参数，决定显示哪个视图
  const params = new URLSearchParams(window.location.search);
  if (params.get('view') === 'result' && state.currentResult) {
    renderAnalysisResult(state.currentResult);
    document.querySelector('[data-tab="result-tab"]')?.click();
  }

  // 加载科室排行榜
  loadDeptRanking();

  // 监听窗口调整以重绘图表
  window.addEventListener('resize', resizeCharts);

  // Tab 切换时加载仪表盘数据
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', e => {
      const tabId = e.target.dataset.tab;
      if (tabId === 'dashboard-tab') {
        // 延迟加载仪表盘数据，确保 tab 内容已显示
        setTimeout(() => {
          resizeCharts();
          loadDashboardData();
        }, 100);
      }
    });
  });
});

// ========== 导出给全局使用 ==========
window.EMRAnalyzer = {
  analyzeEMR,
  generateCounterfactual,
  getDeptRanking,
  renderAnalysisResult,
  renderDeptRanking,
  loadDashboardData,
  state
};