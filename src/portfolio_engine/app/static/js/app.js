/**
 * PORTFOLIO ENGINE STUDIO — APPLICATION CONTROLLER
 * High-performance, vanilla ES module with complete quantitative analytics.
 */

const ASSET_COLORS = [
  '#2563EB', // Royal Blue
  '#7C3AED', // Violet
  '#059669', // Emerald
  '#D97706', // Amber
  '#DC2626', // Red
  '#0891B2', // Cyan
  '#4F46E5', // Indigo
  '#EA580C', // Orange
  '#0D9488', // Teal
  '#9333EA', // Purple
  '#BE185D', // Pink
];

const DEFAULT_ASSET_CATALOG = [
  { ticker: 'SPY', name: 'SPDR S&P 500 ETF Trust', asset_class: 'Actions US Large Cap' },
  { ticker: 'QQQ', name: 'Invesco QQQ Trust (Nasdaq 100)', asset_class: 'Actions US Tech' },
  { ticker: 'IWM', name: 'iShares Russell 2000 ETF', asset_class: 'Actions US Small Cap' },
  { ticker: 'VTI', name: 'Vanguard Total Stock Market ETF', asset_class: 'Actions US Marché Total' },
  { ticker: 'VGK', name: 'Vanguard FTSE Europe ETF', asset_class: 'Actions Europe' },
  { ticker: 'EEM', name: 'iShares MSCI Emerging Markets ETF', asset_class: 'Actions Marchés Émergents' },
  { ticker: 'TLT', name: 'iShares 20+ Year Treasury Bond ETF', asset_class: 'Obligations US Long Terme' },
  { ticker: 'IEF', name: 'iShares 7-10 Year Treasury Bond ETF', asset_class: 'Obligations US Moyen Terme' },
  { ticker: 'SHY', name: 'iShares 1-3 Year Treasury Bond ETF', asset_class: 'Obligations US Court Terme' },
  { ticker: 'AGG', name: 'iShares Core U.S. Aggregate Bond ETF', asset_class: 'Obligations US Globales' },
  { ticker: 'BND', name: 'Vanguard Total Bond Market ETF', asset_class: 'Obligations Marché Total' },
  { ticker: 'TIP', name: 'iShares TIPS Bond ETF', asset_class: 'Obligations US Inflation' },
  { ticker: 'LQD', name: 'iShares iBoxx $ Investment Grade Corporate Bond ETF', asset_class: 'Obligations Crédit IG' },
  { ticker: 'HYG', name: 'iShares iBoxx $ High Yield Corporate Bond ETF', asset_class: 'Obligations Haut Rendement' },
  { ticker: 'GLD', name: 'SPDR Gold Shares', asset_class: 'Matières Premières (Or)' },
  { ticker: 'DBC', name: 'Invesco DB Commodity Index Tracking Fund', asset_class: 'Matières Premières Diversifiées' },
  { ticker: 'VNQ', name: 'Vanguard Real Estate ETF', asset_class: 'Immobilier US (REITs)' },
  { ticker: 'AAPL', name: 'Apple Inc.', asset_class: 'Actions Individuelles US' },
  { ticker: 'MSFT', name: 'Microsoft Corporation', asset_class: 'Actions Individuelles US' },
  { ticker: 'NVDA', name: 'NVIDIA Corporation', asset_class: 'Actions Individuelles US' },
  { ticker: 'AMZN', name: 'Amazon.com Inc.', asset_class: 'Actions Individuelles US' },
  { ticker: 'GOOGL', name: 'Alphabet Inc.', asset_class: 'Actions Individuelles US' },
  { ticker: 'META', name: 'Meta Platforms Inc.', asset_class: 'Actions Individuelles US' },
  { ticker: 'BRK-B', name: 'Berkshire Hathaway Inc.', asset_class: 'Actions Individuelles US' },
  { ticker: 'BTC-USD', name: 'Bitcoin USD', asset_class: 'Crypto-actifs' },
  { ticker: 'ETH-USD', name: 'Ethereum USD', asset_class: 'Crypto-actifs' },
];

class PortfolioStudioApp {
  constructor() {
    this.assetCatalog = [...DEFAULT_ASSET_CATALOG];
    this.assetNamesMap = new Map(this.assetCatalog.map((a) => [a.ticker, a.name]));

    this.state = {
      tickers: ['SPY', 'TLT', 'IEF', 'GLD', 'DBC'],
      strategy: 'equal_risk_contribution',
      startDate: '2018-01-01',
      endDate: '2025-01-01',
      evaluationMode: 'in_sample',
      trainEndDate: '2022-12-30',
      benchmark: 'SPY',
      rebalance: 'monthly',
      costsBps: 5.0,
      capital: 10000.0,
      customWeights: null,
      chartMode: 'nav', // 'nav' | 'drawdown' | 'rolling_vol' | 'rolling_sharpe'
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
        customWeights: { SPY: 0.60, TLT: 0.40 },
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
    this.loadCatalogFromApi();
    this.populateCatalogSelect();
    this.bindEvents();
    this.renderTickerTags();
    this.runAnalysis();
  }

  initElements() {
    // Top Navbar
    this.navTabButtons = document.querySelectorAll('.nav-tab-btn');
    this.viewPanels = document.querySelectorAll('.view-panel');

    // Controls
    this.presetSelect = document.getElementById('preset-select');
    this.catalogAssetSelect = document.getElementById('catalog-asset-select');
    this.btnAddCatalogAsset = document.getElementById('btn-add-catalog-asset');
    this.tickersContainer = document.getElementById('tickers-container');
    this.selectedAssetsCount = document.getElementById('selected-assets-count');
    this.addTickerInput = document.getElementById('add-ticker-input');
    this.btnAddTicker = document.getElementById('btn-add-ticker');
    this.strategySelect = document.getElementById('strategy-select');
    this.startDateInput = document.getElementById('start-date');
    this.endDateInput = document.getElementById('end-date');
    this.evaluationModeSelect = document.getElementById('evaluation-mode-select');
    this.trainEndDateInput = document.getElementById('train-end-date');
    this.trainEndDateGroup = document.getElementById('train-end-date-group');
    this.quickRangeBtns = document.querySelectorAll('.range-btn');
    this.benchmarkSelect = document.getElementById('benchmark-select');
    this.rebalanceSelect = document.getElementById('rebalance-select');
    this.costsInput = document.getElementById('costs-input');
    this.capitalInput = document.getElementById('capital-input');
    this.btnRunAnalysis = document.getElementById('btn-run-analysis');
    this.loadingOverlay = document.getElementById('loading-overlay');

    // Dashboard Header
    this.portfolioTitle = document.getElementById('portfolio-title');
    this.badgeStrategy = document.getElementById('badge-strategy');
    this.badgeMethodology = document.getElementById('badge-methodology');
    this.badgePeriod = document.getElementById('badge-period');
    this.badgeEvaluation = document.getElementById('badge-evaluation');
    this.analysisProvenance = document.getElementById('analysis-provenance');
    this.badgeObs = document.getElementById('badge-obs');

    // Scorecards (6 cards)
    this.kpiCagr = document.getElementById('kpi-cagr');
    this.kpiTotalRet = document.getElementById('kpi-total-ret');
    this.kpiSharpe = document.getElementById('kpi-sharpe');
    this.kpiSortino = document.getElementById('kpi-sortino');
    this.kpiMdd = document.getElementById('kpi-mdd');
    this.kpiCalmar = document.getElementById('kpi-calmar');
    this.kpiVol = document.getElementById('kpi-vol');
    this.kpiVolBench = document.getElementById('kpi-vol-bench');
    this.kpiWinrate = document.getElementById('kpi-winrate');
    this.kpiExtremes = document.getElementById('kpi-extremes');
    this.kpiVar = document.getElementById('kpi-var');
    this.kpiCvar = document.getElementById('kpi-cvar');

    // Chart
    this.chartMainTitle = document.getElementById('chart-main-title');
    this.chartContainer = document.getElementById('main-chart-container');
    this.svgChart = document.getElementById('main-svg-chart');
    this.chartTooltip = document.getElementById('chart-tooltip');
    this.chartToggleBtns = document.querySelectorAll('.chart-toggle-btn');
    this.legendBenchLabel = document.getElementById('legend-bench-label');

    // Comprehensive Table
    this.tableBenchLabel = document.getElementById('table-bench-label');
    this.comprehensiveTableBody = document.getElementById('comprehensive-table-body');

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
    this.tailriskContainer = document.getElementById('tailrisk-container');
    this.alertsContainer = document.getElementById('monitoring-alerts-container');
    this.monthlyContainer = document.getElementById('monthly-matrix-container');

    // Tearsheet Modal
    this.btnOpenTearsheet = document.getElementById('btn-open-tearsheet');
    this.tearsheetModal = document.getElementById('tearsheet-modal');
    this.btnCloseModal = document.getElementById('btn-close-modal');
    this.btnPrintTearsheet = document.getElementById('btn-print-tearsheet');
    this.tearsheetIframe = document.getElementById('tearsheet-iframe');
  }

  async loadCatalogFromApi() {
    try {
      const res = await fetch('/api/assets');
      if (res.ok) {
        const assets = await res.json();
        if (Array.isArray(assets) && assets.length > 0) {
          this.assetCatalog = assets;
          this.assetNamesMap = new Map(assets.map((a) => [a.ticker, a.name]));
          this.populateCatalogSelect();
          this.renderTickerTags();
        }
      }
    } catch {
      // Fallback already populated
    }
  }

  populateCatalogSelect() {
    if (!this.catalogAssetSelect) return;
    this.catalogAssetSelect.innerHTML = '<option value="" disabled selected>-- Sélectionner un actif pour l\'ajouter --</option>';
    
    // Group by asset class
    const groups = {};
    this.assetCatalog.forEach((item) => {
      const groupName = item.asset_class || 'Autres Actifs';
      if (!groups[groupName]) groups[groupName] = [];
      groups[groupName].push(item);
    });

    Object.keys(groups).forEach((grpName) => {
      const optgroup = document.createElement('optgroup');
      optgroup.label = grpName;
      groups[grpName].forEach((asset) => {
        const opt = document.createElement('option');
        opt.value = asset.ticker;
        opt.textContent = `${asset.name} (${asset.ticker})`;
        optgroup.appendChild(opt);
      });
      this.catalogAssetSelect.appendChild(optgroup);
    });
  }

  getAssetName(ticker) {
    return this.assetNamesMap.get(ticker.toUpperCase()) || ticker.toUpperCase();
  }

  bindEvents() {
    // Top Navbar switching
    this.navTabButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        const view = btn.dataset.view;
        this.navTabButtons.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');

        this.viewPanels.forEach((p) => p.classList.remove('active'));
        const target = document.getElementById(`view-${view}`);
        if (target) target.classList.add('active');
      });
    });

    // Preset selector
    this.presetSelect.addEventListener('change', (e) => {
      const val = e.target.value;
      if (this.presets[val]) {
        const p = this.presets[val];
        this.state.tickers = [...p.tickers];
        this.state.strategy = p.strategy;
        this.state.customWeights = p.customWeights ? { ...p.customWeights } : null;
        this.strategySelect.value = p.strategy;
        this.portfolioTitle.textContent = p.name;
        this.renderTickerTags();
        this.runAnalysis();
      }
    });

    // Add asset from database catalogue
    const handleAddCatalogAsset = () => {
      const ticker = this.catalogAssetSelect.value;
      if (ticker && !this.state.tickers.includes(ticker)) {
        this.state.tickers.push(ticker);
        this.state.customWeights = null;
        this.presetSelect.value = 'custom';
        this.portfolioTitle.textContent = 'Allocation Personnalisée';
        this.renderTickerTags();
        this.catalogAssetSelect.value = '';
      }
    };
    if (this.btnAddCatalogAsset) {
      this.btnAddCatalogAsset.addEventListener('click', handleAddCatalogAsset);
    }
    if (this.catalogAssetSelect) {
      this.catalogAssetSelect.addEventListener('change', () => handleAddCatalogAsset());
    }

    // Add custom ticker
    const handleAddCustomTicker = () => {
      const raw = this.addTickerInput.value.trim().toUpperCase();
      if (raw && !this.state.tickers.includes(raw)) {
        this.state.tickers.push(raw);
        this.state.customWeights = null;
        this.addTickerInput.value = '';
        this.presetSelect.value = 'custom';
        this.portfolioTitle.textContent = 'Allocation Personnalisée';
        this.renderTickerTags();
      }
    };
    this.btnAddTicker.addEventListener('click', handleAddCustomTicker);
    this.addTickerInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') handleAddCustomTicker();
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

    // Benchmark select
    this.benchmarkSelect.addEventListener('change', (e) => {
      this.state.benchmark = e.target.value;
    });

    this.evaluationModeSelect.addEventListener('change', (e) => {
      const isOutOfSample = e.target.value === 'out_of_sample';
      this.trainEndDateGroup.classList.toggle('hidden', !isOutOfSample);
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

  updateBenchmarkOptions() {
    if (!this.benchmarkSelect) return;
    const current = this.state.benchmark;
    this.benchmarkSelect.innerHTML = '';

    this.state.tickers.forEach((ticker) => {
      const opt = document.createElement('option');
      opt.value = ticker;
      opt.textContent = `${this.getAssetName(ticker)} (${ticker})`;
      this.benchmarkSelect.appendChild(opt);
    });

    // If current benchmark is in the list, keep it; otherwise default to SPY or first asset
    if (this.state.tickers.includes(current)) {
      this.benchmarkSelect.value = current;
      this.state.benchmark = current;
    } else if (this.state.tickers.includes('SPY')) {
      this.benchmarkSelect.value = 'SPY';
      this.state.benchmark = 'SPY';
    } else if (this.state.tickers.length > 0) {
      this.benchmarkSelect.value = this.state.tickers[0];
      this.state.benchmark = this.state.tickers[0];
    }
  }

  renderTickerTags() {
    this.tickersContainer.innerHTML = '';
    if (this.selectedAssetsCount) {
      this.selectedAssetsCount.textContent = this.state.tickers.length;
    }

    this.state.tickers.forEach((ticker) => {
      const fullName = this.getAssetName(ticker);
      const tag = document.createElement('div');
      tag.className = 'ticker-tag';
      tag.title = fullName;
      tag.innerHTML = `
        <span class="tag-asset-name">${fullName}</span>
        <span class="tag-asset-code">${ticker}</span>
        <button type="button" data-remove="${ticker}" title="Supprimer ${fullName} (${ticker})">✕</button>
      `;
      tag.querySelector('button').addEventListener('click', (e) => {
        e.stopPropagation();
        if (this.state.tickers.length > 2) {
          this.state.tickers = this.state.tickers.filter((t) => t !== ticker);
          this.state.customWeights = null;
          this.presetSelect.value = 'custom';
          this.portfolioTitle.textContent = 'Allocation Personnalisée';
          this.renderTickerTags();
        } else {
          alert('Le portefeuille doit contenir au moins 2 actifs.');
        }
      });
      this.tickersContainer.appendChild(tag);
    });

    this.updateBenchmarkOptions();
  }

  async runAnalysis() {
    if (this.state.isLoading) return;
    this.state.isLoading = true;
    this.loadingOverlay.classList.remove('hidden');

    this.state.startDate = this.startDateInput.value;
    this.state.endDate = this.endDateInput.value;
    this.state.evaluationMode = this.evaluationModeSelect.value;
    this.state.trainEndDate = this.trainEndDateInput.value;
    this.state.strategy = this.strategySelect.value;
    this.state.benchmark = this.benchmarkSelect.value || (this.state.tickers.includes('SPY') ? 'SPY' : this.state.tickers[0]);
    this.state.rebalance = this.rebalanceSelect.value;
    this.state.costsBps = parseFloat(this.costsInput.value) || 5.0;
    this.state.capital = parseFloat(this.capitalInput.value) || 10000.0;

    const payload = {
      tickers: this.state.tickers,
      strategy: this.state.strategy,
      evaluation_mode: this.state.evaluationMode,
      benchmark: this.state.benchmark,
      start_date: this.state.startDate,
      end_date: this.state.endDate,
      initial_capital: this.state.capital,
      rebalance_frequency: this.state.rebalance,
      transaction_cost_bps: this.state.costsBps,
      slippage_bps: 0.0,
    };
    if (this.state.customWeights) {
      payload.custom_weights = this.state.customWeights;
    }
    if (this.state.evaluationMode === 'out_of_sample') {
      payload.train_end_date = this.state.trainEndDate;
    }

    try {
      const response = await fetch('/api/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Erreur lors du calcul de l’analyse');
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
    this.badgeEvaluation.textContent = data.evaluation_mode === 'out_of_sample'
      ? `OOS dès le ${data.evaluation_start_date} · train fini le ${data.train_end_date}`
      : 'Exploration In-Sample';
    this.badgeMethodology.textContent = data.evaluation_mode === 'out_of_sample'
      ? 'OOS · poids estimés avant évaluation'
      : 'IN-SAMPLE · pas un backtest OOS';
    this.analysisProvenance.textContent = ` Données : ${data.data_source}. Exécution : ${data.execution_price_convention}. Rendement : ${data.total_return_convention}.`;
    this.badgeObs.textContent = `${data.kpis.total_observations} séances (${data.kpis.calendar_years.toFixed(1)} ans)`;
    this.legendBenchLabel.textContent = this.state.benchmark;
    this.tableBenchLabel.textContent = this.state.benchmark;

    // KPI Cards
    const kpi = data.kpis;
    const bKpi = data.benchmark_kpis;

    this.kpiCagr.textContent = `${(kpi.cagr * 100).toFixed(2)}%`;
    this.kpiCagr.className = `kpi-value ${kpi.cagr >= 0 ? 'highlight' : 'negative'}`;
    this.kpiTotalRet.textContent = `Cumulé: ${(kpi.total_return * 100).toFixed(2)}%`;

    this.kpiSharpe.textContent = kpi.sharpe_ratio.toFixed(2);
    this.kpiSortino.textContent = `Sortino: ${kpi.sortino_ratio.toFixed(2)}`;

    this.kpiMdd.textContent = `${(kpi.max_drawdown * 100).toFixed(2)}%`;
    this.kpiCalmar.textContent = `Calmar: ${kpi.calmar_ratio.toFixed(2)}`;

    this.kpiVol.textContent = `${(kpi.annual_volatility * 100).toFixed(2)}%`;
    if (bKpi) {
      this.kpiVolBench.textContent = `vs Bench: ${(bKpi.annual_volatility * 100).toFixed(2)}%`;
    }

    this.kpiWinrate.textContent = `${(kpi.win_rate_daily * 100).toFixed(1)}%`;
    this.kpiExtremes.textContent = `Best: +${(kpi.best_day * 100).toFixed(2)}% | Worst: ${(kpi.worst_day * 100).toFixed(2)}%`;

    this.kpiVar.textContent = `${(kpi.var_95_daily * 100).toFixed(2)}%`;
    this.kpiCvar.textContent = `CVaR 95%: ${(kpi.cvar_95_daily * 100).toFixed(2)}%`;

    // Charts, Comprehensive Table & Tabs
    this.renderMainChart();
    this.renderComprehensiveTable(kpi, bKpi, data.benchmark_comparison);
    this.renderAllocationDonutAndBars(data.assets_breakdown);
    this.renderAllocationTable(data.assets_breakdown);
    this.renderStressScenarios(data.stress_scenarios);
    this.renderFactorDecomposition(data.factor_decomposition);
    this.renderTailRisk(kpi);
    this.renderMonitoringAlerts(data.monitoring_alerts);
    this.renderMonthlyMatrix(data.monthly_returns);
  }

  renderMainChart() {
    if (!this.state.currentResult || !this.state.currentResult.timeseries.length) return;

    const pts = this.state.currentResult.timeseries;
    const mode = this.state.chartMode;
    const width = 960;
    const height = 280;
    const padding = { top: 20, right: 30, bottom: 30, left: 65 };

    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    if (mode === 'nav') this.chartMainTitle.textContent = 'Trajectoire Historique Simulée (NAV $10,000 base)';
    else if (mode === 'drawdown') this.chartMainTitle.textContent = 'Profil des Pertes sous le Pic Historique (Drawdown Underwater)';
    else if (mode === 'rolling_vol') this.chartMainTitle.textContent = 'Volatilité Roulante 60 Jours Annualisée (%)';
    else if (mode === 'rolling_sharpe') this.chartMainTitle.textContent = 'Ratio de Sharpe Roulant 60 Jours';

    let yMin = Infinity;
    let yMax = -Infinity;

    const getValues = (pt) => {
      if (mode === 'nav') return { p: pt.portfolio_nav, b: pt.benchmark_nav };
      if (mode === 'drawdown') return { p: pt.portfolio_drawdown * 100, b: pt.benchmark_drawdown !== null ? pt.benchmark_drawdown * 100 : null };
      if (mode === 'rolling_vol') return { p: pt.portfolio_rolling_vol !== null ? pt.portfolio_rolling_vol * 100 : null, b: null };
      if (mode === 'rolling_sharpe') return { p: pt.portfolio_rolling_sharpe, b: null };
      return { p: pt.portfolio_nav, b: pt.benchmark_nav };
    };

    pts.forEach((pt) => {
      const { p, b } = getValues(pt);
      if (p !== null && !isNaN(p)) {
        yMin = Math.min(yMin, p);
        yMax = Math.max(yMax, p);
      }
      if (b !== null && !isNaN(b)) {
        yMin = Math.min(yMin, b);
        yMax = Math.max(yMax, b);
      }
    });

    if (mode === 'drawdown') {
      yMax = 0;
      yMin = Math.min(yMin, -5);
    } else if (mode === 'nav') {
      yMin = Math.max(0, yMin * 0.95);
      yMax = yMax * 1.05;
    } else {
      const pad = (yMax - yMin) * 0.1 || 1.0;
      yMin = yMin - pad;
      yMax = yMax + pad;
    }

    const xScale = (i) => padding.left + (i / (pts.length - 1)) * plotW;
    const yScale = (val) => padding.top + plotH - ((val - yMin) / (yMax - yMin)) * plotH;

    let portPathD = '';
    let benchPathD = '';
    let areaPathD = '';
    let firstValidIdx = -1;

    pts.forEach((pt, i) => {
      const { p, b } = getValues(pt);
      const x = xScale(i);

      if (p !== null && !isNaN(p)) {
        const py = yScale(p);
        if (firstValidIdx === -1) {
          firstValidIdx = i;
          portPathD += `M ${x} ${py}`;
          areaPathD += `M ${x} ${yScale(mode === 'drawdown' ? 0 : yMin)} L ${x} ${py}`;
        } else {
          portPathD += ` L ${x} ${py}`;
          areaPathD += ` L ${x} ${py}`;
        }
      }

      if (b !== null && !isNaN(b)) {
        const by = yScale(b);
        if (!benchPathD) benchPathD += `M ${x} ${by}`;
        else benchPathD += ` L ${x} ${by}`;
      }
    });

    const baselineY = yScale(mode === 'drawdown' ? 0 : yMin);
    areaPathD += ` L ${xScale(pts.length - 1)} ${baselineY} Z`;

    // Horizontal gridlines & Y labels
    let gridSvg = '';
    const numYSteps = 5;
    for (let s = 0; s <= numYSteps; s++) {
      const stepVal = yMin + (s / numYSteps) * (yMax - yMin);
      const gy = yScale(stepVal);
      let valStr = '';
      if (mode === 'nav') valStr = `$${Math.round(stepVal).toLocaleString()}`;
      else if (mode === 'drawdown' || mode === 'rolling_vol') valStr = `${stepVal.toFixed(1)}%`;
      else valStr = stepVal.toFixed(2);

      gridSvg += `
        <line x1="${padding.left}" y1="${gy}" x2="${width - padding.right}" y2="${gy}" stroke="#E2E8F0" stroke-dasharray="3,3" />
        <text x="${padding.left - 8}" y="${gy + 4}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="end">${valStr}</text>
      `;
    }

    // X Date Labels
    let xLabelsSvg = '';
    const numXTicks = 6;
    for (let t = 0; t <= numXTicks; t++) {
      const idx = Math.floor((t / numXTicks) * (pts.length - 1));
      const pt = pts[idx];
      const gx = xScale(idx);
      xLabelsSvg += `
        <text x="${gx}" y="${height - 6}" fill="#64748B" font-size="9.5" font-family="JetBrains Mono" text-anchor="middle">${pt.date.slice(0, 7)}</text>
      `;
    }

    this.svgChart.innerHTML = `
      <defs>
        <linearGradient id="chartAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#2563EB" stop-opacity="0.15"/>
          <stop offset="100%" stop-color="#2563EB" stop-opacity="0.0"/>
        </linearGradient>
      </defs>
      ${gridSvg}
      ${xLabelsSvg}
      <path d="${areaPathD}" fill="url(#chartAreaGrad)" />
      ${benchPathD ? `<path d="${benchPathD}" fill="none" stroke="#D97706" stroke-width="1.8" stroke-dasharray="4,3" opacity="0.9" />` : ''}
      <path d="${portPathD}" fill="none" stroke="#2563EB" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
      <line id="hover-crosshair" x1="0" y1="${padding.top}" x2="0" y2="${height - padding.bottom}" stroke="#94A3B8" stroke-width="1" stroke-dasharray="2,2" class="hidden" />
      <circle id="hover-dot" r="4.5" fill="#2563EB" stroke="#FFFFFF" stroke-width="2" class="hidden" />
    `;

    this._chartMetrics = { pts, mode, getValues, xScale, yScale, padding, plotW, plotH, width, height };
  }

  handleChartHover(e) {
    if (!this._chartMetrics) return;
    const rect = this.svgChart.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const svgWidth = rect.width;

    const { pts, mode, getValues, xScale, yScale, padding, plotW, width } = this._chartMetrics;

    const relX = (mouseX / svgWidth) * width;
    if (relX < padding.left || relX > width - padding.right) {
      this.chartTooltip.classList.add('hidden');
      return;
    }

    const pct = (relX - padding.left) / plotW;
    const index = Math.min(pts.length - 1, Math.max(0, Math.round(pct * (pts.length - 1))));
    const pt = pts[index];

    const { p, b } = getValues(pt);
    if (p === null || isNaN(p)) {
      this.chartTooltip.classList.add('hidden');
      return;
    }

    const cx = xScale(index);
    const cy = yScale(p);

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

    const screenX = (cx / width) * svgWidth;
    const screenY = (cy / 280) * rect.height;

    let pFormatted = '';
    let bFormatted = b !== null ? '' : '--';

    if (mode === 'nav') {
      pFormatted = `$${pt.portfolio_nav.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      bFormatted = pt.benchmark_nav !== null ? `$${pt.benchmark_nav.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '--';
    } else if (mode === 'drawdown') {
      pFormatted = `${(pt.portfolio_drawdown * 100).toFixed(2)}%`;
      bFormatted = pt.benchmark_drawdown !== null ? `${(pt.benchmark_drawdown * 100).toFixed(2)}%` : '--';
    } else if (mode === 'rolling_vol') {
      pFormatted = pt.portfolio_rolling_vol !== null ? `${(pt.portfolio_rolling_vol * 100).toFixed(2)}%` : '--';
    } else if (mode === 'rolling_sharpe') {
      pFormatted = pt.portfolio_rolling_sharpe !== null ? pt.portfolio_rolling_sharpe.toFixed(2) : '--';
    }

    this.chartTooltip.innerHTML = `
      <div style="font-weight: 700; color: #475569; margin-bottom: 4px;">${pt.date}</div>
      <div style="color: #2563EB;">● Portefeuille: <strong>${pFormatted}</strong></div>
      ${bFormatted !== '--' ? `<div style="color: #D97706;">● Benchmark (${this.state.benchmark}): <strong>${bFormatted}</strong></div>` : ''}
    `;
    this.chartTooltip.style.left = `${screenX}px`;
    this.chartTooltip.style.top = `${screenY}px`;
    this.chartTooltip.classList.remove('hidden');
  }

  renderComprehensiveTable(kpi, bKpi, bComp) {
    this.comprehensiveTableBody.innerHTML = '';

    const fmtPct = (val) => (val !== undefined && val !== null ? `${(val * 100).toFixed(2)}%` : '--');
    const fmtDec = (val, dec = 2) => (val !== undefined && val !== null ? val.toFixed(dec) : '--');
    const fmtDiffPct = (pVal, bVal) => {
      if (pVal === undefined || bVal === undefined || pVal === null || bVal === null) return '--';
      const d = (pVal - bVal) * 100;
      return `<span style="color: ${d >= 0 ? '#059669' : '#DC2626'}; font-weight: 600;">${d >= 0 ? '+' : ''}${d.toFixed(2)}%</span>`;
    };
    const fmtDiffDec = (pVal, bVal) => {
      if (pVal === undefined || bVal === undefined || pVal === null || bVal === null) return '--';
      const d = pVal - bVal;
      return `<span style="color: ${d >= 0 ? '#059669' : '#DC2626'}; font-weight: 600;">${d >= 0 ? '+' : ''}${d.toFixed(2)}</span>`;
    };

    const rows = [
      // 1. Performance
      { cat: 'Performance', name: 'Rendement Total Cumulé', p: fmtPct(kpi.total_return), b: bKpi ? fmtPct(bKpi.total_return) : '--', diff: bKpi ? fmtDiffPct(kpi.total_return, bKpi.total_return) : '--' },
      { cat: 'Performance', name: 'CAGR (Rendement Géométrique Annuel)', p: fmtPct(kpi.cagr), b: bKpi ? fmtPct(bKpi.cagr) : '--', diff: bKpi ? fmtDiffPct(kpi.cagr, bKpi.cagr) : '--' },
      { cat: 'Performance', name: 'Rendement Arithmétique Annualisé', p: fmtPct(kpi.annualized_arithmetic_return), b: bKpi ? fmtPct(bKpi.annualized_arithmetic_return) : '--', diff: bKpi ? fmtDiffPct(kpi.annualized_arithmetic_return, bKpi.annualized_arithmetic_return) : '--' },
      
      // 2. Risk & Adjusted Return
      { cat: 'Risque', name: 'Volatilité Annualisée (σ)', p: fmtPct(kpi.annual_volatility), b: bKpi ? fmtPct(bKpi.annual_volatility) : '--', diff: bKpi ? fmtDiffPct(kpi.annual_volatility, bKpi.annual_volatility) : '--' },
      { cat: 'Risque', name: 'Max Drawdown (Perte Maximale)', p: fmtPct(kpi.max_drawdown), b: bKpi ? fmtPct(bKpi.max_drawdown) : '--', diff: bKpi ? fmtDiffPct(kpi.max_drawdown, bKpi.max_drawdown) : '--' },
      { cat: 'Ratios', name: 'Ratio de Sharpe (Rf = 0%)', p: fmtDec(kpi.sharpe_ratio), b: bKpi ? fmtDec(bKpi.sharpe_ratio) : '--', diff: bKpi ? fmtDiffDec(kpi.sharpe_ratio, bKpi.sharpe_ratio) : '--' },
      { cat: 'Ratios', name: 'Ratio de Sortino (Downside Risk)', p: fmtDec(kpi.sortino_ratio), b: bKpi ? fmtDec(bKpi.sortino_ratio) : '--', diff: bKpi ? fmtDiffDec(kpi.sortino_ratio, bKpi.sortino_ratio) : '--' },
      { cat: 'Ratios', name: 'Ratio de Calmar (CAGR / |MaxDD|)', p: fmtDec(kpi.calmar_ratio), b: bKpi ? fmtDec(bKpi.calmar_ratio) : '--', diff: bKpi ? fmtDiffDec(kpi.calmar_ratio, bKpi.calmar_ratio) : '--' },

      // 3. Daily Behavior & Tails
      { cat: 'Distribution', name: 'Taux de Jours Positifs (Win Rate)', p: fmtPct(kpi.win_rate_daily), b: bKpi ? fmtPct(bKpi.win_rate_daily) : '--', diff: bKpi ? fmtDiffPct(kpi.win_rate_daily, bKpi.win_rate_daily) : '--' },
      { cat: 'Distribution', name: 'Meilleure Séance Journalière', p: `+${fmtPct(kpi.best_day)}`, b: bKpi ? `+${fmtPct(bKpi.best_day)}` : '--', diff: '--' },
      { cat: 'Distribution', name: 'Pire Séance Journalière', p: fmtPct(kpi.worst_day), b: bKpi ? fmtPct(bKpi.worst_day) : '--', diff: '--' },
      { cat: 'Risque Extrême', name: 'Value-at-Risk 95% Quotidienne', p: fmtPct(kpi.var_95_daily), b: bKpi ? fmtPct(bKpi.var_95_daily) : '--', diff: '--' },
      { cat: 'Risque Extrême', name: 'CVaR 95% (Expected Shortfall)', p: fmtPct(kpi.cvar_95_daily), b: bKpi ? fmtPct(bKpi.cvar_95_daily) : '--', diff: '--' },
      { cat: 'Risque Extrême', name: 'Value-at-Risk 99% Quotidienne', p: fmtPct(kpi.var_99_daily), b: bKpi ? fmtPct(bKpi.var_99_daily) : '--', diff: '--' },
      { cat: 'Risque Extrême', name: 'CVaR 99% (Expected Shortfall)', p: fmtPct(kpi.cvar_99_daily), b: bKpi ? fmtPct(bKpi.cvar_99_daily) : '--', diff: '--' },
      { cat: 'Moments', name: 'Asymétrie (Skewness)', p: fmtDec(kpi.skewness), b: bKpi ? fmtDec(bKpi.skewness) : '--', diff: '--' },
      { cat: 'Moments', name: 'Excès d\'Aplatissement (Excess Kurtosis)', p: fmtDec(kpi.excess_kurtosis), b: bKpi ? fmtDec(bKpi.excess_kurtosis) : '--', diff: '--' },

      // 4. Benchmark Relative (CAPM)
      { cat: 'Relatif', name: 'Alpha Annualisé (Jensen α)', p: bComp ? fmtPct(bComp.alpha_annualized) : '--', b: '0.00%', diff: bComp ? `<strong style="color: #2563EB;">+${(bComp.alpha_annualized * 100).toFixed(2)}%</strong>` : '--' },
      { cat: 'Relatif', name: 'Sensibilité au Marché (Bêta β)', p: bComp ? fmtDec(bComp.beta) : '--', b: '1.00', diff: '--' },
      { cat: 'Relatif', name: 'Coefficient de Détermination R²', p: bComp ? fmtPct(bComp.r_squared) : '--', b: '100.00%', diff: '--' },
      { cat: 'Relatif', name: 'Corrélation Linéaire (ρ)', p: bComp ? fmtDec(bComp.correlation) : '--', b: '1.00', diff: '--' },
      { cat: 'Relatif', name: 'Tracking Error Annualisée', p: bComp ? fmtPct(bComp.tracking_error) : '--', b: '0.00%', diff: '--' },
      { cat: 'Relatif', name: 'Ratio d\'Information (IR)', p: bComp ? fmtDec(bComp.information_ratio) : '--', b: '0.00', diff: '--' },
    ];

    rows.forEach((r) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><span class="category-badge">${r.cat}</span></td>
        <td style="font-weight: 600; color: #0F172A;">${r.name}</td>
        <td class="text-right" style="color: #2563EB; font-weight: 600;">${r.p}</td>
        <td class="text-right" style="color: #64748B;">${r.b}</td>
        <td class="text-right">${r.diff}</td>
      `;
      this.comprehensiveTableBody.appendChild(tr);
    });
  }

  renderAllocationDonutAndBars(breakdown) {
    this.assetCount.textContent = breakdown.length;

    let currentAngle = 0;
    let donutSvgContent = '';
    const cx = 100;
    const cy = 100;
    const r = 68;
    const innerR = 46;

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

      donutSvgContent += `<path d="${d}" fill="${color}" stroke="#FFFFFF" stroke-width="2"><title>${item.name || this.getAssetName(item.ticker)} (${item.ticker}): ${(item.weight * 100).toFixed(1)}%</title></path>`;
      currentAngle = endAngle;
    });

    this.donutSvg.innerHTML = donutSvgContent;

    this.riskBarsContainer.innerHTML = '';
    breakdown.forEach((item, idx) => {
      const color = ASSET_COLORS[idx % ASSET_COLORS.length];
      const fullName = item.name || this.getAssetName(item.ticker);
      const div = document.createElement('div');
      div.className = 'risk-bar-item';
      div.innerHTML = `
        <div class="risk-bar-meta">
          <span style="color: ${color}; font-weight: 600;" title="${fullName}">${item.ticker} <span style="font-weight: 400; color: #64748B;">(${fullName})</span></span>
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
      const fullName = item.name || this.getAssetName(item.ticker);
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="color: ${color}; font-weight: 700;">${item.ticker}</td>
        <td style="font-weight: 500; color: #334155;">${fullName}</td>
        <td class="text-right">${(item.weight * 100).toFixed(2)}%</td>
        <td class="text-right">${(item.risk_contribution * 100).toFixed(2)}%</td>
        <td class="text-right">${item.marginal_risk.toFixed(4)}</td>
      `;
      this.allocationTableBody.appendChild(tr);
    });
  }

  renderStressScenarios(scenarios) {
    this.stressContainer.innerHTML = '';
    if (!scenarios || !scenarios.length) {
      this.stressContainer.innerHTML = '<p style="color: #64748B;">Aucun scénario de stress historique dans la fenêtre temporelle sélectionnée.</p>';
      return;
    }

    scenarios.forEach((sc) => {
      const card = document.createElement('div');
      card.className = 'scenario-card';
      const isPos = sc.portfolio_return >= 0;
      card.innerHTML = `
        <h4>${sc.name}</h4>
        <div class="scenario-dates">${sc.start_date} ➔ ${sc.end_date}</div>
        <p style="font-size: 11.5px; color: #475569;">${sc.description}</p>
        <div class="scenario-stats">
          <div class="stat-box">
            <div class="lbl">Rendement</div>
            <div class="val" style="color: ${isPos ? '#059669' : '#DC2626'};">${(sc.portfolio_return * 100).toFixed(2)}%</div>
          </div>
          <div class="stat-box">
            <div class="lbl">Max DD</div>
            <div class="val" style="color: #DC2626;">${(sc.max_drawdown * 100).toFixed(2)}%</div>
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

  renderTailRisk(kpi) {
    this.tailriskContainer.innerHTML = '';
    const items = [
      { lbl: 'Value-at-Risk 95%', val: `${(kpi.var_95_daily * 100).toFixed(2)}%`, sub: 'Perte quantile à 95% de confiance' },
      { lbl: 'CVaR 95% (Expected Shortfall)', val: `${(kpi.cvar_95_daily * 100).toFixed(2)}%`, sub: 'Perte moyenne au-delà de la VaR 95%' },
      { lbl: 'Value-at-Risk 99%', val: `${(kpi.var_99_daily * 100).toFixed(2)}%`, sub: 'Perte quantile extrême à 99%' },
      { lbl: 'CVaR 99% (Expected Shortfall)', val: `${(kpi.cvar_99_daily * 100).toFixed(2)}%`, sub: 'Perte moyenne au-delà de la VaR 99%' },
      { lbl: 'Asymétrie (Skewness)', val: kpi.skewness.toFixed(3), sub: kpi.skewness < 0 ? 'Queue gauche lourde (risque de baisse)' : 'Asymétrie positive' },
      { lbl: 'Excès de Kurtosis', val: kpi.excess_kurtosis.toFixed(3), sub: kpi.excess_kurtosis > 0 ? 'Distribution leptokurtique (Fat Tails)' : 'Distribution platykurtique' },
      { lbl: 'Meilleur Jour', val: `+${(kpi.best_day * 100).toFixed(2)}%`, sub: 'Gain record en 1 séance' },
      { lbl: 'Pire Jour', val: `${(kpi.worst_day * 100).toFixed(2)}%`, sub: 'Perte record en 1 séance' },
    ];

    items.forEach((it) => {
      const card = document.createElement('div');
      card.className = 'tailrisk-card';
      card.innerHTML = `
        <div class="lbl">${it.lbl}</div>
        <div class="val" style="color: #2563EB;">${it.val}</div>
        <div class="sub">${it.sub}</div>
      `;
      this.tailriskContainer.appendChild(card);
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
          <strong style="color: ${ok ? '#059669' : '#DC2626'};">${ok ? 'CONFORME' : 'ALERTE'} :</strong>
          <span style="margin-left: 8px;">${alt.message}</span>
        </div>
        <div style="font-family: 'JetBrains Mono'; font-size: 11px; color: #64748B;">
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
      tableHtml += `<tr><td style="font-weight: 700; color: #0F172A;">${yr}</td>`;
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
          tableHtml += '<td style="color: #94A3B8;">-</td>';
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
      run_id: this.state.currentResult.run_id,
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
