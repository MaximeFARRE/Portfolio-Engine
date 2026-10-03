/**
 * PORTFOLIO ENGINE STUDIO — APPLICATION CONTROLLER
 * High-performance, vanilla ES module for quantitative analytics.
 */

// Color mapping for multi-asset charts
const ASSET_COLORS = [
  '#38BDF8', // Sky / Cyan
  '#818CF8', // Indigo
  '#34D399', // Emerald
  '#FBBF24', // Amber
  '#F43F5E', // Rose
  '#A78BFA', // Purple
  '#FB923C', // Orange
  '#2DD4BF', // Teal
  '#E879F9', // Fuchsia
];

class PortfolioStudioApp {
  constructor() {
    this.state = {
      tickers: ['SPY', 'TLT', 'IEF', 'GLD', 'DBC'],
      strategy: 'equal_risk_contribution',
      startDate: '2018-01-01',
      endDate: '2025-01-01',
      benchmark: 'SPY',
      rebalance: 'monthly',
      costsBps: 5.0,
      capital: 10000.0,
      chartMode: 'nav', // 'nav' | 'drawdown'
      activeDrawerTab: 'stress',
      currentResult: null,
      isLoading: false,
    };

    this.presets = {
      all_weather: {
        name: 'Ray Dalio All-Weather',
        tickers: ['SPY', 'TLT', 'IEF', 'GLD', 'DBC'],
        strategy: 'equal_risk_contribution',
      },
      classic_60_40: {
        name: 'Classique 60/40 (SPY / TLT)',
        tickers: ['SPY', 'TLT'],
        strategy: 'equal_weight',
      },
      permanent_portfolio: {
        name: 'Harry Browne Permanent',
        tickers: ['SPY', 'TLT', 'GLD', 'SHY'],
        strategy: 'equal_weight',
      },
      core_growth_diversified: {
        name: 'Global Growth & Multi-Asset',
        tickers: ['SPY', 'QQQ', 'EEM', 'TLT', 'GLD', 'VNQ'],
        strategy: 'hierarchical_risk_parity',
      },
    };

    this.initElements();
    this.bindEvents();
    this.renderTickerTags();
    this.runAnalysis(); // Initial automated run
  }

  initElements() {
    // Nav rail
    this.navButtons = document.querySelectorAll('.nav-item');
    this.viewPanels = document.querySelectorAll('.view-panel');

    // Controls
    this.presetSelect = document.getElementById('preset-select');
    this.tickersContainer = document.getElementById('tickers-container');
    this.addTickerInput = document.getElementById('add-ticker-input');
    this.btnAddTicker = document.getElementById('btn-add-ticker');
    this.strategySelect = document.getElementById('strategy-select');
    this.startDateInput = document.getElementById('start-date');
    this.endDateInput = document.getElementById('end-date');
    this.quickRangeBtns = document.querySelectorAll('.range-btn');
    this.rebalanceSelect = document.getElementById('rebalance-select');
    this.benchmarkInput = document.getElementById('benchmark-input');
    this.costsInput = document.getElementById('costs-input');
    this.capitalInput = document.getElementById('capital-input');
    this.btnRunAnalysis = document.getElementById('btn-run-analysis');
    this.loadingOverlay = document.getElementById('loading-overlay');

    // Dashboard elements
    this.portfolioTitle = document.getElementById('portfolio-title');
    this.badgeStrategy = document.getElementById('badge-strategy');
    this.badgePeriod = document.getElementById('badge-period');
    this.kpiCagr = document.getElementById('kpi-cagr');
    this.kpiCagrBench = document.getElementById('kpi-cagr-bench');
    this.kpiSharpe = document.getElementById('kpi-sharpe');
    this.kpiSortino = document.getElementById('kpi-sortino');
    this.kpiMdd = document.getElementById('kpi-mdd');
    this.kpiCalmar = document.getElementById('kpi-calmar');
    this.kpiVol = document.getElementById('kpi-vol');
    this.kpiVolBench = document.getElementById('kpi-vol-bench');
    this.kpiVar = document.getElementById('kpi-var');
    this.kpiCvar = document.getElementById('kpi-cvar');

    // Chart elements
    this.chartContainer = document.getElementById('main-chart-container');
    this.svgChart = document.getElementById('main-svg-chart');
    this.chartTooltip = document.getElementById('chart-tooltip');
    this.chartToggleBtns = document.querySelectorAll('.chart-toggle-btn');
    this.legendBenchLabel = document.getElementById('legend-bench-label');

    // Allocation & Table
    this.donutSvg = document.getElementById('donut-svg');
    this.assetCount = document.getElementById('asset-count');
    this.riskBarsContainer = document.getElementById('risk-bars-container');
    this.allocationTableBody = document.getElementById('allocation-table-body');

    // Drawer tabs
    this.drawerTabs = document.querySelectorAll('.drawer-tab');
    this.tabPanes = document.querySelectorAll('.tab-pane');
    this.stressContainer = document.getElementById('stress-scenarios-container');
    this.factorsContainer = document.getElementById('factors-container');
    this.alertsContainer = document.getElementById('monitoring-alerts-container');
    this.monthlyContainer = document.getElementById('monthly-matrix-container');

    // Tearsheet Modal
    this.btnOpenTearsheet = document.getElementById('btn-open-tearsheet');
    this.tearsheetModal = document.getElementById('tearsheet-modal');
    this.btnCloseModal = document.getElementById('btn-close-modal');
    this.btnPrintTearsheet = document.getElementById('btn-print-tearsheet');
    this.tearsheetIframe = document.getElementById('tearsheet-iframe');
  }

  bindEvents() {
    // Navigation rail routing
    this.navButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        const view = btn.dataset.view;
        this.navButtons.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');

        this.viewPanels.forEach((p) => p.classList.remove('active'));
        const target = document.getElementById(`view-${view}`);
        if (target) target.classList.add('active');
      });
    });

    // Preset portfolio selector
    this.presetSelect.addEventListener('change', (e) => {
      const val = e.target.value;
      if (this.presets[val]) {
        const p = this.presets[val];
        this.state.tickers = [...p.tickers];
        this.state.strategy = p.strategy;
        this.strategySelect.value = p.strategy;
        this.portfolioTitle.textContent = p.name;
        this.renderTickerTags();
        this.runAnalysis();
      }
    });

    // Add ticker
    const handleAddTicker = () => {
      const raw = this.addTickerInput.value.trim().toUpperCase();
      if (raw && !this.state.tickers.includes(raw)) {
        this.state.tickers.push(raw);
        this.addTickerInput.value = '';
        this.presetSelect.value = 'custom';
        this.portfolioTitle.textContent = 'Allocation Personnalisée';
        this.renderTickerTags();
      }
    };
    this.btnAddTicker.addEventListener('click', handleAddTicker);
    this.addTickerInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') handleAddTicker();
    });

    // Quick add chips
    document.querySelectorAll('.chip-btn').forEach((chip) => {
      chip.addEventListener('click', () => {
        const sym = chip.dataset.add;
        if (sym && !this.state.tickers.includes(sym)) {
          this.state.tickers.push(sym);
          this.renderTickerTags();
        }
      });
    });

    // Date quick ranges
    this.quickRangeBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        this.quickRangeBtns.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        const years = parseInt(btn.dataset.years, 10);
        const end = new Date(this.endDateInput.value || '2025-01-01');
        const start = new Date(end);
        start.setFullYear(end.getFullYear() - years);
        this.startDateInput.value = start.toISOString().split('T')[0];
        this.state.startDate = this.startDateInput.value;
        this.runAnalysis();
      });
    });

    // Strategy select
    this.strategySelect.addEventListener('change', (e) => {
      this.state.strategy = e.target.value;
    });

    // Run Button
    this.btnRunAnalysis.addEventListener('click', () => this.runAnalysis());

    // Chart mode toggle
    this.chartToggleBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        this.chartToggleBtns.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        this.state.chartMode = btn.dataset.mode;
        this.renderMainChart();
      });
    });

    // Drawer tabs
    this.drawerTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const target = tab.dataset.tab;
        this.drawerTabs.forEach((t) => t.classList.remove('active'));
        tab.classList.add('active');

        this.tabPanes.forEach((p) => p.classList.remove('active'));
        const activePane = document.getElementById(`tab-${target}`);
        if (activePane) activePane.classList.add('active');
      });
    });

    // Tearsheet Modal
    this.btnOpenTearsheet.addEventListener('click', () => this.openTearsheetModal());
    this.btnCloseModal.addEventListener('click', () => this.tearsheetModal.classList.add('hidden'));
    this.btnPrintTearsheet.addEventListener('click', () => {
      if (this.tearsheetIframe.contentWindow) {
        this.tearsheetIframe.contentWindow.print();
      }
    });

    // Chart mouse hover / tooltip interaction
    this.svgChart.addEventListener('mousemove', (e) => this.handleChartHover(e));
    this.svgChart.addEventListener('mouseleave', () => this.chartTooltip.classList.add('hidden'));
  }

  renderTickerTags() {
    this.tickersContainer.innerHTML = '';
    this.state.tickers.forEach((ticker) => {
      const tag = document.createElement('div');
      tag.className = 'ticker-tag';
      tag.innerHTML = `
        <span>${ticker}</span>
        <button type="button" data-remove="${ticker}" title="Supprimer ${ticker}">✕</button>
      `;
      tag.querySelector('button').addEventListener('click', () => {
        if (this.state.tickers.length > 2) {
          this.state.tickers = this.state.tickers.filter((t) => t !== ticker);
          this.renderTickerTags();
        } else {
          alert('Le portefeuille doit contenir au moins 2 actifs.');
        }
      });
      this.tickersContainer.appendChild(tag);
    });
  }

  async runAnalysis() {
    if (this.state.isLoading) return;
    this.state.isLoading = true;
    this.loadingOverlay.classList.remove('hidden');

    this.state.startDate = this.startDateInput.value;
    this.state.endDate = this.endDateInput.value;
    this.state.strategy = this.strategySelect.value;
    this.state.benchmark = this.benchmarkInput.value.trim().toUpperCase() || 'SPY';
    this.state.rebalance = this.rebalanceSelect.value;
    this.state.costsBps = parseFloat(this.costsInput.value) || 5.0;
    this.state.capital = parseFloat(this.capitalInput.value) || 10000.0;

    const payload = {
      tickers: this.state.tickers,
      strategy: this.state.strategy,
      benchmark: this.state.benchmark,
      start_date: this.state.startDate,
      end_date: this.state.endDate,
      initial_capital: this.state.capital,
      rebalance_frequency: this.state.rebalance,
      transaction_cost_bps: this.state.costsBps,
      slippage_bps: 0.0,
    };

    try {
      const response = await fetch('/api/backtest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Erreur lors du calcul du backtest');
      }

      const data = await response.json();
      this.state.currentResult = data;
      this.renderResults(data);
    } catch (err) {
      console.error(err);
      alert(`Erreur d'analyse : ${err.message}`);
    } finally {
      this.state.isLoading = false;
      this.loadingOverlay.classList.add('hidden');
    }
  }

  renderResults(data) {
    // Badges & Labels
    this.badgeStrategy.textContent = data.strategy_label;
    this.badgePeriod.textContent = `${this.state.startDate} ➔ ${this.state.endDate}`;
    this.legendBenchLabel.textContent = this.state.benchmark;

    // KPI Cards
    const kpi = data.kpis;
    const bKpi = data.benchmark_kpis;

    this.kpiCagr.textContent = `${(kpi.cagr * 100).toFixed(2)}%`;
    this.kpiCagr.className = `kpi-value ${kpi.cagr >= 0 ? 'highlight' : 'negative'}`;
    if (bKpi) {
      const diff = (kpi.cagr - bKpi.cagr) * 100;
      this.kpiCagrBench.textContent = `vs Bench: ${(bKpi.cagr * 100).toFixed(2)}% (${diff >= 0 ? '+' : ''}${diff.toFixed(2)}%)`;
    }

    this.kpiSharpe.textContent = kpi.sharpe_ratio.toFixed(2);
    this.kpiSortino.textContent = `Sortino: ${kpi.sortino_ratio.toFixed(2)}`;

    this.kpiMdd.textContent = `${(kpi.max_drawdown * 100).toFixed(2)}%`;
    this.kpiCalmar.textContent = `Calmar: ${kpi.calmar_ratio.toFixed(2)}`;

    this.kpiVol.textContent = `${(kpi.annual_volatility * 100).toFixed(2)}%`;
    if (bKpi) {
      this.kpiVolBench.textContent = `vs Bench: ${(bKpi.annual_volatility * 100).toFixed(2)}%`;
    }

    this.kpiVar.textContent = `${(kpi.var_95_daily * 100).toFixed(2)}%`;
    this.kpiCvar.textContent = `CVaR 95%: ${(kpi.cvar_95_daily * 100).toFixed(2)}%`;

    // Charts & Tables
    this.renderMainChart();
    this.renderAllocationDonutAndBars(data.assets_breakdown);
    this.renderAllocationTable(data.assets_breakdown);
    this.renderStressScenarios(data.stress_scenarios);
    this.renderFactorDecomposition(data.factor_decomposition);
    this.renderMonitoringAlerts(data.monitoring_alerts);
    this.renderMonthlyMatrix(data.monthly_returns);
  }

  renderMainChart() {
    if (!this.state.currentResult || !this.state.currentResult.timeseries.length) return;

    const pts = this.state.currentResult.timeseries;
    const isNav = this.state.chartMode === 'nav';
    const width = 900;
    const height = 320;
    const padding = { top: 20, right: 30, bottom: 30, left: 60 };

    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    let yMin = Infinity;
    let yMax = -Infinity;

    pts.forEach((pt) => {
      const pVal = isNav ? pt.portfolio_nav : pt.portfolio_drawdown * 100;
      const bVal = isNav ? pt.benchmark_nav : (pt.benchmark_drawdown !== null ? pt.benchmark_drawdown * 100 : null);

      if (pVal !== null) {
        yMin = Math.min(yMin, pVal);
        yMax = Math.max(yMax, pVal);
      }
      if (bVal !== null) {
        yMin = Math.min(yMin, bVal);
        yMax = Math.max(yMax, bVal);
      }
    });

    if (!isNav) {
      yMax = 0; // Drawdown always tops at 0%
      yMin = Math.min(yMin, -5);
    } else {
      yMin = Math.max(0, yMin * 0.95);
      yMax = yMax * 1.05;
    }

    const xScale = (i) => padding.left + (i / (pts.length - 1)) * plotW;
    const yScale = (val) => padding.top + plotH - ((val - yMin) / (yMax - yMin)) * plotH;

    // Build SVG paths
    let portPathD = '';
    let benchPathD = '';
    let areaPathD = '';

    pts.forEach((pt, i) => {
      const x = xScale(i);
      const pVal = isNav ? pt.portfolio_nav : pt.portfolio_drawdown * 100;
      const py = yScale(pVal);

      if (i === 0) {
        portPathD += `M ${x} ${py}`;
        areaPathD += `M ${x} ${yScale(isNav ? yMin : 0)} L ${x} ${py}`;
      } else {
        portPathD += ` L ${x} ${py}`;
        areaPathD += ` L ${x} ${py}`;
      }

      if (isNav ? pt.benchmark_nav !== null : pt.benchmark_drawdown !== null) {
        const bVal = isNav ? pt.benchmark_nav : pt.benchmark_drawdown * 100;
        const by = yScale(bVal);
        if (i === 0) benchPathD += `M ${x} ${by}`;
        else benchPathD += ` L ${x} ${by}`;
      }
    });

    const baselineY = yScale(isNav ? yMin : 0);
    areaPathD += ` L ${xScale(pts.length - 1)} ${baselineY} Z`;

    // Horizontal gridlines & Y labels
    let gridSvg = '';
    const numYSteps = 5;
    for (let s = 0; s <= numYSteps; s++) {
      const stepVal = yMin + (s / numYSteps) * (yMax - yMin);
      const gy = yScale(stepVal);
      const valStr = isNav ? `$${Math.round(stepVal).toLocaleString()}` : `${stepVal.toFixed(1)}%`;
      gridSvg += `
        <line x1="${padding.left}" y1="${gy}" x2="${width - padding.right}" y2="${gy}" stroke="rgba(255,255,255,0.06)" stroke-dasharray="3,3" />
        <text x="${padding.left - 8}" y="${gy + 4}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="end">${valStr}</text>
      `;
    }

    // X Date Labels (5 ticks)
    let xLabelsSvg = '';
    const numXTicks = 5;
    for (let t = 0; t <= numXTicks; t++) {
      const idx = Math.floor((t / numXTicks) * (pts.length - 1));
      const pt = pts[idx];
      const gx = xScale(idx);
      xLabelsSvg += `
        <text x="${gx}" y="${height - 8}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="middle">${pt.date.slice(0, 7)}</text>
      `;
    }

    this.svgChart.innerHTML = `
      <defs>
        <linearGradient id="chartAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.25"/>
          <stop offset="100%" stop-color="#38BDF8" stop-opacity="0.0"/>
        </linearGradient>
      </defs>
      ${gridSvg}
      ${xLabelsSvg}
      <path d="${areaPathD}" fill="url(#chartAreaGrad)" />
      ${benchPathD ? `<path d="${benchPathD}" fill="none" stroke="#F59E0B" stroke-width="1.8" stroke-dasharray="4,3" opacity="0.8" />` : ''}
      <path d="${portPathD}" fill="none" stroke="#38BDF8" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
      <line id="hover-crosshair" x1="0" y1="${padding.top}" x2="0" y2="${height - padding.bottom}" stroke="rgba(255,255,255,0.3)" stroke-width="1" stroke-dasharray="2,2" class="hidden" />
      <circle id="hover-dot" r="4.5" fill="#38BDF8" stroke="#FFFFFF" stroke-width="2" class="hidden" />
    `;

    this._chartMetrics = { pts, isNav, xScale, yScale, padding, plotW, plotH, width, height };
  }

  handleChartHover(e) {
    if (!this._chartMetrics) return;
    const rect = this.svgChart.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const svgWidth = rect.width;

    const { pts, isNav, xScale, yScale, padding, plotW, width } = this._chartMetrics;

    const relX = (mouseX / svgWidth) * width;
    if (relX < padding.left || relX > width - padding.right) {
      this.chartTooltip.classList.add('hidden');
      return;
    }

    const pct = (relX - padding.left) / plotW;
    const index = Math.min(pts.length - 1, Math.max(0, Math.round(pct * (pts.length - 1))));
    const pt = pts[index];

    const cx = xScale(index);
    const pVal = isNav ? pt.portfolio_nav : pt.portfolio_drawdown * 100;
    const cy = yScale(pVal);

    // Crosshair update
    const crosshair = document.getElementById('hover-crosshair');
    const dot = document.getElementById('hover-dot');
    if (crosshair && dot) {
      crosshair.setAttribute('x1', cx);
      crosshair.setAttribute('x2', cx);
      crosshair.classList.remove('hidden');

      dot.setAttribute('cx', cx);
      dot.setAttribute('cy', cy);
      dot.classList.remove('hidden');
    }

    // Tooltip update
    const screenX = (cx / width) * svgWidth;
    const screenY = (cy / 320) * rect.height;

    const pFormatted = isNav ? `$${pt.portfolio_nav.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : `${(pt.portfolio_drawdown * 100).toFixed(2)}%`;
    const bFormatted = pt.benchmark_nav !== null ? (isNav ? `$${pt.benchmark_nav.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : `${(pt.benchmark_drawdown * 100).toFixed(2)}%`) : '--';

    this.chartTooltip.innerHTML = `
      <div style="font-weight: 700; color: #94A3B8; margin-bottom: 4px;">${pt.date}</div>
      <div style="color: #38BDF8;">● Portefeuille: <strong>${pFormatted}</strong></div>
      <div style="color: #F59E0B;">● Benchmark: <strong>${bFormatted}</strong></div>
    `;
    this.chartTooltip.style.left = `${screenX}px`;
    this.chartTooltip.style.top = `${screenY}px`;
    this.chartTooltip.classList.remove('hidden');
  }

  renderAllocationDonutAndBars(breakdown) {
    this.assetCount.textContent = breakdown.length;

    // Render Donut SVG
    let currentAngle = 0;
    let donutSvgContent = '';
    const cx = 100;
    const cy = 100;
    const r = 70;
    const innerR = 48;

    breakdown.forEach((item, idx) => {
      const sliceAngle = item.weight * 2 * Math.PI;
      const endAngle = currentAngle + sliceAngle;
      const color = ASSET_COLORS[idx % ASSET_COLORS.length];

      const x1 = cx + r * Math.cos(currentAngle - Math.PI / 2);
      const y1 = cy + r * Math.sin(currentAngle - Math.PI / 2);
      const x2 = cx + r * Math.cos(endAngle - Math.PI / 2);
      const y2 = cy + r * Math.sin(endAngle - Math.PI / 2);

      const ix1 = cx + innerR * Math.cos(endAngle - Math.PI / 2);
      const iy1 = cy + innerR * Math.sin(endAngle - Math.PI / 2);
      const ix2 = cx + innerR * Math.cos(currentAngle - Math.PI / 2);
      const iy2 = cy + innerR * Math.sin(currentAngle - Math.PI / 2);

      const largeArc = sliceAngle > Math.PI ? 1 : 0;
      const d = `
        M ${x1} ${y1}
        A ${r} ${r} 0 ${largeArc} 1 ${x2} ${y2}
        L ${ix1} ${iy1}
        A ${innerR} ${innerR} 0 ${largeArc} 0 ${ix2} ${iy2}
        Z
      `;

      donutSvgContent += `<path d="${d}" fill="${color}" stroke="#0E131F" stroke-width="2" />`;
      currentAngle = endAngle;
    });

    this.donutSvg.innerHTML = donutSvgContent;

    // Render Risk Bars
    this.riskBarsContainer.innerHTML = '';
    breakdown.forEach((item, idx) => {
      const color = ASSET_COLORS[idx % ASSET_COLORS.length];
      const div = document.createElement('div');
      div.className = 'risk-bar-item';
      div.innerHTML = `
        <div class="risk-bar-meta">
          <span style="color: ${color}; font-weight: 600;">${item.ticker}</span>
          <span>Poids: <strong>${(item.weight * 100).toFixed(1)}%</strong> | Risque: <strong>${(item.risk_contribution * 100).toFixed(1)}%</strong></span>
        </div>
        <div class="risk-bar-track">
          <div class="risk-bar-fill" style="width: ${item.risk_contribution * 100}%; background-color: ${color};"></div>
        </div>
      `;
      this.riskBarsContainer.appendChild(div);
    });
  }

  renderAllocationTable(breakdown) {
    this.allocationTableBody.innerHTML = '';
    breakdown.forEach((item, idx) => {
      const color = ASSET_COLORS[idx % ASSET_COLORS.length];
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="color: ${color}; font-weight: 700;">${item.ticker}</td>
        <td>${(item.weight * 100).toFixed(2)}%</td>
        <td>${(item.risk_contribution * 100).toFixed(2)}%</td>
        <td>${item.marginal_risk.toFixed(4)}</td>
      `;
      this.allocationTableBody.appendChild(tr);
    });
  }

  renderStressScenarios(scenarios) {
    this.stressContainer.innerHTML = '';
    if (!scenarios || !scenarios.length) {
      this.stressContainer.innerHTML = '<p style="color: #64748B;">Aucun scénario de stress calculé.</p>';
      return;
    }

    scenarios.forEach((sc) => {
      const card = document.createElement('div');
      card.className = 'scenario-card';
      const isPos = sc.portfolio_return >= 0;
      card.innerHTML = `
        <h4>${sc.name}</h4>
        <div class="scenario-dates">${sc.start_date} ➔ ${sc.end_date}</div>
        <p style="font-size: 11px; color: #94A3B8;">${sc.description}</p>
        <div class="scenario-stats">
          <div class="stat-box">
            <div class="lbl">Rendement</div>
            <div class="val" style="color: ${isPos ? '#10B981' : '#F43F5E'};">${(sc.portfolio_return * 100).toFixed(2)}%</div>
          </div>
          <div class="stat-box">
            <div class="lbl">Max DD</div>
            <div class="val" style="color: #F43F5E;">${(sc.max_drawdown * 100).toFixed(2)}%</div>
          </div>
        </div>
      `;
      this.stressContainer.appendChild(card);
    });
  }

  renderFactorDecomposition(factor) {
    this.factorsContainer.innerHTML = '';
    if (!factor) {
      this.factorsContainer.innerHTML = '<p style="color: #64748B;">Données factorielles non disponibles.</p>';
      return;
    }

    const items = [
      { lbl: `Alpha Annualisé vs ${factor.benchmark}`, val: `${(factor.alpha_annualized * 100).toFixed(2)}%` },
      { lbl: `Bêta au Marché (β)`, val: factor.beta.toFixed(2) },
      { lbl: `Coefficient R²`, val: `${(factor.r_squared * 100).toFixed(1)}%` },
      { lbl: 'Part Risque Systématique', val: `${((factor.systematic_risk / factor.total_risk) * 100).toFixed(1)}%` },
    ];

    items.forEach((it) => {
      const card = document.createElement('div');
      card.className = 'factor-card';
      card.innerHTML = `
        <div class="lbl">${it.lbl}</div>
        <div class="val">${it.val}</div>
      `;
      this.factorsContainer.appendChild(card);
    });
  }

  renderMonitoringAlerts(alerts) {
    this.alertsContainer.innerHTML = '';
    if (!alerts || !alerts.length) {
      this.alertsContainer.innerHTML = '<p style="color: #64748B;">Aucune règle de surveillance configurée.</p>';
      return;
    }

    alerts.forEach((alt) => {
      const row = document.createElement('div');
      const ok = !alt.triggered;
      row.className = `alert-row ${ok ? 'status-ok' : 'status-warning'}`;
      row.innerHTML = `
        <div>
          <strong style="color: ${ok ? '#10B981' : '#F43F5E'};">${ok ? '✓ CONFORME' : '⚠ ALERTE'} :</strong>
          <span style="margin-left: 8px;">${alt.message}</span>
        </div>
        <div style="font-family: 'JetBrains Mono'; font-size: 11px; color: #94A3B8;">
          Valeur: ${(alt.current_value * 100).toFixed(2)}% | Limite: ${(alt.threshold_value * 100).toFixed(2)}%
        </div>
      `;
      this.alertsContainer.appendChild(row);
    });
  }

  renderMonthlyMatrix(monthlyData) {
    this.monthlyContainer.innerHTML = '';
    if (!monthlyData || !Object.keys(monthlyData).length) {
      this.monthlyContainer.innerHTML = '<p style="color: #64748B;">Aucune donnée mensuelle disponible.</p>';
      return;
    }

    const months = ['01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12'];
    const monthLabels = ['Jan', 'Fév', 'Mar', 'Avr', 'Mai', 'Juin', 'Juil', 'Août', 'Sep', 'Oct', 'Nov', 'Déc'];

    let tableHtml = '<table class="matrix-table"><thead><tr><th>Année</th>';
    monthLabels.forEach((m) => {
      tableHtml += `<th>${m}</th>`;
    });
    tableHtml += '<th>Année Totale</th></tr></thead><tbody>';

    const years = Object.keys(monthlyData).sort().reverse();
    years.forEach((yr) => {
      tableHtml += `<tr><td style="font-weight: 700; color: #F8FAFC;">${yr}</td>`;
      let yearCompound = 1.0;
      let hasAnyMonth = false;

      months.forEach((m) => {
        const val = monthlyData[yr][m];
        if (val !== undefined && val !== null) {
          hasAnyMonth = true;
          yearCompound *= 1.0 + val;
          const cls = val >= 0 ? 'heat-pos' : 'heat-neg';
          tableHtml += `<td class="${cls}">${(val * 100).toFixed(1)}%</td>`;
        } else {
          tableHtml += '<td style="color: #334155;">-</td>';
        }
      });

      const yearReturn = hasAnyMonth ? yearCompound - 1.0 : 0.0;
      const yCls = yearReturn >= 0 ? 'heat-pos' : 'heat-neg';
      tableHtml += `<td class="${yCls}" style="font-weight: 700;">${(yearReturn * 100).toFixed(1)}%</td></tr>`;
    });

    tableHtml += '</tbody></table>';
    this.monthlyContainer.innerHTML = tableHtml;
  }

  async openTearsheetModal() {
    if (!this.state.currentResult) return;
    this.tearsheetModal.classList.remove('hidden');

    const payload = {
      tickers: this.state.tickers,
      weights: this.state.currentResult.weights,
      benchmark: this.state.benchmark,
      start_date: this.state.startDate,
      end_date: this.state.endDate,
      format: 'html',
    };

    try {
      const response = await fetch('/api/tearsheet', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) throw new Error('Échec de la génération du tearsheet');
      const htmlContent = await response.text();
      this.tearsheetIframe.srcdoc = htmlContent;
    } catch (err) {
      console.error(err);
      this.tearsheetIframe.srcdoc = `<p style="color: red; padding: 20px;">Erreur : ${err.message}</p>`;
    }
  }
}

// Instantiate on DOM load
document.addEventListener('DOMContentLoaded', () => {
  window.portfolioStudioApp = new PortfolioStudioApp();
});
