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
  { ticker: 'CASH', name: 'Liquidités USD', asset_class: 'Liquidités' },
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
      constructionMode: 'preset',
      assetRows: [
        { ticker: 'SPY', targetWeight: 0.30, minWeight: 0, maxWeight: 1 },
        { ticker: 'TLT', targetWeight: 0.40, minWeight: 0, maxWeight: 1 },
        { ticker: 'IEF', targetWeight: 0.15, minWeight: 0, maxWeight: 1 },
        { ticker: 'GLD', targetWeight: 0.075, minWeight: 0, maxWeight: 1 },
        { ticker: 'DBC', targetWeight: 0.075, minWeight: 0, maxWeight: 1 },
        { ticker: 'CASH', targetWeight: 0, minWeight: 0, maxWeight: 1 },
      ],
      tickers: ['SPY', 'TLT', 'IEF', 'GLD', 'DBC', 'CASH'],
      strategy: 'equal_risk_contribution',
      startDate: '2020-01-01',
      endDate: '2025-01-01',
      evaluationMode: 'in_sample',
      trainEndDate: '2022-12-30',
      benchmark: 'SPY',
      rebalance: 'monthly',
      costsBps: 5.0,
      slippageBps: 2.0,
      riskFreeRate: 0.0,
      returnEstimation: 'historical',
      capital: 10000.0,
      customWeights: { SPY: 0.30, TLT: 0.40, IEF: 0.15, GLD: 0.075, DBC: 0.075, CASH: 0 },
      chartMode: 'nav', // 'nav' | 'rolling_vol' | 'rolling_sharpe'
      chartScale: 'linear', // 'linear' | 'log'
      currentResult: null,
      isLoading: false,
    };

    this.presets = {
      all_weather: {
        name: 'Ray Dalio All-Weather',
        tickers: ['SPY', 'TLT', 'IEF', 'GLD', 'DBC'],
        strategy: 'equal_risk_contribution',
        customWeights: { SPY: 0.30, TLT: 0.40, IEF: 0.15, GLD: 0.075, DBC: 0.075 },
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
        customWeights: { SPY: 0.25, TLT: 0.25, GLD: 0.25, SHY: 0.25 },
      },
      core_growth_diversified: {
        name: 'Global Growth & Multi-Asset',
        tickers: ['SPY', 'QQQ', 'EEM', 'TLT', 'GLD', 'VNQ'],
        strategy: 'hierarchical_risk_parity',
        customWeights: { SPY: 0.35, QQQ: 0.20, EEM: 0.10, TLT: 0.15, GLD: 0.10, VNQ: 0.10 },
      },
    };

    this.initElements();
    this.initManagedFunds();
    this.initSettingsAndNotifications();
    this.loadCatalogFromApi();
    this.loadHubAssets();
    this.populateCatalogSelect();
    this.bindEvents();
    this.setupAssetSearchAutocomplete();
    this.setConstructionMode('preset');
  }

  initElements() {
    // Top Navbar
    this.navTabButtons = document.querySelectorAll('.nav-tab-btn');
    this.viewPanels = document.querySelectorAll('.view-panel');

    // Controls
    this.presetSelect = document.getElementById('preset-select');
    this.catalogAssetSelect = document.getElementById('catalog-asset-select');
    this.btnAddCatalogAsset = document.getElementById('btn-add-catalog-asset');
    this.assetTableBody = document.getElementById('asset-table-body');
    this.assetTotals = document.getElementById('asset-totals');
    this.assetValidationSummary = document.getElementById('asset-validation-summary');
    this.constructionModeButtons = document.querySelectorAll('.segment-btn');
    this.presetControlGroup = document.getElementById('preset-control-group');
    this.strategyControlGroup = document.getElementById('strategy-control-group');
    this.btnEqualizeWeights = document.getElementById('btn-equalize-weights');
    this.btnResetBounds = document.getElementById('btn-reset-bounds');
    this.btnClearAssets = document.getElementById('btn-clear-assets');
    this.addTickerInput = document.getElementById('add-ticker-input');
    this.btnAddTicker = document.getElementById('btn-add-ticker');
    this.assetSearchDropdown = document.getElementById('asset-search-dropdown');
    this.btnClearSearchTicker = document.getElementById('btn-clear-search-ticker');
    this.searchFeedbackMsg = document.getElementById('search-feedback-msg');
    this.currentSuggestions = [];
    this.selectedSuggestionIndex = -1;
    this.strategySelect = document.getElementById('strategy-select');
    this.startDateInput = document.getElementById('start-date');
    this.endDateInput = document.getElementById('end-date');
    this.evaluationModeSelect = document.getElementById('evaluation-mode-select');
    this.trainEndDateInput = document.getElementById('train-end-date');
    this.trainEndDateGroup = document.getElementById('train-end-date-group');
    this.quickRangeBtns = document.querySelectorAll('.range-btn');
    this.benchmarkSelect = document.getElementById('benchmark-select');
    this.rebalanceSelect = document.getElementById('rebalance-select');
    this.buyFeeInput = document.getElementById('buy-fee-input');
    this.buyFeeUnit = document.getElementById('buy-fee-unit');
    this.sellFeeInput = document.getElementById('sell-fee-input');
    this.sellFeeUnit = document.getElementById('sell-fee-unit');
    this.costsInput = document.getElementById('costs-input');
    this.slippageInput = document.getElementById('slippage-input');
    this.riskFreeInput = document.getElementById('risk-free-input');
    this.returnEstimationGroup = document.getElementById('return-estimation-group');
    this.returnEstimationSelect = document.getElementById('return-estimation-select');
    this.capitalInput = document.getElementById('capital-input');
    this.btnRunAnalysis = document.getElementById('btn-run-analysis');
    this.btnToggleAdvanced = document.getElementById('btn-toggle-advanced');
    this.topConfigPanel = document.querySelector('.top-config-panel');
    this.configUniverseSummary = document.getElementById('config-universe-summary');
    this.loadingOverlay = document.getElementById('loading-overlay');
    this.analysisError = document.getElementById('analysis-error');
    this.dashboardContent = document.querySelector('.dashboard-content');


    // Dashboard Header
    this.portfolioTitle = document.getElementById('portfolio-title');
    this.badgeStrategy = document.getElementById('badge-strategy');
    this.badgeMethodology = document.getElementById('badge-methodology');
    this.badgePeriod = document.getElementById('badge-period');
    this.badgeEvaluation = document.getElementById('badge-evaluation');
    this.analysisProvenance = document.getElementById('analysis-provenance');
    this.badgeObs = document.getElementById('badge-obs');

    // Overview Elements
    this.decisionCagr = document.getElementById('decision-cagr');
    this.decisionCagrContext = document.getElementById('decision-cagr-context');
    this.decisionVol = document.getElementById('decision-vol');
    this.decisionVolContext = document.getElementById('decision-vol-context');
    this.decisionSharpe = document.getElementById('decision-sharpe');
    this.decisionSortino = document.getElementById('decision-sortino');
    this.decisionDrawdown = document.getElementById('decision-drawdown');
    this.decisionRecovery = document.getElementById('decision-recovery');
    this.decisionCvar = document.getElementById('decision-cvar');
    this.decisionTurnover = document.getElementById('decision-turnover');
    this.decisionCosts = document.getElementById('decision-costs');
    this.decisionRebalances = document.getElementById('decision-rebalances');
    this.btnViewRebalances = document.getElementById('btn-view-rebalances');
    this.modalRebalanceAudit = document.getElementById('modal-rebalance-audit');
    this.btnCloseRebalModal = document.getElementById('btn-close-rebal-modal');
    this.rebalModalSummary = document.getElementById('rebal-modal-summary');
    this.rebalEventsTbody = document.getElementById('rebal-events-tbody');
    this.overviewKpiTbody = document.getElementById('overview-kpi-tbody');

    // Charts
    this.svgChart = document.getElementById('main-svg-chart');
    this.svgDrawdownChart = document.getElementById('drawdown-svg-chart');
    this.chartTooltip = document.getElementById('chart-tooltip');
    this.chartToggleBtns = document.querySelectorAll('.chart-toggle-btn');
    this.scaleBtns = document.querySelectorAll('.scale-btn');
    this.benchLabelBinds = document.querySelectorAll('.bench-label-bind');

    // Allocation Elements
    this.weightRiskBarsContainer = document.getElementById('weight-risk-bars-container');
    this.svgPieCapital = document.getElementById('svg-pie-capital');
    this.pieCapitalCenter = document.getElementById('pie-capital-center');
    this.pieCapitalLegend = document.getElementById('pie-capital-legend');
    this.svgPieRisk = document.getElementById('svg-pie-risk');
    this.pieRiskCenter = document.getElementById('pie-risk-center');
    this.pieRiskLegend = document.getElementById('pie-risk-legend');
    this.overviewAllocationSummary = document.getElementById('overview-allocation-summary');
    this.allocationTableBody = document.getElementById('allocation-table-body');

    // Portfolio Correlation & Diversification Elements
    this.portfolioKpiAvgCorr = document.getElementById('portfolio-kpi-avg-corr');
    this.portfolioKpiAvgCorrContext = document.getElementById('portfolio-kpi-avg-corr-context');
    this.portfolioKpiDivRatio = document.getElementById('portfolio-kpi-div-ratio');
    this.portfolioKpiVolReduction = document.getElementById('portfolio-kpi-vol-reduction');
    this.portfolioKpiEnb = document.getElementById('portfolio-kpi-enb');
    this.portfolioCorrMinVal = document.getElementById('portfolio-corr-min-val');
    this.portfolioCorrMinNames = document.getElementById('portfolio-corr-min-names');
    this.portfolioCorrMaxVal = document.getElementById('portfolio-corr-max-val');
    this.portfolioCorrMaxNames = document.getElementById('portfolio-corr-max-names');
    this.portfolioCorrMatrixContainer = document.getElementById('portfolio-correlation-matrix-container');

    // Performance & Moments Elements
    this.monthlyContainer = document.getElementById('monthly-matrix-container');
    this.annualReturnsTableBody = document.getElementById('annual-returns-table-body');
    this.comprehensiveTableBody = document.getElementById('comprehensive-table-body');
    this.tailriskContainer = document.getElementById('tailrisk-container');

    // Risk Elements
    this.kpiVol = document.getElementById('kpi-vol');
    this.kpiVolBench = document.getElementById('kpi-vol-bench');
    this.kpiMdd = document.getElementById('kpi-mdd');
    this.kpiCalmar = document.getElementById('kpi-calmar');
    this.kpiVar = document.getElementById('kpi-var');
    this.kpiCvar = document.getElementById('kpi-cvar');
    this.kpiBeta = document.getElementById('kpi-beta');
    this.kpiCorr = document.getElementById('kpi-corr');
    this.kpiTe = document.getElementById('kpi-te');
    this.kpiIr = document.getElementById('kpi-ir');
    this.kpiAlpha = document.getElementById('kpi-alpha');
    this.kpiR2 = document.getElementById('kpi-r2');
    this.drawdownsTableBody = document.getElementById('drawdowns-table-body');
    this.alertsContainer = document.getElementById('monitoring-alerts-container');

    // Deep Dive Elements (Stress & Factors)
    this.stressContainer = document.getElementById('stress-scenarios-container');
    this.factorsContainer = document.getElementById('factors-container');
    this.macroRegimesAttributionTbody = document.getElementById('macro-regimes-attribution-tbody');
    this.macroViewRegimesTbody = document.getElementById('macro-view-regimes-tbody');

    // Lab & Frontier Elements
    this.svgFrontierChart = document.getElementById('svg-frontier-chart');
    this.frontierTooltip = document.getElementById('frontier-tooltip');
    this.labStrategiesTbody = document.getElementById('lab-strategies-tbody');

    // Simulation & Robustness Elements
    this.svgFanChart = document.getElementById('svg-fan-chart');
    this.fanTooltip = document.getElementById('fan-tooltip');
    this.horizonBtns = document.querySelectorAll('.horizon-btn');
    this.bootstrapMetricsTbody = document.getElementById('bootstrap-metrics-tbody');
    this.costSensitivityTbody = document.getElementById('cost-sensitivity-tbody');
    this.state.simulationHorizon = 3;

    // Tearsheet Modal
    this.btnOpenTearsheet = document.getElementById('btn-open-tearsheet');
    this.tearsheetModal = document.getElementById('tearsheet-modal');
    this.btnCloseModal = document.getElementById('btn-close-modal');
    this.btnPrintTearsheet = document.getElementById('btn-print-tearsheet');
    this.btnExportMarkdown = document.getElementById('btn-export-markdown');
    this.btnExportJson = document.getElementById('btn-export-json');
    this.tearsheetIframe = document.getElementById('tearsheet-iframe');

    // Macro Terminal Elements
    this.macroStressBadge = document.getElementById('macro-stress-badge');
    this.macroGrowthScore = document.getElementById('macro-growth-score');
    this.macroInflationScore = document.getElementById('macro-inflation-score');
    this.macroActiveRegimeName = document.getElementById('macro-active-regime-name');
    this.macroLatestDate = document.getElementById('macro-latest-date');
    this.macroScorecards = {
      t10y2y: {
        val: document.getElementById('macro-t10y2y-val'),
        status: document.getElementById('macro-t10y2y-status'),
        chg: document.getElementById('macro-t10y2y-chg'),
      },
      dfii10: {
        val: document.getElementById('macro-dfii10-val'),
        status: document.getElementById('macro-dfii10-status'),
        chg: document.getElementById('macro-dfii10-chg'),
      },
      hy: {
        val: document.getElementById('macro-hy-val'),
        status: document.getElementById('macro-hy-status'),
        chg: document.getElementById('macro-hy-chg'),
      },
      fedfunds: {
        val: document.getElementById('macro-fedfunds-val'),
        status: document.getElementById('macro-fedfunds-status'),
        chg: document.getElementById('macro-fedfunds-chg'),
      },
      cpi: {
        val: document.getElementById('macro-cpi-val'),
        status: document.getElementById('macro-cpi-status'),
        chg: document.getElementById('macro-cpi-chg'),
      },
      vix: {
        val: document.getElementById('macro-vix-val'),
        status: document.getElementById('macro-vix-status'),
        chg: document.getElementById('macro-vix-chg'),
      },
    };
    this.quadrantCards = {
      goldilocks: document.getElementById('quadrant-goldilocks'),
      overheating: document.getElementById('quadrant-overheating'),
      stagflation: document.getElementById('quadrant-stagflation'),
      deflation: document.getElementById('quadrant-deflation') || document.getElementById('quadrant-recession'),
    };
    this.macroSensRates = document.getElementById('macro-sens-rates');
    this.macroSensInflation = document.getElementById('macro-sens-inflation');
    this.macroSensCredit = document.getElementById('macro-sens-credit');
    this.macroSensVol = document.getElementById('macro-sens-vol');
    this.macroFamilyFilters = document.getElementById('macro-family-filters');
    this.macroIndicatorsTbody = document.getElementById('macro-indicators-tbody');
    this.svgMacroChart = document.getElementById('svg-macro-chart');
    this.macroTooltip = document.getElementById('macro-tooltip');
    this.macroToggles = {
      T10Y2Y: document.getElementById('toggle-macro-t10y2y'),
      DFII10: document.getElementById('toggle-macro-dfii10'),
      BAMLH0A0HYM2: document.getElementById('toggle-macro-hy'),
      FEDFUNDS: document.getElementById('toggle-macro-fedfunds'),
      CPIAUCSL: document.getElementById('toggle-macro-cpi'),
      VIXCLS: document.getElementById('toggle-macro-vix'),
    };
    this.macroData = null;
    this.activeMacroFamily = 'ALL';
    this.fgCurrentPeriod = '1Y';
    this.vixCurrentPeriod = '1Y';
    this.fgData = null;
    this.vixData = null;
    this.svgFgChart = document.getElementById('svg-fg-chart');
    this.fgTooltip = document.getElementById('fg-tooltip');
    this.svgVixChart = document.getElementById('svg-vix-chart');
    this.vixTooltip = document.getElementById('vix-tooltip');
    this.ycCurrentPeriod = '1Y';
    this.mpCurrentPeriod = '1Y';
    this.ycData = null;
    this.mpData = null;
    this.svgYcChart = document.getElementById('svg-yield-curve-chart');
    this.ycTooltip = document.getElementById('yc-tooltip');
    this.svgMpChart = document.getElementById('svg-monetary-chart');
    this.mpTooltip = document.getElementById('mp-tooltip');

    // Research Studio Elements
    this.btnRunTournament = document.getElementById('btn-run-tournament');
    this.tournamentSpinner = document.getElementById('tournament-spinner');
    this.tournamentResults = document.getElementById('tournament-results-container');
    this.btnRevealHoldout = document.getElementById('btn-reveal-holdout');
    this.candidatesTbody = document.getElementById('candidates-tbody');
    this.svgParetoChart = document.getElementById('svg-pareto-chart');
    this.paretoTooltip = document.getElementById('pareto-tooltip');
    this.chipTotalCandidates = document.getElementById('chip-total-candidates');
    this.chipHoldoutStatus = document.getElementById('chip-holdout-status');
    this.holdoutMetricsGrid = document.getElementById('holdout-metrics-grid');
    this.researchUniverseInput = document.getElementById('research-universe-input');
    this.researchBenchmarkSelect = document.getElementById('research-benchmark-select');
    this.researchRebalanceSelect = document.getElementById('research-rebalance-select');
    this.researchCostsInput = document.getElementById('research-costs-input');
    this.researchSlippageInput = document.getElementById('research-slippage-input');
    this.researchRfInput = document.getElementById('research-rf-input');
    this.researchTrainStart = document.getElementById('research-train-start');
    this.researchTrainEnd = document.getElementById('research-train-end');
    this.researchValStart = document.getElementById('research-val-start');
    this.researchValEnd = document.getElementById('research-val-end');
    this.researchOosStart = document.getElementById('research-oos-start');
    this.researchOosEnd = document.getElementById('research-oos-end');
    this.researchHoldoutStart = document.getElementById('research-holdout-start');
    this.researchHoldoutEnd = document.getElementById('research-holdout-end');

    // Research Explorer & Promotion Modal Elements
    this.researchExperimentSelect = document.getElementById('research-experiment-select');
    this.btnRefreshExperiments = document.getElementById('btn-refresh-experiments');
    this.btnToggleNewTournament = document.getElementById('btn-toggle-new-tournament');
    this.researchConfigPanel = document.getElementById('research-config-panel');
    this.modalCandidateDetail = document.getElementById('modal-candidate-detail');
    this.btnCloseCandidateModal = document.getElementById('btn-close-candidate-modal');
    this.candModalExpName = document.getElementById('cand-modal-exp-name');
    this.candModalTitle = document.getElementById('cand-modal-title');
    this.candModalKpis = document.getElementById('cand-modal-kpis');
    this.candModalAllocations = document.getElementById('cand-modal-allocations');
    this.candModalParams = document.getElementById('cand-modal-params');
    this.inputPromoteStratName = document.getElementById('input-promote-strat-name');
    this.btnConfirmPromoteCandidate = document.getElementById('btn-confirm-promote-candidate');
    this.promoteStatusMessage = document.getElementById('promote-status-message');

    // Hub d'Actifs Elements
    this.hubSearchInput = document.getElementById('hub-search-input');
    this.hubClearSearchBtn = document.getElementById('hub-clear-search');
    this.hubAssetsCount = document.getElementById('hub-assets-count');
    this.hubAssetsTbody = document.getElementById('hub-assets-tbody');
    this.hubLoadingIndicator = document.getElementById('hub-loading-indicator');
    this.hubEmptyState = document.getElementById('hub-empty-state');
    this.hubErrorState = document.getElementById('hub-error-state');
    this.btnRefreshHub = document.getElementById('btn-refresh-hub');
    this.btnOpenAddAssetModal = document.getElementById('btn-open-add-asset-modal');
    this.modalAddAsset = document.getElementById('modal-add-asset');
    this.btnCloseAddAssetModal = document.getElementById('btn-close-add-asset-modal');
    this.btnCancelAddAsset = document.getElementById('btn-cancel-add-asset');
    this.formAddAsset = document.getElementById('form-add-asset');
    this.inputAssetIdentifier = document.getElementById('input-asset-identifier');
    this.addAssetError = document.getElementById('add-asset-error');
    this.btnSubmitAddAsset = document.getElementById('btn-submit-add-asset');

    this.assetLookupContainer = document.getElementById('asset-lookup-container');
    this.assetLookupLoading = document.getElementById('asset-lookup-loading');
    this.assetLookupResult = document.getElementById('asset-lookup-result');
    this.previewAssetName = document.getElementById('preview-asset-name');
    this.previewAssetExchange = document.getElementById('preview-asset-exchange');
    this.previewAssetCurrency = document.getElementById('preview-asset-currency');
    this.previewAssetType = document.getElementById('preview-asset-type');
    this.previewAssetTicker = document.getElementById('preview-asset-ticker');
    this.previewAssetIsin = document.getElementById('preview-asset-isin');
    this.previewAssetSource = document.getElementById('preview-asset-source');
    this.assetLookupSuggestion = document.getElementById('asset-lookup-suggestion');
    this.previewSuggestionText = document.getElementById('preview-suggestion-text');
    this.btnApplySuggestion = document.getElementById('btn-apply-suggestion');
    this.assetLookupNotfound = document.getElementById('asset-lookup-notfound');
    this.previewNotfoundText = document.getElementById('preview-notfound-text');
    this.assetLookupTimeout = null;

    // Multi-Asset Comparison in Hub
    this.hubSelectAllCheckbox = document.getElementById('hub-select-all');
    this.btnCompareHubAssets = document.getElementById('btn-compare-hub-assets');
    this.hubSelectedCount = document.getElementById('hub-selected-count');
    this.modalCompareAssets = document.getElementById('modal-compare-assets');
    this.btnCloseCompareModal = document.getElementById('btn-close-compare-modal');
    this.compareModalSubtitle = document.getElementById('compare-modal-subtitle');
    this.comparePeriodPills = document.getElementById('compare-period-pills');
    this.comparePeriodDates = document.getElementById('compare-period-dates');
    this.compareLoading = document.getElementById('compare-loading');
    this.compareError = document.getElementById('compare-error');
    this.compareContent = document.getElementById('compare-content');
    this.compareChartSvg = document.getElementById('compare-chart-svg');
    this.compareChartTooltip = document.getElementById('compare-chart-tooltip');
    this.compareChartLegend = document.getElementById('compare-chart-legend');
    this.compareMetricsTbody = document.getElementById('compare-metrics-tbody');
    this.correlationMatrixContainer = document.getElementById('correlation-matrix-container');

    this.hubAssets = [];
    this.hubFilterText = '';
    this.selectedHubSymbols = new Set();
    this.compareActivePeriod = '1Y';
    this.currentCompareData = null;

    this.currentTournamentExperiment = null;
    this.selectedCandidate = null;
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
      // Catalog fallback is already populated
    }
  }

  populateCatalogSelect() {
    if (!this.catalogAssetSelect) return;
    this.catalogAssetSelect.innerHTML = '<option value="" disabled selected>-- Sélectionner un actif du Hub --</option>';

    const hubItems = (this.hubAssets || []).map((a) => ({
      ticker: (a.symbol || a.ticker || '').toUpperCase(),
      name: a.name || a.symbol,
      asset_class: a.asset_class || a.sector_type || 'Actifs du Hub',
    }));
    const assetsList = [...new Map([...this.assetCatalog, ...hubItems].map(a => [a.ticker, a])).values()];

    const groups = {};
    assetsList.forEach((item) => {
      if (item.ticker === 'CASH') return;
      const groupName = item.asset_class || 'Autres Actifs';
      if (!groups[groupName]) groups[groupName] = [];
      groups[groupName].push(item);
    });

    Object.keys(groups).sort().forEach((grpName) => {
      const optgroup = document.createElement('optgroup');
      optgroup.label = grpName.toUpperCase();
      groups[grpName].forEach((asset) => {
        const opt = document.createElement('option');
        opt.value = asset.ticker;
        opt.textContent = `${asset.ticker} — ${asset.name}`;
        optgroup.appendChild(opt);
      });
      this.catalogAssetSelect.appendChild(optgroup);
    });
  }

  getAssetName(ticker) {
    return this.assetNamesMap.get(ticker.toUpperCase()) || ticker.toUpperCase();
  }

  /* ==========================================================================
     ASSET SEARCH & HUB AUTOCOMPLETE
     ========================================================================== */
  setupAssetSearchAutocomplete() {
    if (!this.addTickerInput || !this.assetSearchDropdown) return;

    this.currentSuggestions = [];
    this.selectedSuggestionIndex = -1;

    // Live search on input
    this.addTickerInput.addEventListener('input', (e) => {
      const query = e.target.value.trim();
      if (this.btnClearSearchTicker) {
        this.btnClearSearchTicker.classList.toggle('hidden', !query);
      }
      this.hideSearchFeedback();

      if (!query) {
        this.closeAssetSearchDropdown();
        return;
      }

      this.currentSuggestions = this.getHubAssetSuggestions(query);
      this.selectedSuggestionIndex = -1;
      this.renderAssetSearchSuggestions(this.currentSuggestions, query);
      this.openAssetSearchDropdown();
    });

    // Re-open suggestions on focus if query present
    this.addTickerInput.addEventListener('focus', () => {
      const query = this.addTickerInput.value.trim();
      if (query) {
        this.currentSuggestions = this.getHubAssetSuggestions(query);
        this.renderAssetSearchSuggestions(this.currentSuggestions, query);
        this.openAssetSearchDropdown();
      }
    });

    // Keyboard navigation (arrows, escape)
    this.addTickerInput.addEventListener('keydown', (e) => {
      if (!this.assetSearchDropdown.classList.contains('hidden')) {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          this.moveSuggestionSelection(1);
          return;
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          this.moveSuggestionSelection(-1);
          return;
        } else if (e.key === 'Escape') {
          e.preventDefault();
          this.closeAssetSearchDropdown();
          return;
        }
      }
    });

    // Clear search button
    if (this.btnClearSearchTicker) {
      this.btnClearSearchTicker.addEventListener('click', () => {
        this.addTickerInput.value = '';
        this.btnClearSearchTicker.classList.add('hidden');
        this.closeAssetSearchDropdown();
        this.hideSearchFeedback();
        this.addTickerInput.focus();
      });
    }

    // Click outside to dismiss dropdown
    document.addEventListener('click', (e) => {
      if (
        this.addTickerInput &&
        !this.addTickerInput.contains(e.target) &&
        this.assetSearchDropdown &&
        !this.assetSearchDropdown.contains(e.target)
      ) {
        this.closeAssetSearchDropdown();
      }
    });
  }

  getHubAssetSuggestions(query) {
    if (!query) return [];
    const q = query.trim().toLowerCase();
    if (!q) return [];

    const results = [];
    const pool = [...(this.hubAssets || [])];
    for (const asset of this.assetCatalog.filter(a => ['LQQ-FR', 'DBPG-DE', 'MS139003'].includes(a.ticker))) {
      if (!pool.some(a => (a.symbol || a.ticker) === asset.ticker)) {
        pool.push({ symbol: asset.ticker, name: asset.name, asset_class: asset.asset_class, currency: asset.ticker === 'MS139003' ? 'USD' : 'EUR', exchange: 'FactSet' });
      }
    }

    // Include synthetic cash if matching
    if ('cash'.includes(q) || 'liquidités'.includes(q) || 'liquidites'.includes(q)) {
      pool.push({
        symbol: 'CASH',
        name: 'Liquidités USD',
        isin: 'SYNTHÉTIQUE',
        asset_class: 'Liquidités',
        currency: 'USD',
        exchange: 'SYNTHÉTIQUE',
      });
    }

    pool.forEach((asset) => {
      const sym = (asset.symbol || asset.ticker || '').toLowerCase();
      const name = (asset.name || '').toLowerCase();
      const isin = (asset.isin || '').toLowerCase();

      let score = 0;
      if (sym === q) {
        score = 100;
      } else if (sym.startsWith(q)) {
        score = 80;
      } else if (name.startsWith(q)) {
        score = 70;
      } else if (isin === q) {
        score = 65;
      } else if (isin.startsWith(q)) {
        score = 60;
      } else if (name.split(/\s+/).some((w) => w.startsWith(q))) {
        score = 50;
      } else if (sym.includes(q)) {
        score = 40;
      } else if (name.includes(q)) {
        score = 30;
      } else if (isin.includes(q)) {
        score = 20;
      }

      if (score > 0) {
        results.push({ asset, score });
      }
    });

    results.sort((a, b) => {
      if (b.score !== a.score) return b.score - a.score;
      return (a.asset.symbol || a.asset.ticker || '').localeCompare(b.asset.symbol || b.asset.ticker || '');
    });

    return results.slice(0, 8).map((r) => r.asset);
  }

  renderAssetSearchSuggestions(suggestions, query) {
    if (!this.assetSearchDropdown) return;

    if (!suggestions || suggestions.length === 0) {
      this.assetSearchDropdown.innerHTML = `
        <div class="asset-search-empty">
          <div>Aucun actif trouvé dans le Hub pour "<strong>${this.escapeHtml(query)}</strong>"</div>
          <div class="empty-hint">Seuls les actifs présents dans votre Hub d'actifs peuvent être sélectionnés. Importez-le d'abord dans l'onglet « Hub d'actifs ».</div>
        </div>
      `;
      return;
    }

    const currentTickers = new Set(this.state.assetRows.map((r) => r.ticker));

    this.assetSearchDropdown.innerHTML = suggestions.map((item, idx) => {
      const sym = (item.symbol || item.ticker || '').toUpperCase();
      const isAlreadyAdded = currentTickers.has(sym);
      const isinText = item.isin ? `<span class="suggestion-isin-badge">ISIN: ${this.escapeHtml(item.isin)}</span>` : '';
      const metaParts = [];
      if (item.currency) metaParts.push(this.escapeHtml(item.currency));
      if (item.asset_class) metaParts.push(this.escapeHtml(item.asset_class));
      if (item.exchange) metaParts.push(this.escapeHtml(item.exchange));
      const metaText = metaParts.join(' · ');

      return `
        <div class="asset-suggestion-item ${idx === this.selectedSuggestionIndex ? 'is-selected' : ''}" data-symbol="${sym}" data-index="${idx}">
          <div class="suggestion-info">
            <span class="suggestion-symbol-badge">${this.escapeHtml(sym)}</span>
            <div class="suggestion-text">
              <span class="suggestion-name">${this.escapeHtml(item.name || sym)}</span>
              <div class="suggestion-meta">
                ${isinText}
                ${metaText ? `<span>${metaText}</span>` : ''}
              </div>
            </div>
          </div>
          <div class="suggestion-status">
            ${isAlreadyAdded ? '<span class="suggestion-badge-added">✓ Déjà ajouté</span>' : '<span class="suggestion-badge-add">+ Ajouter</span>'}
          </div>
        </div>
      `;
    }).join('');

    // Attach click listeners to suggestions
    const items = this.assetSearchDropdown.querySelectorAll('.asset-suggestion-item');
    items.forEach((itemEl) => {
      itemEl.addEventListener('click', () => {
        const sym = itemEl.dataset.symbol;
        this.selectAssetFromSearch(sym);
      });
    });
  }

  moveSuggestionSelection(direction) {
    const items = this.assetSearchDropdown.querySelectorAll('.asset-suggestion-item');
    if (items.length === 0) return;

    if (this.selectedSuggestionIndex >= 0 && this.selectedSuggestionIndex < items.length) {
      items[this.selectedSuggestionIndex].classList.remove('is-selected');
    }

    this.selectedSuggestionIndex += direction;
    if (this.selectedSuggestionIndex >= items.length) {
      this.selectedSuggestionIndex = 0;
    } else if (this.selectedSuggestionIndex < 0) {
      this.selectedSuggestionIndex = items.length - 1;
    }

    const selectedItem = items[this.selectedSuggestionIndex];
    selectedItem.classList.add('is-selected');
    selectedItem.scrollIntoView({ block: 'nearest' });
  }

  selectAssetFromSearch(symbol) {
    if (!symbol) return;
    const cleanSym = symbol.toUpperCase();
    if (this.state.assetRows.some((a) => a.ticker === cleanSym)) {
      this.showSearchFeedback(`L'actif « ${cleanSym} » est déjà dans votre portefeuille.`);
      this.closeAssetSearchDropdown();
      return;
    }

    this.addAsset(cleanSym);
    this.addTickerInput.value = '';
    if (this.btnClearSearchTicker) this.btnClearSearchTicker.classList.add('hidden');
    this.closeAssetSearchDropdown();
    this.hideSearchFeedback();
  }

  openAssetSearchDropdown() {
    if (this.assetSearchDropdown) {
      this.assetSearchDropdown.classList.remove('hidden');
    }
  }

  closeAssetSearchDropdown() {
    if (this.assetSearchDropdown) {
      this.assetSearchDropdown.classList.add('hidden');
      this.selectedSuggestionIndex = -1;
    }
  }

  showSearchFeedback(msg) {
    if (this.searchFeedbackMsg) {
      this.searchFeedbackMsg.textContent = msg;
      this.searchFeedbackMsg.classList.remove('hidden');
    }
  }

  hideSearchFeedback() {
    if (this.searchFeedbackMsg) {
      this.searchFeedbackMsg.textContent = '';
      this.searchFeedbackMsg.classList.add('hidden');
    }
  }

  escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  bindEvents() {
    this.btnToggleAdvanced.addEventListener('click', () => {
      const isOpen = this.topConfigPanel.classList.toggle('advanced-open');
      this.btnToggleAdvanced.setAttribute('aria-expanded', String(isOpen));
      this.btnToggleAdvanced.textContent = isOpen
        ? 'Masquer les options'
        : 'Options avancées';
    });

    this.constructionModeButtons.forEach((button) => {
      button.addEventListener('click', () => this.setConstructionMode(button.dataset.mode));
    });
    this.returnEstimationSelect.addEventListener('change', () => {
      this.state.returnEstimation = this.returnEstimationSelect.value;
      this.validateAssetRows();
    });

    this.assetTableBody.addEventListener('input', (event) => {
      const input = event.target.closest('input[data-field]');
      if (!input) return;
      const asset = this.state.assetRows.find((row) => row.ticker === input.dataset.ticker);
      if (!asset) return;
      const fallback = input.dataset.field === 'maxWeight' ? 1 : 0;
      const rawValue = input.value === '' ? fallback : Number.parseFloat(input.value) / 100;
      asset[input.dataset.field] = Number.isFinite(rawValue) ? rawValue : fallback;
      this.state.customWeights = null;
      this.validateAssetRows();
    });
    this.assetTableBody.addEventListener('change', () => {
      if (this.state.constructionMode === 'preset') this.setConstructionMode('manual');
    });

    this.assetTableBody.addEventListener('click', (event) => {
      const button = event.target.closest('[data-remove]');
      if (!button) return;
      this.state.assetRows = this.state.assetRows.filter((row) => row.ticker !== button.dataset.remove);
      this.state.customWeights = null;
      this.presetSelect.value = 'custom';
      this.portfolioTitle.textContent = 'Allocation Personnalisée';
      this.setConstructionMode('manual');
    });

    this.btnEqualizeWeights.addEventListener('click', () => {
      const weight = 1 / this.state.assetRows.length;
      this.state.assetRows.forEach((asset) => { asset.targetWeight = weight; });
      this.state.customWeights = null;
      this.setConstructionMode('manual');
    });
    this.btnResetBounds.addEventListener('click', () => {
      this.state.assetRows.forEach((asset) => {
        asset.minWeight = 0;
        asset.maxWeight = 1;
      });
      this.renderTickerTags();
      this.validateAssetRows();
    });
    this.btnClearAssets.addEventListener('click', () => {
      this.state.assetRows = this.state.assetRows.filter((asset) => asset.ticker === 'CASH');
      this.state.customWeights = null;
      this.setConstructionMode('manual');
    });

    // Top Navbar switching
    this.navTabButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        const view = btn.dataset.view;
        this.navTabButtons.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');

        this.viewPanels.forEach((p) => p.classList.remove('active'));
        const target = document.getElementById(`view-${view}`);
        if (target) target.classList.add('active');

        if (view === 'markets') {
          this.fetchMarketIndicators();
        } else if (view === 'macro') {
          this.fetchMacroRegimes();
          this.fetchFearAndGreed(this.fgCurrentPeriod || '1Y');
          this.fetchVixHistory(this.vixCurrentPeriod || '1Y');
          this.fetchYieldCurveHistory(this.ycCurrentPeriod || '1Y');
          this.fetchMonetaryPolicyHistory(this.mpCurrentPeriod || '1Y');
          this.fetchEconomicCalendar();
          this.fetchRegionalEquityMonitor();
          this.fetchCommodityMonitor();
          this.fetchFixedIncomeMonitor();
        } else if (view === 'research') {
          this.loadExperimentsList();
        } else if (view === 'assets') {
          this.loadHubAssets();
        } else if (view === 'live') {
          this.loadManagedFunds();
        }
      });
    });

    const btnRefreshMacro = document.getElementById('btn-refresh-macro-deep');
    if (btnRefreshMacro) {
      btnRefreshMacro.addEventListener('click', () => {
        this.refreshMacroDeepHistory();
      });
    }

    // Fear & Greed Period Tabs
    const fgTabs = document.getElementById('fg-period-tabs');
    if (fgTabs) {
      fgTabs.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          fgTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const p = btn.getAttribute('data-period');
          this.fgCurrentPeriod = p;
          this.fetchFearAndGreed(p);
        });
      });
    }

    // VIX Period Tabs
    const vixTabs = document.getElementById('vix-period-tabs');
    if (vixTabs) {
      vixTabs.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          vixTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const p = btn.getAttribute('data-period');
          this.vixCurrentPeriod = p;
          this.fetchVixHistory(p);
        });
      });
    }

    // Yield Curve Period Tabs
    const ycTabs = document.getElementById('yc-period-tabs');
    if (ycTabs) {
      ycTabs.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          ycTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const p = btn.getAttribute('data-period');
          this.ycCurrentPeriod = p;
          this.fetchYieldCurveHistory(p);
        });
      });
    }

    // Monetary Policy Period Tabs
    const mpTabs = document.getElementById('mp-period-tabs');
    if (mpTabs) {
      mpTabs.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          mpTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const p = btn.getAttribute('data-period');
          this.mpCurrentPeriod = p;
          this.fetchMonetaryPolicyHistory(p);
        });
      });
    }

    // Economic Calendar Controls
    const btnRefreshEconCal = document.getElementById('btn-refresh-econ-cal');
    if (btnRefreshEconCal) {
      btnRefreshEconCal.addEventListener('click', () => {
        this.fetchEconomicCalendar(true);
      });
    }

    const econCatFilters = document.getElementById('econ-cat-filters');
    if (econCatFilters) {
      econCatFilters.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          econCatFilters.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const cat = btn.getAttribute('data-econ-cat') || 'all';
          this.econActiveCategory = cat;
          this.renderEconEventsList();
        });
      });
    }

    // Equity Market Monitor Controls
    const btnRefreshEquity = document.getElementById('btn-refresh-equity-monitor');
    if (btnRefreshEquity) {
      btnRefreshEquity.addEventListener('click', () => {
        this.fetchRegionalEquityMonitor(true);
      });
    }

    const equityViewTabs = document.getElementById('equity-monitor-view-tabs');
    if (equityViewTabs) {
      equityViewTabs.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          equityViewTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const viewMode = btn.getAttribute('data-equity-view') || 'cards';
          document.querySelectorAll('.equity-sub-view').forEach((v) => v.classList.add('hidden'));
          const targetSubView = document.getElementById(`equity-view-${viewMode}`);
          if (targetSubView) targetSubView.classList.remove('hidden');
        });
      });
    }

    // Commodity Market Monitor Controls
    const btnRefreshCommodity = document.getElementById('btn-refresh-commodity-monitor');
    if (btnRefreshCommodity) {
      btnRefreshCommodity.addEventListener('click', () => {
        this.fetchCommodityMonitor(true);
      });
    }

    const commodityViewTabs = document.getElementById('commodity-monitor-view-tabs');
    if (commodityViewTabs) {
      commodityViewTabs.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          commodityViewTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const viewMode = btn.getAttribute('data-commodity-view') || 'cards';
          document.querySelectorAll('.commodity-sub-view').forEach((v) => v.classList.add('hidden'));
          const targetSubView = document.getElementById(`commodity-view-${viewMode}`);
          if (targetSubView) targetSubView.classList.remove('hidden');
        });
      });
    }

    // Fixed Income & Credit Market Monitor Controls
    const btnRefreshFI = document.getElementById('btn-refresh-fi-monitor');
    if (btnRefreshFI) {
      btnRefreshFI.addEventListener('click', () => {
        this.fetchFixedIncomeMonitor(true);
      });
    }

    const fiViewTabs = document.getElementById('fi-monitor-view-tabs');
    if (fiViewTabs) {
      fiViewTabs.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          fiViewTabs.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
          btn.classList.add('active');
          const viewMode = btn.getAttribute('data-fi-view') || 'cards';
          document.querySelectorAll('.fi-sub-view').forEach((v) => v.classList.add('hidden'));
          const targetSubView = document.getElementById(`fi-view-${viewMode}`);
          if (targetSubView) targetSubView.classList.remove('hidden');
        });
      });
    }

    // Hub d'Actifs Events
    if (this.hubSearchInput) {
      this.hubSearchInput.addEventListener('input', (e) => {
        this.filterHubAssets(e.target.value);
      });
    }
    if (this.hubClearSearchBtn) {
      this.hubClearSearchBtn.addEventListener('click', () => {
        if (this.hubSearchInput) this.hubSearchInput.value = '';
        this.filterHubAssets('');
      });
    }
    if (this.btnRefreshHub) {
      this.btnRefreshHub.addEventListener('click', () => {
        this.refreshHubAssets();
      });
    }
    if (this.btnOpenAddAssetModal) {
      this.btnOpenAddAssetModal.addEventListener('click', () => {
        this.openAddAssetModal();
      });
    }
    if (this.btnCloseAddAssetModal) {
      this.btnCloseAddAssetModal.addEventListener('click', () => {
        this.closeAddAssetModal();
      });
    }
    if (this.btnCancelAddAsset) {
      this.btnCancelAddAsset.addEventListener('click', () => {
        this.closeAddAssetModal();
      });
    }
    if (this.formAddAsset) {
      this.formAddAsset.addEventListener('submit', (e) => {
        e.preventDefault();
        this.submitAddAsset();
      });
    }
    if (this.inputAssetIdentifier) {
      this.inputAssetIdentifier.addEventListener('input', () => {
        if (this.assetLookupTimeout) clearTimeout(this.assetLookupTimeout);
        const query = this.inputAssetIdentifier.value.trim();
        this.assetLookupTimeout = setTimeout(() => {
          this.lookupAssetMetadata(query);
        }, 300);
      });
    }
    if (this.btnApplySuggestion) {
      this.btnApplySuggestion.addEventListener('click', () => {
        const sym = this.btnApplySuggestion.dataset.symbol;
        if (sym && this.inputAssetIdentifier) {
          this.inputAssetIdentifier.value = sym;
          this.lookupAssetMetadata(sym);
        }
      });
    }

    // Hub Multi-Asset Selection & Compare Listeners
    if (this.hubSelectAllCheckbox) {
      this.hubSelectAllCheckbox.addEventListener('change', (e) => {
        this.toggleHubSelectAll(e.target.checked);
      });
    }

    if (this.btnCompareHubAssets) {
      this.btnCompareHubAssets.addEventListener('click', () => {
        this.openCompareAssetsModal();
      });
    }

    if (this.btnCloseCompareModal) {
      this.btnCloseCompareModal.addEventListener('click', () => {
        this.closeCompareAssetsModal();
      });
    }

    if (this.comparePeriodPills) {
      this.comparePeriodPills.addEventListener('click', (e) => {
        const btn = e.target.closest('.compare-pill');
        if (!btn || !btn.dataset.period) return;
        const newPeriod = btn.dataset.period;
        if (newPeriod === this.compareActivePeriod) return;

        this.compareActivePeriod = newPeriod;
        this.comparePeriodPills.querySelectorAll('.compare-pill').forEach((p) => p.classList.remove('active'));
        btn.classList.add('active');

        this.loadAssetComparison();
      });
    }

    // Macro Chart series toggles
    Object.values(this.macroToggles).forEach((chk) => {
      if (chk) {
        chk.addEventListener('change', () => {
          if (this.macroData && this.macroData.indicators) {
            this.renderMacroChart(this.macroData.indicators);
          }
        });
      }
    });

    // Macro Catalog Family Filter Buttons
    if (this.macroFamilyFilters) {
      this.macroFamilyFilters.addEventListener('click', (e) => {
        const btn = e.target.closest('button[data-family]');
        if (!btn) return;
        this.activeMacroFamily = btn.dataset.family;
        this.macroFamilyFilters.querySelectorAll('button').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        this.filterMacroIndicatorsTable();
      });
    }

    // Preset selector
    this.presetSelect.addEventListener('change', (e) => {
      const val = e.target.value;
      if (this.presets[val]) {
        const p = this.presets[val];
        this.setAssetRows(p.tickers, p.customWeights);
        this.state.strategy = p.strategy;
        this.strategySelect.value = p.strategy;
        this.portfolioTitle.textContent = p.name;
        this.setConstructionMode('preset');
      }
    });

    // Add asset from database catalogue
    const handleAddCatalogAsset = () => {
      const ticker = this.catalogAssetSelect.value;
      if (ticker) {
        this.addAsset(ticker);
        this.catalogAssetSelect.value = '';
      }
    };
    if (this.btnAddCatalogAsset) {
      this.btnAddCatalogAsset.addEventListener('click', handleAddCatalogAsset);
    }
    if (this.catalogAssetSelect) {
      this.catalogAssetSelect.addEventListener('change', () => handleAddCatalogAsset());
    }

    // Add ticker via hub search / button
    const handleAddCustomTicker = () => {
      if (
        this.selectedSuggestionIndex >= 0 &&
        this.currentSuggestions &&
        this.currentSuggestions[this.selectedSuggestionIndex]
      ) {
        const item = this.currentSuggestions[this.selectedSuggestionIndex];
        this.selectAssetFromSearch(item.symbol || item.ticker);
        return;
      }

      const raw = this.addTickerInput.value.trim();
      if (!raw) return;

      const q = raw.toLowerCase();
      const exactMatch = this.hubAssets.find((a) =>
        (a.symbol && a.symbol.toLowerCase() === q) ||
        (a.isin && a.isin.toLowerCase() === q) ||
        (a.name && a.name.toLowerCase() === q)
      ) || (q === 'cash' || q === 'liquidités' || q === 'liquidites' ? { symbol: 'CASH', name: 'Liquidités USD' } : null);

      if (exactMatch) {
        this.selectAssetFromSearch(exactMatch.symbol || exactMatch.ticker);
        return;
      }

      const suggestions = this.getHubAssetSuggestions(raw);
      if (suggestions.length > 0) {
        this.selectAssetFromSearch(suggestions[0].symbol || suggestions[0].ticker);
      } else {
        this.showSearchFeedback(`L'actif « ${raw} » n'est pas dans votre Hub d'actifs. Veuillez d'abord l'importer depuis l'onglet « Hub d'actifs ».`);
      }
    };
    if (this.btnAddTicker) {
      this.btnAddTicker.addEventListener('click', handleAddCustomTicker);
    }
    if (this.addTickerInput) {
      this.addTickerInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          handleAddCustomTicker();
        }
      });
    }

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
      });
    });

    // Strategy select
    this.strategySelect.addEventListener('change', (e) => {
      this.state.strategy = e.target.value;
      this.validateAssetRows();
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

    // Scale toggle (Linear vs Log)
    this.scaleBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        this.scaleBtns.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        this.state.chartScale = btn.dataset.scale;
        this.renderMainChart();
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
    this.btnExportMarkdown.addEventListener('click', () => this.downloadTearsheet('markdown'));
    this.btnExportJson.addEventListener('click', () => this.downloadTearsheet('json'));

    // Simulation horizon toggle
    this.horizonBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        this.horizonBtns.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        this.state.simulationHorizon = parseInt(btn.dataset.years, 10);
        this.fetchValidationSimulation();
      });
    });

    // Research Studio Tournament & Explorer events
    if (this.btnRunTournament) {
      this.btnRunTournament.addEventListener('click', () => this.runResearchTournament());
    }
    if (this.btnRevealHoldout) {
      this.btnRevealHoldout.addEventListener('click', () => this.revealQuarantinedHoldout());
    }
    if (this.btnRefreshExperiments) {
      this.btnRefreshExperiments.addEventListener('click', () => this.loadExperimentsList());
    }
    if (this.researchExperimentSelect) {
      this.researchExperimentSelect.addEventListener('change', (e) => {
        const expId = e.target.value;
        if (expId) this.loadExperimentById(expId);
      });
    }
    if (this.btnToggleNewTournament) {
      this.btnToggleNewTournament.addEventListener('click', () => {
        if (this.researchConfigPanel) {
          this.researchConfigPanel.classList.toggle('hidden');
          const isHidden = this.researchConfigPanel.classList.contains('hidden');
          this.btnToggleNewTournament.innerHTML = isHidden ? '<span>+ Nouveau Tournoi</span>' : '<span>✕ Masquer Paramètres</span>';
        }
      });
    }

    // Candidate Detail Modal events
    if (this.btnCloseCandidateModal) {
      this.btnCloseCandidateModal.addEventListener('click', () => {
        if (this.modalCandidateDetail) this.modalCandidateDetail.classList.add('hidden');
      });
    }
    if (this.modalCandidateDetail) {
      this.modalCandidateDetail.addEventListener('click', (e) => {
        if (e.target === this.modalCandidateDetail) {
          this.modalCandidateDetail.classList.add('hidden');
        }
      });
    }
    if (this.btnConfirmPromoteCandidate) {
      this.btnConfirmPromoteCandidate.addEventListener('click', () => this.promoteSelectedCandidate());
    }

    // Rebalance Audit Modal events
    if (this.btnViewRebalances) {
      this.btnViewRebalances.addEventListener('click', () => {
        this.openRebalanceModal(this.state.currentResult ? this.state.currentResult.rebalance_stats : null);
      });
    }
    if (this.btnCloseRebalModal && this.modalRebalanceAudit) {
      this.btnCloseRebalModal.addEventListener('click', () => {
        this.modalRebalanceAudit.classList.add('hidden');
      });
      this.modalRebalanceAudit.addEventListener('click', (e) => {
        if (e.target === this.modalRebalanceAudit) {
          this.modalRebalanceAudit.classList.add('hidden');
        }
      });
    }

    // Chart hover
    this.svgChart.addEventListener('mousemove', (e) => this.handleChartHover(e));
    this.svgChart.addEventListener('mouseleave', () => this.chartTooltip.classList.add('hidden'));
  }

  updateBenchmarkOptions() {
    if (!this.benchmarkSelect) return;
    const current = this.state.benchmark;
    const factset = ['LQQ-FR', 'DBPG-DE', 'MS139003'];
    const risky = this.state.assetRows.map(a => a.ticker).filter(t => t !== 'CASH');
    const isFactset = risky.length > 0 && risky.every(t => factset.includes(t));
    const allowed = risky.includes('MS139003') ? ['MS139003'] : ['LQQ-FR', 'DBPG-DE'];
    const benchmarkAssets = this.assetCatalog.filter((asset) => asset.ticker !== 'CASH' && (isFactset ? allowed.includes(asset.ticker) : !factset.includes(asset.ticker)));
    this.benchmarkSelect.innerHTML = '';

    benchmarkAssets.forEach((asset) => {
      const opt = document.createElement('option');
      opt.value = asset.ticker;
      opt.textContent = `${asset.name} (${asset.ticker})`;
      this.benchmarkSelect.appendChild(opt);
    });

    if (benchmarkAssets.some((asset) => asset.ticker === current)) {
      this.benchmarkSelect.value = current;
      this.state.benchmark = current;
    } else if (benchmarkAssets.some((asset) => asset.ticker === 'SPY')) {
      this.benchmarkSelect.value = 'SPY';
      this.state.benchmark = 'SPY';
    } else if (benchmarkAssets.length > 0) {
      this.benchmarkSelect.value = benchmarkAssets[0].ticker;
      this.state.benchmark = benchmarkAssets[0].ticker;
    }
  }

  setConstructionMode(mode) {
    if (mode === 'preset' && this.presets[this.presetSelect.value]) {
      const preset = this.presets[this.presetSelect.value];
      this.setAssetRows(preset.tickers, preset.customWeights);
      this.state.strategy = preset.strategy;
      this.strategySelect.value = preset.strategy;
      this.portfolioTitle.textContent = preset.name;
    }
    this.state.constructionMode = mode;
    this.constructionModeButtons.forEach((button) => {
      button.classList.toggle('active', button.dataset.mode === mode);
    });
    this.presetControlGroup.classList.toggle('hidden', mode !== 'preset');
    this.strategyControlGroup.classList.toggle('hidden', mode !== 'optimization');
    this.returnEstimationGroup.classList.toggle('hidden', mode !== 'optimization');
    this.btnRunAnalysis.querySelector('span').textContent = mode === 'optimization'
      ? 'Optimiser et analyser'
      : 'Analyser le portefeuille';
    if (mode === 'manual' && this.state.assetRows.some((asset) => asset.targetWeight === null)) {
      const weight = 1 / this.state.assetRows.length;
      this.state.assetRows.forEach((asset) => { asset.targetWeight = weight; });
    }
    if (mode === 'optimization') this.state.customWeights = null;
    this.renderTickerTags();
    this.validateAssetRows();
  }

  addAsset(ticker) {
    if (ticker === 'CASH' || this.state.assetRows.some((asset) => asset.ticker === ticker)) return;
    const cashIndex = this.state.assetRows.findIndex((asset) => asset.ticker === 'CASH');
    const asset = { ticker, targetWeight: 0, minWeight: 0, maxWeight: 1 };
    this.state.assetRows.splice(cashIndex < 0 ? this.state.assetRows.length : cashIndex, 0, asset);
    this.state.customWeights = null;
    this.presetSelect.value = 'custom';
    this.portfolioTitle.textContent = 'Allocation Personnalisée';
    if (this.state.constructionMode === 'preset') {
      this.setConstructionMode('manual');
    } else {
      this.renderTickerTags();
      this.validateAssetRows();
    }
  }

  validateAssetRows() {
    const errors = [];
    const manualWeights = this.state.constructionMode !== 'optimization';
    const riskyAssets = this.state.assetRows.filter((asset) => asset.ticker !== 'CASH');
    const minTotal = this.state.assetRows.reduce((sum, asset) => sum + asset.minWeight, 0);
    const maxTotal = this.state.assetRows.reduce((sum, asset) => sum + asset.maxWeight, 0);
    const targetTotal = this.state.assetRows.reduce((sum, asset) => sum + (asset.targetWeight || 0), 0);

    if (riskyAssets.length < 2 && !(riskyAssets.length === 1 && ['MS139003', 'LQQ-FR', 'DBPG-DE'].includes(riskyAssets[0].ticker))) errors.push('Ajoutez au moins deux actifs risqués.');
    const factsetSymbols = ['LQQ-FR', 'DBPG-DE', 'MS139003'];
    const factsetRows = riskyAssets.filter(a => factsetSymbols.includes(a.ticker));
    if (factsetRows.length && factsetRows.length !== riskyAssets.length) errors.push('Séparez les données FactSet et Yahoo : leurs devises doivent être vérifiées.');
    if (factsetRows.some(a => a.ticker === 'MS139003') && factsetRows.length > 1) errors.push('Le World x2 est en USD ; les ETF FactSet sont en EUR.');
    this.state.assetRows.forEach((asset) => {
      const invalidBounds = asset.minWeight < 0 || asset.maxWeight > 1 || asset.minWeight > asset.maxWeight;
      const invalidTarget = manualWeights && (
        asset.targetWeight === null
        || asset.targetWeight < asset.minWeight
        || asset.targetWeight > asset.maxWeight
      );
      const row = this.assetTableBody.querySelector(`[data-asset-row="${asset.ticker}"]`);
      row?.classList.toggle('asset-row-error', invalidBounds || invalidTarget);
      if (invalidBounds) errors.push(`${asset.ticker} : minimum et maximum incohérents.`);
      if (invalidTarget) errors.push(`${asset.ticker} : poids cible hors limites.`);
    });
    if (minTotal > 1 + 1e-9) errors.push('La somme des minima dépasse 100 %.');
    if (maxTotal < 1 - 1e-9) errors.push('La capacité maximale est inférieure à 100 %.');
    if (manualWeights && Math.abs(targetTotal - 1) > 1e-6) {
      errors.push('La somme des poids cibles doit être égale à 100 %.');
    }
    const cash = this.state.assetRows.find((asset) => asset.ticker === 'CASH');
    const fixedCashStrategies = ['equal_risk_contribution', 'hierarchical_risk_parity', 'maximum_diversification'];
    if (
      this.state.constructionMode === 'optimization'
      && fixedCashStrategies.includes(this.state.strategy)
      && cash
      && Math.abs(cash.minWeight - cash.maxWeight) > 1e-9
    ) {
      errors.push('Avec cet optimiseur, le poids Cash doit être fixé (minimum = maximum).');
    }
    if (
      this.state.constructionMode === 'optimization'
      && this.state.returnEstimation === 'black_litterman'
      && !['maximum_sharpe', 'mean_variance'].includes(this.state.strategy)
    ) {
      errors.push('Black-Litterman requiert Maximum Sharpe ou Mean-Variance.');
    }

    this.assetTotals.innerHTML = `
      <span>Poids : ${(targetTotal * 100).toFixed(1)} %</span>
      <span>Minima : ${(minTotal * 100).toFixed(1)} %</span>
      <span>Capacité : ${(maxTotal * 100).toFixed(1)} %</span>`;
    this.assetValidationSummary.textContent = errors[0] || 'Contraintes cohérentes · portefeuille investi à 100 %';
    this.assetValidationSummary.classList.toggle('valid', errors.length === 0);
    return errors;
  }

  assetPayload(includeTargets = false) {
    return this.state.assetRows.map((asset) => {
      const row = {
        ticker: asset.ticker,
        min_weight: asset.minWeight,
        max_weight: asset.maxWeight,
      };
      if (includeTargets) row.target_weight = asset.targetWeight;
      return row;
    });
  }

  setAssetRows(tickers, targetWeights = null) {
    const riskyTickers = tickers.filter((ticker) => ticker !== 'CASH');
    this.state.assetRows = riskyTickers.map((ticker) => ({
      ticker,
      targetWeight: targetWeights ? targetWeights[ticker] : null,
      minWeight: 0,
      maxWeight: 1,
    }));
    this.state.assetRows.push({
      ticker: 'CASH',
      targetWeight: targetWeights ? (targetWeights.CASH || 0) : null,
      minWeight: 0,
      maxWeight: 1,
    });
    this.state.customWeights = targetWeights
      ? { ...targetWeights, CASH: 0 }
      : null;
  }

  renderTickerTags() {
    const isOptimization = this.state.constructionMode === 'optimization';
    this.state.tickers = this.state.assetRows.map((asset) => asset.ticker);
    if (this.configUniverseSummary) {
      const riskyCount = this.state.tickers.filter((ticker) => ticker !== 'CASH').length;
      this.configUniverseSummary.textContent = `${riskyCount} actifs + Cash`;
    }
    this.assetTableBody.innerHTML = this.state.assetRows.map((asset) => {
      const isCash = asset.ticker === 'CASH';
      const targetValue = asset.targetWeight === null ? '' : asset.targetWeight * 100;
      const weightCell = isOptimization
        ? '<span class="cash-lock">Calculé par le moteur</span>'
        : `<label class="weight-input-wrap"><input type="number" data-field="targetWeight" data-ticker="${asset.ticker}" value="${targetValue}" min="0" max="100" step="0.1" aria-label="Poids cible ${asset.ticker}"><span>%</span></label>`;
      const boundInput = (field, value, placeholder) => `
        <label class="weight-input-wrap">
          <input type="number" data-field="${field}" data-ticker="${asset.ticker}" value="${value}" min="0" max="100" step="0.1" placeholder="${placeholder}" aria-label="${field === 'minWeight' ? 'Poids minimum' : 'Poids maximum'} ${asset.ticker}">
          <span>%</span>
        </label>`;
      return `
        <tr class="${isCash ? 'cash-row' : ''}" data-asset-row="${asset.ticker}">
          <td><div class="asset-identity"><span class="asset-symbol">${asset.ticker}</span><span class="asset-name">${this.getAssetName(asset.ticker)}</span></div></td>
          <td><span class="asset-data-status ${isCash ? 'synthetic' : ''}">${isCash ? 'Cash synthétique' : (['LQQ-FR', 'DBPG-DE', 'MS139003'].includes(asset.ticker) ? 'FactSet · proxy' : 'Yahoo · ajusté')}</span></td>
          <td class="text-right">${weightCell}</td>
          <td class="text-right">${boundInput('minWeight', asset.minWeight === 0 ? '' : asset.minWeight * 100, 'Auto')}</td>
          <td class="text-right">${boundInput('maxWeight', asset.maxWeight === 1 ? '' : asset.maxWeight * 100, 'Auto')}</td>
          <td class="text-right">${isCash ? '<span class="cash-lock">Épinglé</span>' : `<button type="button" class="asset-action-btn" data-remove="${asset.ticker}">Retirer</button>`}</td>
        </tr>`;
    }).join('');

    this.updateBenchmarkOptions();
  }

  async runAnalysis() {
    if (this.state.isLoading) return;
    const validationErrors = this.validateAssetRows();
    if (validationErrors.length > 0) {
      this.analysisError.textContent = `Configuration invalide : ${validationErrors[0]}`;
      this.analysisError.classList.remove('hidden');
      this.dashboardContent.dataset.analysisState = 'error';
      return;
    }
    this.state.isLoading = true;
    this.btnRunAnalysis.disabled = true;
    this.btnRunAnalysis.setAttribute('aria-busy', 'true');
    this.btnRunAnalysis.querySelector('span').textContent = 'Analyse en cours…';
    this.loadingOverlay.classList.remove('hidden');
    this.analysisError.classList.add('hidden');
    this.dashboardContent.dataset.analysisState = 'loading';

    this.state.startDate = this.startDateInput.value;
    this.state.endDate = this.endDateInput.value;
    this.state.evaluationMode = this.evaluationModeSelect.value;
    this.state.trainEndDate = this.trainEndDateInput.value;
    this.state.strategy = this.strategySelect.value;
    this.state.benchmark = this.benchmarkSelect.value || (this.state.tickers.includes('SPY') ? 'SPY' : this.state.tickers[0]);
    this.state.rebalance = this.rebalanceSelect.value;
    const readNumber = (input, fallback) => {
      if (!input) return fallback;
      const value = Number.parseFloat(input.value);
      return Number.isFinite(value) ? value : fallback;
    };

    let buyCostBps = null;
    let sellCostBps = null;
    let fixedBuyCost = 0.0;
    let fixedSellCost = 0.0;

    const buyVal = readNumber(this.buyFeeInput, 0.05);
    const buyUnit = this.buyFeeUnit ? this.buyFeeUnit.value : 'pct';
    if (buyUnit === 'pct') {
      buyCostBps = buyVal * 100.0;
      fixedBuyCost = 0.0;
    } else {
      buyCostBps = 0.0;
      fixedBuyCost = buyVal;
    }

    const sellVal = readNumber(this.sellFeeInput, 0.05);
    const sellUnit = this.sellFeeUnit ? this.sellFeeUnit.value : 'pct';
    if (sellUnit === 'pct') {
      sellCostBps = sellVal * 100.0;
      fixedSellCost = 0.0;
    } else {
      sellCostBps = 0.0;
      fixedSellCost = sellVal;
    }

    this.state.costsBps = buyCostBps !== null ? buyCostBps : readNumber(this.costsInput, 5.0);
    this.state.slippageBps = readNumber(this.slippageInput, 2.0);
    this.state.riskFreeRate = readNumber(this.riskFreeInput, 0.0) / 100.0;
    this.state.returnEstimation = this.returnEstimationSelect.value;
    this.state.capital = readNumber(this.capitalInput, 10000.0);

    const payload = {
      assets: this.assetPayload(this.state.constructionMode !== 'optimization'),
      strategy: this.state.strategy,
      evaluation_mode: this.state.evaluationMode,
      benchmark: this.state.benchmark,
      start_date: this.state.startDate,
      end_date: this.state.endDate,
      initial_capital: this.state.capital,
      rebalance_frequency: this.state.rebalance,
      transaction_cost_bps: this.state.costsBps,
      buy_cost_bps: buyCostBps,
      sell_cost_bps: sellCostBps,
      fixed_buy_cost: fixedBuyCost,
      fixed_sell_cost: fixedSellCost,
      slippage_bps: this.state.slippageBps,
      risk_free_rate: this.state.riskFreeRate,
      return_estimation: this.state.constructionMode === 'optimization'
        ? this.state.returnEstimation
        : 'historical',
    };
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
      this.dashboardContent.dataset.analysisState = 'content';
      this.topConfigPanel.classList.remove('advanced-open');
      this.btnToggleAdvanced.setAttribute('aria-expanded', 'false');
      this.btnToggleAdvanced.textContent = 'Options avancées';

      void this.fetchOptimizationLab();
      void this.fetchValidationSimulation();
    } catch (err) {
      console.error(err);
      this.analysisError.textContent = `Analyse impossible : ${err.message}`;
      this.analysisError.classList.remove('hidden');
      this.dashboardContent.dataset.analysisState = 'error';
    } finally {
      this.state.isLoading = false;
      this.btnRunAnalysis.disabled = false;
      this.btnRunAnalysis.removeAttribute('aria-busy');
      this.btnRunAnalysis.querySelector('span').textContent = this.state.constructionMode === 'optimization'
        ? 'Optimiser et analyser'
        : 'Analyser le portefeuille';
      this.loadingOverlay.classList.add('hidden');
    }
  }

  async fetchOptimizationLab() {
    try {
      const response = await fetch('/api/optimization-lab', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          assets: this.assetPayload(false),
          start_date: this.state.startDate,
          end_date: this.state.endDate,
          risk_free_rate: this.state.riskFreeRate,
          return_estimation: this.state.returnEstimation,
          num_frontier_points: 35,
        }),
      });
      if (!response.ok) return;
      const data = await response.json();
      this.state.labData = data;
      this.renderOptimizationLab(data);
    } catch (error) {
      console.warn('Optimization lab calculation failed:', error);
    }
  }

  renderResults(data) {
    const kpi = data.kpis;
    const bKpi = data.benchmark_kpis;
    const bComp = data.benchmark_comparison;

    // Badges & Labels
    this.badgeStrategy.textContent = data.strategy_label;
    this.badgePeriod.textContent = `${this.state.startDate} ➔ ${this.state.endDate}`;
    this.badgeEvaluation.textContent = data.evaluation_mode === 'out_of_sample'
      ? `OOS dès le ${data.evaluation_start_date} · train fini le ${data.train_end_date}`
      : 'Exploration In-Sample';
    this.badgeMethodology.textContent = data.evaluation_mode === 'out_of_sample'
      ? 'OOS · poids estimés avant évaluation'
      : 'IN-SAMPLE · pas un backtest OOS';
    const estimation = data.assumptions.return_estimation === 'black_litterman'
      ? `Rendements Black-Litterman : prior d’équilibre équipondéré, aversion ${data.assumptions.black_litterman_risk_aversion}, τ ${data.assumptions.black_litterman_tau}, ${data.assumptions.black_litterman_view_count} vue(s).`
      : 'Rendements espérés historiques annualisés.';
    const assumptions = data.assumptions;
    const buyCost = assumptions.buy_cost_bps ?? assumptions.transaction_cost_bps;
    const sellCost = assumptions.sell_cost_bps ?? assumptions.transaction_cost_bps;
    const tradingCosts = `achat ${buyCost} bps + ${assumptions.fixed_buy_cost} ${data.base_currency} par ordre, vente ${sellCost} bps + ${assumptions.fixed_sell_cost} ${data.base_currency} par ordre`;
    this.analysisProvenance.textContent = ` Données ${data.data_start_date}–${data.data_end_date} : ${data.data_source}. ${data.data_source.startsWith('FactSet') ? 'Historique FactSet figé ; conventions et calendrier à vérifier.' : 'Historique non figé : point-in-time et reproductibilité non garantis.'} Exécution : ${data.execution_price_convention}. Rendement : ${data.total_return_convention}. Frais : ${tradingCosts} ; slippage ${assumptions.slippage_bps} bps. ${assumptions.periods_per_year} séances/an. Cash rémunéré à ${(assumptions.risk_free_rate * 100).toFixed(2)} %, sans volatilité ni coût d’exécution. ${estimation}`;
    this.badgeObs.textContent = `${kpi.total_observations} séances (${kpi.calendar_years.toFixed(1)} ans)`;
    
    this.benchLabelBinds.forEach((el) => {
      el.textContent = this.state.benchmark;
    });

    const fmtPct = (value) => `${(value * 100).toFixed(2)}%`;
    const cagrDelta = bKpi ? kpi.cagr - bKpi.cagr : null;
    const mainDrawdown = data.drawdown_episodes?.[0];
    this.decisionCagr.textContent = fmtPct(kpi.cagr);
    this.decisionCagrContext.textContent = cagrDelta === null
      ? 'Benchmark indisponible'
      : `${cagrDelta >= 0 ? '+' : ''}${fmtPct(cagrDelta)} vs ${this.state.benchmark}`;
    this.decisionVol.textContent = fmtPct(kpi.annual_volatility);
    this.decisionVolContext.textContent = bKpi
      ? `${fmtPct(kpi.annual_volatility - bKpi.annual_volatility)} vs benchmark`
      : 'Annualisée';
    this.decisionSharpe.textContent = kpi.sharpe_ratio.toFixed(2);
    this.decisionSortino.textContent = `Sortino ${kpi.sortino_ratio.toFixed(2)}`;
    this.decisionDrawdown.textContent = fmtPct(kpi.max_drawdown);
    this.decisionRecovery.textContent = mainDrawdown?.recovery_days === null
      ? 'Non récupéré sur la période'
      : `Récupération ${mainDrawdown?.recovery_days ?? '—'} jours`;
    this.decisionCvar.textContent = fmtPct(kpi.cvar_95_daily);
    this.decisionTurnover.textContent = fmtPct(data.trading_summary.annualized_turnover);
    this.decisionCosts.textContent = `Frais cumulés ${data.trading_summary.total_transaction_cost.toFixed(2)} ${data.base_currency}`;

    const reb = data.rebalance_stats;
    if (this.decisionRebalances) {
      if (!reb || reb.is_buy_and_hold) {
        this.decisionRebalances.textContent = '0 (Buy & Hold)';
      } else {
        this.decisionRebalances.textContent = `${reb.total_rebalances} (${reb.rebalances_per_year}/an)`;
      }
    }

    // 2. Overview Top 5 KPIs Table
    this.renderOverviewKpiTable(kpi, bKpi, data.assumptions);

    // 3. Charts
    this.renderMainChart();
    this.renderDrawdownChart();

    // 4. Allocation (Camemberts Capital/Risque & Detailed Table)
    this.renderAllocationDonuts(data.assets_breakdown);
    this.renderAllocationTable(data.assets_breakdown);
    this.renderOverviewAllocation(data.assets_breakdown);
    this.renderPortfolioCorrelation(data.correlation_analytics);

    // 5. Performance (Heatmap & Metrics)
    this.renderAnnualReturnsTable(data.annual_returns);
    this.renderMonthlyMatrix(data.monthly_returns);
    this.renderComprehensiveTable(kpi, bKpi, bComp, data.assumptions);
    this.renderTailRisk(kpi);

    // 6. Risk Tab
    this.renderRiskTab(kpi, bKpi, bComp, data.drawdown_episodes, data.monitoring_alerts);

    // 7. Deep Dive (Stress & Factors)
    this.renderStressScenarios(data.stress_scenarios);
    this.renderFactorDecomposition(data.factor_decomposition);

    // 8. Macro Regime Attribution (Point-in-Time)
    this.renderMacroRegimeAttribution(data.macro_attribution);

    // 9. Macro Portfolio Sensitivities
    this.updateMacroPortfolioSensitivities();
  }

  openRebalanceModal(reb) {
    if (!this.modalRebalanceAudit) return;
    if (!reb) {
      if (this.rebalModalSummary) {
        this.rebalModalSummary.innerHTML = '<p style="color:var(--text-muted); font-size:13px; grid-column:1/-1;">Aucune donnée de rééquilibrage disponible pour cette analyse.</p>';
      }
      if (this.rebalEventsTbody) {
        this.rebalEventsTbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:1.5rem;">Aucun arbitrage enregistré</td></tr>';
      }
      this.modalRebalanceAudit.classList.remove('hidden');
      return;
    }

    if (this.rebalModalSummary) {
      if (reb.is_buy_and_hold) {
        this.rebalModalSummary.innerHTML = `
          <div class="rebal-badge-buyhold">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"></polyline></svg>
            <span>Stratégie Buy & Hold Active : Achats/ventes et arbitrages désactivés après l'allocation initiale.</span>
          </div>
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Rééquilibrages</span>
            <span class="rebal-stat-value">0</span>
          </div>
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Ordres Initiaux</span>
            <span class="rebal-stat-value">${reb.buy_trades} achats</span>
          </div>
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Frais de Constitution</span>
            <span class="rebal-stat-value">${reb.total_transaction_cost.toFixed(2)} ${this.state.currentResult?.base_currency || "USD"}</span>
          </div>
        `;
      } else {
        this.rebalModalSummary.innerHTML = `
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Rééquilibrages</span>
            <span class="rebal-stat-value">${reb.total_rebalances}</span>
          </div>
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Fréquence annuelle</span>
            <span class="rebal-stat-value">${reb.rebalances_per_year} / an</span>
          </div>
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Total Ordres</span>
            <span class="rebal-stat-value">${reb.total_trades} (<span style="color:#10b981;">+${reb.buy_trades}</span> / <span style="color:#f43f5e;">-${reb.sell_trades}</span>)</span>
          </div>
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Moyenne Ordres / Arbitrage</span>
            <span class="rebal-stat-value">${reb.avg_trades_per_rebalance}</span>
          </div>
          <div class="rebal-stat-item">
            <span class="rebal-stat-label">Frais de négociation</span>
            <span class="rebal-stat-value">${reb.total_transaction_cost.toFixed(2)} ${this.state.currentResult?.base_currency || "USD"}</span>
          </div>
        `;
      }
    }

    if (this.rebalEventsTbody) {
      if (!reb.events || reb.events.length === 0) {
        this.rebalEventsTbody.innerHTML = '<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:1.5rem;">Aucun événement d\'arbitrage</td></tr>';
      } else {
        this.rebalEventsTbody.innerHTML = reb.events.map((ev, i) => {
          const typeBadge = ev.event_type === 'initial_allocation'
            ? '<span class="tag-badge insample-tag" style="font-size:10px;">Constitution Initiale</span>'
            : `<span class="tag-badge strategy-tag" style="font-size:10px;">Rééquilibrage #${i}</span>`;
          const symbols = (ev.traded_symbols && ev.traded_symbols.length > 0)
            ? ev.traded_symbols.map(s => `<span class="tag-badge period-tag" style="font-size:10px; margin-right:3px;">${s}</span>`).join('')
            : '—';
          return `
            <tr>
              <td style="font-family:var(--font-mono, monospace); font-weight:600;">${ev.date}</td>
              <td>${typeBadge}</td>
              <td style="text-align:right;"><span class="rebal-badge-pill sell">-${ev.sell_trades}</span></td>
              <td style="text-align:right;"><span class="rebal-badge-pill buy">+${ev.buy_trades}</span></td>
              <td style="text-align:right; font-weight:700;">${ev.total_trades}</td>
              <td style="text-align:right; font-family:var(--font-mono, monospace);">${ev.total_cost.toFixed(2)} ${this.state.currentResult?.base_currency || "USD"}</td>
              <td>${symbols}</td>
            </tr>
          `;
        }).join('');
      }
    }

    this.modalRebalanceAudit.classList.remove('hidden');
  }

  renderOverviewKpiTable(kpi, bKpi, assumptions) {
    this.overviewKpiTbody.innerHTML = '';
    const fmtPct = (v) => (v !== undefined && v !== null ? `${(v * 100).toFixed(2)}%` : '--');
    const fmtDec = (v) => (v !== undefined && v !== null ? v.toFixed(2) : '--');
    
    const rows = [
      {
        name: 'CAGR (Rendement Géométrique Annuel)',
        desc: 'Taux de croissance annuel composé',
        p: fmtPct(kpi.cagr),
        b: bKpi ? fmtPct(bKpi.cagr) : '--',
        diff: bKpi ? `<strong style="color: ${kpi.cagr >= bKpi.cagr ? '#059669' : '#DC2626'};">${kpi.cagr >= bKpi.cagr ? '+' : ''}${((kpi.cagr - bKpi.cagr) * 100).toFixed(2)}%</strong>` : '--',
      },
      {
        name: 'Volatilité Annualisée (σ)',
        desc: 'Écart-type des rendements journaliers annualisé (252j)',
        p: fmtPct(kpi.annual_volatility),
        b: bKpi ? fmtPct(bKpi.annual_volatility) : '--',
        diff: bKpi ? `<strong style="color: ${kpi.annual_volatility <= bKpi.annual_volatility ? '#059669' : '#DC2626'};">${kpi.annual_volatility <= bKpi.annual_volatility ? '-' : '+'}${Math.abs((kpi.annual_volatility - bKpi.annual_volatility) * 100).toFixed(2)}%</strong>` : '--',
      },
      {
        name: `Ratio de Sharpe (Rf = ${(assumptions.risk_free_rate * 100).toFixed(1)}%)`,
        desc: 'Rendement excédentaire par unité de volatilité',
        p: fmtDec(kpi.sharpe_ratio),
        b: bKpi ? fmtDec(bKpi.sharpe_ratio) : '--',
        diff: bKpi ? `<strong style="color: ${kpi.sharpe_ratio >= bKpi.sharpe_ratio ? '#059669' : '#DC2626'};">${kpi.sharpe_ratio >= bKpi.sharpe_ratio ? '+' : ''}${(kpi.sharpe_ratio - bKpi.sharpe_ratio).toFixed(2)}</strong>` : '--',
      },
      {
        name: 'Max Drawdown (Perte Maximale sous le pic)',
        desc: 'Plus forte baisse historique observée',
        p: fmtPct(kpi.max_drawdown),
        b: bKpi ? fmtPct(bKpi.max_drawdown) : '--',
        diff: bKpi ? `<strong style="color: ${kpi.max_drawdown >= bKpi.max_drawdown ? '#059669' : '#DC2626'};">${((kpi.max_drawdown - bKpi.max_drawdown) * 100).toFixed(2)}%</strong>` : '--',
      },
      {
        name: 'Ratio de Calmar (CAGR / |MaxDD|)',
        desc: 'Rendement annuel rapporté à la perte maximale',
        p: fmtDec(kpi.calmar_ratio),
        b: bKpi ? fmtDec(bKpi.calmar_ratio) : '--',
        diff: bKpi ? `<strong style="color: ${kpi.calmar_ratio >= bKpi.calmar_ratio ? '#059669' : '#DC2626'};">${kpi.calmar_ratio >= bKpi.calmar_ratio ? '+' : ''}${(kpi.calmar_ratio - bKpi.calmar_ratio).toFixed(2)}</strong>` : '--',
      },
    ];

    rows.forEach((r) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-weight: 700; color: #0F172A;">${r.name}</td>
        <td style="color: #64748B; font-size: 11.5px;">${r.desc}</td>
        <td class="text-right" style="color: #2563EB; font-weight: 700; font-family: 'JetBrains Mono';">${r.p}</td>
        <td class="text-right" style="color: #475569; font-weight: 600; font-family: 'JetBrains Mono';">${r.b}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono';">${r.diff}</td>
      `;
      this.overviewKpiTbody.appendChild(tr);
    });
  }

  renderOverviewAllocation(assets) {
    if (!this.overviewAllocationSummary) return;
    this.overviewAllocationSummary.innerHTML = '';
    [...assets]
      .sort((left, right) => right.risk_contribution - left.risk_contribution)
      .slice(0, 4)
      .forEach((asset) => {
        const fullName = asset.name || this.getAssetName(asset.ticker);
        const row = document.createElement('div');
        row.className = 'overview-allocation-row';
        row.innerHTML = `
          <div style="display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 3px;">
            <strong style="font-size: 12px; color: var(--text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 170px;" title="${fullName}">${fullName}</strong>
            <span style="font-family: var(--font-mono); font-size: 10.5px; color: var(--text-secondary); background: var(--bg-elevated); padding: 1px 4px; border-radius: 3px;">${asset.ticker}</span>
          </div>
          <div class="overview-allocation-track">
            <span class="capital-bar" style="width:${asset.weight * 100}%" title="Capital: ${(asset.weight * 100).toFixed(1)}%"></span>
            <span class="risk-bar" style="width:${Math.max(0, asset.risk_contribution) * 100}%" title="Risque: ${(asset.risk_contribution * 100).toFixed(1)}%"></span>
          </div>
          <span>${(asset.weight * 100).toFixed(1)}% capital · ${(asset.risk_contribution * 100).toFixed(1)}% risque</span>
        `;
        this.overviewAllocationSummary.appendChild(row);
      });
  }

  renderMainChart() {
    if (!this.state.currentResult || !this.state.currentResult.timeseries.length) return;

    const pts = this.state.currentResult.timeseries;
    const mode = this.state.chartMode;
    const scale = this.state.chartScale;
    const width = 960;
    const height = 280;
    const padding = { top: 20, right: 30, bottom: 30, left: 65 };

    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    const initNavP = pts[0].portfolio_nav || 1.0;
    const initNavB = pts[0].benchmark_nav || 1.0;

    const getValues = (pt) => {
      if (mode === 'nav') {
        const p100 = (pt.portfolio_nav / initNavP) * 100;
        const b100 = pt.benchmark_nav !== null ? (pt.benchmark_nav / initNavB) * 100 : null;
        return { p: p100, b: b100 };
      }
      if (mode === 'rolling_vol') return { p: pt.portfolio_rolling_vol !== null ? pt.portfolio_rolling_vol * 100 : null, b: null };
      if (mode === 'rolling_sharpe') return { p: pt.portfolio_rolling_sharpe, b: null };
      return { p: pt.portfolio_nav, b: pt.benchmark_nav };
    };

    let yMin = Infinity;
    let yMax = -Infinity;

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

    if (mode === 'nav') {
      yMin = Math.max(10, yMin * 0.95);
      yMax = yMax * 1.05;
    } else {
      const pad = (yMax - yMin) * 0.1 || 1.0;
      yMin = yMin - pad;
      yMax = yMax + pad;
    }

    const transformY = (val) => (scale === 'log' && val > 0 ? Math.log10(val) : val);
    const transYMin = transformY(yMin);
    const transYMax = transformY(yMax);

    const xScale = (i) => padding.left + (i / (pts.length - 1)) * plotW;
    const yScale = (val) => {
      const tVal = transformY(val);
      return padding.top + plotH - ((tVal - transYMin) / (transYMax - transYMin)) * plotH;
    };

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
          areaPathD += `M ${x} ${yScale(yMin)} L ${x} ${py}`;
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

    const baselineY = yScale(yMin);
    areaPathD += ` L ${xScale(pts.length - 1)} ${baselineY} Z`;

    let gridSvg = '';
    const numYSteps = 5;
    for (let s = 0; s <= numYSteps; s++) {
      const stepTrans = transYMin + (s / numYSteps) * (transYMax - transYMin);
      const stepVal = scale === 'log' ? Math.pow(10, stepTrans) : stepTrans;
      const gy = padding.top + plotH - (s / numYSteps) * plotH;
      let valStr = '';
      if (mode === 'nav') valStr = `${Math.round(stepVal)}`;
      else if (mode === 'rolling_vol') valStr = `${stepVal.toFixed(1)}%`;
      else valStr = stepVal.toFixed(2);

      gridSvg += `
        <line x1="${padding.left}" y1="${gy}" x2="${width - padding.right}" y2="${gy}" stroke="#E2E8F0" stroke-dasharray="3,3" />
        <text x="${padding.left - 8}" y="${gy + 4}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="end">${valStr}</text>
      `;
    }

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
          <stop offset="0%" stop-color="#2563EB" stop-opacity="0.12"/>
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

    this._chartMetrics = { pts, mode, getValues, xScale, yScale, padding, plotW, plotH, width, height, initNavP, initNavB };
  }

  renderDrawdownChart() {
    if (!this.state.currentResult || !this.state.currentResult.timeseries.length) return;

    const pts = this.state.currentResult.timeseries;
    const width = 960;
    const height = 200;
    const padding = { top: 15, right: 30, bottom: 25, left: 65 };

    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    let minDD = 0;
    pts.forEach((pt) => {
      minDD = Math.min(minDD, pt.portfolio_drawdown * 100);
      if (pt.benchmark_drawdown !== null) {
        minDD = Math.min(minDD, pt.benchmark_drawdown * 100);
      }
    });
    // Ensure minDD is strictly negative with a floor of at least -5%
    minDD = Math.min(minDD * 1.1, -5.0);

    const nPts = Math.max(1, pts.length - 1);
    const xScale = (i) => padding.left + (i / nPts) * plotW;
    const yScale = (val) => {
      const clampedVal = Math.min(0, Math.max(minDD * 1.05, val));
      const ratio = minDD !== 0 ? (clampedVal - 0) / (minDD - 0) : 0;
      return Math.max(padding.top, Math.min(height - padding.bottom, padding.top + ratio * plotH));
    };

    let portDDP = '';
    let benchDDP = '';
    let areaDDP = '';

    pts.forEach((pt, i) => {
      const p = Math.min(0, pt.portfolio_drawdown * 100);
      const b = pt.benchmark_drawdown !== null ? Math.min(0, pt.benchmark_drawdown * 100) : null;
      const x = xScale(i);
      const py = yScale(p);

      if (i === 0) {
        portDDP += `M ${x.toFixed(1)} ${py.toFixed(1)}`;
        areaDDP += `M ${x.toFixed(1)} ${yScale(0).toFixed(1)} L ${x.toFixed(1)} ${py.toFixed(1)}`;
      } else {
        portDDP += ` L ${x.toFixed(1)} ${py.toFixed(1)}`;
        areaDDP += ` L ${x.toFixed(1)} ${py.toFixed(1)}`;
      }

      if (b !== null) {
        const by = yScale(b);
        if (!benchDDP) benchDDP += `M ${x.toFixed(1)} ${by.toFixed(1)}`;
        else benchDDP += ` L ${x.toFixed(1)} ${by.toFixed(1)}`;
      }
    });

    areaDDP += ` L ${xScale(pts.length - 1).toFixed(1)} ${yScale(0).toFixed(1)} Z`;

    let gridSvg = '';
    const numSteps = 4;
    for (let s = 0; s <= numSteps; s++) {
      const val = (s / numSteps) * minDD;
      const gy = yScale(val);
      gridSvg += `
        <line x1="${padding.left}" y1="${gy.toFixed(1)}" x2="${width - padding.right}" y2="${gy.toFixed(1)}" stroke="#E2E8F0" stroke-dasharray="3,3" />
        <text x="${padding.left - 8}" y="${(gy + 4).toFixed(1)}" fill="#64748B" font-size="9.5" font-family="JetBrains Mono" text-anchor="end">${val.toFixed(0)}%</text>
      `;
    }

    // Baseline at 0%
    gridSvg += `
      <line x1="${padding.left}" y1="${yScale(0).toFixed(1)}" x2="${width - padding.right}" y2="${yScale(0).toFixed(1)}" stroke="#CBD5E1" stroke-width="1.2" />
    `;

    // Date ticks on X axis (start, middle, end)
    if (pts.length > 1) {
      const firstDate = pts[0].date || '';
      const midIdx = Math.floor(pts.length / 2);
      const midDate = pts[midIdx]?.date || '';
      const lastDate = pts[pts.length - 1].date || '';

      gridSvg += `
        <text x="${padding.left}" y="${height - 8}" fill="#64748B" font-size="9" font-family="JetBrains Mono" text-anchor="start">${firstDate}</text>
        <text x="${width / 2}" y="${height - 8}" fill="#64748B" font-size="9" font-family="JetBrains Mono" text-anchor="middle">${midDate}</text>
        <text x="${width - padding.right}" y="${height - 8}" fill="#64748B" font-size="9" font-family="JetBrains Mono" text-anchor="end">${lastDate}</text>
      `;
    }

    this.svgDrawdownChart.innerHTML = `
      <defs>
        <clipPath id="ddClip">
          <rect x="${padding.left}" y="${padding.top}" width="${plotW}" height="${plotH}" />
        </clipPath>
        <linearGradient id="ddAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#DC2626" stop-opacity="0.05"/>
          <stop offset="100%" stop-color="#DC2626" stop-opacity="0.25"/>
        </linearGradient>
      </defs>
      ${gridSvg}
      <g clip-path="url(#ddClip)">
        <path d="${areaDDP}" fill="url(#ddAreaGrad)" />
        ${benchDDP ? `<path d="${benchDDP}" fill="none" stroke="#D97706" stroke-width="1.6" stroke-dasharray="3,3" opacity="0.8" />` : ''}
        <path d="${portDDP}" fill="none" stroke="#DC2626" stroke-width="2.0" stroke-linecap="round" stroke-linejoin="round" />
      </g>
    `;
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
      pFormatted = `Base 100: ${p.toFixed(2)} (${pt.portfolio_nav.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${this.state.currentResult?.base_currency || "USD"})`;
      bFormatted = pt.benchmark_nav !== null ? `Base 100: ${b.toFixed(2)} (${pt.benchmark_nav.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${this.state.currentResult?.base_currency || "USD"})` : '--';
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

  renderAllocationDonuts(breakdown) {
    if (!breakdown || !breakdown.length) return;
    this.renderCapitalPieChart(breakdown);
    this.renderRiskPieChart(breakdown);
  }

  renderCapitalPieChart(breakdown) {
    if (!this.svgPieCapital || !this.pieCapitalLegend) return;
    this.renderDonutChart({
      svg: this.svgPieCapital,
      centerEl: this.pieCapitalCenter,
      legendEl: this.pieCapitalLegend,
      items: breakdown.map((item, idx) => ({
        ticker: item.ticker,
        name: item.name || this.getAssetName(item.ticker),
        value: Math.max(0, item.weight || 0),
        color: ASSET_COLORS[idx % ASSET_COLORS.length],
        secondaryInfo: `Cible : ${((item.weight || 0) * 100).toFixed(1)}%`,
      })),
      defaultCenterValue: '100%',
      defaultCenterLabel: 'Capital Total',
      valueFormatter: (pct) => `${(pct * 100).toFixed(1)}%`,
    });
  }

  renderRiskPieChart(breakdown) {
    if (!this.svgPieRisk || !this.pieRiskLegend) return;
    this.renderDonutChart({
      svg: this.svgPieRisk,
      centerEl: this.pieRiskCenter,
      legendEl: this.pieRiskLegend,
      items: breakdown.map((item, idx) => {
        const rawRc = item.risk_contribution || 0;
        const displayPct = (rawRc * 100).toFixed(1);
        return {
          ticker: item.ticker,
          name: item.name || this.getAssetName(item.ticker),
          value: Math.max(0, rawRc),
          rawPercent: rawRc,
          color: ASSET_COLORS[idx % ASSET_COLORS.length],
          secondaryInfo: rawRc <= 0
            ? '0.0% (Amortisseur)'
            : `Part : ${displayPct}%`,
        };
      }),
      defaultCenterValue: '100%',
      defaultCenterLabel: 'Risque Global',
      valueFormatter: (pct, item) => {
        if (item && item.rawPercent !== undefined) {
          return `${(item.rawPercent * 100).toFixed(1)}%`;
        }
        return `${(pct * 100).toFixed(1)}%`;
      },
    });
  }

  renderDonutChart({ svg, centerEl, legendEl, items, defaultCenterValue, defaultCenterLabel, valueFormatter }) {
    svg.innerHTML = '';
    legendEl.innerHTML = '';

    const cx = 120;
    const cy = 120;
    const rOuter = 100;
    const rInner = 58;

    const total = items.reduce((sum, it) => sum + it.value, 0);

    const resetCenter = () => {
      if (centerEl) {
        centerEl.innerHTML = `
          <span class="pie-center-value">${defaultCenterValue}</span>
          <span class="pie-center-label">${defaultCenterLabel}</span>
        `;
      }
    };
    resetCenter();

    if (total <= 1e-6) {
      svg.innerHTML = `
        <circle cx="${cx}" cy="${cy}" r="${rOuter}" fill="none" stroke="#E2E8F0" stroke-width="${rOuter - rInner}" />
        <text x="${cx}" y="${cy}" text-anchor="middle" dominant-baseline="middle" fill="#94A3B8" font-size="12">Aucune donnée</text>
      `;
      return;
    }

    let startAngle = -Math.PI / 2; // 12 o'clock

    // Draw slices
    items.forEach((item, idx) => {
      if (item.value <= 1e-6) return;

      const fraction = item.value / total;
      const angleSpan = fraction * 2 * Math.PI;
      const endAngle = startAngle + angleSpan;

      const pathD = this.getDonutSlicePath(cx, cy, rInner, rOuter, startAngle, endAngle);
      startAngle = endAngle;

      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', pathD);
      path.setAttribute('fill', item.color);
      path.setAttribute('stroke', '#FFFFFF');
      path.setAttribute('stroke-width', '2');
      path.setAttribute('class', 'pie-slice');
      path.setAttribute('data-index', idx.toString());
      path.style.cursor = 'pointer';

      const highlight = () => {
        path.setAttribute('stroke-width', '3.5');
        path.style.opacity = '0.92';
        if (centerEl) {
          const valText = valueFormatter ? valueFormatter(fraction, item) : `${(fraction * 100).toFixed(1)}%`;
          centerEl.innerHTML = `
            <span class="pie-center-value" style="color: ${item.color}">${valText}</span>
            <span class="pie-center-label" title="${item.name}">${item.name}</span>
          `;
        }
        const legItem = legendEl.querySelector(`[data-legend-index="${idx}"]`);
        if (legItem) legItem.classList.add('is-hovered');
      };

      const unhighlight = () => {
        path.setAttribute('stroke-width', '2');
        path.style.opacity = '1';
        resetCenter();
        const legItem = legendEl.querySelector(`[data-legend-index="${idx}"]`);
        if (legItem) legItem.classList.remove('is-hovered');
      };

      path.addEventListener('mouseenter', highlight);
      path.addEventListener('mouseleave', unhighlight);

      svg.appendChild(path);
    });

    // Create Legend Items
    items.forEach((item, idx) => {
      const fraction = total > 0 ? (item.value / total) : 0;
      const valText = valueFormatter ? valueFormatter(fraction, item) : `${(fraction * 100).toFixed(1)}%`;

      const legRow = document.createElement('div');
      legRow.className = 'pie-legend-item';
      legRow.setAttribute('data-legend-index', idx.toString());

      legRow.innerHTML = `
        <div class="legend-color-indicator" style="background-color: ${item.color};"></div>
        <div class="legend-asset-info">
          <div class="legend-asset-name" title="${item.name}">${item.name}</div>
          <div class="legend-asset-meta">
            <span class="legend-ticker-tag">${item.ticker}</span>
            <span class="legend-sub-text">${item.secondaryInfo || ''}</span>
          </div>
        </div>
        <div class="legend-asset-value">${valText}</div>
      `;

      const slicePath = svg.querySelector(`[data-index="${idx}"]`);
      legRow.addEventListener('mouseenter', () => {
        legRow.classList.add('is-hovered');
        if (slicePath) {
          slicePath.setAttribute('stroke-width', '3.5');
          slicePath.style.opacity = '0.92';
        }
        if (centerEl) {
          centerEl.innerHTML = `
            <span class="pie-center-value" style="color: ${item.color}">${valText}</span>
            <span class="pie-center-label" title="${item.name}">${item.name}</span>
          `;
        }
      });

      legRow.addEventListener('mouseleave', () => {
        legRow.classList.remove('is-hovered');
        if (slicePath) {
          slicePath.setAttribute('stroke-width', '2');
          slicePath.style.opacity = '1';
        }
        resetCenter();
      });

      legendEl.appendChild(legRow);
    });
  }

  getDonutSlicePath(cx, cy, rInner, rOuter, startAngle, endAngle) {
    const diff = endAngle - startAngle;
    if (diff >= 2 * Math.PI - 1e-4) {
      return `M ${cx} ${cy - rOuter} A ${rOuter} ${rOuter} 0 1 1 ${cx} ${cy + rOuter} A ${rOuter} ${rOuter} 0 1 1 ${cx} ${cy - rOuter} M ${cx} ${cy - rInner} A ${rInner} ${rInner} 0 1 0 ${cx} ${cy + rInner} A ${rInner} ${rInner} 0 1 0 ${cx} ${cy - rInner} Z`;
    }
    const x1 = cx + rOuter * Math.cos(startAngle);
    const y1 = cy + rOuter * Math.sin(startAngle);
    const x2 = cx + rOuter * Math.cos(endAngle);
    const y2 = cy + rOuter * Math.sin(endAngle);
    const x3 = cx + rInner * Math.cos(endAngle);
    const y3 = cy + rInner * Math.sin(endAngle);
    const x4 = cx + rInner * Math.cos(startAngle);
    const y4 = cy + rInner * Math.sin(startAngle);
    const largeArc = diff > Math.PI ? 1 : 0;
    return `M ${x1} ${y1} A ${rOuter} ${rOuter} 0 ${largeArc} 1 ${x2} ${y2} L ${x3} ${y3} A ${rInner} ${rInner} 0 ${largeArc} 0 ${x4} ${y4} Z`;
  }

  renderAllocationTable(breakdown) {
    this.allocationTableBody.innerHTML = '';
    breakdown.forEach((item, idx) => {
      const color = ASSET_COLORS[idx % ASSET_COLORS.length];
      const fullName = item.name || this.getAssetName(item.ticker);
      const finalWeight = item.final_weight ?? item.weight;
      const drift = item.weight_drift ?? 0;
      const driftColor = Math.abs(drift) >= 0.05 ? '#D97706' : '#475569';
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="color: ${color}; font-weight: 700;">${item.ticker}</td>
        <td style="font-weight: 500; color: #334155;">${fullName}</td>
        <td class="text-right" style="font-weight: 600;">${(item.weight * 100).toFixed(2)}%</td>
        <td class="text-right" style="font-weight: 600;">${(finalWeight * 100).toFixed(2)}%</td>
        <td class="text-right" style="color: ${driftColor}; font-weight: 600;">${drift >= 0 ? '+' : ''}${(drift * 100).toFixed(2)}</td>
        <td class="text-right" style="color: #7C3AED; font-weight: 600;">${(item.risk_contribution * 100).toFixed(2)}%</td>
        <td class="text-right">${item.marginal_risk.toFixed(4)}</td>
      `;
      this.allocationTableBody.appendChild(tr);
    });
  }

  getCorrelationCellVisual(val, isDiagonal = false) {
    if (val === undefined || val === null || isNaN(val)) {
      return {
        bg: 'rgba(255, 255, 255, 0.04)',
        textColor: '#64748b',
        border: '1px solid rgba(255, 255, 255, 0.08)',
      };
    }

    if (isDiagonal) {
      return {
        bg: 'rgba(185, 28, 28, 0.90)',
        textColor: '#ffffff',
        border: '1px solid rgba(252, 165, 165, 0.6)',
      };
    }

    // Classic Institutional Financial Palette (High Contrast):
    // 1. Fortement négative (val <= -0.40) : Vert émeraude vif
    if (val <= -0.40) {
      const op = Math.min(0.96, 0.70 + Math.abs(val + 0.40) * 0.5);
      return {
        bg: `rgba(16, 185, 129, ${op.toFixed(2)})`,
        textColor: '#ffffff',
        border: '1px solid rgba(110, 231, 183, 0.65)',
      };
    }
    // 2. Modérément négative (-0.40 < val <= -0.15) : Cyan / bleu-vert contrasté
    if (val <= -0.15) {
      const op = Math.min(0.88, 0.55 + Math.abs(val + 0.15) * 0.8);
      return {
        bg: `rgba(6, 182, 212, ${op.toFixed(2)})`,
        textColor: '#ffffff',
        border: '1px solid rgba(103, 232, 249, 0.55)',
      };
    }
    // 3. Neutre (-0.15 < val < +0.15) : Gris ardoise dense
    if (val < 0.15) {
      return {
        bg: 'rgba(71, 85, 105, 0.65)',
        textColor: '#f8fafc',
        border: '1px solid rgba(148, 163, 184, 0.4)',
      };
    }
    // 4. Modérément positive (+0.15 <= val < +0.45) : Bleu cobalt franc
    if (val < 0.45) {
      const op = Math.min(0.88, 0.55 + (val - 0.15) * 0.8);
      return {
        bg: `rgba(37, 99, 235, ${op.toFixed(2)})`,
        textColor: '#ffffff',
        border: '1px solid rgba(147, 197, 253, 0.55)',
      };
    }
    // 5. Positive moyenne à forte (+0.45 <= val < +0.70) : Orange vif
    if (val < 0.70) {
      const op = Math.min(0.92, 0.65 + (val - 0.45) * 0.9);
      return {
        bg: `rgba(249, 115, 22, ${op.toFixed(2)})`,
        textColor: '#ffffff',
        border: '1px solid rgba(253, 186, 116, 0.65)',
      };
    }
    // 6. Fortement positive (val >= +0.70) : Rouge vif / carmin intense
    const op = Math.min(0.96, 0.75 + (val - 0.70) * 0.8);
    return {
      bg: `rgba(239, 68, 68, ${op.toFixed(2)})`,
      textColor: '#ffffff',
      border: '1px solid rgba(252, 165, 165, 0.65)',
    };
  }

  renderPortfolioCorrelation(analytics) {
    if (!this.portfolioCorrMatrixContainer) return;

    if (!analytics || !analytics.symbols || !analytics.symbols.length) {
      this.portfolioCorrMatrixContainer.innerHTML = `
        <div style="text-align: center; color: var(--text-muted); padding: 24px; font-size: 13px;">
          Données de corrélation indisponibles pour cette sélection.
        </div>
      `;
      return;
    }

    // 1. Diversification KPI Scorecards
    if (this.portfolioKpiAvgCorr) {
      const avg = analytics.average_correlation;
      this.portfolioKpiAvgCorr.textContent = avg >= 0 ? `+${avg.toFixed(2)}` : avg.toFixed(2);
      this.portfolioKpiAvgCorr.style.color = avg <= 0.2 ? '#10b981' : (avg <= 0.5 ? '#38bdf8' : '#f59e0b');
    }
    if (this.portfolioKpiAvgCorrContext) {
      const avg = analytics.average_correlation;
      if (avg < 0.1) {
        this.portfolioKpiAvgCorrContext.textContent = 'Décorrélation exceptionnelle';
      } else if (avg <= 0.35) {
        this.portfolioKpiAvgCorrContext.textContent = 'Forte diversification';
      } else if (avg <= 0.65) {
        this.portfolioKpiAvgCorrContext.textContent = 'Diversification modérée';
      } else {
        this.portfolioKpiAvgCorrContext.textContent = 'Co-mouvement élevé (redondance)';
      }
    }

    if (this.portfolioKpiDivRatio) {
      const dr = analytics.diversification_ratio;
      this.portfolioKpiDivRatio.textContent = `${dr.toFixed(2)}x`;
      this.portfolioKpiDivRatio.style.color = dr >= 1.25 ? '#10b981' : '#38bdf8';
    }

    if (this.portfolioKpiVolReduction) {
      const vr = analytics.volatility_reduction_pct;
      this.portfolioKpiVolReduction.textContent = `${vr.toFixed(1)}%`;
      this.portfolioKpiVolReduction.style.color = vr >= 20.0 ? '#10b981' : (vr >= 5.0 ? '#38bdf8' : 'var(--text-primary)');
    }

    if (this.portfolioKpiEnb) {
      const enb = analytics.effective_number_of_bets;
      const n = analytics.symbols.length;
      this.portfolioKpiEnb.textContent = enb ? `${enb.toFixed(1)} / ${n}` : '—';
      this.portfolioKpiEnb.style.color = enb && enb >= (n * 0.7) ? '#10b981' : '#38bdf8';
    }

    // 2. Extremes Pairs (Min Corr Diversifier & Max Corr Redundancy)
    if (this.portfolioCorrMinVal && this.portfolioCorrMinNames) {
      const minP = analytics.min_correlation_pair;
      if (minP) {
        this.portfolioCorrMinVal.textContent = minP.correlation >= 0 ? `+${minP.correlation.toFixed(2)}` : minP.correlation.toFixed(2);
        const nameA = analytics.labels?.[minP.asset_a] || minP.asset_a;
        const nameB = analytics.labels?.[minP.asset_b] || minP.asset_b;
        this.portfolioCorrMinNames.textContent = `${minP.asset_a} ↔ ${minP.asset_b} (${nameA} & ${nameB})`;
      } else {
        this.portfolioCorrMinVal.textContent = '—';
        this.portfolioCorrMinNames.textContent = 'Actif unique (pas de paire)';
      }
    }

    if (this.portfolioCorrMaxVal && this.portfolioCorrMaxNames) {
      const maxP = analytics.max_correlation_pair;
      if (maxP) {
        this.portfolioCorrMaxVal.textContent = maxP.correlation >= 0 ? `+${maxP.correlation.toFixed(2)}` : maxP.correlation.toFixed(2);
        const nameA = analytics.labels?.[maxP.asset_a] || maxP.asset_a;
        const nameB = analytics.labels?.[maxP.asset_b] || maxP.asset_b;
        this.portfolioCorrMaxNames.textContent = `${maxP.asset_a} ↔ ${maxP.asset_b} (${nameA} & ${nameB})`;
      } else {
        this.portfolioCorrMaxVal.textContent = '—';
        this.portfolioCorrMaxNames.textContent = 'Actif unique (pas de paire)';
      }
    }

    // 3. Heatmap Matrix
    const { symbols, matrix, labels, asset_volatilities } = analytics;
    const headerHtml = `
      <thead>
        <tr>
          <th style="text-align: left; padding: 10px 14px; color: var(--text-muted); font-size: 11px; min-width: 140px;">ACTIF</th>
          ${symbols.map((s) => {
            const vol = asset_volatilities?.[s] !== undefined ? ` (${(asset_volatilities[s] * 100).toFixed(1)}% vol)` : '';
            const lbl = labels?.[s] || s;
            return `<th style="padding: 10px 12px; text-align: center;" title="${lbl}${vol}">${s}</th>`;
          }).join('')}
        </tr>
      </thead>
    `;

    const rowsHtml = symbols.map((symA, rIdx) => {
      const volA = asset_volatilities?.[symA] !== undefined ? ` · Vol ${(asset_volatilities[symA] * 100).toFixed(1)}%` : '';
      const lblA = labels?.[symA] || symA;
      const cells = symbols.map((symB, cIdx) => {
        const val = Array.isArray(matrix) ? matrix[rIdx]?.[cIdx] : (matrix[symA]?.[symB]);
        if (val === undefined || val === null) {
          return `<td class="corr-matrix-cell" style="background: rgba(255,255,255,0.04); color: #64748b;">—</td>`;
        }

        const isDiag = symA === symB;
        const visual = this.getCorrelationCellVisual(val, isDiag);
        const formatted = val >= 0 ? `+${val.toFixed(2)}` : val.toFixed(2);
        const titleTooltip = `Corrélation journalière (${symA} vs ${symB}) = ${val.toFixed(3)}`;
        return `
          <td class="corr-matrix-cell" style="background: ${visual.bg}; color: ${visual.textColor}; border: ${visual.border};" title="${titleTooltip}">
            ${formatted}
          </td>
        `;
      }).join('');

      return `
        <tr>
          <th style="text-align: left; padding: 10px 14px; font-weight: 700;">
            <div style="font-family: monospace; color: #38bdf8;">${symA}</div>
            <div style="font-size: 10px; font-weight: 500; color: var(--text-muted); line-height: 1.2;">${lblA}${volA}</div>
          </th>
          ${cells}
        </tr>
      `;
    }).join('');

    this.portfolioCorrMatrixContainer.innerHTML = `
      <table class="corr-matrix-table" style="min-width: 480px;">
        ${headerHtml}
        <tbody>${rowsHtml}</tbody>
      </table>
    `;
  }

  renderAnnualReturnsTable(rows) {
    this.annualReturnsTableBody.innerHTML = '';
    if (!rows || !rows.length) {
      this.annualReturnsTableBody.innerHTML = '<tr><td colspan="4" class="empty-table-cell">Aucun rendement annuel disponible.</td></tr>';
      return;
    }
    rows.slice().reverse().forEach((row) => {
      const active = row.active_return;
      const activeColor = active === null || active === undefined
        ? '#64748B'
        : active >= 0 ? '#059669' : '#DC2626';
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-weight: 700;">${row.year}</td>
        <td class="text-right" style="font-weight: 600;">${(row.portfolio_return * 100).toFixed(2)}%</td>
        <td class="text-right">${row.benchmark_return === null || row.benchmark_return === undefined ? '--' : `${(row.benchmark_return * 100).toFixed(2)}%`}</td>
        <td class="text-right" style="color: ${activeColor}; font-weight: 700;">${active === null || active === undefined ? '--' : `${active >= 0 ? '+' : ''}${(active * 100).toFixed(2)} pts`}</td>
      `;
      this.annualReturnsTableBody.appendChild(tr);
    });
  }

  renderRiskTab(kpi, bKpi, bComp, drawdownEpisodes, alerts) {
    this.kpiVol.textContent = `${(kpi.annual_volatility * 100).toFixed(2)}%`;
    if (bKpi) {
      this.kpiVolBench.textContent = `vs Bench: ${(bKpi.annual_volatility * 100).toFixed(2)}%`;
    }

    this.kpiMdd.textContent = `${(kpi.max_drawdown * 100).toFixed(2)}%`;
    this.kpiCalmar.textContent = `Calmar: ${kpi.calmar_ratio.toFixed(2)}`;

    this.kpiVar.textContent = `${(kpi.var_95_daily * 100).toFixed(2)}%`;
    this.kpiCvar.textContent = `CVaR 95%: ${(kpi.cvar_95_daily * 100).toFixed(2)}%`;

    if (bComp) {
      this.kpiBeta.textContent = bComp.beta.toFixed(2);
      this.kpiCorr.textContent = `Corrélation: ${bComp.correlation.toFixed(2)}`;
      this.kpiTe.textContent = `${(bComp.tracking_error * 100).toFixed(2)}%`;
      this.kpiIr.textContent = `Info Ratio: ${bComp.information_ratio.toFixed(2)}`;
      const alphaPrefix = bComp.alpha_annualized >= 0 ? '+' : '';
      this.kpiAlpha.textContent = `${alphaPrefix}${(bComp.alpha_annualized * 100).toFixed(2)}%`;
      this.kpiR2.textContent = `R²: ${(bComp.r_squared * 100).toFixed(1)}%`;
    }

    // Drawdowns Episodes Table (Time to Recovery)
    this.drawdownsTableBody.innerHTML = '';
    if (drawdownEpisodes && drawdownEpisodes.length > 0) {
      drawdownEpisodes.forEach((ep, idx) => {
        const tr = document.createElement('tr');
        const recDateStr = ep.recovery_date || '<span style="color: #D97706; font-weight: 600;">En cours</span>';
        const recDaysStr = ep.recovery_days !== null ? `${ep.total_days} j` : '<span style="color: #D97706;">En cours</span>';
        const troughDaysStr = ep.recovery_days !== null ? `${ep.total_days - ep.recovery_days} j` : `${ep.total_days} j`;

        tr.innerHTML = `
          <td style="font-weight: 700; color: #DC2626;">#${idx + 1}</td>
          <td>${ep.start_date}</td>
          <td>${ep.trough_date}</td>
          <td>${recDateStr}</td>
          <td class="text-right" style="color: #DC2626; font-weight: 700;">${(ep.drawdown * 100).toFixed(2)}%</td>
          <td class="text-right">${troughDaysStr}</td>
          <td class="text-right" style="font-weight: 600;">${recDaysStr}</td>
        `;
        this.drawdownsTableBody.appendChild(tr);
      });
    } else {
      this.drawdownsTableBody.innerHTML = '<tr><td colspan="7" style="text-align: center; color: #64748B;">Aucun drawdown significatif détecté.</td></tr>';
    }

    // Monitoring alerts
    this.alertsContainer.innerHTML = '';
    if (alerts && alerts.length > 0) {
      alerts.forEach((alt) => {
        const row = document.createElement('div');
        const ok = !alt.triggered;
        row.className = `alert-row ${ok ? 'status-ok' : 'status-warning'}`;
        const limitDetails = alt.triggered
          ? `Valeur: ${(alt.current_value * 100).toFixed(2)}% | Limite: ${(alt.threshold_value * 100).toFixed(2)}%`
          : '';
        row.innerHTML = `
          <div>
            <strong style="color: ${ok ? '#059669' : '#DC2626'};">${ok ? 'CONFORME' : 'ALERTE'} :</strong>
            <span style="margin-left: 8px;">${alt.message}</span>
          </div>
          <div style="font-family: 'JetBrains Mono'; font-size: 11px; color: #64748B;">
            ${limitDetails}
          </div>
        `;
        this.alertsContainer.appendChild(row);
      });
    }
  }

  renderComprehensiveTable(kpi, bKpi, bComp, assumptions) {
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
      { cat: 'Performance', name: 'Rendement Total Cumulé', p: fmtPct(kpi.total_return), b: bKpi ? fmtPct(bKpi.total_return) : '--', diff: bKpi ? fmtDiffPct(kpi.total_return, bKpi.total_return) : '--' },
      { cat: 'Performance', name: 'CAGR (Rendement Géométrique Annuel)', p: fmtPct(kpi.cagr), b: bKpi ? fmtPct(bKpi.cagr) : '--', diff: bKpi ? fmtDiffPct(kpi.cagr, bKpi.cagr) : '--' },
      { cat: 'Performance', name: 'Rendement Arithmétique Annualisé', p: fmtPct(kpi.annualized_arithmetic_return), b: bKpi ? fmtPct(bKpi.annualized_arithmetic_return) : '--', diff: bKpi ? fmtDiffPct(kpi.annualized_arithmetic_return, bKpi.annualized_arithmetic_return) : '--' },
      { cat: 'Risque', name: 'Volatilité Annualisée (σ)', p: fmtPct(kpi.annual_volatility), b: bKpi ? fmtPct(bKpi.annual_volatility) : '--', diff: bKpi ? fmtDiffPct(kpi.annual_volatility, bKpi.annual_volatility) : '--' },
      { cat: 'Risque', name: 'Max Drawdown (Perte Maximale)', p: fmtPct(kpi.max_drawdown), b: bKpi ? fmtPct(bKpi.max_drawdown) : '--', diff: bKpi ? fmtDiffPct(kpi.max_drawdown, bKpi.max_drawdown) : '--' },
      { cat: 'Ratios', name: `Ratio de Sharpe (Rf = ${(assumptions.risk_free_rate * 100).toFixed(1)}%)`, p: fmtDec(kpi.sharpe_ratio), b: bKpi ? fmtDec(bKpi.sharpe_ratio) : '--', diff: bKpi ? fmtDiffDec(kpi.sharpe_ratio, bKpi.sharpe_ratio) : '--' },
      { cat: 'Ratios', name: 'Ratio de Sortino (Downside Risk)', p: fmtDec(kpi.sortino_ratio), b: bKpi ? fmtDec(bKpi.sortino_ratio) : '--', diff: bKpi ? fmtDiffDec(kpi.sortino_ratio, bKpi.sortino_ratio) : '--' },
      { cat: 'Ratios', name: 'Ratio de Calmar (CAGR / |MaxDD|)', p: fmtDec(kpi.calmar_ratio), b: bKpi ? fmtDec(bKpi.calmar_ratio) : '--', diff: bKpi ? fmtDiffDec(kpi.calmar_ratio, bKpi.calmar_ratio) : '--' },
      { cat: 'Distribution', name: 'Taux de Jours Positifs (Win Rate)', p: fmtPct(kpi.win_rate_daily), b: bKpi ? fmtPct(bKpi.win_rate_daily) : '--', diff: bKpi ? fmtDiffPct(kpi.win_rate_daily, bKpi.win_rate_daily) : '--' },
      { cat: 'Distribution', name: 'Meilleure Séance Journalière', p: `+${fmtPct(kpi.best_day)}`, b: bKpi ? `+${fmtPct(bKpi.best_day)}` : '--', diff: '--' },
      { cat: 'Distribution', name: 'Pire Séance Journalière', p: fmtPct(kpi.worst_day), b: bKpi ? fmtPct(bKpi.worst_day) : '--', diff: '--' },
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

  renderTailRisk(kpi) {
    this.tailriskContainer.innerHTML = '';
    const items = [
      { lbl: 'Value-at-Risk 95%', val: `${(kpi.var_95_daily * 100).toFixed(2)}%`, sub: 'Perte quantile à 95% de confiance' },
      { lbl: 'CVaR 95% (Expected Shortfall)', val: `${(kpi.cvar_95_daily * 100).toFixed(2)}%`, sub: 'Perte moyenne au-delà de la VaR 95%' },
      { lbl: 'Value-at-Risk 99%', val: `${(kpi.var_99_daily * 100).toFixed(2)}%`, sub: 'Perte quantile extrême à 99%' },
      { lbl: 'CVaR 99% (Expected Shortfall)', val: `${(kpi.cvar_99_daily * 100).toFixed(2)}%`, sub: 'Perte moyenne au-delà de la VaR 99%' },
      { lbl: 'Asymétrie (Skewness)', val: kpi.skewness.toFixed(3), sub: kpi.skewness < 0 ? 'Queue gauche lourde (risque de baisse)' : 'Asymétrie positive' },
      { lbl: 'Excès de Kurtosis', val: kpi.excess_kurtosis.toFixed(3), sub: kpi.excess_kurtosis > 0 ? 'Distribution leptokurtique (Fat Tails)' : 'Distribution normale' },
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

    const systematicShare = factor.total_risk > 0
      ? (factor.systematic_risk / factor.total_risk) * 100
      : 0;
    const items = [
      { lbl: `Alpha Annualisé vs ${factor.benchmark}`, val: `${(factor.alpha_annualized * 100).toFixed(2)}%` },
      { lbl: `Bêta au Marché (β)`, val: factor.beta.toFixed(2) },
      { lbl: 'R² ajusté', val: `${(factor.adjusted_r_squared * 100).toFixed(1)}%` },
      { lbl: 'Part de risque systématique', val: `${systematicShare.toFixed(1)}%` },
      { lbl: 'Alpha · significativité', val: `t ${factor.alpha_t_stat.toFixed(2)} · p ${factor.alpha_p_value.toFixed(3)}` },
      { lbl: 'Bêta · significativité', val: `t ${factor.beta_t_stat.toFixed(2)} · p ${factor.beta_p_value.toFixed(3)}` },
      { lbl: 'Risque spécifique annualisé', val: `${(factor.idiosyncratic_risk * 100).toFixed(2)}%` },
      { lbl: 'Observations communes', val: String(factor.observations) },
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
    const note = document.createElement('p');
    note.className = 'factor-attribution-note';
    note.textContent = factor.attribution_status;
    this.factorsContainer.appendChild(note);
  }

  renderMacroRegimeAttribution(macroAttrib) {
    const targets = [
      this.macroRegimesAttributionTbody,
      this.macroViewRegimesTbody,
    ].filter(Boolean);

    if (!targets.length) return;

    if (!macroAttrib || !macroAttrib.regimes || !macroAttrib.regimes.length) {
      targets.forEach((t) => {
        t.innerHTML = '<tr><td colspan="9" style="text-align: center; color: var(--text-muted); padding: 1.5rem;">Attribution historique indisponible : des millésimes ALFRED explicites sont requis pour préserver le Point-in-Time.</td></tr>';
      });
      return;
    }

    const fmtPct = (val) => (val !== null && val !== undefined ? `${(val * 100).toFixed(2)}%` : '—');
    const fmtCagr = (val) => {
      if (val === null || val === undefined) return '—';
      const color = val >= 0 ? '#059669' : '#DC2626';
      const prefix = val >= 0 ? '+' : '';
      return `<strong style="color: ${color};">${prefix}${(val * 100).toFixed(2)}%</strong>`;
    };

    let rowsHtml = '';
    macroAttrib.regimes.forEach((r) => {
      const pillClass = `regime-pill regime-pill-${r.regime_id || 'goldilocks'}`;
      const timeStr = `${(r.pct_of_time * 100).toFixed(1)}% <span style="font-size: 11px; color: var(--text-muted);">(${r.days_count} j)</span>`;
      const cagrStr = fmtCagr(r.portfolio_cagr);
      const volStr = fmtPct(r.portfolio_volatility);
      const sharpeColor = r.portfolio_sharpe >= 1.0 ? '#059669' : r.portfolio_sharpe >= 0.5 ? '#2563EB' : r.portfolio_sharpe < 0 ? '#DC2626' : 'inherit';
      const sharpeStr = `<span style="font-weight: 700; color: ${sharpeColor};">${r.portfolio_sharpe.toFixed(2)}</span>`;
      const ddStr = `<span style="color: #DC2626; font-weight: 600;">${fmtPct(r.portfolio_max_drawdown)}</span>`;
      const benchCagrStr = r.benchmark_cagr !== null && r.benchmark_cagr !== undefined ? fmtPct(r.benchmark_cagr) : '—';

      let activeStr = '—';
      if (r.active_return !== null && r.active_return !== undefined) {
        const actColor = r.active_return >= 0 ? '#059669' : '#DC2626';
        const actPrefix = r.active_return >= 0 ? '+' : '';
        activeStr = `<strong style="color: ${actColor};">${actPrefix}${(r.active_return * 100).toFixed(2)}%</strong>`;
      }

      let assetsStr = '—';
      if (r.top_asset || r.worst_asset) {
        const top = r.top_asset ? `<span style="color: #059669; font-weight: 600;" title="Meilleur actif dans ce régime">▲ ${r.top_asset}</span>` : '';
        const worst = r.worst_asset ? `<span style="color: #DC2626; font-weight: 600;" title="Actif le plus en difficulté">▼ ${r.worst_asset}</span>` : '';
        assetsStr = [top, worst].filter(Boolean).join(' <span style="color: var(--text-muted); margin: 0 2px;">/</span> ');
      }

      rowsHtml += `
        <tr>
          <td>
            <div style="display: flex; flex-direction: column; gap: 3px;">
              <span class="${pillClass}">${r.name}</span>
              <span style="font-size: 11px; color: var(--text-muted); line-height: 1.2;">${r.description}</span>
            </div>
          </td>
          <td class="text-right" style="white-space: nowrap;">${timeStr}</td>
          <td class="text-right" style="white-space: nowrap;">${cagrStr}</td>
          <td class="text-right" style="white-space: nowrap;">${volStr}</td>
          <td class="text-right" style="white-space: nowrap;">${sharpeStr}</td>
          <td class="text-right" style="white-space: nowrap;">${ddStr}</td>
          <td class="text-right" style="white-space: nowrap;">${benchCagrStr}</td>
          <td class="text-right" style="white-space: nowrap;">${activeStr}</td>
          <td style="white-space: nowrap;">${assetsStr}</td>
        </tr>
      `;
    });

    targets.forEach((t) => {
      t.innerHTML = rowsHtml;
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

  renderOptimizationLab(labData) {
    if (!labData) return;
    this.renderFrontierChart(labData);
    this.renderLabStrategiesTable(labData);
  }

  renderFrontierChart(labData) {
    if (!this.svgFrontierChart) return;
    const curve = labData.frontier_curve || [];
    const assets = labData.individual_assets || [];
    const ports = labData.portfolios || [];

    const width = 960;
    const height = 380;
    const padding = { top: 35, right: 50, bottom: 45, left: 65 };
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    const allPoints = [];
    curve.forEach((p) => allPoints.push({ x: p.annual_volatility * 100, y: p.expected_annual_return * 100 }));
    assets.forEach((a) => allPoints.push({ x: a.annual_volatility * 100, y: a.expected_annual_return * 100 }));
    ports.forEach((pr) => allPoints.push({ x: pr.annual_volatility * 100, y: pr.expected_annual_return * 100 }));

    if (!allPoints.length) {
      this.svgFrontierChart.innerHTML = '<text x="480" y="190" text-anchor="middle" fill="#64748B">Données d\'optimisation insuffisantes</text>';
      return;
    }

    const xVals = allPoints.map((p) => p.x);
    const yVals = allPoints.map((p) => p.y);

    const riskFreeRate = (labData.risk_free_rate || 0.0) * 100;
    const xMin = 0.0;
    const xMax = Math.max(1.0, Math.max(...xVals) * 1.12);
    const rawYMin = Math.min(riskFreeRate, ...yVals);
    const rawYMax = Math.max(riskFreeRate, ...yVals);
    const yRange = Math.max(rawYMax - rawYMin, 2.0);
    const yMin = rawYMin - yRange * 0.12;
    const yMax = rawYMax + yRange * 0.12;

    const xScale = (val) => padding.left + ((val - xMin) / (xMax - xMin)) * plotW;
    const yScale = (val) => padding.top + plotH - ((val - yMin) / (yMax - yMin)) * plotH;

    // Grid & Labels
    let gridSvg = '';
    const numYSteps = 6;
    for (let s = 0; s <= numYSteps; s++) {
      const yVal = yMin + (s / numYSteps) * (yMax - yMin);
      const gy = yScale(yVal);
      gridSvg += `
        <line x1="${padding.left}" y1="${gy}" x2="${width - padding.right}" y2="${gy}" stroke="#E2E8F0" stroke-dasharray="3,3" />
        <text x="${padding.left - 8}" y="${gy + 4}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="end">${yVal.toFixed(1)}%</text>
      `;
    }

    const numXSteps = 7;
    for (let s = 0; s <= numXSteps; s++) {
      const xVal = xMin + (s / numXSteps) * (xMax - xMin);
      const gx = xScale(xVal);
      gridSvg += `
        <line x1="${gx}" y1="${padding.top}" x2="${gx}" y2="${height - padding.bottom}" stroke="#E2E8F0" stroke-dasharray="3,3" />
        <text x="${gx}" y="${height - padding.bottom + 18}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="middle">${xVal.toFixed(1)}%</text>
      `;
    }

    // Axis titles
    gridSvg += `
      <text x="${width / 2}" y="${height - 8}" fill="#475569" font-size="11" font-weight="600" font-family="Inter" text-anchor="middle">Volatilité Annualisée (σ) ➔ Risque</text>
      <text x="18" y="${height / 2}" fill="#475569" font-size="11" font-weight="600" font-family="Inter" text-anchor="middle" transform="rotate(-90 18 ${height / 2})">Rendement Espéré Annualisé (μ)</text>
    `;

    // 1. Markowitz Efficient Frontier curve
    let curvePathD = '';
    if (curve.length > 1) {
      curve.forEach((pt, i) => {
        const cx = xScale(pt.annual_volatility * 100);
        const cy = yScale(pt.expected_annual_return * 100);
        if (i === 0) curvePathD += `M ${cx} ${cy}`;
        else curvePathD += ` L ${cx} ${cy}`;
      });
    }

    // 2. Capital Allocation Line (CAL)
    let calSvg = '';
    const maxSharpePort = ports.find((p) => p.strategy === 'maximum_sharpe');
    if (maxSharpePort && maxSharpePort.annual_volatility > 0) {
      const msX = maxSharpePort.annual_volatility * 100;
      const msY = maxSharpePort.expected_annual_return * 100;
      const slope = (msY - riskFreeRate) / msX;
      const endX = slope > 0 ? Math.min(xMax, (yMax - riskFreeRate) / slope) : xMax;
      const endY = riskFreeRate + slope * endX;
      calSvg = `
        <line x1="${xScale(0)}" y1="${yScale(riskFreeRate)}" x2="${xScale(endX)}" y2="${yScale(endY)}" stroke="#2563EB" stroke-width="1.5" stroke-dasharray="4,4" opacity="0.65" />
        <text x="${xScale(endX) - 10}" y="${yScale(endY) - 8}" fill="#2563EB" font-size="9.5" font-family="JetBrains Mono" text-anchor="end">CAL (Sharpe max)</text>
      `;
    }

    // 3. Individual Assets
    let assetsSvg = '';
    assets.forEach((a) => {
      const ax = xScale(a.annual_volatility * 100);
      const ay = yScale(a.expected_annual_return * 100);
      assetsSvg += `
        <g class="frontier-node" data-title="${a.name} (${a.ticker})" data-ret="${(a.expected_annual_return * 100).toFixed(2)}%" data-vol="${(a.annual_volatility * 100).toFixed(2)}%" data-sharpe="${a.sharpe_ratio.toFixed(2)}">
          <circle cx="${ax}" cy="${ay}" r="5" fill="#FFFFFF" stroke="#64748B" stroke-width="2" />
        </g>
      `;
    });

    // 4. Strategic Portfolios
    const stratColors = {
      maximum_sharpe: { bg: '#2563EB', stroke: '#1D4ED8', label: 'Max Sharpe' },
      minimum_variance: { bg: '#059669', stroke: '#047857', label: 'Min Vol' },
      equal_risk_contribution: { bg: '#7C3AED', stroke: '#6D28D9', label: 'ERC Parité' },
      equal_weight: { bg: '#0891B2', stroke: '#0E7490', label: '1/N' },
      hierarchical_risk_parity: { bg: '#D97706', stroke: '#B45309', label: 'HRP' },
      maximum_diversification: { bg: '#4F46E5', stroke: '#4338CA', label: 'Max Div' },
    };

    let portsSvg = '';
    ports.forEach((pr) => {
      const style = stratColors[pr.strategy] || { bg: '#64748B', stroke: '#475569', label: pr.strategy_label };
      const px = xScale(pr.annual_volatility * 100);
      const py = yScale(pr.expected_annual_return * 100);
      const wSummary = Object.entries(pr.weights)
        .sort((a, b) => b[1] - a[1])
        .map(([t, w]) => `${t}: ${(w * 100).toFixed(1)}%`)
        .slice(0, 4)
        .join(', ');

      portsSvg += `
        <g class="frontier-node" data-title="${pr.strategy_label}" data-ret="${(pr.expected_annual_return * 100).toFixed(2)}%" data-vol="${(pr.annual_volatility * 100).toFixed(2)}%" data-sharpe="${pr.sharpe_ratio.toFixed(2)}" data-weights="${wSummary}">
          <circle cx="${px}" cy="${py}" r="7.5" fill="${style.bg}" stroke="#FFFFFF" stroke-width="2.5" />
        </g>
      `;
    });

    // Smart label layout for frontier chart to prevent overlaps and frame clipping
    const frontierItems = [
      ...ports.map((pr) => {
        const style = stratColors[pr.strategy] || { bg: '#64748B', stroke: '#475569', label: pr.strategy_label };
        return {
          id: `port-${pr.strategy}`,
          x: xScale(pr.annual_volatility * 100),
          y: yScale(pr.expected_annual_return * 100),
          text: style.label,
          fontSize: 10,
          fontWeight: '800',
          color: style.bg,
          isMono: true,
          isPriority: true,
          preferredAnchor: 'middle',
        };
      }),
      ...assets.map((a) => ({
        id: `asset-${a.ticker}`,
        x: xScale(a.annual_volatility * 100),
        y: yScale(a.expected_annual_return * 100),
        text: a.ticker,
        fontSize: 10,
        fontWeight: '700',
        color: '#334155',
        isMono: true,
        isPriority: false,
      })),
    ];

    const frontierBounds = {
      minX: padding.left + 5,
      maxX: width - padding.right + 25,
      minY: padding.top + 8,
      maxY: height - padding.bottom - 4,
    };

    const positionedFrontierLabels = this.computeSmartLabelPositions(frontierItems, frontierBounds);
    let frontierLabelsSvg = '';
    positionedFrontierLabels.forEach((l) => {
      frontierLabelsSvg += `
        <text class="frontier-smart-label" x="${l.renderX}" y="${l.renderY}" fill="${l.color}" font-size="${l.fontSize}" font-weight="${l.fontWeight}" font-family="JetBrains Mono, monospace" text-anchor="${l.anchor}">${l.text}</text>
      `;
    });

    this.svgFrontierChart.innerHTML = `
      ${gridSvg}
      ${calSvg}
      ${curvePathD ? `<path d="${curvePathD}" fill="none" stroke="#2563EB" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />` : ''}
      ${assetsSvg}
      ${portsSvg}
      ${frontierLabelsSvg}
    `;

    // Tooltips
    const nodes = this.svgFrontierChart.querySelectorAll('.frontier-node');
    nodes.forEach((node) => {
      node.addEventListener('mouseenter', (e) => {
        const title = node.dataset.title;
        const ret = node.dataset.ret;
        const vol = node.dataset.vol;
        const sharpe = node.dataset.sharpe;
        const weights = node.dataset.weights;

        let content = `
          <strong>${title}</strong><br/>
          Rendement Espéré: <strong>${ret}</strong><br/>
          Volatilité: <strong>${vol}</strong><br/>
          Sharpe: <strong>${sharpe}</strong>
        `;
        if (weights) {
          content += `<br/><span style="color: #64748B; font-size: 11px;">Poids : ${weights}</span>`;
        }
        this.frontierTooltip.innerHTML = content;
        this.frontierTooltip.classList.remove('hidden');
      });

      node.addEventListener('mousemove', (e) => {
        const rect = this.svgFrontierChart.getBoundingClientRect();
        this.frontierTooltip.style.left = `${e.clientX - rect.left + 15}px`;
        this.frontierTooltip.style.top = `${e.clientY - rect.top - 10}px`;
      });

      node.addEventListener('mouseleave', () => {
        this.frontierTooltip.classList.add('hidden');
      });
    });
  }

  renderLabStrategiesTable(labData) {
    if (!this.labStrategiesTbody) return;
    this.labStrategiesTbody.innerHTML = '';
    const ports = labData.portfolios || [];

    const assetColors = [
      '#2563EB', '#7C3AED', '#059669', '#D97706',
      '#0891B2', '#DC2626', '#4F46E5', '#0D9488',
      '#EA580C', '#475569'
    ];

    ports.forEach((p, pIdx) => {
      const tr = document.createElement('tr');
      const ret = (p.expected_annual_return * 100).toFixed(2);
      const vol = (p.annual_volatility * 100).toFixed(2);
      const sharpe = p.sharpe_ratio.toFixed(2);

      let barSegments = '';
      const tickers = Object.keys(p.weights);
      tickers.forEach((t, tIdx) => {
        const w = p.weights[t];
        if (w > 0.001) {
          const color = assetColors[tIdx % assetColors.length];
          barSegments += `
            <div class="weight-segment" style="width: ${(w * 100).toFixed(1)}%; background: ${color};" title="${t}: ${(w * 100).toFixed(1)}%"></div>
          `;
        }
      });

      const weightChips = tickers
        .filter((t) => p.weights[t] > 0.01)
        .map((t) => `<span style="font-size: 11px; font-family: 'JetBrains Mono'; margin-right: 6px;"><strong>${t}</strong>: ${(p.weights[t] * 100).toFixed(1)}%</span>`)
        .join('');

      tr.innerHTML = `
        <td>
          <div style="font-weight: 700; color: #0F172A;">${p.strategy_label}</div>
          <div style="color: #64748B; font-size: 11px;">Algorithme : ${p.strategy}</div>
        </td>
        <td class="text-right" style="color: #059669; font-weight: 700; font-family: 'JetBrains Mono';">+${ret}%</td>
        <td class="text-right" style="color: #475569; font-weight: 600; font-family: 'JetBrains Mono';">${vol}%</td>
        <td class="text-right" style="color: #2563EB; font-weight: 700; font-family: 'JetBrains Mono';">${sharpe}</td>
        <td>
          <div class="strategy-weights-bar" style="margin-bottom: 4px;">${barSegments}</div>
          <div>${weightChips}</div>
        </td>
        <td class="text-right">
          <button type="button" class="btn-apply-strategy" data-idx="${pIdx}">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>
            <span>Appliquer & Tester</span>
          </button>
        </td>
      `;

      const applyBtn = tr.querySelector('.btn-apply-strategy');
      applyBtn.addEventListener('click', () => {
        this.setAssetRows(Object.keys(p.weights), p.weights);
        this.setConstructionMode('manual');
        this.presetSelect.value = 'custom';
        this.strategySelect.value = p.strategy;
        this.portfolioTitle.textContent = p.strategy_label;
        
        this.runAnalysis();
      });

      this.labStrategiesTbody.appendChild(tr);
    });
  }

  async fetchValidationSimulation() {
    try {
      const simPayload = {
        assets: this.assetPayload(false),
        strategy: this.state.strategy,
        start_date: this.state.startDate,
        end_date: this.state.endDate,
        initial_capital: this.state.capital,
        horizon_years: this.state.simulationHorizon || 3,
        num_simulations: 500,
      };
      if (this.state.currentResult?.weights) simPayload.weights = this.state.currentResult.weights;
      const res = await fetch('/api/validation-simulation', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(simPayload),
      });
      if (res.ok) {
        const simData = await res.json();
        this.state.simData = simData;
        this.renderValidationSimulation(simData);
      }
    } catch (err) {
      console.warn('Simulation calculation failed:', err);
    }
  }

  renderValidationSimulation(simData) {
    if (!simData) return;
    this.renderFanChart(simData);
    this.renderBootstrapMetricsTable(simData.bootstrap_metrics);
    this.renderCostSensitivityTable(simData.cost_sensitivities);
  }

  renderFanChart(simData) {
    if (!this.svgFanChart) return;
    const trajectories = simData.trajectories || [];
    if (!trajectories.length) {
      this.svgFanChart.innerHTML = '<text x="480" y="160" text-anchor="middle" fill="#64748B">Simulation non disponible</text>';
      return;
    }

    const initCap = simData.initial_capital || 10000.0;
    const years = simData.horizon_years || 3;
    const totalPeriods = years * 252;

    const width = 960;
    const height = 320;
    const padding = { top: 25, right: 40, bottom: 40, left: 75 };
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    let yMin = initCap * 0.7;
    let yMax = initCap * 1.3;

    trajectories.forEach((pt) => {
      yMin = Math.min(yMin, pt.p5);
      yMax = Math.max(yMax, pt.p95);
    });
    yMin = Math.max(0, yMin * 0.92);
    yMax = yMax * 1.08;

    const xScale = (period) => padding.left + (period / totalPeriods) * plotW;
    const yScale = (val) => padding.top + plotH - ((val - yMin) / (yMax - yMin)) * plotH;

    // Grid & Y labels
    let gridSvg = '';
    const numYSteps = 5;
    for (let s = 0; s <= numYSteps; s++) {
      const yVal = yMin + (s / numYSteps) * (yMax - yMin);
      const gy = yScale(yVal);
      gridSvg += `
        <line x1="${padding.left}" y1="${gy}" x2="${width - padding.right}" y2="${gy}" stroke="#E2E8F0" stroke-dasharray="3,3" />
        <text x="${padding.left - 8}" y="${gy + 4}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="end">$${Math.round(yVal).toLocaleString()}</text>
      `;
    }

    // X labels (Years / Months)
    let xLabelsSvg = '';
    const stepMonths = years >= 5 ? 12 : 6;
    const totalMonths = years * 12;
    for (let m = 0; m <= totalMonths; m += stepMonths) {
      const period = Math.round((m / 12) * 252);
      const gx = xScale(period);
      const labelStr = m === 0 ? 'T0' : `+${m} mois (${(m / 12).toFixed(m % 12 === 0 ? 0 : 1)}A)`;
      xLabelsSvg += `
        <line x1="${gx}" y1="${padding.top}" x2="${gx}" y2="${height - padding.bottom}" stroke="#E2E8F0" stroke-dasharray="3,3" />
        <text x="${gx}" y="${height - padding.bottom + 18}" fill="#64748B" font-size="10" font-family="JetBrains Mono" text-anchor="middle">${labelStr}</text>
      `;
    }

    // Baseline (Initial capital)
    const baseGy = yScale(initCap);
    const baselineSvg = `
      <line x1="${padding.left}" y1="${baseGy}" x2="${width - padding.right}" y2="${baseGy}" stroke="#94A3B8" stroke-dasharray="4,4" stroke-width="1.5" />
      <text x="${width - padding.right - 6}" y="${baseGy - 6}" fill="#64748B" font-size="9.5" font-family="JetBrains Mono" text-anchor="end">Capital Initial ($${initCap.toLocaleString()})</text>
    `;

    // Polygons: P5-P95 and P25-P75
    let p5_95_upper = `M ${xScale(0)} ${yScale(initCap)}`;
    let p5_95_lower = '';
    let p25_75_upper = `M ${xScale(0)} ${yScale(initCap)}`;
    let p25_75_lower = '';
    let medianPathD = `M ${xScale(0)} ${yScale(initCap)}`;

    trajectories.forEach((pt) => {
      const gx = xScale(pt.period);
      p5_95_upper += ` L ${gx} ${yScale(pt.p95)}`;
      p5_95_lower = ` L ${gx} ${yScale(pt.p5)}` + p5_95_lower;

      p25_75_upper += ` L ${gx} ${yScale(pt.p75)}`;
      p25_75_lower = ` L ${gx} ${yScale(pt.p25)}` + p25_75_lower;

      medianPathD += ` L ${gx} ${yScale(pt.p50)}`;
    });

    const p5_95_path = p5_95_upper + p5_95_lower + ` L ${xScale(0)} ${yScale(initCap)} Z`;
    const p25_75_path = p25_75_upper + p25_75_lower + ` L ${xScale(0)} ${yScale(initCap)} Z`;

    this.svgFanChart.innerHTML = `
      <defs>
        <linearGradient id="fan95Grad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#2563EB" stop-opacity="0.15"/>
          <stop offset="100%" stop-color="#2563EB" stop-opacity="0.04"/>
        </linearGradient>
        <linearGradient id="fan75Grad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#2563EB" stop-opacity="0.30"/>
          <stop offset="100%" stop-color="#2563EB" stop-opacity="0.10"/>
        </linearGradient>
      </defs>
      ${gridSvg}
      ${xLabelsSvg}
      ${baselineSvg}
      <path d="${p5_95_path}" fill="url(#fan95Grad)" stroke="none" />
      <path d="${p25_75_path}" fill="url(#fan75Grad)" stroke="none" />
      <path d="${medianPathD}" fill="none" stroke="#2563EB" stroke-width="2.5" stroke-linecap="round" />
    `;

    // Tooltip interaction
    this.svgFanChart.onmousemove = (e) => {
      const rect = this.svgFanChart.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      if (mouseX < padding.left || mouseX > width - padding.right) {
        this.fanTooltip.classList.add('hidden');
        return;
      }
      const fraction = (mouseX - padding.left) / plotW;
      const targetPeriod = fraction * totalPeriods;
      let closestPt = trajectories[0];
      let minDiff = Infinity;
      trajectories.forEach((pt) => {
        const diff = Math.abs(pt.period - targetPeriod);
        if (diff < minDiff) {
          minDiff = diff;
          closestPt = pt;
        }
      });
      if (closestPt) {
        const monthNum = Math.round((closestPt.period / 252) * 12);
        this.fanTooltip.innerHTML = `
          <strong>Mois +${monthNum} (${(closestPt.period / 252).toFixed(1)} ans)</strong><br/>
          P95 (Optimiste 5%): <strong style="color: #059669;">$${Math.round(closestPt.p95).toLocaleString()}</strong><br/>
          P75 (Quartile Sup): <strong>$${Math.round(closestPt.p75).toLocaleString()}</strong><br/>
          P50 (Médiane): <strong style="color: #2563EB;">$${Math.round(closestPt.p50).toLocaleString()}</strong><br/>
          P25 (Quartile Inf): <strong>$${Math.round(closestPt.p25).toLocaleString()}</strong><br/>
          P5 (Pire 5%): <strong style="color: #DC2626;">$${Math.round(closestPt.p5).toLocaleString()}</strong>
        `;
        this.fanTooltip.style.left = `${mouseX + 15}px`;
        this.fanTooltip.style.top = `${e.clientY - rect.top - 10}px`;
        this.fanTooltip.classList.remove('hidden');
      }
    };
    this.svgFanChart.onmouseleave = () => this.fanTooltip.classList.add('hidden');
  }

  renderBootstrapMetricsTable(metrics) {
    if (!this.bootstrapMetricsTbody || !metrics) return;
    this.bootstrapMetricsTbody.innerHTML = '';
    const isPctMetric = (m) => m.toLowerCase().includes('cagr') || m.toLowerCase().includes('drawdown') || m.toLowerCase().includes('volatility');

    metrics.forEach((row) => {
      const tr = document.createElement('tr');
      const isPct = isPctMetric(row.metric);
      const fmt = (v) => isPct ? `${(v * 100).toFixed(2)}%` : v.toFixed(2);
      const isNegativeBad = row.metric.toLowerCase().includes('drawdown');

      tr.innerHTML = `
        <td style="font-weight: 700; color: #0F172A;">${row.metric}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; font-weight: 600;">${fmt(row.mean)}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; color: #64748B;">${fmt(row.std)}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; color: ${isNegativeBad ? '#DC2626' : '#64748B'};">${fmt(row.p5)}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; color: #475569;">${fmt(row.p25)}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; font-weight: 700; color: #2563EB;">${fmt(row.p50)}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; color: #475569;">${fmt(row.p75)}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; color: #059669; font-weight: 600;">${fmt(row.p95)}</td>
      `;
      this.bootstrapMetricsTbody.appendChild(tr);
    });
  }

  renderCostSensitivityTable(sensitivities) {
    if (!this.costSensitivityTbody || !sensitivities || !sensitivities.length) return;
    this.costSensitivityTbody.innerHTML = '';
    const baseCagr = sensitivities[0].cagr;

    sensitivities.forEach((row) => {
      const tr = document.createElement('tr');
      const drag = baseCagr - row.cagr;
      const dragStr = drag > 0.0001 ? `-${(drag * 100).toFixed(2)}%` : '0.00%';
      const dragColor = drag > 0.01 ? '#DC2626' : (drag > 0.002 ? '#D97706' : '#059669');

      tr.innerHTML = `
        <td style="font-weight: 700; color: #0F172A; font-family: 'JetBrains Mono';">${row.cost_bps} bps</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; font-weight: 700; color: #059669;">+${(row.cagr * 100).toFixed(2)}%</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; font-weight: 600; color: #2563EB;">${row.sharpe_ratio.toFixed(2)}</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; color: #475569;">${(row.annual_volatility * 100).toFixed(2)}%</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; color: #DC2626;">${(row.max_drawdown * 100).toFixed(2)}%</td>
        <td class="text-right" style="font-family: 'JetBrains Mono'; font-weight: 700; color: ${dragColor};">${dragStr}</td>
      `;
      this.costSensitivityTbody.appendChild(tr);
    });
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

  async downloadTearsheet(format) {
    if (!this.state.currentResult) return;
    try {
      const response = await fetch('/api/tearsheet', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: this.state.currentResult.run_id, format }),
      });
      if (!response.ok) throw new Error('Échec de la génération du rapport');
      const content = await response.text();
      const extension = format === 'markdown' ? 'md' : 'json';
      const mediaType = format === 'markdown' ? 'text/markdown' : 'application/json';
      const file = new Blob([content], { type: mediaType });
      const url = URL.createObjectURL(file);
      const link = document.createElement('a');
      link.href = url;
      link.download = `portfolio-engine-tearsheet-${this.state.currentResult.run_id}.${extension}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error(err);
      this.tearsheetIframe.srcdoc = `<p style="color: red; padding: 20px;">Erreur : ${err.message}</p>`;
    }
  }

  async fetchMarketIndicators() {
    if (this.marketIndicatorsData) {
      this.renderMarketIndicators(this.marketIndicatorsData);
      return;
    }
    const status = document.getElementById('market-data-status');
    const groups = document.getElementById('market-indicator-groups');
    if (groups) {
      groups.innerHTML = '<div class="market-loading-state"><strong>Chargement des séries de marché…</strong><span>Les données locales et leurs disponibilités PIT sont vérifiées.</span></div>';
    }
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 45_000);
    try {
      const response = await fetch('/api/market-indicators', { signal: controller.signal });
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        const detail = payload?.detail || 'Échec du chargement des indicateurs de marché';
        const message = detail.includes('DuckDB database lock')
          ? "La base de données est déjà utilisée par une autre instance locale. Fermez-la ou démarrez l'application avec une base distincte."
          : detail;
        throw new Error(message);
      }
      this.marketIndicatorsData = await response.json();
      this.renderMarketIndicators(this.marketIndicatorsData);
    } catch (error) {
      console.error(error);
      if (status) status.textContent = 'Données indisponibles';
      if (groups) {
        const message = error instanceof DOMException && error.name === 'AbortError'
          ? "Le chargement dépasse 45 secondes. Vérifiez la connexion aux fournisseurs de données, puis réessayez."
          : error instanceof Error
            ? error.message
            : 'Une erreur inattendue est survenue.';
        groups.innerHTML = `<div class="market-empty-state market-error-state"><strong>Chargement impossible</strong><span>${this.escapeHtml(message)}</span></div>`;
      }
    } finally {
      window.clearTimeout(timeoutId);
    }
  }

  renderMarketIndicators(data) {
    const status = document.getElementById('market-data-status');
    const asOf = document.getElementById('market-as-of');
    const summary = document.getElementById('market-summary');
    const groups = document.getElementById('market-indicator-groups');
    const catalog = document.getElementById('market-indicator-catalog');
    const sourceNote = document.getElementById('market-source-note');
    const marketGroups = data.groups || [];
    const statusLabels = {
      research_only: 'Recherche descriptive',
      pit_bce: 'PIT BCE',
      pit_cboe: 'PIT Cboe',
      pit_vix_research_sp500: 'PIT Cboe · S&P 500 descriptif',
    };
    const signedKeys = /return|momentum|distance_sma|slope|ma_cross|acceleration|drawdown|zscore|estr_change|curve_.*change/;
    const formatMetric = (item) => {
      if (!Number.isFinite(item.value)) return '—';
      const isPercentile = String(item.key || '').includes('percentile');
      const isDecimalPercentage = ['%', '% annualisé'].includes(item.unit || '');
      const value = isDecimalPercentage && !isPercentile ? item.value * 100 : item.value;
      return `${value.toFixed(2)} ${item.unit || ''}`.trim();
    };
    const valueTone = (item) => {
      if (!Number.isFinite(item.value)) return 'unavailable';
      if (signedKeys.test(String(item.key || ''))) return item.value < 0 ? 'negative' : item.value > 0 ? 'positive' : '';
      if ((String(item.key || '').includes('percentile') && item.value >= 80)
        || (String(item.key || '').startsWith('rsi_') && (item.value >= 70 || item.value <= 30))) return 'caution';
      return '';
    };
    const meter = (item) => {
      const key = String(item.key || '');
      if (!Number.isFinite(item.value) || !(key.includes('percentile') || key.startsWith('rsi_'))) return '';
      const width = Math.max(0, Math.min(100, item.value));
      return `<div class="market-meter" aria-label="Position visuelle : ${width.toFixed(0)} sur 100"><span style="width:${width}%"></span></div>`;
    };
    const zone = (item) => item.zone
      ? `<span class="market-zone market-zone-${item.zone.tone}" title="${item.zone.description}">${item.zone.label}</span>`
      : '';
    if (status) status.textContent = data.status === 'available' ? 'Données disponibles' : 'Données partielles';
    if (asOf) asOf.textContent = data.as_of ? new Date(data.as_of).toLocaleString('fr-FR') : '—';
    if (summary) {
      const sections = data.summary || [];
      summary.innerHTML = sections.map((section) => {
        const sectionMetrics = section.metrics || [];
        const freshness = section.as_of ? new Date(section.as_of).toLocaleString('fr-FR') : 'Indisponible';
        const metrics = sectionMetrics.map((item) => `<article class="market-research-metric"><span class="market-metric-label">${item.label}</span><strong class="market-research-value">${formatMetric(item)}</strong>${zone(item)}<span class="market-metric-note">${item.note}</span></article>`).join('');
        return `<article class="market-research-section"><header><div><h3>${section.title}</h3><p>${section.description}</p></div><div class="market-research-provenance"><span>${section.source}</span><strong>${freshness}</strong></div></header><div class="market-research-metrics">${metrics || '<div class="market-empty-state">Métriques indisponibles.</div>'}</div></article>`;
      }).join('');
    }
    if (groups) {
      groups.innerHTML = marketGroups.map((group) => {
        const metrics = group.metrics || [];
        const rows = metrics.length ? metrics.map((item) => {
          return `<article class="market-metric"><div class="market-metric-label">${item.label}</div><strong class="market-metric-value ${valueTone(item)}">${formatMetric(item)}</strong>${zone(item)}${meter(item)}<div class="market-metric-note">${item.note}</div></article>`;
        }).join('') : `<div class="market-empty-state">${group.empty_reason}</div>`;
        const label = statusLabels[group.status] || 'Qualité documentée';
        const count = metrics.length === 1 ? '1 métrique' : `${metrics.length} métriques`;
        return `<article class="split-card market-group-card"><header class="market-group-header"><div><h3 class="market-group-title">${group.title}</h3><div class="market-group-kicker">${label}</div></div><span class="market-group-count">${count}</span></header><div class="market-metric-grid">${rows}</div></article>`;
      }).join('');
    }
    if (catalog) catalog.innerHTML = (data.catalog || []).map((item) => `<div class="market-catalog-item">${item}</div>`).join('');
    if (sourceNote) sourceNote.textContent = data.source_note || '';
  }

  async fetchMacroRegimes() {
    if (this.macroData) {
      this.renderMacroRegimes(this.macroData);
      return;
    }
    try {
      if (this.macroActiveRegimeName) {
        this.macroActiveRegimeName.textContent = 'Chargement FRED...';
      }
      const res = await fetch('/api/macro-regimes');
      if (!res.ok) throw new Error('Échec du chargement des indicateurs macroéconomiques');
      const data = await res.json();
      this.macroData = data;
      this.renderMacroRegimes(data);
    } catch (err) {
      console.error(err);
      if (this.macroActiveRegimeName) {
        this.macroActiveRegimeName.textContent = 'Indisponible';
        this.macroActiveRegimeName.style.color = '#DC2626';
      }
      if (this.macroLatestDate) this.macroLatestDate.textContent = 'Indisponible';
    }
  }

  async refreshMacroDeepHistory() {
    const btn = document.getElementById('btn-refresh-macro-deep');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<span>Vérification des millésimes ALFRED...</span>';
    }
    try {
      const res = await fetch('/api/macro-regimes/refresh?start_year=1960', { method: 'POST' });
      if (!res.ok) throw new Error('Échec du rafraîchissement');
      const data = await res.json();
      if (data.status === 'REQUIRES_EXPLICIT_VINTAGES') {
        if (btn) {
          btn.disabled = false;
          btn.innerHTML = '<span>Millésimes ALFRED requis</span>';
        }
        return;
      }
      if (data.status !== 'COMPLETED') {
        throw new Error(data.message || 'Millésimes ALFRED requis');
      }
      this.macroData = null;
      await this.fetchMacroRegimes();
      if (btn) {
        btn.innerHTML = `<span>✓ ${Number(data.total_points_loaded || 0).toLocaleString()} obs Point-in-Time</span>`;
        setTimeout(() => {
          btn.disabled = false;
          btn.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg> Historique PIT : millésimes requis';
        }, 4000);
      }
    } catch (err) {
      console.error(err);
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<span>Erreur synchronisation</span>';
      }
    }
  }

  renderMacroRegimes(data) {
    if (!data) return;
    const formatNumber = (value, digits = 2, suffix = '') => (
      Number.isFinite(value) ? `${value.toFixed(digits)}${suffix}` : '—'
    );
    const formatSigned = (value, digits = 2, suffix = '') => (
      Number.isFinite(value) ? `${value >= 0 ? '+' : ''}${value.toFixed(digits)}${suffix}` : '—'
    );

    // 1. Header Badges & Scores
    if (this.macroStressBadge) {
      if (data.financial_stress_alert === null || data.financial_stress_alert === undefined) {
        this.macroStressBadge.textContent = 'Données macro incomplètes';
        this.macroStressBadge.style.background = 'rgba(148, 163, 184, 0.15)';
        this.macroStressBadge.style.color = '#94a3b8';
        this.macroStressBadge.style.borderColor = 'rgba(148, 163, 184, 0.3)';
      } else if (data.financial_stress_alert) {
        this.macroStressBadge.textContent = '⚠️ Alerte Stress Financier (HY / Vol)';
        this.macroStressBadge.style.background = 'rgba(239, 68, 68, 0.15)';
        this.macroStressBadge.style.color = '#ef4444';
        this.macroStressBadge.style.borderColor = 'rgba(239, 68, 68, 0.3)';
      } else {
        this.macroStressBadge.textContent = 'Conditions Sereines';
        this.macroStressBadge.style.background = 'rgba(16, 185, 129, 0.15)';
        this.macroStressBadge.style.color = '#10b981';
        this.macroStressBadge.style.borderColor = 'rgba(16, 185, 129, 0.3)';
      }
    }

    if (this.macroGrowthScore) {
      const gs = data.growth_score;
      this.macroGrowthScore.textContent = `${formatSigned(gs)} (${data.growth_status})`;
      this.macroGrowthScore.style.color = Number.isFinite(gs) && gs >= 0 ? '#10b981' : '#94a3b8';
    }

    if (this.macroInflationScore) {
      const is = data.inflation_score;
      this.macroInflationScore.textContent = `${formatSigned(is)} (${data.inflation_status})`;
      this.macroInflationScore.style.color = Number.isFinite(is) && is >= 0 ? '#f59e0b' : '#94a3b8';
    }

    if (this.macroActiveRegimeName) {
      this.macroActiveRegimeName.textContent = data.quadrant_label;
      this.macroActiveRegimeName.style.color = '#2563EB';
    }

    if (this.macroLatestDate) {
      const dates = (data.indicators || []).map((indicator) => indicator.latest_date).filter(Boolean);
      this.macroLatestDate.textContent = dates.length ? dates.sort().at(-1) : '—';
    }

    // 2. Scorecards (6 Key Indicators)
    if (this.macroScorecards.t10y2y && this.macroScorecards.t10y2y.val) {
      const v = data.yield_curve_spread_10y_2y;
      this.macroScorecards.t10y2y.val.textContent = formatSigned(v, 2, '%');
      this.macroScorecards.t10y2y.val.style.color = Number.isFinite(v) ? (v < 0 ? '#DC2626' : '#059669') : '#94a3b8';
      
      const t10Ind = (data.indicators || []).find((i) => i.series_id === 'T10Y2Y');
      if (t10Ind) {
        this.macroScorecards.t10y2y.status.textContent = t10Ind.status_label;
        this.macroScorecards.t10y2y.status.style.color = t10Ind.status_color;
        const chg = t10Ind.change_1y;
        this.macroScorecards.t10y2y.chg.textContent = formatSigned(chg, 2, '%');
      }
    }

    if (this.macroScorecards.dfii10 && this.macroScorecards.dfii10.val) {
      const v = data.real_yield_10y;
      this.macroScorecards.dfii10.val.textContent = formatSigned(v, 2, '%');
      this.macroScorecards.dfii10.val.style.color = !Number.isFinite(v) ? '#94a3b8' : (v > 2.0 ? '#D97706' : (v < 0 ? '#DC2626' : '#059669'));
      
      const dfiiInd = (data.indicators || []).find((i) => i.series_id === 'DFII10');
      if (dfiiInd) {
        this.macroScorecards.dfii10.status.textContent = dfiiInd.status_label;
        this.macroScorecards.dfii10.status.style.color = dfiiInd.status_color;
        const chg = dfiiInd.change_1y;
        this.macroScorecards.dfii10.chg.textContent = formatSigned(chg, 2, '%');
      }
    }

    if (this.macroScorecards.hy && this.macroScorecards.hy.val) {
      const v = data.credit_spread_hy;
      this.macroScorecards.hy.val.textContent = formatNumber(v, 2, '%');
      this.macroScorecards.hy.val.style.color = !Number.isFinite(v) ? '#94a3b8' : (v > 5.0 ? '#DC2626' : '#059669');
      
      const hyInd = (data.indicators || []).find((i) => i.series_id === 'BAMLH0A0HYM2');
      if (hyInd) {
        this.macroScorecards.hy.status.textContent = hyInd.status_label;
        this.macroScorecards.hy.status.style.color = hyInd.status_color;
        const chg = hyInd.change_1y;
        this.macroScorecards.hy.chg.textContent = formatSigned(chg, 2, '%');
      }
    }

    if (this.macroScorecards.cpi && this.macroScorecards.cpi.val) {
      const v = data.cpi_inflation_yoy;
      this.macroScorecards.cpi.val.textContent = formatSigned(v, 2, '%');
      this.macroScorecards.cpi.val.style.color = !Number.isFinite(v) ? '#94a3b8' : (v > 3.2 ? '#D97706' : '#059669');
      this.macroScorecards.cpi.status.textContent = data.inflation_status;
      this.macroScorecards.cpi.status.style.color = !Number.isFinite(v) ? '#94a3b8' : (v > 3.2 ? '#D97706' : '#059669');
      
      const cpiInd = (data.indicators || []).find((i) => i.series_id === 'CPIAUCSL');
      if (cpiInd) {
        const chg = cpiInd.change_1y;
        this.macroScorecards.cpi.chg.textContent = formatSigned(chg, 1, ' pts');
      }
    }

    if (this.macroScorecards.fedfunds && this.macroScorecards.fedfunds.val) {
      const v = data.fed_funds_rate;
      this.macroScorecards.fedfunds.val.textContent = formatNumber(v, 2, '%');
      const ffInd = (data.indicators || []).find((i) => i.series_id === 'FEDFUNDS');
      if (ffInd) {
        this.macroScorecards.fedfunds.status.textContent = ffInd.status_label;
        this.macroScorecards.fedfunds.status.style.color = ffInd.status_color;
        const chg = ffInd.change_1y;
        this.macroScorecards.fedfunds.chg.textContent = formatSigned(chg, 2, '%');
      }
    }

    if (this.macroScorecards.vix && this.macroScorecards.vix.val) {
      const v = data.vix_index;
      this.macroScorecards.vix.val.textContent = formatNumber(v, 1, ' Pts');
      const vixInd = (data.indicators || []).find((i) => i.series_id === 'VIXCLS');
      if (vixInd) {
        this.macroScorecards.vix.status.textContent = vixInd.status_label;
        this.macroScorecards.vix.status.style.color = vixInd.status_color;
        const chg = vixInd.change_1y;
        this.macroScorecards.vix.chg.textContent = formatSigned(chg, 1, ' pts');
      }
    }

    // 3. Dalio 2x2 Quadrants Highlighting
    Object.keys(this.quadrantCards).forEach((qKey) => {
      const card = this.quadrantCards[qKey];
      if (card) {
        card.classList.remove('active-quadrant');
        const banner = card.querySelector('.quadrant-active-banner');
        if (banner) banner.classList.add('hidden');
      }
    });

    const activeCard = this.quadrantCards[data.active_quadrant];
    if (activeCard) {
      activeCard.classList.add('active-quadrant');
      const banner = activeCard.querySelector('.quadrant-active-banner');
      if (banner) banner.classList.remove('hidden');
    }

    // 4. Update Portfolio Macro Sensitivities
    this.updateMacroPortfolioSensitivities();

    // 5. Render Full 20 Indicators Catalog Table
    if (this.macroIndicatorsTbody && data.indicators) {
      this.macroIndicatorsTbody.innerHTML = data.indicators.map((ind) => {
        const mChg = ind.change_1m;
        const yChg = ind.change_1y;
        const mSign = mChg > 0 ? '+' : '';
        const ySign = yChg > 0 ? '+' : '';
        const mColor = !Number.isFinite(mChg) || Math.abs(mChg) < 0.001 ? 'var(--text-muted)' : (mChg > 0 ? '#10b981' : '#ef4444');
        const yColor = !Number.isFinite(yChg) || Math.abs(yChg) < 0.001 ? 'var(--text-muted)' : (yChg > 0 ? '#10b981' : '#ef4444');
        
        let freshnessBadge = ind.latest_date || '—';
        let freshBg = 'rgba(100, 116, 139, 0.1)';
        let freshCol = 'var(--text-secondary)';
        if (Number.isFinite(ind.data_freshness_days) && ind.data_freshness_days <= 7) {
          freshnessBadge = `J-${ind.data_freshness_days}`;
          freshBg = 'rgba(16, 185, 129, 0.15)';
          freshCol = '#10b981';
        } else if (Number.isFinite(ind.data_freshness_days) && ind.data_freshness_days <= 45) {
          freshnessBadge = `${ind.latest_date.slice(0, 7)}`;
          freshBg = 'rgba(59, 130, 246, 0.12)';
          freshCol = '#3b82f6';
        }

        return `
          <tr data-family="${ind.category}">
            <td>
              <div style="display: flex; flex-direction: column;">
                <strong style="color: var(--text-primary); font-size: 13px;">${ind.name}</strong>
                <span style="font-size: 11px; color: var(--text-muted); font-family: var(--font-mono);">${ind.series_id} · ${ind.source}</span>
              </div>
            </td>
            <td>
              <span class="badge" style="background: rgba(59, 130, 246, 0.1); color: #3b82f6; font-size: 11px; padding: 2px 8px; border-radius: 9999px;">${ind.category}</span>
            </td>
            <td style="text-align: center; font-size: 12px; color: var(--text-secondary);">${ind.frequency}</td>
            <td style="text-align: right; font-weight: 700; font-family: var(--font-mono); font-size: 13.5px; color: var(--text-primary);">${formatNumber(ind.latest_value)} ${ind.latest_value === null ? '' : ind.unit}</td>
            <td style="text-align: right; font-family: var(--font-mono); font-size: 12px; color: ${mColor};">${Number.isFinite(mChg) ? `${mSign}${mChg.toFixed(2)}` : '—'}</td>
            <td style="text-align: right; font-family: var(--font-mono); font-size: 12px; color: ${yColor};">${Number.isFinite(yChg) ? `${ySign}${yChg.toFixed(2)}` : '—'}</td>
            <td>
              <span class="macro-badge" style="color: ${ind.status_color}; border: 1px solid ${ind.status_color}44; background: ${ind.status_color}18; font-size: 11px; padding: 2px 8px; border-radius: 6px;">${ind.status_label}</span>
            </td>
            <td style="font-size: 11px; line-height: 1.35; color: var(--text-secondary); max-width: 190px;">${ind.availability_note || 'Publication selon la fréquence de la série.'}</td>
            <td style="text-align: center;">
              <span title="Dernière observation : ${ind.latest_date}" style="font-size: 11px; font-weight: 600; padding: 2px 7px; border-radius: 4px; background: ${freshBg}; color: ${freshCol};">${freshnessBadge}</span>
            </td>
          </tr>
        `;
      }).join('');
      this.filterMacroIndicatorsTable();
    }

    // 6. Render Multi-indicator historical chart
    if (data.indicators) {
      this.renderMacroChart(data.indicators);
    }
  }

  filterMacroIndicatorsTable() {
    if (!this.macroIndicatorsTbody) return;
    const filter = this.activeMacroFamily || 'ALL';
    const rows = this.macroIndicatorsTbody.querySelectorAll('tr');
    rows.forEach((row) => {
      const rowFamily = row.dataset.family;
      row.style.display = (filter === 'ALL' || rowFamily === filter) ? '' : 'none';
    });
  }

  updateMacroPortfolioSensitivities() {
    if (!this.macroSensRates || !this.macroSensInflation || !this.macroSensCredit || !this.macroSensVol) return;
    
    let weights = [];
    if (this.state && this.state.currentResult && this.state.currentResult.weights) {
      weights = this.state.currentResult.weights;
    } else if (this.state && this.state.assetRows && this.state.assetRows.length) {
      const rows = this.state.assetRows;
      const totalW = rows.reduce((acc, r) => acc + (r.targetWeight ?? 1 / rows.length), 0) || 1;
      weights = rows.map((r) => ({
        ticker: r.ticker,
        weight: (r.targetWeight ?? 1 / rows.length) / totalW,
      }));
    }

    if (!weights.length) {
      this.macroSensRates.textContent = 'Non configuré';
      this.macroSensInflation.textContent = 'Non configuré';
      this.macroSensCredit.textContent = 'Non configuré';
      this.macroSensVol.textContent = 'Non configuré';
      return;
    }

    const bondTickers = new Set(['TLT', 'IEF', 'SHY', 'BND', 'AGG', 'GOVT', 'VGIT', 'VGLT', 'BIL']);
    const tipsTickers = new Set(['TIPS', 'VTIP', 'STIP', 'TIP']);
    const inflCommoditiesTickers = new Set(['GLD', 'IAU', 'SLV', 'DBC', 'GSG', 'PDBC', 'USO', 'XLE']);
    const creditTickers = new Set(['HYG', 'JNK', 'LQD', 'VCIT', 'VCLT', 'EMB', 'BKLN']);

    let bondWeight = 0;
    let tipsWeight = 0;
    let commodityWeight = 0;
    let equityWeight = 0;
    let creditWeight = 0;

    weights.forEach((w) => {
      const t = (w.ticker || '').toUpperCase();
      const wt = w.weight || 0;
      if (bondTickers.has(t)) bondWeight += wt;
      else if (tipsTickers.has(t)) tipsWeight += wt;
      else if (inflCommoditiesTickers.has(t)) commodityWeight += wt;
      else if (creditTickers.has(t)) creditWeight += wt;
      else equityWeight += wt;
    });

    // 1. Taux Réels 10Y (TIPS) Sensitivity
    if (bondWeight > 0.40) {
      this.macroSensRates.textContent = 'Sensible (Duration longue)';
      this.macroSensRates.style.color = '#ef4444';
    } else if (bondWeight > 0.15 || tipsWeight > 0.15) {
      this.macroSensRates.textContent = 'Équilibrée (Duration modérée)';
      this.macroSensRates.style.color = '#38bdf8';
    } else {
      this.macroSensRates.textContent = 'Faible (Prédominance actions)';
      this.macroSensRates.style.color = '#10b981';
    }

    // 2. Inflation (CPI) Hedging
    const inflHedge = commodityWeight + tipsWeight;
    if (inflHedge >= 0.20) {
      this.macroSensInflation.textContent = 'Excellente Couverture (Actifs réels)';
      this.macroSensInflation.style.color = '#10b981';
    } else if (inflHedge >= 0.08) {
      this.macroSensInflation.textContent = 'Couverture Modérée';
      this.macroSensInflation.style.color = '#38bdf8';
    } else {
      this.macroSensInflation.textContent = 'Vulnérable aux Chocs de Prix';
      this.macroSensInflation.style.color = '#f59e0b';
    }

    // 3. Spreads Crédit (HY)
    const riskCredit = creditWeight + equityWeight;
    if (creditWeight > 0.25 || riskCredit > 0.75) {
      this.macroSensCredit.textContent = 'Exposition Significative';
      this.macroSensCredit.style.color = '#f59e0b';
    } else if (bondWeight > 0.45) {
      this.macroSensCredit.textContent = 'Faible (Refuge souverain)';
      this.macroSensCredit.style.color = '#10b981';
    } else {
      this.macroSensCredit.textContent = 'Exposition Modérée';
      this.macroSensCredit.style.color = '#38bdf8';
    }

    // 4. Volatilité (VIX)
    const vol = this.state?.currentResult?.kpis?.annual_volatility;
    if (vol !== undefined) {
      if (vol > 0.18) {
        this.macroSensVol.textContent = 'Bêta Élevé (Forte sensibilité)';
        this.macroSensVol.style.color = '#ef4444';
      } else if (vol > 0.10) {
        this.macroSensVol.textContent = 'Bêta Standard (Modéré)';
        this.macroSensVol.style.color = '#38bdf8';
      } else {
        this.macroSensVol.textContent = 'Défensif (Amortisseur VIX)';
        this.macroSensVol.style.color = '#10b981';
      }
    } else {
      if (equityWeight > 0.60) {
        this.macroSensVol.textContent = 'Bêta Élevé (Profil actions)';
        this.macroSensVol.style.color = '#ef4444';
      } else {
        this.macroSensVol.textContent = 'Bêta Modéré (Multi-actifs)';
        this.macroSensVol.style.color = '#10b981';
      }
    }
  }

  renderMacroChart(indicators) {
    if (!this.svgMacroChart || !indicators || !indicators.length) return;

    // Filter enabled series across 6 available indicators
    const seriesConfigs = [
      { id: 'T10Y2Y', color: '#2563EB', strokeWidth: 2.2, label: 'Courbe 10Y-2Y (%)' },
      { id: 'DFII10', color: '#06B6D4', strokeWidth: 2.0, label: 'Taux Réel 10Y TIPS (%)' },
      { id: 'BAMLH0A0HYM2', color: '#F59E0B', strokeWidth: 2.0, label: 'Spread HY US (%)' },
      { id: 'FEDFUNDS', color: '#7C3AED', strokeWidth: 2.0, label: 'FED Funds (%)' },
      { id: 'CPIAUCSL', color: '#D97706', strokeWidth: 2.0, label: 'CPI (Indice)' },
      { id: 'VIXCLS', color: '#DC2626', strokeWidth: 1.8, label: 'VIX (Pts)' },
    ];

    const activeSeriesList = [];
    seriesConfigs.forEach((cfg) => {
      const toggle = this.macroToggles[cfg.id];
      if (toggle && toggle.checked) {
        const ind = indicators.find((i) => i.series_id === cfg.id);
        if (ind && ind.timeseries && ind.timeseries.length > 0) {
          activeSeriesList.push({
            ...cfg,
            data: ind.timeseries,
          });
        }
      }
    });

    this.svgMacroChart.innerHTML = '';
    if (activeSeriesList.length === 0) {
      this.svgMacroChart.innerHTML = '<text x="480" y="160" fill="#64748B" font-size="13" text-anchor="middle">Aucune série sélectionnée</text>';
      return;
    }

    const width = 960;
    const height = 320;
    const padding = { top: 25, right: 35, bottom: 35, left: 55 };
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    // Find date range
    const allDates = [];
    activeSeriesList.forEach((s) => {
      s.data.forEach((pt) => allDates.push(pt.date));
    });
    const uniqueDates = Array.from(new Set(allDates)).sort();
    if (uniqueDates.length < 2) return;

    // Draw Background & Gridlines
    for (let i = 0; i <= 4; i++) {
      const y = padding.top + (plotH / 4) * i;
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', padding.left);
      line.setAttribute('y1', y);
      line.setAttribute('x2', width - padding.right);
      line.setAttribute('y2', y);
      line.setAttribute('stroke', '#E2E8F0');
      line.setAttribute('stroke-dasharray', '3,3');
      line.setAttribute('stroke-width', '1');
      this.svgMacroChart.appendChild(line);
    }

    // Time X scale mapping
    const getX = (dateStr) => {
      const idx = uniqueDates.indexOf(dateStr);
      if (idx === -1) return padding.left;
      return padding.left + (idx / (uniqueDates.length - 1)) * plotW;
    };

    // Draw zero-line if 10Y2Y is active
    const t10Series = activeSeriesList.find((s) => s.id === 'T10Y2Y');
    if (t10Series) {
      const minV = Math.min(...t10Series.data.map((d) => d.value));
      const maxV = Math.max(...t10Series.data.map((d) => d.value));
      if (minV < 0 && maxV > 0) {
        const zeroFrac = (0 - minV) / (maxV - minV || 1);
        const zeroY = padding.top + plotH - zeroFrac * plotH;
        const zeroLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        zeroLine.setAttribute('x1', padding.left);
        zeroLine.setAttribute('y1', zeroY);
        zeroLine.setAttribute('x2', width - padding.right);
        zeroLine.setAttribute('y2', zeroY);
        zeroLine.setAttribute('stroke', '#DC2626');
        zeroLine.setAttribute('stroke-width', '1.2');
        zeroLine.setAttribute('stroke-dasharray', '4,2');
        this.svgMacroChart.appendChild(zeroLine);
      }
    }

    // Draw Each Active Series
    activeSeriesList.forEach((s) => {
      const vals = s.data.map((d) => d.value);
      const minVal = Math.min(...vals);
      const maxVal = Math.max(...vals);
      const valSpan = maxVal - minVal || 1;

      const pts = s.data
        .map((d) => {
          const x = getX(d.date);
          const y = padding.top + plotH - ((d.value - minVal) / valSpan) * plotH;
          return `${x.toFixed(1)},${y.toFixed(1)}`;
        })
        .join(' ');

      const polyline = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
      polyline.setAttribute('points', pts);
      polyline.setAttribute('fill', 'none');
      polyline.setAttribute('stroke', s.color);
      polyline.setAttribute('stroke-width', s.strokeWidth.toString());
      polyline.setAttribute('stroke-linejoin', 'round');
      polyline.setAttribute('stroke-linecap', 'round');
      this.svgMacroChart.appendChild(polyline);
    });

    // Date X-Axis labels
    const stepCount = 5;
    for (let i = 0; i <= stepCount; i++) {
      const idx = Math.min(uniqueDates.length - 1, Math.floor((i / stepCount) * (uniqueDates.length - 1)));
      const dStr = uniqueDates[idx];
      const x = padding.left + (idx / (uniqueDates.length - 1)) * plotW;

      const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      txt.setAttribute('x', x.toString());
      txt.setAttribute('y', (height - 12).toString());
      txt.setAttribute('fill', '#64748B');
      txt.setAttribute('font-size', '10.5');
      txt.setAttribute('font-family', 'Inter, sans-serif');
      txt.setAttribute('text-anchor', i === 0 ? 'start' : (i === stepCount ? 'end' : 'middle'));
      txt.textContent = dStr.substring(0, 7);
      this.svgMacroChart.appendChild(txt);
    }

    // Interactive Hover Tracking Line & Tooltip
    this.svgMacroChart.onmousemove = (e) => {
      const rect = this.svgMacroChart.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      if (mouseX < padding.left || mouseX > width - padding.right) {
        this.macroTooltip.classList.add('hidden');
        return;
      }
      const fraction = (mouseX - padding.left) / plotW;
      const targetIdx = Math.min(uniqueDates.length - 1, Math.max(0, Math.round(fraction * (uniqueDates.length - 1))));
      const targetDate = uniqueDates[targetIdx];

      let tooltipHtml = `<strong>Date : ${targetDate}</strong><br/>`;
      activeSeriesList.forEach((s) => {
        const pt = s.data.find((d) => d.date === targetDate);
        if (pt) {
          tooltipHtml += `<span style="color: ${s.color}; font-weight: 600;">${s.label}: ${pt.value.toFixed(2)}</span><br/>`;
        }
      });

      this.macroTooltip.innerHTML = tooltipHtml;
      this.macroTooltip.style.left = `${mouseX + 15}px`;
      this.macroTooltip.style.top = `${e.clientY - rect.top - 10}px`;
      this.macroTooltip.classList.remove('hidden');
    };

    this.svgMacroChart.onmouseleave = () => this.macroTooltip.classList.add('hidden');
  }

  // ==========================================================================
  // FEAR & GREED (CNN) & VIX INTERACTIVE METHODS
  // ==========================================================================

  async fetchFearAndGreed(period = '1Y') {
    try {
      const res = await fetch(`/api/fear-and-greed?period=${encodeURIComponent(period)}`);
      if (!res.ok) throw new Error('Échec du chargement du Fear & Greed');
      const data = await res.json();
      this.fgData = data;
      this.renderFearAndGreed(data);
    } catch (err) {
      console.error('Error fetching Fear and Greed:', err);
    }
  }

  getFgRatingMeta(score) {
    if (score < 25) return { label: 'Extreme Fear', color: '#ef4444' };
    if (score < 45) return { label: 'Fear', color: '#f97316' };
    if (score <= 55) return { label: 'Neutral', color: '#eab308' };
    if (score <= 75) return { label: 'Greed', color: '#84cc16' };
    return { label: 'Extreme Greed', color: '#10b981' };
  }

  renderFearAndGreed(data) {
    if (!data) return;

    // 1. Current Score & Rating
    const valCurrent = document.getElementById('fg-val-current');
    const badgeCurrent = document.getElementById('fg-badge-current');
    const prevCloseEl = document.getElementById('fg-val-prev-close');
    const needleEl = document.getElementById('fg-cursor-needle');

    if (valCurrent) valCurrent.textContent = Math.round(data.current_score);
    if (badgeCurrent) {
      badgeCurrent.textContent = data.current_rating_label;
      badgeCurrent.style.background = `${data.rating_color}22`;
      badgeCurrent.style.color = data.rating_color;
      badgeCurrent.style.border = `1px solid ${data.rating_color}66`;
    }
    if (prevCloseEl) {
      prevCloseEl.textContent = data.previous_close !== null ? `${Math.round(data.previous_close)}/100` : '--';
    }

    // Needle position
    if (needleEl) {
      const clamped = Math.max(2, Math.min(98, data.current_score));
      needleEl.style.left = `${clamped}%`;
    }

    // 2. 7-Day Average
    const val7d = document.getElementById('fg-val-7d');
    const badge7d = document.getElementById('fg-badge-7d');
    const diff7d = document.getElementById('fg-diff-7d');
    if (val7d) val7d.textContent = Math.round(data.avg_7d);
    if (badge7d) {
      const rating7d = this.getFgRatingMeta(data.avg_7d);
      badge7d.textContent = rating7d.label;
      badge7d.style.background = `${rating7d.color}22`;
      badge7d.style.color = rating7d.color;
      badge7d.style.border = `1px solid ${rating7d.color}66`;
    }
    if (diff7d) {
      const delta7 = data.current_score - data.avg_7d;
      const sign = delta7 >= 0 ? '+' : '';
      diff7d.textContent = `${sign}${delta7.toFixed(1)} pts`;
      diff7d.style.color = delta7 >= 0 ? '#10b981' : '#ef4444';
    }

    // 3. 30-Day Average
    const val30d = document.getElementById('fg-val-30d');
    const badge30d = document.getElementById('fg-badge-30d');
    const diff30d = document.getElementById('fg-diff-30d');
    if (val30d) val30d.textContent = Math.round(data.avg_30d);
    if (badge30d) {
      const rating30d = this.getFgRatingMeta(data.avg_30d);
      badge30d.textContent = rating30d.label;
      badge30d.style.background = `${rating30d.color}22`;
      badge30d.style.color = rating30d.color;
      badge30d.style.border = `1px solid ${rating30d.color}66`;
    }
    if (diff30d) {
      const delta30 = data.current_score - data.avg_30d;
      const sign = delta30 >= 0 ? '+' : '';
      diff30d.textContent = `${sign}${delta30.toFixed(1)} pts`;
      diff30d.style.color = delta30 >= 0 ? '#10b981' : '#ef4444';
    }

    // 4. Observations count
    const obsCountEl = document.getElementById('fg-chart-obs-count');
    if (obsCountEl) {
      obsCountEl.textContent = `${data.observations_count || (data.history ? data.history.length : 0)} observations`;
    }

    // 5. Render Historical SVG Chart
    this.renderFgSvgChart(data.history || []);

    // 6. Render 7 Components
    const compContainer = document.getElementById('fg-components-list');
    if (compContainer && data.components && data.components.length > 0) {
      compContainer.innerHTML = data.components
        .map((comp) => {
          const meta = this.getFgRatingMeta(comp.score);
          return `
            <div class="fg-component-row">
              <div class="fg-comp-info">
                <div class="fg-comp-name">${comp.name}</div>
                <div class="fg-comp-desc">${comp.description}</div>
              </div>
              <div class="fg-comp-metrics" style="display: flex; align-items: center; gap: 8px; flex-shrink: 0;">
                <span style="font-family: var(--font-mono); font-weight: 700; font-size: 13.5px; color: ${meta.color};">
                  ${Math.round(comp.score)}<span style="font-size: 10.5px; color: var(--text-muted); font-weight: 400;">/100</span>
                </span>
                <span class="badge" style="font-size: 10px; padding: 2px 7px; background: ${meta.color}22; color: ${meta.color}; border: 1px solid ${meta.color}55; white-space: nowrap;">
                  ${meta.label}
                </span>
              </div>
            </div>
          `;
        })
        .join('');
    }
  }

  renderFgSvgChart(history) {
    if (!this.svgFgChart) return;
    this.svgFgChart.innerHTML = '';
    history = (history || []).filter((h) => h && h.score !== null && !isNaN(h.score));
    if (history.length < 2) {
      this.svgFgChart.innerHTML = '<text x="350" y="90" fill="#64748B" font-size="12" text-anchor="middle">Historique insuffisant</text>';
      return;
    }

    const width = 700;
    const height = 180;
    const padding = { top: 15, right: 35, bottom: 25, left: 35 };
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    const getY = (val) => padding.top + (1 - Math.max(0, Math.min(100, val)) / 100) * plotH;
    const getX = (idx) => padding.left + (idx / (history.length - 1)) * plotW;

    // Draw 5 background zone bands
    const zones = [
      { y1: 100, y2: 75, fill: 'rgba(16, 185, 129, 0.08)' },
      { y1: 75, y2: 55, fill: 'rgba(132, 204, 22, 0.06)' },
      { y1: 55, y2: 45, fill: 'rgba(234, 179, 8, 0.05)' },
      { y1: 45, y2: 25, fill: 'rgba(249, 115, 22, 0.06)' },
      { y1: 25, y2: 0, fill: 'rgba(239, 68, 68, 0.08)' },
    ];

    zones.forEach((z) => {
      const topY = getY(z.y1);
      const botY = getY(z.y2);
      const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      rect.setAttribute('x', padding.left.toString());
      rect.setAttribute('y', topY.toString());
      rect.setAttribute('width', plotW.toString());
      rect.setAttribute('height', (botY - topY).toString());
      rect.setAttribute('fill', z.fill);
      this.svgFgChart.appendChild(rect);
    });

    // Horizontal threshold lines (25, 45, 55, 75)
    [25, 45, 55, 75].forEach((level) => {
      const y = getY(level);
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', padding.left.toString());
      line.setAttribute('y1', y.toString());
      line.setAttribute('x2', (width - padding.right).toString());
      line.setAttribute('y2', y.toString());
      line.setAttribute('stroke', '#334155');
      line.setAttribute('stroke-dasharray', '3,3');
      line.setAttribute('stroke-width', '1');
      line.setAttribute('opacity', '0.6');
      this.svgFgChart.appendChild(line);

      const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      label.setAttribute('x', (width - padding.right + 4).toString());
      label.setAttribute('y', (y + 3.5).toString());
      label.setAttribute('fill', '#64748B');
      label.setAttribute('font-size', '9.5');
      label.setAttribute('font-family', 'monospace');
      label.textContent = level.toString();
      this.svgFgChart.appendChild(label);
    });

    // Chart defs (Gradient fill)
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    defs.innerHTML = `
      <linearGradient id="fgAreaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.3"/>
        <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.0"/>
      </linearGradient>
    `;
    this.svgFgChart.appendChild(defs);

    // Plot Points & Area
    const pts = history.map((h, i) => ({ x: getX(i), y: getY(h.score) }));
    const areaPoints = `${pts.map((p) => `${p.x},${p.y}`).join(' ')} ${pts[pts.length - 1].x},${padding.top + plotH} ${pts[0].x},${padding.top + plotH}`;
    const areaPoly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
    areaPoly.setAttribute('points', areaPoints);
    areaPoly.setAttribute('fill', 'url(#fgAreaGrad)');
    this.svgFgChart.appendChild(areaPoly);

    const polyline = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
    polyline.setAttribute('points', pts.map((p) => `${p.x},${p.y}`).join(' '));
    polyline.setAttribute('fill', 'none');
    polyline.setAttribute('stroke', '#38bdf8');
    polyline.setAttribute('stroke-width', '2');
    polyline.setAttribute('stroke-linecap', 'round');
    polyline.setAttribute('stroke-linejoin', 'round');
    this.svgFgChart.appendChild(polyline);

    // X-Axis dates (first, middle, last)
    const dateIndices = [0, Math.floor(history.length / 2), history.length - 1];
    dateIndices.forEach((idx, i) => {
      const h = history[idx];
      const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      txt.setAttribute('x', getX(idx).toString());
      txt.setAttribute('y', (height - 8).toString());
      txt.setAttribute('fill', '#64748B');
      txt.setAttribute('font-size', '9.5');
      txt.setAttribute('text-anchor', i === 0 ? 'start' : (i === 2 ? 'end' : 'middle'));
      txt.textContent = (h.date || '').substring(0, 10);
      this.svgFgChart.appendChild(txt);
    });

    // Tooltip hover tracking
    this.svgFgChart.onmousemove = (e) => {
      const rect = this.svgFgChart.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      if (mouseX < padding.left || mouseX > width - padding.right) {
        if (this.fgTooltip) this.fgTooltip.classList.add('hidden');
        return;
      }
      const fraction = (mouseX - padding.left) / plotW;
      const targetIdx = Math.min(history.length - 1, Math.max(0, Math.round(fraction * (history.length - 1))));
      const pt = history[targetIdx];
      if (!pt || !this.fgTooltip) return;

      const meta = this.getFgRatingMeta(pt.score);
      this.fgTooltip.innerHTML = `
        <div style="font-weight: 700; margin-bottom: 2px;">${(pt.date || '').substring(0, 10)}</div>
        <div style="display: flex; align-items: center; gap: 6px;">
          <span>Score : <strong style="color: ${meta.color};">${Math.round(pt.score)}/100</strong></span>
          <span style="font-size: 10px; padding: 1px 6px; border-radius: 4px; background: ${meta.color}22; color: ${meta.color};">${meta.label}</span>
        </div>
      `;
      this.fgTooltip.style.left = `${mouseX + 15}px`;
      this.fgTooltip.style.top = `${e.clientY - rect.top - 10}px`;
      this.fgTooltip.classList.remove('hidden');
    };

    this.svgFgChart.onmouseleave = () => {
      if (this.fgTooltip) this.fgTooltip.classList.add('hidden');
    };
  }

  async fetchVixHistory(period = '1Y') {
    try {
      const res = await fetch(`/api/vix-history?period=${encodeURIComponent(period)}`);
      if (!res.ok) throw new Error('Échec du chargement du VIX');
      const data = await res.json();
      this.vixData = data;
      this.renderVixHistory(data);
    } catch (err) {
      console.error('Error fetching VIX history:', err);
    }
  }

  renderVixHistory(data) {
    if (!data) return;

    // Metrics Row
    const valEl = document.getElementById('vix-current-val');
    const badgeEl = document.getElementById('vix-regime-badge');
    const avgEl = document.getElementById('vix-period-avg');
    const rangeEl = document.getElementById('vix-period-range');
    const chg1mEl = document.getElementById('vix-chg-1m');
    const chg1yEl = document.getElementById('vix-chg-1y');

    if (data.data_status === 'unavailable') {
      if (valEl) valEl.textContent = '—';
      if (badgeEl) badgeEl.textContent = data.unavailability_reason || data.regime_label;
      if (avgEl) avgEl.textContent = '—';
      if (rangeEl) rangeEl.textContent = '—';
      if (chg1mEl) chg1mEl.textContent = '—';
      if (chg1yEl) chg1yEl.textContent = '—';
      this.renderVixSvgChart([]);
      return;
    }

    if (valEl) valEl.textContent = data.current_value.toFixed(2);
    if (badgeEl) {
      badgeEl.textContent = data.regime_label;
      badgeEl.style.background = `${data.regime_color}22`;
      badgeEl.style.color = data.regime_color;
      badgeEl.style.border = `1px solid ${data.regime_color}66`;
    }
    if (avgEl) avgEl.textContent = data.period_avg.toFixed(2);
    if (rangeEl) rangeEl.textContent = `${data.period_min.toFixed(1)} / ${data.period_max.toFixed(1)}`;

    if (chg1mEl) {
      if (data.change_1m !== null && data.change_1m !== undefined) {
        const sign = data.change_1m >= 0 ? '+' : '';
        chg1mEl.textContent = `${sign}${data.change_1m.toFixed(2)} pts (1M)`;
        chg1mEl.style.color = data.change_1m >= 0 ? '#ef4444' : '#10b981';
      } else {
        chg1mEl.textContent = '--';
      }
    }
    if (chg1yEl) {
      if (data.change_1y !== null && data.change_1y !== undefined) {
        const sign = data.change_1y >= 0 ? '+' : '';
        chg1yEl.textContent = `${sign}${data.change_1y.toFixed(2)} pts (1Y)`;
        chg1yEl.style.color = data.change_1y >= 0 ? '#ef4444' : '#10b981';
      } else {
        chg1yEl.textContent = '--';
      }
    }

    // Render VIX Chart
    this.renderVixSvgChart(data.timeseries || []);
  }

  renderVixSvgChart(timeseries) {
    if (!this.svgVixChart) return;
    this.svgVixChart.innerHTML = '';
    timeseries = (timeseries || []).filter((t) => t && t.value !== null && !isNaN(t.value));
    if (timeseries.length < 2) {
      this.svgVixChart.innerHTML = '<text x="350" y="140" fill="#64748B" font-size="12" text-anchor="middle">Historique insuffisant</text>';
      return;
    }

    const width = 700;
    const height = 280;
    const padding = { top: 20, right: 40, bottom: 30, left: 40 };
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    const values = timeseries.map((t) => t.value);
    const minVal = Math.min(...values);
    const maxVal = Math.max(...values);
    const domainMin = Math.max(0, Math.floor(minVal - 2));
    const domainMax = Math.max(35, Math.ceil(maxVal + 3));

    const getY = (val) => padding.top + (1 - (val - domainMin) / (domainMax - domainMin)) * plotH;
    const getX = (idx) => padding.left + (idx / (timeseries.length - 1)) * plotW;

    // Background Volatility Regime Bands
    const regimeBands = [
      { min: 30, max: domainMax, fill: 'rgba(239, 68, 68, 0.08)' }, // Crise
      { min: 20, max: 30, fill: 'rgba(245, 158, 11, 0.06)' },        // Tendu
      { min: 15, max: 20, fill: 'rgba(14, 165, 233, 0.05)' },        // Tempéré
      { min: domainMin, max: 15, fill: 'rgba(16, 185, 129, 0.06)' }, // Calme
    ];

    regimeBands.forEach((b) => {
      if (domainMax >= b.min && domainMin <= b.max) {
        const topVal = Math.min(domainMax, b.max);
        const botVal = Math.max(domainMin, b.min);
        const topY = getY(topVal);
        const botY = getY(botVal);
        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('x', padding.left.toString());
        rect.setAttribute('y', topY.toString());
        rect.setAttribute('width', plotW.toString());
        rect.setAttribute('height', Math.max(0, botY - topY).toString());
        rect.setAttribute('fill', b.fill);
        this.svgVixChart.appendChild(rect);
      }
    });

    // Reference lines at 15, 20, 30
    [15, 20, 30].forEach((level) => {
      if (level >= domainMin && level <= domainMax) {
        const y = getY(level);
        const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        line.setAttribute('x1', padding.left.toString());
        line.setAttribute('y1', y.toString());
        line.setAttribute('x2', (width - padding.right).toString());
        line.setAttribute('y2', y.toString());
        line.setAttribute('stroke', '#334155');
        line.setAttribute('stroke-dasharray', '3,3');
        line.setAttribute('stroke-width', '1');
        line.setAttribute('opacity', '0.7');
        this.svgVixChart.appendChild(line);

        const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        label.setAttribute('x', (width - padding.right + 4).toString());
        label.setAttribute('y', (y + 3.5).toString());
        label.setAttribute('fill', '#64748B');
        label.setAttribute('font-size', '10');
        label.setAttribute('font-family', 'monospace');
        label.textContent = `${level}`;
        this.svgVixChart.appendChild(label);
      }
    });

    // Chart Defs Gradient
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    defs.innerHTML = `
      <linearGradient id="vixAreaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#f43f5e" stop-opacity="0.35"/>
        <stop offset="60%" stop-color="#f59e0b" stop-opacity="0.15"/>
        <stop offset="100%" stop-color="#0ea5e9" stop-opacity="0.0"/>
      </linearGradient>
    `;
    this.svgVixChart.appendChild(defs);

    // Plot Points & Area
    const pts = timeseries.map((t, i) => ({ x: getX(i), y: getY(t.value) }));
    const areaPoints = `${pts.map((p) => `${p.x},${p.y}`).join(' ')} ${pts[pts.length - 1].x},${padding.top + plotH} ${pts[0].x},${padding.top + plotH}`;
    const areaPoly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
    areaPoly.setAttribute('points', areaPoints);
    areaPoly.setAttribute('fill', 'url(#vixAreaGrad)');
    this.svgVixChart.appendChild(areaPoly);

    const polyline = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
    polyline.setAttribute('points', pts.map((p) => `${p.x},${p.y}`).join(' '));
    polyline.setAttribute('fill', 'none');
    polyline.setAttribute('stroke', '#f43f5e');
    polyline.setAttribute('stroke-width', '2');
    polyline.setAttribute('stroke-linecap', 'round');
    polyline.setAttribute('stroke-linejoin', 'round');
    this.svgVixChart.appendChild(polyline);

    // X-Axis dates (4 labels)
    const stepCount = 3;
    for (let i = 0; i <= stepCount; i++) {
      const idx = Math.min(timeseries.length - 1, Math.round((i / stepCount) * (timeseries.length - 1)));
      const t = timeseries[idx];
      const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      txt.setAttribute('x', getX(idx).toString());
      txt.setAttribute('y', (height - 8).toString());
      txt.setAttribute('fill', '#64748B');
      txt.setAttribute('font-size', '10');
      txt.setAttribute('text-anchor', i === 0 ? 'start' : (i === stepCount ? 'end' : 'middle'));
      txt.textContent = (t.date || '').substring(0, 10);
      this.svgVixChart.appendChild(txt);
    }

    // Tooltip hover
    this.svgVixChart.onmousemove = (e) => {
      const rect = this.svgVixChart.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      if (mouseX < padding.left || mouseX > width - padding.right) {
        if (this.vixTooltip) this.vixTooltip.classList.add('hidden');
        return;
      }
      const fraction = (mouseX - padding.left) / plotW;
      const targetIdx = Math.min(timeseries.length - 1, Math.max(0, Math.round(fraction * (timeseries.length - 1))));
      const pt = timeseries[targetIdx];
      if (!pt || !this.vixTooltip) return;

      let regLabel = 'Calme (<15)';
      let regCol = '#10b981';
      if (pt.value >= 30) { regLabel = 'Crise / Panique (>30)'; regCol = '#ef4444'; }
      else if (pt.value >= 20) { regLabel = 'Tendu (20-30)'; regCol = '#f59e0b'; }
      else if (pt.value >= 15) { regLabel = 'Tempéré (15-20)'; regCol = '#0ea5e9'; }

      this.vixTooltip.innerHTML = `
        <div style="font-weight: 700; margin-bottom: 2px;">${(pt.date || '').substring(0, 10)}</div>
        <div style="display: flex; align-items: center; gap: 6px;">
          <span>VIX : <strong style="color: ${regCol};">${pt.value.toFixed(2)} pts</strong></span>
          <span style="font-size: 10px; padding: 1px 6px; border-radius: 4px; background: ${regCol}22; color: ${regCol};">${regLabel}</span>
        </div>
      `;
      this.vixTooltip.style.left = `${mouseX + 15}px`;
      this.vixTooltip.style.top = `${e.clientY - rect.top - 10}px`;
      this.vixTooltip.classList.remove('hidden');
    };

    this.svgVixChart.onmouseleave = () => {
      if (this.vixTooltip) this.vixTooltip.classList.add('hidden');
    };
  }

  // ==========================================================================
  // YIELD CURVE & MONETARY POLICY INTERACTIVE METHODS
  // ==========================================================================

  async fetchYieldCurveHistory(period = '1Y') {
    try {
      const res = await fetch(`/api/yield-curve-history?period=${encodeURIComponent(period)}`);
      if (!res.ok) throw new Error('Échec du chargement de la courbe des taux');
      const data = await res.json();
      this.ycData = data;
      this.renderYieldCurveHistory(data);
    } catch (err) {
      console.error('Error fetching yield curve history:', err);
    }
  }

  renderYieldCurveHistory(data) {
    if (!data) return;

    const valEl = document.getElementById('yc-current-val');
    const statusBadge = document.getElementById('yc-status-badge');
    const bankVal = document.getElementById('yc-bank-val');
    const avgEl = document.getElementById('yc-period-avg');
    const rangeEl = document.getElementById('yc-period-range');
    const chg1mEl = document.getElementById('yc-chg-1m');
    const chg1yEl = document.getElementById('yc-chg-1y');

    if (data.data_status === 'unavailable') {
      if (valEl) valEl.textContent = '—';
      if (statusBadge) statusBadge.textContent = data.unavailability_reason || data.status_label;
      if (bankVal) bankVal.textContent = 'Indisponible';
      if (avgEl) avgEl.textContent = '—';
      if (rangeEl) rangeEl.textContent = '—';
      if (chg1mEl) chg1mEl.textContent = '—';
      if (chg1yEl) chg1yEl.textContent = '—';
      this.renderYieldCurveSvgChart([]);
      return;
    }

    if (valEl) {
      const sign = data.current_t10y2y >= 0 ? '+' : '';
      valEl.textContent = `${sign}${data.current_t10y2y.toFixed(2)}%`;
      valEl.style.color = data.status_color;
    }
    if (statusBadge) {
      statusBadge.textContent = data.status_label;
      statusBadge.style.background = `${data.status_color}22`;
      statusBadge.style.color = data.status_color;
      statusBadge.style.border = `1px solid ${data.status_color}66`;
    }
    if (bankVal) {
      bankVal.textContent = data.banking_impact_label;
      bankVal.style.color = data.banking_impact_color;
    }
    if (avgEl) {
      const signAvg = data.period_avg_t10y2y >= 0 ? '+' : '';
      avgEl.textContent = `${signAvg}${data.period_avg_t10y2y.toFixed(2)}%`;
    }
    if (rangeEl) {
      rangeEl.textContent = `Min: ${data.period_min_t10y2y.toFixed(2)}% / Max: ${data.period_max_t10y2y.toFixed(2)}%`;
    }
    if (chg1mEl) {
      if (data.change_1m !== null && data.change_1m !== undefined) {
        const sign = data.change_1m >= 0 ? '+' : '';
        chg1mEl.textContent = `${sign}${data.change_1m.toFixed(2)} pts (1M)`;
        chg1mEl.style.color = data.change_1m >= 0 ? '#10b981' : '#f59e0b';
      } else {
        chg1mEl.textContent = '--';
      }
    }
    if (chg1yEl) {
      if (data.change_1y !== null && data.change_1y !== undefined) {
        const sign = data.change_1y >= 0 ? '+' : '';
        chg1yEl.textContent = `${sign}${data.change_1y.toFixed(2)} pts (1Y)`;
        chg1yEl.style.color = data.change_1y >= 0 ? '#10b981' : '#f59e0b';
      } else {
        chg1yEl.textContent = '--';
      }
    }

    this.renderYieldCurveSvgChart(data.timeseries || []);
  }

  renderYieldCurveSvgChart(timeseries) {
    if (!this.svgYcChart) return;
    this.svgYcChart.innerHTML = '';
    timeseries = (timeseries || []).filter((t) => t && t.t10y2y !== null && !isNaN(t.t10y2y));
    if (timeseries.length < 2) {
      this.svgYcChart.innerHTML = '<text x="350" y="140" fill="#64748B" font-size="12" text-anchor="middle">Historique insuffisant</text>';
      return;
    }

    const width = 700;
    const height = 280;
    const padding = { top: 20, right: 45, bottom: 30, left: 45 };
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    const values = [];
    timeseries.forEach((t) => {
      if (t.t10y2y !== null && !isNaN(t.t10y2y)) values.push(t.t10y2y);
      if (t.t10y3m !== null && !isNaN(t.t10y3m)) values.push(t.t10y3m);
    });

    const minVal = Math.min(...values);
    const maxVal = Math.max(...values);
    const domainMin = Math.min(-1.0, Math.floor(minVal - 0.5));
    const domainMax = Math.max(1.0, Math.ceil(maxVal + 0.5));

    const getY = (val) => padding.top + (1 - (val - domainMin) / (domainMax - domainMin)) * plotH;
    const getX = (idx) => padding.left + (idx / (timeseries.length - 1)) * plotW;

    // Inversion Shading Band (< 0.0 %)
    if (domainMin < 0.0) {
      const zeroY = getY(0.0);
      const bottomY = getY(domainMin);
      const invRect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      invRect.setAttribute('x', padding.left.toString());
      invRect.setAttribute('y', zeroY.toString());
      invRect.setAttribute('width', plotW.toString());
      invRect.setAttribute('height', (bottomY - zeroY).toString());
      invRect.setAttribute('fill', 'rgba(239, 68, 68, 0.08)');
      this.svgYcChart.appendChild(invRect);

      const invLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      invLabel.setAttribute('x', (padding.left + 8).toString());
      invLabel.setAttribute('y', (zeroY + 14).toString());
      invLabel.setAttribute('fill', '#ef4444');
      invLabel.setAttribute('font-size', '9.5');
      invLabel.setAttribute('font-weight', '600');
      invLabel.textContent = 'ZONE D\'INVERSION (< 0%)';
      this.svgYcChart.appendChild(invLabel);
    }

    // Horizontal Grid Lines & Zero Line
    const gridLevels = [];
    for (let l = domainMin; l <= domainMax; l += 0.5) {
      gridLevels.push(Math.round(l * 10) / 10);
    }

    gridLevels.forEach((level) => {
      const y = getY(level);
      const isZero = Math.abs(level) < 0.01;
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', padding.left.toString());
      line.setAttribute('y1', y.toString());
      line.setAttribute('x2', (width - padding.right).toString());
      line.setAttribute('y2', y.toString());
      line.setAttribute('stroke', isZero ? '#ef4444' : '#334155');
      line.setAttribute('stroke-dasharray', isZero ? '4,3' : '3,3');
      line.setAttribute('stroke-width', isZero ? '1.5' : '1');
      line.setAttribute('opacity', isZero ? '0.9' : '0.5');
      this.svgYcChart.appendChild(line);

      const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      label.setAttribute('x', (width - padding.right + 4).toString());
      label.setAttribute('y', (y + 3.5).toString());
      label.setAttribute('fill', isZero ? '#ef4444' : '#64748B');
      label.setAttribute('font-size', '9.5');
      label.setAttribute('font-family', 'monospace');
      label.setAttribute('font-weight', isZero ? '700' : '400');
      label.textContent = `${level >= 0 ? '+' : ''}${level.toFixed(1)}%`;
      this.svgYcChart.appendChild(label);
    });

    // Gradient Defs
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    defs.innerHTML = `
      <linearGradient id="ycAreaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.25"/>
        <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.0"/>
      </linearGradient>
    `;
    this.svgYcChart.appendChild(defs);

    // Area for T10Y2Y
    const pts10y2y = timeseries.map((t, i) => ({ x: getX(i), y: getY(t.t10y2y) }));
    const areaPoints = `${pts10y2y.map((p) => `${p.x},${p.y}`).join(' ')} ${pts10y2y[pts10y2y.length - 1].x},${getY(0.0)} ${pts10y2y[0].x},${getY(0.0)}`;
    const areaPoly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
    areaPoly.setAttribute('points', areaPoints);
    areaPoly.setAttribute('fill', 'url(#ycAreaGrad)');
    this.svgYcChart.appendChild(areaPoly);

    // Line 1: T10Y2Y (Cyan/Sky)
    const poly10y2y = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
    poly10y2y.setAttribute('points', pts10y2y.map((p) => `${p.x},${p.y}`).join(' '));
    poly10y2y.setAttribute('fill', 'none');
    poly10y2y.setAttribute('stroke', '#38bdf8');
    poly10y2y.setAttribute('stroke-width', '2.2');
    poly10y2y.setAttribute('stroke-linecap', 'round');
    this.svgYcChart.appendChild(poly10y2y);

    // Line 2: T10Y3M (Purple, dashed)
    const pts10y3m = timeseries
      .map((t, i) => (t.t10y3m !== null && !isNaN(t.t10y3m) ? { x: getX(i), y: getY(t.t10y3m) } : null))
      .filter(Boolean);
    if (pts10y3m.length > 1) {
      const poly10y3m = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
      poly10y3m.setAttribute('points', pts10y3m.map((p) => `${p.x},${p.y}`).join(' '));
      poly10y3m.setAttribute('fill', 'none');
      poly10y3m.setAttribute('stroke', '#a855f7');
      poly10y3m.setAttribute('stroke-width', '1.6');
      poly10y3m.setAttribute('stroke-dasharray', '3,2');
      poly10y3m.setAttribute('opacity', '0.85');
      this.svgYcChart.appendChild(poly10y3m);
    }

    // X-Axis Date Labels
    const stepCount = 3;
    for (let i = 0; i <= stepCount; i++) {
      const idx = Math.min(timeseries.length - 1, Math.round((i / stepCount) * (timeseries.length - 1)));
      const t = timeseries[idx];
      const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      txt.setAttribute('x', getX(idx).toString());
      txt.setAttribute('y', (height - 8).toString());
      txt.setAttribute('fill', '#64748B');
      txt.setAttribute('font-size', '10');
      txt.setAttribute('text-anchor', i === 0 ? 'start' : (i === stepCount ? 'end' : 'middle'));
      txt.textContent = (t.date || '').substring(0, 10);
      this.svgYcChart.appendChild(txt);
    }

    // Tooltip Hover
    this.svgYcChart.onmousemove = (e) => {
      const rect = this.svgYcChart.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      if (mouseX < padding.left || mouseX > width - padding.right) {
        if (this.ycTooltip) this.ycTooltip.classList.add('hidden');
        return;
      }
      const fraction = (mouseX - padding.left) / plotW;
      const targetIdx = Math.min(timeseries.length - 1, Math.max(0, Math.round(fraction * (timeseries.length - 1))));
      const pt = timeseries[targetIdx];
      if (!pt || !this.ycTooltip) return;

      const isInv = pt.t10y2y < 0;
      const invLabel = isInv ? 'Courbe Inversée (<0%)' : 'Courbe Pentifiée (>0%)';
      const invCol = isInv ? '#ef4444' : '#10b981';

      let html = `
        <div style="font-weight: 700; margin-bottom: 2px;">${(pt.date || '').substring(0, 10)}</div>
        <div style="display: flex; flex-direction: column; gap: 2px;">
          <div style="color: #38bdf8; font-weight: 600;">Spread 10Y-2Y : ${(pt.t10y2y >= 0 ? '+' : '') + pt.t10y2y.toFixed(2)}%</div>
      `;
      if (pt.t10y3m !== null && pt.t10y3m !== undefined) {
        html += `<div style="color: #a855f7; font-weight: 500; font-size: 11px;">Spread 10Y-3M : ${(pt.t10y3m >= 0 ? '+' : '') + pt.t10y3m.toFixed(2)}%</div>`;
      }
      html += `
          <div style="font-size: 10px; margin-top: 2px; padding: 1px 6px; border-radius: 4px; background: ${invCol}22; color: ${invCol}; align-self: flex-start;">
            ${invLabel}
          </div>
        </div>
      `;

      this.ycTooltip.innerHTML = html;
      this.ycTooltip.style.left = `${mouseX + 15}px`;
      this.ycTooltip.style.top = `${e.clientY - rect.top - 10}px`;
      this.ycTooltip.classList.remove('hidden');
    };

    this.svgYcChart.onmouseleave = () => {
      if (this.ycTooltip) this.ycTooltip.classList.add('hidden');
    };
  }

  async fetchMonetaryPolicyHistory(period = '1Y') {
    try {
      const res = await fetch(`/api/monetary-policy-history?period=${encodeURIComponent(period)}`);
      if (!res.ok) throw new Error('Échec du chargement de la politique monétaire');
      const data = await res.json();
      this.mpData = data;
      this.renderMonetaryPolicyHistory(data);
    } catch (err) {
      console.error('Error fetching monetary policy history:', err);
    }
  }

  renderMonetaryPolicyHistory(data) {
    if (!data) return;

    const fedVal = document.getElementById('mp-fed-val');
    const stanceBadge = document.getElementById('mp-stance-badge');
    const realVal = document.getElementById('mp-real-val');
    const dgs10Val = document.getElementById('mp-dgs10-val');
    const chg1mEl = document.getElementById('mp-chg-1m');
    const chg1yEl = document.getElementById('mp-chg-1y');

    if (data.data_status === 'unavailable') {
      if (fedVal) fedVal.textContent = '—';
      if (stanceBadge) stanceBadge.textContent = data.unavailability_reason || data.policy_stance_label;
      if (realVal) realVal.textContent = '—';
      if (dgs10Val) dgs10Val.textContent = '—';
      if (chg1mEl) chg1mEl.textContent = '—';
      if (chg1yEl) chg1yEl.textContent = '—';
      this.renderMonetaryPolicySvgChart([]);
      return;
    }

    if (fedVal) fedVal.textContent = `${data.current_fedfunds.toFixed(2)}%`;
    if (stanceBadge) {
      stanceBadge.textContent = data.policy_stance_label;
      stanceBadge.style.background = `${data.policy_stance_color}22`;
      stanceBadge.style.color = data.policy_stance_color;
      stanceBadge.style.border = `1px solid ${data.policy_stance_color}66`;
    }
    if (realVal) {
      realVal.textContent = data.current_real_rate_10y !== null ? `${data.current_real_rate_10y.toFixed(2)}%` : '--%';
    }
    if (dgs10Val) {
      dgs10Val.textContent = data.current_dgs10 !== null ? `${data.current_dgs10.toFixed(2)}%` : '--%';
    }
    if (chg1mEl) {
      if (data.change_1m !== null && data.change_1m !== undefined) {
        const sign = data.change_1m >= 0 ? '+' : '';
        chg1mEl.textContent = `${sign}${data.change_1m.toFixed(2)} pts (1M)`;
        chg1mEl.style.color = data.change_1m >= 0 ? '#ef4444' : '#10b981';
      } else {
        chg1mEl.textContent = '--';
      }
    }
    if (chg1yEl) {
      if (data.change_1y !== null && data.change_1y !== undefined) {
        const sign = data.change_1y >= 0 ? '+' : '';
        chg1yEl.textContent = `${sign}${data.change_1y.toFixed(2)} pts (1Y)`;
        chg1yEl.style.color = data.change_1y >= 0 ? '#ef4444' : '#10b981';
      } else {
        chg1yEl.textContent = '--';
      }
    }

    this.renderMonetaryPolicySvgChart(data.timeseries || []);
  }

  renderMonetaryPolicySvgChart(timeseries) {
    if (!this.svgMpChart) return;
    this.svgMpChart.innerHTML = '';
    timeseries = (timeseries || []).filter((t) => t && t.fedfunds !== null && !isNaN(t.fedfunds));
    if (timeseries.length < 2) {
      this.svgMpChart.innerHTML = '<text x="350" y="140" fill="#64748B" font-size="12" text-anchor="middle">Historique insuffisant</text>';
      return;
    }

    const width = 700;
    const height = 280;
    const padding = { top: 20, right: 45, bottom: 30, left: 45 };
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    const values = [];
    timeseries.forEach((t) => {
      if (t.fedfunds !== null && !isNaN(t.fedfunds)) values.push(t.fedfunds);
      if (t.real_rate_10y !== null && !isNaN(t.real_rate_10y)) values.push(t.real_rate_10y);
      if (t.dgs10 !== null && !isNaN(t.dgs10)) values.push(t.dgs10);
    });

    const minVal = Math.min(...values);
    const maxVal = Math.max(...values);
    const domainMin = Math.min(-1.0, Math.floor(minVal - 0.5));
    const domainMax = Math.max(6.0, Math.ceil(maxVal + 0.5));

    const getY = (val) => padding.top + (1 - (val - domainMin) / (domainMax - domainMin)) * plotH;
    const getX = (idx) => padding.left + (idx / (timeseries.length - 1)) * plotW;

    // Horizontal Grid Lines & Zero Line
    const gridLevels = [];
    const stepSize = domainMax - domainMin > 10 ? 2.0 : 1.0;
    for (let l = domainMin; l <= domainMax; l += stepSize) {
      gridLevels.push(Math.round(l * 10) / 10);
    }

    gridLevels.forEach((level) => {
      const y = getY(level);
      const isZero = Math.abs(level) < 0.01;
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', padding.left.toString());
      line.setAttribute('y1', y.toString());
      line.setAttribute('x2', (width - padding.right).toString());
      line.setAttribute('y2', y.toString());
      line.setAttribute('stroke', isZero ? '#64748B' : '#334155');
      line.setAttribute('stroke-dasharray', isZero ? '4,3' : '3,3');
      line.setAttribute('stroke-width', isZero ? '1.5' : '1');
      line.setAttribute('opacity', '0.6');
      this.svgMpChart.appendChild(line);

      const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      label.setAttribute('x', (width - padding.right + 4).toString());
      label.setAttribute('y', (y + 3.5).toString());
      label.setAttribute('fill', isZero ? '#94A3B8' : '#64748B');
      label.setAttribute('font-size', '9.5');
      label.setAttribute('font-family', 'monospace');
      label.textContent = `${level >= 0 ? '+' : ''}${level.toFixed(1)}%`;
      this.svgMpChart.appendChild(label);
    });

    // Gradient Defs
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    defs.innerHTML = `
      <linearGradient id="mpAreaGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#7c3aed" stop-opacity="0.25"/>
        <stop offset="100%" stop-color="#7c3aed" stop-opacity="0.0"/>
      </linearGradient>
    `;
    this.svgMpChart.appendChild(defs);

    // Area for FEDFUNDS
    const ptsFed = timeseries.map((t, i) => ({ x: getX(i), y: getY(t.fedfunds) }));
    const areaPoints = `${ptsFed.map((p) => `${p.x},${p.y}`).join(' ')} ${ptsFed[ptsFed.length - 1].x},${padding.top + plotH} ${ptsFed[0].x},${padding.top + plotH}`;
    const areaPoly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
    areaPoly.setAttribute('points', areaPoints);
    areaPoly.setAttribute('fill', 'url(#mpAreaGrad)');
    this.svgMpChart.appendChild(areaPoly);

    // Line 1: FEDFUNDS (Purple)
    const polyFed = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
    polyFed.setAttribute('points', ptsFed.map((p) => `${p.x},${p.y}`).join(' '));
    polyFed.setAttribute('fill', 'none');
    polyFed.setAttribute('stroke', '#7c3aed');
    polyFed.setAttribute('stroke-width', '2.2');
    polyFed.setAttribute('stroke-linecap', 'round');
    this.svgMpChart.appendChild(polyFed);

    // Line 2: DFII10 (Real Rate TIPS 10Y, Cyan)
    const ptsReal = timeseries
      .map((t, i) => (t.real_rate_10y !== null && !isNaN(t.real_rate_10y) ? { x: getX(i), y: getY(t.real_rate_10y) } : null))
      .filter(Boolean);
    if (ptsReal.length > 1) {
      const polyReal = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
      polyReal.setAttribute('points', ptsReal.map((p) => `${p.x},${p.y}`).join(' '));
      polyReal.setAttribute('fill', 'none');
      polyReal.setAttribute('stroke', '#06b6d4');
      polyReal.setAttribute('stroke-width', '2.0');
      polyReal.setAttribute('stroke-linecap', 'round');
      this.svgMpChart.appendChild(polyReal);
    }

    // Line 3: DGS10 (Nominal 10Y, Amber dashed)
    const ptsNom = timeseries
      .map((t, i) => (t.dgs10 !== null && !isNaN(t.dgs10) ? { x: getX(i), y: getY(t.dgs10) } : null))
      .filter(Boolean);
    if (ptsNom.length > 1) {
      const polyNom = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
      polyNom.setAttribute('points', ptsNom.map((p) => `${p.x},${p.y}`).join(' '));
      polyNom.setAttribute('fill', 'none');
      polyNom.setAttribute('stroke', '#f59e0b');
      polyNom.setAttribute('stroke-width', '1.6');
      polyNom.setAttribute('stroke-dasharray', '4,3');
      polyNom.setAttribute('opacity', '0.85');
      this.svgMpChart.appendChild(polyNom);
    }

    // X-Axis Date Labels
    const stepCount = 3;
    for (let i = 0; i <= stepCount; i++) {
      const idx = Math.min(timeseries.length - 1, Math.round((i / stepCount) * (timeseries.length - 1)));
      const t = timeseries[idx];
      const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      txt.setAttribute('x', getX(idx).toString());
      txt.setAttribute('y', (height - 8).toString());
      txt.setAttribute('fill', '#64748B');
      txt.setAttribute('font-size', '10');
      txt.setAttribute('text-anchor', i === 0 ? 'start' : (i === stepCount ? 'end' : 'middle'));
      txt.textContent = (t.date || '').substring(0, 10);
      this.svgMpChart.appendChild(txt);
    }

    // Tooltip Hover
    this.svgMpChart.onmousemove = (e) => {
      const rect = this.svgMpChart.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      if (mouseX < padding.left || mouseX > width - padding.right) {
        if (this.mpTooltip) this.mpTooltip.classList.add('hidden');
        return;
      }
      const fraction = (mouseX - padding.left) / plotW;
      const targetIdx = Math.min(timeseries.length - 1, Math.max(0, Math.round(fraction * (timeseries.length - 1))));
      const pt = timeseries[targetIdx];
      if (!pt || !this.mpTooltip) return;

      let html = `
        <div style="font-weight: 700; margin-bottom: 2px;">${(pt.date || '').substring(0, 10)}</div>
        <div style="display: flex; flex-direction: column; gap: 2px;">
          <div style="color: #7c3aed; font-weight: 600;">FED Funds : ${pt.fedfunds.toFixed(2)}%</div>
      `;
      if (pt.real_rate_10y !== null && pt.real_rate_10y !== undefined) {
        html += `<div style="color: #06b6d4; font-weight: 600;">Taux Réel 10Y : ${(pt.real_rate_10y >= 0 ? '+' : '') + pt.real_rate_10y.toFixed(2)}%</div>`;
      }
      if (pt.dgs10 !== null && pt.dgs10 !== undefined) {
        html += `<div style="color: #f59e0b; font-weight: 500; font-size: 11px;">Taux Nominal 10Y : ${pt.dgs10.toFixed(2)}%</div>`;
      }
      html += `</div>`;

      this.mpTooltip.innerHTML = html;
      this.mpTooltip.style.left = `${mouseX + 15}px`;
      this.mpTooltip.style.top = `${e.clientY - rect.top - 10}px`;
      this.mpTooltip.classList.remove('hidden');
    };

    this.svgMpChart.onmouseleave = () => {
      if (this.mpTooltip) this.mpTooltip.classList.add('hidden');
    };
  }

  // ==========================================================================
  // ECONOMIC CALENDAR METHODS (15 JOURS : J-7 À J+7)
  // ==========================================================================

  async fetchEconomicCalendar(forceRefresh = false) {
    const totalEl = document.getElementById('econ-total-events');
    const btnRefresh = document.getElementById('btn-refresh-econ-cal');
    if (btnRefresh) btnRefresh.classList.add('btn-loading');

    try {
      const url = `/api/economic-calendar${forceRefresh ? '?force_refresh=true' : ''}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error('Échec du chargement du calendrier économique');
      const data = await res.json();
      this.econCalendarData = data;
      this.econActiveCategory = this.econActiveCategory || 'all';
      this.econSelectedDateFilter = null;
      this.renderEconomicCalendar(data);
    } catch (err) {
      console.error('Error fetching economic calendar:', err);
      if (totalEl) totalEl.textContent = 'Err';
    } finally {
      if (btnRefresh) btnRefresh.classList.remove('btn-loading');
    }
  }

  renderEconomicCalendar(data) {
    if (!data) return;

    // 1. KPI Cards
    const totalEl = document.getElementById('econ-total-events');
    const detailEl = document.getElementById('econ-counts-detail');
    const favCountEl = document.getElementById('econ-favorable-count');
    const unfavCountEl = document.getElementById('econ-unfavorable-count');
    const lastEventName = document.getElementById('econ-last-event-name');
    const lastImpactBadge = document.getElementById('econ-last-impact-badge');
    const nextEventName = document.getElementById('econ-next-event-name');
    const nextEventTime = document.getElementById('econ-next-event-time');
    const rangeLabel = document.getElementById('econ-calendar-range-label');

    if (totalEl) totalEl.textContent = data.total_events;
    if (detailEl) detailEl.textContent = `${data.published_count} publiés • ${data.upcoming_count} à venir`;
    if (favCountEl) favCountEl.textContent = `${data.positive_count}`;
    if (unfavCountEl) unfavCountEl.textContent = `${data.negative_count}`;

    // Last published event
    const publishedEvents = (data.all_events || []).filter((e) => e.is_published);
    if (publishedEvents.length > 0) {
      const lastEv = publishedEvents[publishedEvents.length - 1];
      if (lastEventName) {
        lastEventName.textContent = `${lastEv.flag} ${lastEv.event_name}`;
        lastEventName.title = lastEv.event_name;
      }
      if (lastImpactBadge) {
        lastImpactBadge.textContent = lastEv.market_impact_label;
        if (lastEv.market_impact === 'positive') {
          lastImpactBadge.className = 'badge econ-impact-badge positive';
        } else if (lastEv.market_impact === 'negative') {
          lastImpactBadge.className = 'badge econ-impact-badge negative';
        } else {
          lastImpactBadge.className = 'badge econ-impact-badge neutral';
        }
      }
    } else {
      if (lastEventName) lastEventName.textContent = 'Aucun récent';
      if (lastImpactBadge) lastImpactBadge.textContent = '--';
    }

    // Next key event
    if (data.next_key_event) {
      const nxt = data.next_key_event;
      if (nextEventName) {
        nextEventName.textContent = `${nxt.flag} ${nxt.event_name}`;
        nextEventName.title = nxt.event_name;
      }
      if (nextEventTime) {
        nextEventTime.textContent = `${nxt.date} ${nxt.time ? 'à ' + nxt.time : ''}`;
      }
    } else {
      if (nextEventName) nextEventName.textContent = 'Aucun planifié';
      if (nextEventTime) nextEventTime.textContent = '--';
    }

    if (rangeLabel) {
      rangeLabel.textContent = `Du ${data.start_date} au ${data.end_date}`;
    }

    // 2. Day Pills Strip
    this.renderEconDayPills(data.days || []);

    // 3. Events List Feed
    this.renderEconEventsList();
  }

  renderEconDayPills(days) {
    const stripEl = document.getElementById('econ-days-strip');
    if (!stripEl) return;
    stripEl.innerHTML = '';

    // "Tous les jours" pill
    const allPill = document.createElement('div');
    allPill.className = `econ-day-pill ${!this.econSelectedDateFilter ? 'active' : ''}`;
    allPill.innerHTML = `
      <span style="font-weight: 700;">TOUS</span>
      <span class="day-pill-events-count">${this.econCalendarData ? this.econCalendarData.total_events : '--'}</span>
    `;
    allPill.onclick = () => {
      this.econSelectedDateFilter = null;
      stripEl.querySelectorAll('.econ-day-pill').forEach((p) => p.classList.remove('active'));
      allPill.classList.add('active');
      this.renderEconEventsList();
    };
    stripEl.appendChild(allPill);

    days.forEach((day) => {
      const pill = document.createElement('div');
      const isSelected = this.econSelectedDateFilter === day.date;
      pill.className = `econ-day-pill ${isSelected ? 'active' : ''} ${day.is_today ? 'is-today' : ''}`;

      const shortDay = (day.day_name || '').substring(0, 3).toUpperCase();
      const dateParts = day.date.split('-');
      const formattedDayNum = `${dateParts[2]}/${dateParts[1]}`;

      pill.innerHTML = `
        <span style="font-weight: 600; font-size: 10px; color: ${day.is_today ? 'var(--primary)' : 'inherit'};">${day.is_today ? 'AUJ.' : shortDay}</span>
        <span style="font-family: var(--font-mono); font-size: 11px;">${formattedDayNum}</span>
        <span class="day-pill-events-count" style="${day.events_count > 0 ? 'background: rgba(56, 189, 248, 0.2); color: #38bdf8;' : ''}">${day.events_count}</span>
      `;

      pill.onclick = () => {
        if (this.econSelectedDateFilter === day.date) {
          this.econSelectedDateFilter = null;
          stripEl.querySelectorAll('.econ-day-pill').forEach((p) => p.classList.remove('active'));
          allPill.classList.add('active');
        } else {
          this.econSelectedDateFilter = day.date;
          stripEl.querySelectorAll('.econ-day-pill').forEach((p) => p.classList.remove('active'));
          pill.classList.add('active');
        }
        this.renderEconEventsList();
      };

      stripEl.appendChild(pill);
    });
  }

  renderEconEventsList() {
    const listContainer = document.getElementById('econ-events-list');
    if (!listContainer || !this.econCalendarData) return;
    listContainer.innerHTML = '';

    const activeCat = this.econActiveCategory || 'all';
    const dateFilter = this.econSelectedDateFilter;
    const days = this.econCalendarData.days || [];

    let totalVisible = 0;

    days.forEach((day) => {
      if (dateFilter && day.date !== dateFilter) return;

      const filteredEvents = (day.events || []).filter((e) => {
        if (activeCat !== 'all' && e.category !== activeCat) return false;
        return true;
      });

      if (filteredEvents.length === 0) {
        return;
      }

      totalVisible += filteredEvents.length;

      const dayGroup = document.createElement('div');
      dayGroup.className = `econ-day-group ${day.is_today ? 'is-today-group' : ''}`;

      dayGroup.innerHTML = `
        <div class="econ-day-header">
          <div class="day-title">
            <span>📅 ${day.day_label}</span>
            ${day.is_today ? '<span class="badge badge-primary" style="font-size: 10px; padding: 2px 8px; background: rgba(99, 102, 241, 0.25); color: #818cf8; border: 1px solid rgba(99, 102, 241, 0.5);">AUJOURD\'HUI</span>' : ''}
          </div>
          <span style="font-size: 11px; color: var(--text-muted);">${filteredEvents.length} annonce${filteredEvents.length > 1 ? 's' : ''}</span>
        </div>
        <div class="econ-day-rows">
          ${filteredEvents.map((ev) => this._renderEconEventRowHtml(ev)).join('')}
        </div>
      `;

      listContainer.appendChild(dayGroup);
    });

    if (totalVisible === 0) {
      listContainer.innerHTML = `
        <div style="text-align: center; padding: 32px 16px; color: var(--text-muted); font-size: 12.5px;">
          Aucune publication économique majeure trouvée pour ce filtre.
        </div>
      `;
    }

    this.setupEconTooltipEvents();
  }

  _renderEconEventRowHtml(ev) {
    const isPublished = ev.is_published && ev.actual !== null;
    let actualHtml = '';
    let badgeHtml = '';

    if (isPublished) {
      const cls = ev.market_impact === 'positive' ? 'positive' : ev.market_impact === 'negative' ? 'negative' : 'neutral';
      actualHtml = `<strong class="econ-val-number econ-val-actual ${cls}">${ev.actual}${ev.unit || '%'}</strong>`;
      badgeHtml = `<span class="badge econ-impact-badge ${cls}">${ev.market_impact === 'positive' ? '✓ ' : ev.market_impact === 'negative' ? '✗ ' : ''}${ev.market_impact_label}</span>`;
    } else {
      actualHtml = `<span class="econ-val-number" style="color: var(--text-muted); font-style: italic; font-size: 11px;">En attente</span>`;
      badgeHtml = `<span class="badge econ-impact-badge pending">À venir</span>`;
    }

    const forecastHtml = ev.forecast !== null ? `${ev.forecast}${ev.unit || '%'}` : '--';
    const prevHtml = ev.previous !== null ? `${ev.previous}${ev.unit || '%'}` : '--';

    return `
      <div class="econ-event-row" id="${ev.id}">
        <div class="econ-event-meta">
          <span class="econ-event-time">${ev.time || '--:--'}</span>
          <div class="econ-event-region" title="${ev.country_name}">
            <span style="font-size: 14px;">${ev.flag}</span>
            <span style="font-size: 11px; font-weight: 600; color: var(--text-secondary);">${ev.region}</span>
          </div>
          <div class="econ-event-title-wrap">
            <span class="econ-event-title" title="${ev.raw_event}">${ev.event_name}</span>
            <span class="badge" style="font-size: 9.5px; padding: 1px 6px; background: var(--bg-elevated); color: var(--text-muted); border: 1px solid var(--border-subtle); flex-shrink: 0;">${ev.category_label}</span>
            <button type="button" class="econ-info-btn" data-title="${encodeURIComponent(ev.event_name)}" data-desc="${encodeURIComponent(ev.explanation)}" title="En savoir plus sur cet indicateur">i</button>
          </div>
        </div>

        <div class="econ-event-values">
          <div class="econ-val-block">
            <span class="econ-val-label">Résultat</span>
            ${actualHtml}
          </div>
          <div class="econ-val-block">
            <span class="econ-val-label">Prévision</span>
            <span class="econ-val-number" style="color: var(--text-secondary);">${forecastHtml}</span>
          </div>
          <div class="econ-val-block">
            <span class="econ-val-label">Précédent</span>
            <span class="econ-val-number" style="color: var(--text-muted); font-size: 11.5px;">${prevHtml}</span>
          </div>
          <div style="min-width: 90px; display: flex; justify-content: flex-end;">
            ${badgeHtml}
          </div>
        </div>
      </div>
    `;
  }

  setupEconTooltipEvents() {
    let popover = document.getElementById('econ-tooltip-popover');
    if (!popover) {
      popover = document.createElement('div');
      popover.id = 'econ-tooltip-popover';
      popover.className = 'econ-tooltip-popover hidden';
      document.body.appendChild(popover);
    }

    const infoBtns = document.querySelectorAll('.econ-info-btn');
    infoBtns.forEach((btn) => {
      btn.onmouseenter = (e) => {
        const title = decodeURIComponent(btn.getAttribute('data-title') || '');
        const desc = decodeURIComponent(btn.getAttribute('data-desc') || '');
        popover.innerHTML = `
          <strong>ℹ️ ${title}</strong>
          <div>${desc}</div>
        `;
        const rect = btn.getBoundingClientRect();
        popover.style.left = `${Math.min(window.innerWidth - 330, Math.max(10, rect.left - 120))}px`;
        popover.style.top = `${rect.bottom + window.scrollY + 8}px`;
        popover.classList.remove('hidden');
      };

      btn.onmouseleave = () => {
        popover.classList.add('hidden');
      };
    });
  }

  // ==========================================================================
  // RESEARCH STUDIO & TOURNAMENT METHODS
  // ==========================================================================

  async runResearchTournament() {
    if (!this.btnRunTournament) return;
    const rawUniverse = (this.researchUniverseInput ? this.researchUniverseInput.value : 'SPY, TLT, GLD, VNQ, DBC')
      .split(',')
      .map((t) => t.trim().toUpperCase())
      .filter((t) => t.length > 0);

    const universe = Array.from(new Set(rawUniverse));
    if (universe.length < 2) {
      alert('Veuillez spécifier au moins 2 actifs distincts dans l\'univers.');
      return;
    }

    const payload = {
      universe,
      benchmark: this.researchBenchmarkSelect ? this.researchBenchmarkSelect.value : 'SPY',
      rebalance_frequency: this.researchRebalanceSelect ? this.researchRebalanceSelect.value : 'monthly',
      transaction_cost_bps: parseFloat(this.researchCostsInput ? this.researchCostsInput.value : '5.0') || 5.0,
      slippage_bps: parseFloat(this.researchSlippageInput ? this.researchSlippageInput.value : '5.0') || 5.0,
      risk_free_rate: (parseFloat(this.researchRfInput ? this.researchRfInput.value : '2.0') || 2.0) / 100.0,
      train_start: this.researchTrainStart ? this.researchTrainStart.value : '2016-01-01',
      train_end: this.researchTrainEnd ? this.researchTrainEnd.value : '2019-12-31',
      val_start: this.researchValStart ? this.researchValStart.value : '2020-01-01',
      val_end: this.researchValEnd ? this.researchValEnd.value : '2021-12-31',
      oos_start: this.researchOosStart ? this.researchOosStart.value : '2022-01-01',
      oos_end: this.researchOosEnd ? this.researchOosEnd.value : '2023-12-31',
      holdout_start: this.researchHoldoutStart ? this.researchHoldoutStart.value : '2024-01-01',
      holdout_end: this.researchHoldoutEnd ? this.researchHoldoutEnd.value : '2024-12-31',
      initial_cash: 100000.0,
    };

    if (this.tournamentSpinner) this.tournamentSpinner.classList.remove('hidden');
    this.btnRunTournament.disabled = true;

    try {
      const res = await fetch('/api/research/tournament', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur lors du tournoi de recherche');
      }

      const data = await res.json();
      this.currentTournamentExperiment = data;
      if (this.tournamentResults) this.tournamentResults.classList.remove('hidden');
      this.renderTournamentResults(data);
    } catch (e) {
      console.error('Erreur tournoi recherche:', e);
      alert(`Erreur : ${e.message}`);
    } finally {
      if (this.tournamentSpinner) this.tournamentSpinner.classList.add('hidden');
      this.btnRunTournament.disabled = false;
    }
  }

  renderTournamentResults(data) {
    if (!data || !Array.isArray(data.candidates)) return;

    // Update Chips
    if (this.chipTotalCandidates) {
      const paretoCount = data.candidates.filter((c) => c.is_pareto).length;
      this.chipTotalCandidates.textContent = `${data.candidates.length} Modèles (${paretoCount} Pareto)`;
    }
    if (this.chipHoldoutStatus) {
      if (data.holdout_revealed) {
        this.chipHoldoutStatus.textContent = '✅ Dévoilé (Évalué)';
        this.chipHoldoutStatus.className = 'chip-value text-emerald';
      } else {
        this.chipHoldoutStatus.textContent = '🔒 Quarantané (Non Dévoilé)';
        this.chipHoldoutStatus.className = 'chip-value text-amber';
      }
    }

    this.renderParetoChart(data.candidates);
    this.renderCandidatesTable(data.candidates);
    this.renderHoldoutSection(data);
  }

  computeSmartLabelPositions(items, bounds) {
    const sorted = [...items].sort((a, b) => (b.isPriority ? 1 : 0) - (a.isPriority ? 1 : 0));
    const placedBoxes = [];

    return sorted.map((item) => {
      const charW = item.isMono ? (item.fontSize * 0.62) : (item.fontSize * 0.56);
      const textWidth = Math.min((item.text || '').length * charW, 175);
      const textHeight = item.fontSize + 3;

      const candidatePlacements = [
        { dx: 11, dy: 3.5, anchor: 'start' },
        { dx: -11, dy: 3.5, anchor: 'end' },
        { dx: 9, dy: -10, anchor: 'start' },
        { dx: -9, dy: -10, anchor: 'end' },
        { dx: 9, dy: 16, anchor: 'start' },
        { dx: -9, dy: 16, anchor: 'end' },
        { dx: 0, dy: -13, anchor: 'middle' },
        { dx: 0, dy: 18, anchor: 'middle' },
      ];

      if (item.preferredAnchor === 'middle') {
        const topIdx = candidatePlacements.findIndex((p) => p.dy === -13);
        if (topIdx > -1) {
          const [top] = candidatePlacements.splice(topIdx, 1);
          candidatePlacements.unshift(top);
        }
      }

      let best = candidatePlacements[0];
      let bestScore = Infinity;

      for (const cp of candidatePlacements) {
        const x = item.x + cp.dx;
        const y = item.y + cp.dy;

        let left, right;
        if (cp.anchor === 'start') {
          left = x;
          right = x + textWidth;
        } else if (cp.anchor === 'end') {
          left = x - textWidth;
          right = x;
        } else {
          left = x - textWidth / 2;
          right = x + textWidth / 2;
        }
        const top = y - textHeight + 2;
        const bottom = y + 2;

        let score = 0;
        // Heavy penalty if outside chart boundaries
        if (left < bounds.minX) score += (bounds.minX - left) * 40;
        if (right > bounds.maxX) score += (right - bounds.maxX) * 50;
        if (top < bounds.minY) score += (bounds.minY - top) * 40;
        if (bottom > bounds.maxY) score += (bottom - bounds.maxY) * 40;

        // Overlap penalty with already placed labels
        for (const pb of placedBoxes) {
          const ox = Math.max(0, Math.min(right, pb.right) - Math.max(left, pb.left));
          const oy = Math.max(0, Math.min(bottom, pb.bottom) - Math.max(top, pb.top));
          if (ox > 0 && oy > 0) {
            score += (ox * oy) * 20;
          }
        }

        score += Math.abs(cp.dx) * 0.1 + Math.abs(cp.dy) * 0.1;

        if (score < bestScore) {
          bestScore = score;
          best = { ...cp, box: { left, right, top, bottom }, x, y };
        }
      }

      // Safety clamping to guarantee text is completely inside boundaries
      if (best.anchor === 'start' && best.box.right > bounds.maxX) {
        best.x = bounds.maxX - 4;
        best.anchor = 'end';
      } else if (best.anchor === 'end' && best.box.left < bounds.minX) {
        best.x = bounds.minX + 4;
        best.anchor = 'start';
      } else if (best.anchor === 'middle') {
        if (best.box.right > bounds.maxX) {
          best.x = bounds.maxX - textWidth / 2 - 2;
        } else if (best.box.left < bounds.minX) {
          best.x = bounds.minX + textWidth / 2 + 2;
        }
      }

      if (best.y - textHeight < bounds.minY) {
        best.y = bounds.minY + textHeight;
      } else if (best.y > bounds.maxY) {
        best.y = bounds.maxY;
      }

      placedBoxes.push({
        left: best.anchor === 'start' ? best.x : (best.anchor === 'end' ? best.x - textWidth : best.x - textWidth / 2),
        right: best.anchor === 'start' ? best.x + textWidth : (best.anchor === 'end' ? best.x : best.x + textWidth / 2),
        top: best.y - textHeight + 2,
        bottom: best.y + 2,
      });

      return {
        ...item,
        renderX: Math.round(best.x * 10) / 10,
        renderY: Math.round(best.y * 10) / 10,
        anchor: best.anchor,
      };
    });
  }

  renderParetoChart(candidates) {
    if (!this.svgParetoChart) return;
    this.svgParetoChart.innerHTML = '';

    const width = 960;
    const height = 360;
    const pad = { top: 32, right: 65, bottom: 50, left: 70 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    // Extract metrics: X = Max Drawdown (e.g. -0.40 to 0.0), Y = CAGR (e.g. -0.05 to +0.25)
    const points = candidates.map((c) => {
      const m = c.oos_metrics || c.val_metrics || c.train_metrics || {};
      return {
        candidate: c,
        x: m.max_drawdown !== undefined ? m.max_drawdown : -0.3, // MaxDD
        y: m.cagr !== undefined ? m.cagr : 0.05,                  // CAGR
        sharpe: m.sharpe_ratio !== undefined ? m.sharpe_ratio : 0.5,
        turnover: m.turnover !== undefined ? m.turnover : 0.0,
      };
    });

    let minX = Math.min(-0.35, ...points.map((p) => p.x));
    let maxX = 0.0;
    let minY = Math.min(0.0, ...points.map((p) => p.y));
    let maxY = Math.max(0.20, Math.max(...points.map((p) => p.y)) * 1.15);

    const scaleX = (val) => pad.left + ((val - minX) / (maxX - minX)) * plotW;
    const scaleY = (val) => height - pad.bottom - ((val - minY) / (maxY - minY)) * plotH;

    // Grid lines & Y Axis (CAGR)
    const ySteps = 5;
    for (let i = 0; i <= ySteps; i++) {
      const val = minY + (i / ySteps) * (maxY - minY);
      const y = scaleY(val);

      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', pad.left.toString());
      line.setAttribute('x2', (width - pad.right).toString());
      line.setAttribute('y1', y.toString());
      line.setAttribute('y2', y.toString());
      line.setAttribute('stroke', '#E2E8F0');
      line.setAttribute('stroke-dasharray', '3,3');
      this.svgParetoChart.appendChild(line);

      const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      txt.setAttribute('x', (pad.left - 10).toString());
      txt.setAttribute('y', (y + 4).toString());
      txt.setAttribute('fill', '#64748B');
      txt.setAttribute('font-size', '10.5');
      txt.setAttribute('font-family', 'JetBrains Mono, monospace');
      txt.setAttribute('text-anchor', 'end');
      txt.textContent = `${(val * 100).toFixed(1)}%`;
      this.svgParetoChart.appendChild(txt);
    }

    // Grid lines & X Axis (Max Drawdown)
    const xSteps = 5;
    for (let i = 0; i <= xSteps; i++) {
      const val = minX + (i / xSteps) * (maxX - minX);
      const x = scaleX(val);

      const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      txt.setAttribute('x', x.toString());
      txt.setAttribute('y', (height - pad.bottom + 20).toString());
      txt.setAttribute('fill', '#64748B');
      txt.setAttribute('font-size', '10.5');
      txt.setAttribute('font-family', 'JetBrains Mono, monospace');
      txt.setAttribute('text-anchor', 'middle');
      txt.textContent = `${(val * 100).toFixed(0)}%`;
      this.svgParetoChart.appendChild(txt);
    }

    // Axis Titles
    const xLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    xLabel.setAttribute('x', (width / 2).toString());
    xLabel.setAttribute('y', (height - 10).toString());
    xLabel.setAttribute('fill', '#475569');
    xLabel.setAttribute('font-size', '11.5');
    xLabel.setAttribute('font-weight', '600');
    xLabel.setAttribute('text-anchor', 'middle');
    xLabel.textContent = 'Maximum Drawdown OOS (Risque & Perte Maximale) \u2192 (Vers la droite = Moins de perte)';
    this.svgParetoChart.appendChild(xLabel);

    const yLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    yLabel.setAttribute('x', (-height / 2).toString());
    yLabel.setAttribute('y', '18');
    yLabel.setAttribute('transform', 'rotate(-90)');
    yLabel.setAttribute('fill', '#475569');
    yLabel.setAttribute('font-size', '11.5');
    yLabel.setAttribute('font-weight', '600');
    yLabel.setAttribute('text-anchor', 'middle');
    yLabel.textContent = 'CAGR OOS (Rendement Composé Annuel)';
    this.svgParetoChart.appendChild(yLabel);

    // Draw Pareto Frontier Curve (connecting Pareto-optimal points ordered by X)
    const paretoPoints = points
      .filter((p) => p.candidate.is_pareto)
      .sort((a, b) => a.x - b.x);

    if (paretoPoints.length >= 2) {
      let dStr = '';
      paretoPoints.forEach((p, idx) => {
        const px = scaleX(p.x);
        const py = scaleY(p.y);
        dStr += `${idx === 0 ? 'M' : 'L'} ${px.toFixed(1)} ${py.toFixed(1)} `;
      });

      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', dStr);
      path.setAttribute('fill', 'none');
      path.setAttribute('stroke', '#059669');
      path.setAttribute('stroke-width', '2.5');
      path.setAttribute('stroke-dasharray', '5,4');
      this.svgParetoChart.appendChild(path);
    }

    // Draw Scatter Circles
    points.forEach((p) => {
      const cx = scaleX(p.x);
      const cy = scaleY(p.y);
      const isPareto = p.candidate.is_pareto;
      const isQualified = p.candidate.status === 'QUALIFIED';

      const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
      circle.setAttribute('cx', cx.toString());
      circle.setAttribute('cy', cy.toString());
      circle.setAttribute('r', isPareto ? '7.5' : (isQualified ? '6' : '4.5'));
      circle.setAttribute('fill', isPareto ? '#059669' : (isQualified ? '#2563EB' : '#94A3B8'));
      circle.setAttribute('stroke', '#FFFFFF');
      circle.setAttribute('stroke-width', isPareto ? '2.5' : '1.5');
      circle.style.cursor = 'pointer';
      circle.style.transition = 'transform 0.15s ease';

      // Tooltip events
      circle.onmouseenter = (e) => {
        circle.setAttribute('r', (parseFloat(circle.getAttribute('r')) + 3).toString());
        if (this.paretoTooltip) {
          const rect = this.svgParetoChart.getBoundingClientRect();
          this.paretoTooltip.innerHTML = `
            <strong>${p.candidate.name}</strong><br/>
            <span style="color: ${isPareto ? '#059669' : '#2563EB'}; font-weight: 700;">
              ${isPareto ? '\u2728 Front de Pareto (Optimal)' : (isQualified ? 'Qualifié' : 'Dominé')}
            </span><br/>
            <span>CAGR OOS : <strong>${(p.y * 100).toFixed(1)}%</strong></span><br/>
            <span>Max Drawdown : <strong>${(p.x * 100).toFixed(1)}%</strong></span><br/>
            <span>Sharpe OOS : <strong>${p.sharpe.toFixed(2)}</strong></span><br/>
            <span>Turnover : <strong>${(p.turnover * 100).toFixed(0)}% / an</strong></span>
          `;
          this.paretoTooltip.style.left = `${e.clientX - rect.left + 15}px`;
          this.paretoTooltip.style.top = `${e.clientY - rect.top - 10}px`;
          this.paretoTooltip.classList.remove('hidden');
        }
      };

      circle.onmouseleave = () => {
        circle.setAttribute('r', isPareto ? '7.5' : (isQualified ? '6' : '4.5'));
        if (this.paretoTooltip) this.paretoTooltip.classList.add('hidden');
      };

      circle.onclick = () => {
        this.loadCandidateIntoBacktestMode(p.candidate);
      };

      this.svgParetoChart.appendChild(circle);
    });

    // Smart non-overlapping labels layout
    const labelItems = points.map((p) => {
      const isPareto = p.candidate.is_pareto;
      const isQualified = p.candidate.status === 'QUALIFIED';
      return {
        id: p.candidate.candidate_id || p.candidate.name,
        x: scaleX(p.x),
        y: scaleY(p.y),
        text: p.candidate.name || 'Modèle',
        fontSize: isPareto ? 11 : 10,
        fontWeight: isPareto ? '700' : '500',
        color: isPareto ? '#047857' : (isQualified ? '#1E40AF' : '#475569'),
        isPriority: isPareto || isQualified,
        isMono: false,
      };
    });

    const paretoBounds = {
      minX: pad.left + 5,
      maxX: width - pad.right + 25,
      minY: pad.top + 6,
      maxY: height - pad.bottom - 4,
    };

    const positionedLabels = this.computeSmartLabelPositions(labelItems, paretoBounds);

    positionedLabels.forEach((l) => {
      const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      label.setAttribute('x', l.renderX.toString());
      label.setAttribute('y', l.renderY.toString());
      label.setAttribute('fill', l.color);
      label.setAttribute('font-size', l.fontSize.toString());
      label.setAttribute('font-weight', l.fontWeight);
      label.setAttribute('font-family', 'Inter, system-ui, sans-serif');
      label.setAttribute('text-anchor', l.anchor);
      label.setAttribute('class', 'pareto-label');
      label.textContent = l.text;
      this.svgParetoChart.appendChild(label);
    });
  }

  renderCandidatesTable(candidates) {
    if (!this.candidatesTbody) return;
    this.candidatesTbody.innerHTML = '';

    candidates.forEach((c) => {
      const tr = document.createElement('tr');
      const oos = c.oos_metrics || {};
      const is = c.train_metrics || {};
      const h = c.holdout_metrics;

      let statusBadge = `<span class="status-badge-rejected">REJETÉ</span>`;
      if (c.status === 'FAILED') {
        const failureReason = c.parameters && c.parameters.evaluation_error
          ? c.parameters.evaluation_error
          : 'Optimisation infaisable';
        statusBadge = `<span class="status-badge-rejected">ÉCHEC</span>`;
        tr.title = failureReason;
      } else if (c.is_pareto) {
        statusBadge = `<span class="status-badge-pareto"><svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg> PARETO OPTIMAL</span>`;
      } else if (c.status === 'QUALIFIED') {
        statusBadge = `<span class="status-badge-qualified">QUALIFIÉ</span>`;
      }

      const oosSharpe = oos.sharpe_ratio !== undefined ? oos.sharpe_ratio.toFixed(2) : '--';
      const isSharpe = is.sharpe_ratio !== undefined ? is.sharpe_ratio.toFixed(2) : '--';
      const oosCagr = oos.cagr !== undefined ? `${(oos.cagr * 100).toFixed(1)}%` : '--';
      const oosMaxDD = oos.max_drawdown !== undefined ? `${(oos.max_drawdown * 100).toFixed(1)}%` : '--';
      const turnover = oos.turnover !== undefined ? `${(oos.turnover * 100).toFixed(0)}%` : '--';

      let holdoutCell = '<span class="text-muted">🔒 Quarantané</span>';
      if (h && h.sharpe_ratio !== undefined) {
        const hSharpe = h.sharpe_ratio.toFixed(2);
        const diff = (h.sharpe_ratio - (oos.sharpe_ratio || 0)).toFixed(2);
        const diffColor = parseFloat(diff) >= 0 ? 'text-emerald' : 'text-rose';
        holdoutCell = `<strong>${hSharpe}</strong> <small class="${diffColor}">(${diff >= 0 ? '+' : ''}${diff})</small>`;
      }

      tr.innerHTML = `
        <td class="text-center font-mono"><strong>#${c.pareto_rank}</strong></td>
        <td><strong class="cand-clickable-name" style="cursor: pointer; color: var(--color-primary-light, #38BDF8);">${c.name}</strong></td>
        <td><span class="font-mono text-muted" style="font-size: 11px;">${c.method}</span></td>
        <td>${statusBadge}</td>
        <td class="text-right font-mono highlight"><strong>${oosSharpe}</strong></td>
        <td class="text-right font-mono">${isSharpe}</td>
        <td class="text-right font-mono">${oosCagr}</td>
        <td class="text-right font-mono text-rose">${oosMaxDD}</td>
        <td class="text-right font-mono">${turnover}</td>
        <td class="text-center font-mono">${holdoutCell}</td>
        <td class="text-center">
          <div class="candidate-row-actions">
            <button type="button" class="btn-inspect-cand btn-sm" title="Voir les pondérations d'actifs et promouvoir">
              <span>Détails & ⭐</span>
            </button>
            <button type="button" class="btn-deepdive btn-sm" title="Examiner en Mode Backtest / Analyse">
              <span>Analyser</span> &rarr;
            </button>
          </div>
        </td>
      `;

      const inspectBtn = tr.querySelector('.btn-inspect-cand');
      if (inspectBtn) {
        inspectBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          this.openCandidateDetailModal(c);
        });
      }

      const nameSpan = tr.querySelector('.cand-clickable-name');
      if (nameSpan) {
        nameSpan.addEventListener('click', (e) => {
          e.stopPropagation();
          this.openCandidateDetailModal(c);
        });
      }

      const deepdiveBtn = tr.querySelector('.btn-deepdive');
      if (deepdiveBtn) {
        deepdiveBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          this.loadCandidateIntoBacktestMode(c);
        });
      }

      this.candidatesTbody.appendChild(tr);
    });
  }

  renderHoldoutSection(data) {
    if (!this.holdoutMetricsGrid) return;

    if (!data.holdout_revealed) {
      this.holdoutMetricsGrid.classList.add('hidden');
      if (this.btnRevealHoldout) {
        this.btnRevealHoldout.disabled = false;
        this.btnRevealHoldout.textContent = 'Dévoiler le Holdout Quarantané';
      }
      return;
    }

    // Holdout revealed: show summary cards
    this.holdoutMetricsGrid.classList.remove('hidden');
    if (this.btnRevealHoldout) {
      this.btnRevealHoldout.disabled = true;
      this.btnRevealHoldout.textContent = 'Holdout Dévoilé (Scellé)';
    }

    const paretoCandidates = data.candidates.filter((c) => c.is_pareto && c.holdout_metrics);
    const topCand = paretoCandidates.length > 0 ? paretoCandidates[0] : (data.candidates[0] || null);

    if (!topCand || !topCand.holdout_metrics) return;

    const hm = topCand.holdout_metrics;
    const om = topCand.oos_metrics || {};

    const diffSharpe = ((hm.sharpe_ratio || 0) - (om.sharpe_ratio || 0)).toFixed(2);
    const degradationColor = parseFloat(diffSharpe) >= -0.2 ? 'text-emerald' : 'text-rose';

    this.holdoutMetricsGrid.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-header"><span class="kpi-title">Modèle Pareto #1</span></div>
        <div class="kpi-value">${topCand.name}</div>
        <div class="kpi-sub">Validation Holdout Quarantané</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header"><span class="kpi-title">CAGR Holdout</span></div>
        <div class="kpi-value font-mono text-emerald">${(hm.cagr * 100).toFixed(1)}%</div>
        <div class="kpi-sub">OOS : ${(om.cagr ? (om.cagr * 100).toFixed(1) : '--')}%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header"><span class="kpi-title">Sharpe Holdout</span></div>
        <div class="kpi-value font-mono highlight">${hm.sharpe_ratio.toFixed(2)}</div>
        <div class="kpi-sub">OOS : ${(om.sharpe_ratio ? om.sharpe_ratio.toFixed(2) : '--')}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-header"><span class="kpi-title">Dégradation OOS &rarr; Holdout</span></div>
        <div class="kpi-value font-mono ${degradationColor}">${parseFloat(diffSharpe) >= 0 ? '+' : ''}${diffSharpe}</div>
        <div class="kpi-sub">${parseFloat(diffSharpe) >= -0.2 ? '\u2705 Stabilité Confirmée' : '\u26a0\ufe0f Surapprentissage Possible'}</div>
      </div>
    `;
  }

  async loadExperimentsList(selectedId = null) {
    if (!this.researchExperimentSelect) return;

    try {
      const res = await fetch('/api/research/experiments');
      if (!res.ok) throw new Error('Impossible de charger la liste des expériences');

      const experiments = await res.json();
      this.researchExperimentSelect.innerHTML = '<option value="">-- Charger une expérience existante --</option>';

      if (Array.isArray(experiments) && experiments.length > 0) {
        experiments.forEach((exp) => {
          const opt = document.createElement('option');
          opt.value = exp.experiment_id;
          const name = exp.name || exp.experiment_id;
          const count = exp.candidates ? exp.candidates.length : 0;
          const status = exp.status || 'COMPLETED';
          opt.textContent = `${name} [${exp.experiment_id.slice(0, 8)}] (${count} modèles - ${status})`;
          this.researchExperimentSelect.appendChild(opt);
        });

        // If target ID or default first
        const targetId = selectedId || (this.currentTournamentExperiment ? this.currentTournamentExperiment.experiment_id : experiments[0].experiment_id);
        if (targetId) {
          this.researchExperimentSelect.value = targetId;
          await this.loadExperimentById(targetId);
        }
      }
    } catch (e) {
      console.warn('Erreur chargement liste expériences:', e);
    }
  }

  async loadExperimentById(experimentId) {
    if (!experimentId) return;

    try {
      const res = await fetch(`/api/research/experiments/${encodeURIComponent(experimentId)}`);
      if (!res.ok) throw new Error(`Expérience ${experimentId} introuvable`);

      const data = await res.json();
      this.currentTournamentExperiment = data;
      if (this.tournamentResults) this.tournamentResults.classList.remove('hidden');
      this.renderTournamentResults(data);
    } catch (e) {
      console.error('Erreur chargement expérience:', e);
      alert(`Erreur : ${e.message}`);
    }
  }

  openCandidateDetailModal(candidate) {
    if (!candidate || !this.modalCandidateDetail) return;
    this.selectedCandidate = candidate;

    // Set Header
    if (this.candModalExpName && this.currentTournamentExperiment) {
      this.candModalExpName.textContent = `Expérience : ${this.currentTournamentExperiment.name || this.currentTournamentExperiment.experiment_id}`;
    }
    if (this.candModalTitle) {
      const paretoTag = candidate.is_pareto ? ' ⭐ (Pareto Optimal)' : '';
      this.candModalTitle.textContent = `${candidate.name} — ${candidate.method}${paretoTag}`;
    }

    // Set KPIs
    if (this.candModalKpis) {
      const train = candidate.train_metrics || {};
      const val = candidate.val_metrics || {};
      const oos = candidate.oos_metrics || {};
      const h = candidate.holdout_metrics;

      this.candModalKpis.innerHTML = `
        <div class="cand-kpi-box">
          <span class="cand-kpi-label">Entraînement (In-Sample)</span>
          <span class="cand-kpi-val">${train.sharpe_ratio !== undefined ? train.sharpe_ratio.toFixed(2) : '--'} Sharpe</span>
          <span class="cand-kpi-sub">CAGR: ${train.cagr !== undefined ? (train.cagr * 100).toFixed(1) + '%' : '--'} | MaxDD: ${train.max_drawdown !== undefined ? (train.max_drawdown * 100).toFixed(1) + '%' : '--'}</span>
        </div>
        <div class="cand-kpi-box">
          <span class="cand-kpi-label">Validation</span>
          <span class="cand-kpi-val">${val.sharpe_ratio !== undefined ? val.sharpe_ratio.toFixed(2) : '--'} Sharpe</span>
          <span class="cand-kpi-sub">CAGR: ${val.cagr !== undefined ? (val.cagr * 100).toFixed(1) + '%' : '--'} | MaxDD: ${val.max_drawdown !== undefined ? (val.max_drawdown * 100).toFixed(1) + '%' : '--'}</span>
        </div>
        <div class="cand-kpi-box highlight-box">
          <span class="cand-kpi-label">Hors-Échantillon (OOS)</span>
          <span class="cand-kpi-val font-mono highlight">${oos.sharpe_ratio !== undefined ? oos.sharpe_ratio.toFixed(2) : '--'} Sharpe</span>
          <span class="cand-kpi-sub">CAGR: ${oos.cagr !== undefined ? (oos.cagr * 100).toFixed(1) + '%' : '--'} | MaxDD: ${oos.max_drawdown !== undefined ? (oos.max_drawdown * 100).toFixed(1) + '%' : '--'}</span>
        </div>
        <div class="cand-kpi-box">
          <span class="cand-kpi-label">Holdout Quarantané</span>
          <span class="cand-kpi-val font-mono">${h && h.sharpe_ratio !== undefined ? h.sharpe_ratio.toFixed(2) + ' Sharpe' : '🔒 Quarantané'}</span>
          <span class="cand-kpi-sub">${h && h.cagr !== undefined ? 'CAGR: ' + (h.cagr * 100).toFixed(1) + '%' : 'Non dévoilé'}</span>
        </div>
      `;
    }

    // Set Asset Allocations
    if (this.candModalAllocations) {
      const weights = candidate.weights || {};
      const tickers = Object.keys(weights);

      if (tickers.length === 0) {
        this.candModalAllocations.innerHTML = '<p class="text-muted">Pondérations dynamiques gérées par rebalancement automatique.</p>';
      } else {
        let html = '';
        tickers.forEach((ticker) => {
          const w = weights[ticker] || 0;
          const pct = (w * 100).toFixed(1);
          const name = this.getAssetName(ticker);
          html += `
            <div class="allocation-bar-row">
              <div class="allocation-bar-header">
                <span class="alloc-ticker"><strong>${ticker}</strong> <span class="alloc-name">${name}</span></span>
                <span class="alloc-pct font-mono">${pct}%</span>
              </div>
              <div class="allocation-progress-track">
                <div class="allocation-progress-fill" style="width: ${Math.min(100, Math.max(0, w * 100))}%;"></div>
              </div>
            </div>
          `;
        });
        this.candModalAllocations.innerHTML = html;
      }
    }

    // Set Parameters
    if (this.candModalParams) {
      const p = candidate.parameters || {};
      const rows = [];
      rows.push(`<tr><th>Méthode Quant</th><td><code>${candidate.method}</code></td></tr>`);
      if (p.covariance_estimator) rows.push(`<tr><th>Estimateur Covariance</th><td><code>${p.covariance_estimator}</code></td></tr>`);
      if (p.rebalance_frequency) rows.push(`<tr><th>Rebalancement</th><td><code>${p.rebalance_frequency}</code></td></tr>`);
      if (p.l2_penalty !== undefined) rows.push(`<tr><th>Pénalité L2 Régularisation</th><td><code>${p.l2_penalty}</code></td></tr>`);
      if (p.target_volatility !== undefined) rows.push(`<tr><th>Volatilité Cible</th><td><code>${(p.target_volatility * 100).toFixed(1)}%</code></td></tr>`);
      if (p.turnover_penalty !== undefined) rows.push(`<tr><th>Pénalité de Turnover</th><td><code>${p.turnover_penalty}</code></td></tr>`);
      if (p.risk_free_rate !== undefined) rows.push(`<tr><th>Taux sans Risque (Rf)</th><td><code>${(p.risk_free_rate * 100).toFixed(1)}%</code></td></tr>`);
      if (p.min_weight !== undefined && p.max_weight !== undefined) {
        rows.push(`<tr><th>Bornes de Poids [Min, Max]</th><td><code>[${(p.min_weight * 100).toFixed(0)}%, ${(p.max_weight * 100).toFixed(0)}%]</code></td></tr>`);
      }

      this.candModalParams.innerHTML = `<table class="mini-params-table"><tbody>${rows.join('')}</tbody></table>`;
    }

    // Set default strategy name
    if (this.inputPromoteStratName) {
      this.inputPromoteStratName.value = `${candidate.name} (Production)`;
    }
    if (this.promoteStatusMessage) {
      this.promoteStatusMessage.classList.add('hidden');
      this.promoteStatusMessage.textContent = '';
    }

    this.modalCandidateDetail.classList.remove('hidden');
  }

  async promoteSelectedCandidate() {
    if (!this.selectedCandidate || !this.currentTournamentExperiment) return;

    const stratName = (this.inputPromoteStratName ? this.inputPromoteStratName.value.trim() : '') || this.selectedCandidate.name;
    if (this.btnConfirmPromoteCandidate) this.btnConfirmPromoteCandidate.disabled = true;

    try {
      const res = await fetch('/api/research/promote', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          experiment_id: this.currentTournamentExperiment.experiment_id,
          candidate_id: this.selectedCandidate.candidate_id,
          strategy_name: stratName,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur lors de la promotion de la stratégie');
      }

      const result = await res.json();
      if (this.promoteStatusMessage) {
        this.promoteStatusMessage.innerHTML = `✅ <strong>Succès !</strong> Stratégie enregistrée sous l'identifiant <code>${result.strategy_id}</code> dans le registre de production.`;
        this.promoteStatusMessage.className = 'status-msg status-success';
        this.promoteStatusMessage.classList.remove('hidden');
      }
    } catch (e) {
      console.error('Erreur promotion stratégie:', e);
      if (this.promoteStatusMessage) {
        this.promoteStatusMessage.textContent = `❌ ${e.message}`;
        this.promoteStatusMessage.className = 'status-msg status-error';
        this.promoteStatusMessage.classList.remove('hidden');
      }
    } finally {
      if (this.btnConfirmPromoteCandidate) this.btnConfirmPromoteCandidate.disabled = false;
    }
  }

  loadCandidateIntoBacktestMode(candidate) {
    if (!candidate) return;

    // Switch to studio tab
    const studioTabBtn = document.querySelector('.nav-tab-btn[data-view="studio"]');
    if (studioTabBtn) studioTabBtn.click();

    // Map candidate method to strategy-select
    if (this.strategySelect && candidate.method) {
      this.strategySelect.value = candidate.method;
    }

    // Set universe tickers if inputs available
    if (this.currentTournamentExperiment && Array.isArray(this.currentTournamentExperiment.universe)) {
      this.setAssetRows(this.currentTournamentExperiment.universe);
      this.setConstructionMode('optimization');
    }

    // Set dates from experiment
    if (this.currentTournamentExperiment) {
      if (this.startDateInput) this.startDateInput.value = this.currentTournamentExperiment.train_start;
      if (this.endDateInput) {
        this.endDateInput.value = this.currentTournamentExperiment.oos_end || this.currentTournamentExperiment.train_end;
      }
    }

    // Run deep-dive analysis
    this.runAnalysis();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async revealQuarantinedHoldout() {
    if (!this.currentTournamentExperiment || !this.btnRevealHoldout) return;
    this.btnRevealHoldout.disabled = true;
    this.btnRevealHoldout.textContent = 'Révélation en cours...';

    try {
      const res = await fetch('/api/research/reveal-holdout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ experiment_id: this.currentTournamentExperiment.experiment_id }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur lors du dévoilement du holdout');
      }

      const updatedExp = await res.json();
      this.currentTournamentExperiment = updatedExp;
      this.renderTournamentResults(updatedExp);
    } catch (e) {
      console.error('Erreur révélation holdout:', e);
      alert(`Erreur : ${e.message}`);
      this.btnRevealHoldout.disabled = false;
      this.btnRevealHoldout.textContent = 'Dévoiler le Holdout Quarantané';
    }
  }

  /* ==========================================================================
     HUB D'ACTIFS CONTROLLER METHODS
     ========================================================================== */
  async loadHubAssets() {
    if (this.hubLoadingIndicator) this.hubLoadingIndicator.classList.remove('hidden');
    if (this.hubEmptyState) this.hubEmptyState.classList.add('hidden');
    if (this.hubErrorState) this.hubErrorState.classList.add('hidden');
    if (this.hubAssetsTbody) this.hubAssetsTbody.innerHTML = '';

    try {
      const res = await fetch('/api/hub/assets');
      if (!res.ok) {
        throw new Error('Erreur lors du chargement des actifs');
      }
      const data = await res.json();
      this.hubAssets = Array.isArray(data) ? data : [];
      this.hubAssets.forEach((asset) => {
        const sym = (asset.symbol || asset.ticker || '').toUpperCase();
        if (sym) {
          this.assetNamesMap.set(sym, asset.name || sym);
        }
      });
      this.populateCatalogSelect();
      this.renderHubAssets();
      this.renderTickerTags();
    } catch (e) {
      console.error('Erreur Hub d’actifs:', e);
      if (this.hubErrorState) {
        this.hubErrorState.textContent = `Données indisponibles : ${e.message}`;
        this.hubErrorState.classList.remove('hidden');
      }
    } finally {
      if (this.hubLoadingIndicator) this.hubLoadingIndicator.classList.add('hidden');
    }
  }

  filterHubAssets(query) {
    this.hubFilterText = (query || '').trim().toLowerCase();
    if (this.hubClearSearchBtn) {
      if (this.hubFilterText.length > 0) {
        this.hubClearSearchBtn.classList.remove('hidden');
      } else {
        this.hubClearSearchBtn.classList.add('hidden');
      }
    }
    this.renderHubAssets();
  }

  renderHubAssets() {
    if (!this.hubAssetsTbody) return;
    const q = this.hubFilterText;
    const filtered = this.hubAssets.filter((item) => {
      if (!q) return true;
      const s = (item.symbol || '').toLowerCase();
      const n = (item.name || '').toLowerCase();
      const isin = (item.isin || '').toLowerCase();
      const sec = (item.sector_type || '').toLowerCase();
      const geo = (item.geo_region || '').toLowerCase();
      const curr = (item.currency || '').toLowerCase();
      return s.includes(q) || n.includes(q) || isin.includes(q) || sec.includes(q) || geo.includes(q) || curr.includes(q);
    });

    if (this.hubAssetsCount) {
      this.hubAssetsCount.textContent = `${filtered.length} actif${filtered.length > 1 ? 's' : ''}`;
    }

    if (filtered.length === 0) {
      this.hubAssetsTbody.innerHTML = '';
      if (this.hubEmptyState) this.hubEmptyState.classList.remove('hidden');
      return;
    }

    if (this.hubEmptyState) this.hubEmptyState.classList.add('hidden');

    const formatCurrencyPrice = (price, currency) => {
      if (price === null || price === undefined || isNaN(price)) return '—';
      const symbolMap = { USD: '$', EUR: '€', GBP: '£', CHF: 'CHF ' };
      const prefix = symbolMap[currency] || `${currency} `;
      return `${prefix}${Number(price).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    };

    const rowsHtml = filtered.map((item) => {
      const sym = item.symbol || '';
      const name = item.name || sym;
      const isin = item.isin || '<span style="color:var(--text-muted); font-size:11px;">—</span>';
      const curr = item.currency || 'USD';
      const priceStr = formatCurrencyPrice(item.current_price, curr);
      const geo = item.geo_region || 'États-Unis';
      const sector = item.sector_type || 'Actions';
      const dateStr = item.last_date || '—';
      const isChecked = this.selectedHubSymbols.has(sym);

      let perfBadge = '<span class="hub-perf-badge hub-perf-neutral">—</span>';
      if (item.return_1y !== null && item.return_1y !== undefined && !isNaN(item.return_1y)) {
        const ret = Number(item.return_1y);
        if (ret > 0) {
          perfBadge = `<span class="hub-perf-badge hub-perf-positive">▲ +${ret.toFixed(2)}%</span>`;
        } else if (ret < 0) {
          perfBadge = `<span class="hub-perf-badge hub-perf-negative">▼ ${ret.toFixed(2)}%</span>`;
        } else {
          perfBadge = `<span class="hub-perf-badge hub-perf-neutral">0.00%</span>`;
        }
      }

      return `
        <tr data-symbol="${sym}">
          <td class="col-select" style="text-align: center;">
            <input type="checkbox" class="hub-row-checkbox" data-symbol="${sym}" ${isChecked ? 'checked' : ''} />
          </td>
          <td class="col-ticker">${sym}</td>
          <td class="col-name" style="font-weight: 500;">${name}</td>
          <td class="col-isin">${isin}</td>
          <td class="col-price" style="text-align: right; font-weight: 600; font-family: ui-monospace, monospace;">${priceStr}</td>
          <td class="col-perf" style="text-align: right;">${perfBadge}</td>
          <td class="col-curr" style="text-align: center;"><span class="hub-tag-badge">${curr}</span></td>
          <td class="col-geo"><span class="hub-geo-badge">${geo}</span></td>
          <td class="col-sector"><span class="hub-tag-badge">${sector}</span></td>
          <td class="col-date" style="text-align: center; font-size: 12px; color: var(--text-muted);">${dateStr}</td>
          <td class="col-actions" style="text-align: center;">
            <button type="button" class="hub-btn-delete" title="Supprimer ${sym} de la base" data-action="delete-asset" data-symbol="${sym}">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="3 6 5 6 21 6"></polyline>
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
              </svg>
            </button>
          </td>
        </tr>
      `;
    }).join('');

    this.hubAssetsTbody.innerHTML = rowsHtml;

    // Attach row checkbox handlers
    const rowCheckboxes = this.hubAssetsTbody.querySelectorAll('.hub-row-checkbox');
    rowCheckboxes.forEach((cb) => {
      cb.addEventListener('change', (e) => {
        e.stopPropagation();
        const sym = cb.dataset.symbol;
        if (!sym) return;
        if (cb.checked) {
          this.selectedHubSymbols.add(sym);
        } else {
          this.selectedHubSymbols.delete(sym);
        }
        this.updateHubSelectionUI(filtered);
      });
    });

    // Attach delete handlers
    const deleteButtons = this.hubAssetsTbody.querySelectorAll('button[data-action="delete-asset"]');
    deleteButtons.forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const symbol = btn.dataset.symbol;
        if (symbol) this.deleteHubAsset(symbol);
      });
    });

    this.updateHubSelectionUI(filtered);
  }

  updateHubSelectionUI(filteredList = null) {
    const count = this.selectedHubSymbols.size;
    if (this.hubSelectedCount) {
      this.hubSelectedCount.textContent = count.toString();
    }
    if (this.btnCompareHubAssets) {
      this.btnCompareHubAssets.disabled = count < 2;
    }
    if (this.hubSelectAllCheckbox) {
      const list = filteredList || this.hubAssets;
      const visibleSymbols = list.map((a) => a.symbol).filter(Boolean);
      if (visibleSymbols.length === 0) {
        this.hubSelectAllCheckbox.checked = false;
        this.hubSelectAllCheckbox.indeterminate = false;
      } else {
        const selectedVisibleCount = visibleSymbols.filter((s) => this.selectedHubSymbols.has(s)).length;
        if (selectedVisibleCount === visibleSymbols.length) {
          this.hubSelectAllCheckbox.checked = true;
          this.hubSelectAllCheckbox.indeterminate = false;
        } else if (selectedVisibleCount > 0) {
          this.hubSelectAllCheckbox.checked = false;
          this.hubSelectAllCheckbox.indeterminate = true;
        } else {
          this.hubSelectAllCheckbox.checked = false;
          this.hubSelectAllCheckbox.indeterminate = false;
        }
      }
    }
  }

  toggleHubSelectAll(isChecked) {
    const q = this.hubFilterText;
    const filtered = this.hubAssets.filter((item) => {
      if (!q) return true;
      const s = (item.symbol || '').toLowerCase();
      const n = (item.name || '').toLowerCase();
      const isin = (item.isin || '').toLowerCase();
      const sec = (item.sector_type || '').toLowerCase();
      const geo = (item.geo_region || '').toLowerCase();
      const curr = (item.currency || '').toLowerCase();
      return s.includes(q) || n.includes(q) || isin.includes(q) || sec.includes(q) || geo.includes(q) || curr.includes(q);
    });

    filtered.forEach((item) => {
      if (item.symbol) {
        if (isChecked) {
          this.selectedHubSymbols.add(item.symbol);
        } else {
          this.selectedHubSymbols.delete(item.symbol);
        }
      }
    });

    if (this.hubAssetsTbody) {
      const checkboxes = this.hubAssetsTbody.querySelectorAll('.hub-row-checkbox');
      checkboxes.forEach((cb) => {
        const sym = cb.dataset.symbol;
        cb.checked = this.selectedHubSymbols.has(sym);
      });
    }

    this.updateHubSelectionUI(filtered);
  }

  openCompareAssetsModal() {
    if (this.selectedHubSymbols.size < 2) return;
    if (this.modalCompareAssets) {
      this.modalCompareAssets.classList.remove('hidden');
    }
    this.loadAssetComparison();
  }

  closeCompareAssetsModal() {
    if (this.modalCompareAssets) {
      this.modalCompareAssets.classList.add('hidden');
    }
  }

  async loadAssetComparison() {
    const symbols = Array.from(this.selectedHubSymbols);
    if (symbols.length < 2) return;

    if (this.compareModalSubtitle) {
      this.compareModalSubtitle.textContent = `Comparaison de ${symbols.length} actifs (${symbols.join(', ')}) • Période : ${this.compareActivePeriod}`;
    }
    if (this.compareLoading) this.compareLoading.classList.remove('hidden');
    if (this.compareError) this.compareError.classList.add('hidden');
    if (this.compareContent) this.compareContent.style.opacity = '0.4';

    try {
      const res = await fetch('/api/hub/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbols: symbols,
          period: this.compareActivePeriod,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Erreur lors du calcul de comparaison' }));
        throw new Error(err.detail || 'Erreur lors du calcul');
      }

      const data = await res.json();
      this.currentCompareData = data;
      this.renderAssetComparison(data);
    } catch (e) {
      console.error('Erreur comparaison multi-actifs:', e);
      if (this.compareError) {
        this.compareError.textContent = `Erreur : ${e.message}`;
        this.compareError.classList.remove('hidden');
      }
    } finally {
      if (this.compareLoading) this.compareLoading.classList.add('hidden');
      if (this.compareContent) this.compareContent.style.opacity = '1';
    }
  }

  renderAssetComparison(data) {
    if (!data || !Array.isArray(data.items) || data.items.length === 0) return;

    const PALETTE = ['#38bdf8', '#10b981', '#f59e0b', '#ec4899', '#a855f7', '#06b6d4', '#f97316', '#14b8a6', '#6366f1', '#e11d48', '#84cc16'];
    const symbolColors = new Map();
    data.items.forEach((item, idx) => {
      symbolColors.set(item.symbol, PALETTE[idx % PALETTE.length]);
    });

    if (this.comparePeriodDates) {
      this.comparePeriodDates.textContent = `Du ${data.start_date} au ${data.end_date} (${data.trading_days} séances)`;
    }

    // 1. Legend
    if (this.compareChartLegend) {
      this.compareChartLegend.innerHTML = data.items.map((item) => {
        const color = symbolColors.get(item.symbol);
        const retPct = (item.total_return * 100).toFixed(2);
        const sign = item.total_return >= 0 ? '+' : '';
        return `
          <div class="compare-legend-badge">
            <span class="compare-legend-color" style="background-color: ${color};"></span>
            <span>${item.symbol}</span>
            <span style="color: ${item.total_return >= 0 ? '#10b981' : '#f43f5e'}; font-family: monospace;">${sign}${retPct}%</span>
          </div>
        `;
      }).join('');
    }

    // 2. Trajectory SVG Chart (Base 100)
    if (this.compareChartSvg && Array.isArray(data.timeseries) && data.timeseries.length >= 2) {
      const svg = this.compareChartSvg;
      svg.innerHTML = '';
      const width = 960;
      const height = 340;
      const padding = { top: 25, right: 35, bottom: 40, left: 60 };
      const plotW = width - padding.left - padding.right;
      const plotH = height - padding.top - padding.bottom;

      const allValues = [];
      data.timeseries.forEach((pt) => {
        data.items.forEach((item) => {
          if (pt.values && pt.values[item.symbol] !== undefined) {
            allValues.push(pt.values[item.symbol]);
          }
        });
      });

      let minV = Math.min(...allValues);
      let maxV = Math.max(...allValues);
      const span = maxV - minV || 1;
      const minVal = minV - span * 0.05;
      const maxVal = maxV + span * 0.05;
      const valSpan = maxVal - minVal || 1;

      // Draw horizontal grid lines & Y-axis labels
      const gridSteps = 4;
      for (let i = 0; i <= gridSteps; i++) {
        const y = padding.top + (plotH / gridSteps) * i;
        const lineVal = maxVal - (valSpan / gridSteps) * i;

        const gridLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        gridLine.setAttribute('x1', padding.left.toString());
        gridLine.setAttribute('y1', y.toString());
        gridLine.setAttribute('x2', (width - padding.right).toString());
        gridLine.setAttribute('y2', y.toString());
        gridLine.setAttribute('stroke', 'rgba(255, 255, 255, 0.07)');
        gridLine.setAttribute('stroke-dasharray', '3,3');
        gridLine.setAttribute('stroke-width', '1');
        svg.appendChild(gridLine);

        const yTxt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        yTxt.setAttribute('x', (padding.left - 10).toString());
        yTxt.setAttribute('y', (y + 4).toString());
        yTxt.setAttribute('text-anchor', 'end');
        yTxt.setAttribute('fill', '#94a3b8');
        yTxt.setAttribute('font-size', '11');
        yTxt.setAttribute('font-family', 'ui-monospace, monospace');
        yTxt.textContent = lineVal.toFixed(0);
        svg.appendChild(yTxt);
      }

      // Base 100 Reference line
      if (minVal <= 100 && 100 <= maxVal) {
        const y100 = padding.top + plotH - ((100 - minVal) / valSpan) * plotH;
        const baseLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        baseLine.setAttribute('x1', padding.left.toString());
        baseLine.setAttribute('y1', y100.toString());
        baseLine.setAttribute('x2', (width - padding.right).toString());
        baseLine.setAttribute('y2', y100.toString());
        baseLine.setAttribute('stroke', 'rgba(255, 255, 255, 0.28)');
        baseLine.setAttribute('stroke-dasharray', '4,3');
        baseLine.setAttribute('stroke-width', '1.2');
        svg.appendChild(baseLine);

        const baseLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        baseLabel.setAttribute('x', (width - padding.right - 4).toString());
        baseLabel.setAttribute('y', (y100 - 6).toString());
        baseLabel.setAttribute('text-anchor', 'end');
        baseLabel.setAttribute('fill', '#cbd5e1');
        baseLabel.setAttribute('font-size', '10');
        baseLabel.setAttribute('font-weight', '600');
        baseLabel.textContent = 'Réf. Base 100';
        svg.appendChild(baseLabel);
      }

      // Draw series lines
      const totalPoints = data.timeseries.length;
      data.items.forEach((item) => {
        const color = symbolColors.get(item.symbol) || '#3b82f6';
        const pts = [];

        data.timeseries.forEach((pt, idx) => {
          if (pt.values && pt.values[item.symbol] !== undefined) {
            const x = padding.left + (idx / (totalPoints - 1)) * plotW;
            const y = padding.top + plotH - ((pt.values[item.symbol] - minVal) / valSpan) * plotH;
            pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
          }
        });

        if (pts.length > 0) {
          const polyline = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
          polyline.setAttribute('points', pts.join(' '));
          polyline.setAttribute('fill', 'none');
          polyline.setAttribute('stroke', color);
          polyline.setAttribute('stroke-width', '2.2');
          polyline.setAttribute('stroke-linejoin', 'round');
          polyline.setAttribute('stroke-linecap', 'round');
          svg.appendChild(polyline);
        }
      });

      // Date labels on X axis
      const numDateLabels = 5;
      for (let i = 0; i <= numDateLabels; i++) {
        const idx = Math.min(totalPoints - 1, Math.floor((i / numDateLabels) * (totalPoints - 1)));
        const dStr = data.timeseries[idx].date;
        const x = padding.left + (idx / (totalPoints - 1)) * plotW;

        const xTxt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        xTxt.setAttribute('x', x.toString());
        xTxt.setAttribute('y', (height - 12).toString());
        xTxt.setAttribute('text-anchor', i === 0 ? 'start' : i === numDateLabels ? 'end' : 'middle');
        xTxt.setAttribute('fill', '#94a3b8');
        xTxt.setAttribute('font-size', '11');
        xTxt.setAttribute('font-family', 'ui-monospace, monospace');
        xTxt.textContent = dStr;
        svg.appendChild(xTxt);
      }

      // Hover crosshair & interactive tooltip
      const hoverLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      hoverLine.setAttribute('y1', padding.top.toString());
      hoverLine.setAttribute('y2', (padding.top + plotH).toString());
      hoverLine.setAttribute('stroke', 'rgba(255, 255, 255, 0.4)');
      hoverLine.setAttribute('stroke-width', '1');
      hoverLine.setAttribute('stroke-dasharray', '3,3');
      hoverLine.setAttribute('style', 'display: none;');
      svg.appendChild(hoverLine);

      const overlay = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      overlay.setAttribute('x', padding.left.toString());
      overlay.setAttribute('y', padding.top.toString());
      overlay.setAttribute('width', plotW.toString());
      overlay.setAttribute('height', plotH.toString());
      overlay.setAttribute('fill', 'transparent');
      overlay.style.cursor = 'crosshair';
      svg.appendChild(overlay);

      overlay.addEventListener('mousemove', (e) => {
        const rect = svg.getBoundingClientRect();
        const mouseX = e.clientX - rect.left;
        const normX = Math.max(0, Math.min(1, (mouseX - (padding.left * rect.width / width)) / (plotW * rect.width / width)));
        const idx = Math.min(totalPoints - 1, Math.max(0, Math.round(normX * (totalPoints - 1))));
        const pt = data.timeseries[idx];
        if (!pt) return;

        const lineX = padding.left + (idx / (totalPoints - 1)) * plotW;
        hoverLine.setAttribute('x1', lineX.toString());
        hoverLine.setAttribute('x2', lineX.toString());
        hoverLine.setAttribute('style', 'display: block;');

        if (this.compareChartTooltip) {
          const rows = data.items.map((item) => {
            const color = symbolColors.get(item.symbol);
            const val = pt.values ? pt.values[item.symbol] : null;
            if (val === null || val === undefined) return '';
            const diff = val - 100;
            const diffSign = diff >= 0 ? '+' : '';
            return `
              <div class="compare-tooltip-row">
                <span style="display:flex; align-items:center; gap:5px;">
                  <span style="width:8px; height:8px; border-radius:50%; background:${color}; display:inline-block;"></span>
                  <strong>${item.symbol}</strong>
                </span>
                <span style="font-family: monospace; font-weight: 600;">
                  ${val.toFixed(2)} (${diffSign}${diff.toFixed(2)}%)
                </span>
              </div>
            `;
          }).join('');

          this.compareChartTooltip.innerHTML = `
            <div class="compare-tooltip-date">${pt.date}</div>
            ${rows}
          `;

          const clientXRel = ((lineX) / width) * 100;
          this.compareChartTooltip.style.left = `${clientXRel}%`;
          this.compareChartTooltip.style.top = '25%';
          this.compareChartTooltip.classList.remove('hidden');
        }
      });

      overlay.addEventListener('mouseleave', () => {
        hoverLine.setAttribute('style', 'display: none;');
        if (this.compareChartTooltip) {
          this.compareChartTooltip.classList.add('hidden');
        }
      });
    }

    // 3. Financial Metrics Table
    if (this.compareMetricsTbody) {
      this.compareMetricsTbody.innerHTML = data.items.map((item) => {
        const color = symbolColors.get(item.symbol);
        const totSign = item.total_return >= 0 ? '+' : '';
        const cagrSign = item.cagr >= 0 ? '+' : '';
        const totClass = item.total_return >= 0 ? 'pos' : 'neg';
        const cagrClass = item.cagr >= 0 ? 'pos' : 'neg';

        return `
          <tr>
            <td>
              <div class="compare-asset-cell">
                <span class="compare-asset-pill" style="background-color: ${color};"></span>
                <div>
                  <div class="compare-asset-sym">${item.symbol}</div>
                  <div class="compare-asset-name">${item.name}</div>
                </div>
              </div>
            </td>
            <td style="text-align: right;" class="compare-val ${totClass}">
              ${totSign}${(item.total_return * 100).toFixed(2)}%
            </td>
            <td style="text-align: right;" class="compare-val ${cagrClass}">
              ${cagrSign}${(item.cagr * 100).toFixed(2)}%
            </td>
            <td style="text-align: right;" class="compare-val">
              ${(item.annualized_volatility * 100).toFixed(2)}%
            </td>
            <td style="text-align: right;" class="compare-val neg">
              ${(item.max_drawdown * 100).toFixed(2)}%
            </td>
            <td style="text-align: right;" class="compare-val">
              ${item.sharpe_ratio.toFixed(2)}
            </td>
            <td style="text-align: right;" class="compare-val">
              ${item.calmar_ratio.toFixed(2)}
            </td>
          </tr>
        `;
      }).join('');
    }

    // 4. Correlation Matrix Heatmap
    if (this.correlationMatrixContainer && data.correlation_matrix) {
      const { symbols, matrix } = data.correlation_matrix;

      const headerHtml = `
        <thead>
          <tr>
            <th style="text-align: left; padding-left: 12px; color: var(--text-muted); font-size: 11px;">ACTIFS</th>
            ${symbols.map((s) => `<th>${s}</th>`).join('')}
          </tr>
        </thead>
      `;

      const rowsHtml = symbols.map((symA) => {
        const cells = symbols.map((symB) => {
          const val = matrix[symA] && matrix[symA][symB] !== undefined ? matrix[symA][symB] : null;
          if (val === null) {
            return `<td class="corr-matrix-cell" style="background: rgba(255,255,255,0.04); color: #64748b;">—</td>`;
          }

          const isDiag = symA === symB;
          const visual = this.getCorrelationCellVisual(val, isDiag);
          const formattedVal = val >= 0 ? `+${val.toFixed(2)}` : val.toFixed(2);
          return `
            <td class="corr-matrix-cell" style="background: ${visual.bg}; color: ${visual.textColor}; border: ${visual.border};" title="Corrélation journalière (${symA} vs ${symB}) = ${val.toFixed(3)}">
              ${formattedVal}
            </td>
          `;
        }).join('');

        return `
          <tr>
            <th style="text-align: left; padding-left: 12px;">${symA}</th>
            ${cells}
          </tr>
        `;
      }).join('');

      this.correlationMatrixContainer.innerHTML = `
        <table class="corr-matrix-table">
          ${headerHtml}
          <tbody>${rowsHtml}</tbody>
        </table>
      `;
    }
  }

  resetAssetLookupPreview() {
    if (this.assetLookupTimeout) {
      clearTimeout(this.assetLookupTimeout);
      this.assetLookupTimeout = null;
    }
    if (this.assetLookupContainer) this.assetLookupContainer.classList.add('hidden');
    if (this.assetLookupLoading) this.assetLookupLoading.classList.add('hidden');
    if (this.assetLookupResult) this.assetLookupResult.classList.add('hidden');
    if (this.assetLookupSuggestion) this.assetLookupSuggestion.classList.add('hidden');
    if (this.assetLookupNotfound) this.assetLookupNotfound.classList.add('hidden');
    if (this.btnApplySuggestion) delete this.btnApplySuggestion.dataset.symbol;
  }

  async lookupAssetMetadata(query) {
    if (!query || query.length < 2) {
      this.resetAssetLookupPreview();
      return;
    }

    if (this.assetLookupContainer) this.assetLookupContainer.classList.remove('hidden');
    if (this.assetLookupLoading) this.assetLookupLoading.classList.remove('hidden');
    if (this.assetLookupResult) this.assetLookupResult.classList.add('hidden');
    if (this.assetLookupSuggestion) this.assetLookupSuggestion.classList.add('hidden');
    if (this.assetLookupNotfound) this.assetLookupNotfound.classList.add('hidden');

    try {
      const res = await fetch(`/api/hub/assets/lookup?query=${encodeURIComponent(query)}`);
      if (!res.ok) {
        throw new Error('Erreur lors de la recherche des métadonnées');
      }
      const data = await res.json();

      if (this.assetLookupLoading) this.assetLookupLoading.classList.add('hidden');

      if (data.found) {
        if (this.previewAssetName) this.previewAssetName.textContent = data.name || data.symbol;
        if (this.previewAssetTicker) this.previewAssetTicker.textContent = data.symbol || '-';
        if (this.previewAssetIsin) this.previewAssetIsin.textContent = data.isin || 'Non renseigné';
        if (this.previewAssetExchange) this.previewAssetExchange.textContent = data.exchange || 'Bourse';
        if (this.previewAssetCurrency) this.previewAssetCurrency.textContent = data.currency || 'USD';
        if (this.previewAssetType) {
          const typeLabels = {
            equity: 'Actions',
            etf: 'ETF / Tracker',
            crypto: 'Crypto',
            index: 'Indice',
            commodity: 'Matières premières',
          };
          this.previewAssetType.textContent = typeLabels[data.asset_class] || data.asset_class || 'Actions';
        }
        if (this.previewAssetSource) {
          this.previewAssetSource.innerHTML = `
            <span style="width: 6px; height: 6px; border-radius: 50%; background: #10b981; display: inline-block;"></span>
            ${data.data_source || 'Yahoo Finance'}
          `;
        }
        if (this.assetLookupResult) this.assetLookupResult.classList.remove('hidden');
      } else if (data.suggestion) {
        if (this.previewSuggestionText) {
          this.previewSuggestionText.textContent = data.message || `Actif introuvable. Suggestion : ${data.suggestion}`;
        }
        if (this.btnApplySuggestion) {
          this.btnApplySuggestion.dataset.symbol = data.suggestion;
          this.btnApplySuggestion.textContent = `Utiliser ${data.suggestion}`;
        }
        if (this.assetLookupSuggestion) this.assetLookupSuggestion.classList.remove('hidden');
      } else {
        if (this.previewNotfoundText) {
          this.previewNotfoundText.textContent = data.message || `Aucun actif trouvé pour "${query}".`;
        }
        if (this.assetLookupNotfound) this.assetLookupNotfound.classList.remove('hidden');
      }
    } catch (err) {
      console.warn('Erreur lookup actif:', err);
      if (this.assetLookupLoading) this.assetLookupLoading.classList.add('hidden');
    }
  }

  openAddAssetModal() {
    if (this.modalAddAsset) {
      if (this.inputAssetIdentifier) this.inputAssetIdentifier.value = '';
      if (this.addAssetError) {
        this.addAssetError.textContent = '';
        this.addAssetError.classList.add('hidden');
      }
      this.resetAssetLookupPreview();
      this.modalAddAsset.classList.remove('hidden');
      if (this.inputAssetIdentifier) this.inputAssetIdentifier.focus();
    }
  }

  closeAddAssetModal() {
    if (this.modalAddAsset) {
      this.modalAddAsset.classList.add('hidden');
      this.resetAssetLookupPreview();
    }
  }

  async submitAddAsset() {
    if (!this.inputAssetIdentifier) return;
    const identifier = this.inputAssetIdentifier.value.trim().toUpperCase();
    if (!identifier) return;

    if (this.btnSubmitAddAsset) {
      this.btnSubmitAddAsset.disabled = true;
      this.btnSubmitAddAsset.innerHTML = '<span>Téléchargement...</span>';
    }
    if (this.addAssetError) this.addAssetError.classList.add('hidden');

    try {
      const res = await fetch('/api/hub/assets', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Impossible d’ajouter cet actif');
      }

      await res.json();
      this.closeAddAssetModal();
      await this.loadHubAssets();
      await this.loadCatalogFromApi();
    } catch (e) {
      console.error('Erreur ajout actif:', e);
      if (this.addAssetError) {
        this.addAssetError.textContent = `❌ ${e.message}`;
        this.addAssetError.classList.remove('hidden');
      }
    } finally {
      if (this.btnSubmitAddAsset) {
        this.btnSubmitAddAsset.disabled = false;
        this.btnSubmitAddAsset.innerHTML = '<span>Télécharger & Ajouter</span>';
      }
    }
  }

  async deleteHubAsset(symbol) {
    if (!symbol) return;
    if (!confirm(`Supprimer définitivement l’actif "${symbol}" et son historique de la base DuckDB ?`)) {
      return;
    }

    try {
      const res = await fetch(`/api/hub/assets/${encodeURIComponent(symbol)}`, {
        method: 'DELETE',
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur lors de la suppression');
      }

      await this.loadHubAssets();
      await this.loadCatalogFromApi();
    } catch (e) {
      console.error('Erreur suppression actif:', e);
      alert(`Erreur : ${e.message}`);
    }
  }

  async refreshHubAssets() {
    if (!this.btnRefreshHub) return;
    const origHtml = this.btnRefreshHub.innerHTML;
    this.btnRefreshHub.disabled = true;
    this.btnRefreshHub.innerHTML = '<span>Actualisation...</span>';

    try {
      const res = await fetch('/api/hub/assets/refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });

      if (!res.ok) {
        throw new Error('Erreur lors du rafraîchissement');
      }

      await this.loadHubAssets();
    } catch (e) {
      console.error('Erreur actualisation hub:', e);
      alert(`Erreur : ${e.message}`);
    } finally {
      this.btnRefreshHub.disabled = false;
      this.btnRefreshHub.innerHTML = origHtml;
    }
  }

  // ============================================================================
  // EQUITY MARKET MONITOR METHODS
  // ============================================================================

  async fetchRegionalEquityMonitor(forceRefresh = false) {
    const btnRefresh = document.getElementById('btn-refresh-equity-monitor');
    if (btnRefresh) btnRefresh.classList.add('btn-loading');

    try {
      const url = `/api/equity-monitor${forceRefresh ? '?force_refresh=true' : ''}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error('Échec du chargement du moniteur actions régional');
      const data = await res.json();
      this.regionalEquityData = data;
      this.renderRegionalEquityMonitor(data);
    } catch (err) {
      console.error('Error fetching regional equity monitor:', err);
    } finally {
      if (btnRefresh) btnRefresh.classList.remove('btn-loading');
    }
  }

  renderRegionalEquityMonitor(data) {
    if (!data) return;

    // As of date
    const asOfEl = document.getElementById('equity-monitor-as-of-date');
    if (asOfEl && data.as_of_date) {
      asOfEl.textContent = data.as_of_date;
    }

    if (data.regions) {
      this.renderRegionalCards(data.regions);
      this.renderRegionalTable(data.regions);
    }

    if (data.relative_spreads_vs_us) {
      this.renderRegionalSpreads(data.relative_spreads_vs_us, data.regions);
    }

    this.renderRegionalInsights(data.cross_variable_insights || [], data.methodology_notes || []);
  }

  renderRegionalCards(regions) {
    const container = document.getElementById('equity-cards-grid');
    if (!container) return;

    const flags = {
      us: '🇺🇸',
      europe: '🇪🇺',
      japan: '🇯🇵',
      em: '🌏',
    };

    const valLabels = {
      cheap: 'Bon Marché',
      neutral: 'Neutre',
      expensive: 'Cher',
    };

    const cycleLabels = {
      expansion: 'Expansion',
      slowdown: 'Ralentissement',
      contraction: 'Contraction',
      recovery: 'Reprise',
    };

    let html = '';
    const order = ['us', 'europe', 'japan', 'em'];

    for (const rid of order) {
      const r = regions[rid];
      if (!r) continue;

      const flag = flags[rid] || '🌐';
      const val = r.valuation || {};
      const fnd = r.fundamentals || {};
      const mac = r.macro_cycle || {};
      const mon = r.monetary_rates || {};
      const mom = r.momentum || {};
      const cur = r.currency || {};

      const valStatus = val.valuation_status || 'neutral';
      const valLabel = valLabels[valStatus] || valStatus;
      const cyclePhase = mac.cycle_phase || 'expansion';
      const cycleLabel = cycleLabels[cyclePhase] || cyclePhase;

      const isPePercentile = rid === 'us' && Number.isFinite(val.pe_percentile_vs_history);
      const hasDistributionYieldPercentile = rid !== 'us' && Number.isFinite(val.distribution_yield_percentile_vs_history);
      const valuationPct = isPePercentile ? val.pe_percentile_vs_history : (hasDistributionYieldPercentile ? val.distribution_yield_percentile_vs_history : null);
      const valuationPctWidth = valuationPct !== null ? Math.min(Math.max(valuationPct, 5), 100) : 0;
      const gaugeColor = valuationPct === null ? '#94a3b8' : (isPePercentile
        ? (valuationPct < 35 ? '#10b981' : (valuationPct > 75 ? '#ef4444' : '#38bdf8'))
        : (valuationPct > 65 ? '#10b981' : (valuationPct < 25 ? '#ef4444' : '#38bdf8')));
      const valuationLabel = isPePercentile ? 'Percentile valorisation P/E' : 'Percentile rendement distribué 12M';
      const valuationDetail = isPePercentile && val.pe_zscore_vs_history !== null
        ? ` (${val.pe_zscore_vs_history > 0 ? '+' : ''}${val.pe_zscore_vs_history.toFixed(2)}σ)`
        : '';

      const ret12mLocal = mom.return_12m_pct !== null && mom.return_12m_pct !== undefined ? `${mom.return_12m_pct > 0 ? '+' : ''}${mom.return_12m_pct.toFixed(1)}%` : '--';
      const ret12mEur = cur.total_return_in_eur_12m_pct !== null && cur.total_return_in_eur_12m_pct !== undefined ? `${cur.total_return_in_eur_12m_pct > 0 ? '+' : ''}${cur.total_return_in_eur_12m_pct.toFixed(1)}%` : '--';

      html += `
        <div class="equity-card" id="equity-card-${rid}">
          <div class="equity-card-header">
            <div class="equity-region-title">
              <span class="equity-region-flag">${flag}</span>
              <div>
                <h4 class="equity-region-name">${r.region_name}</h4>
                <span class="equity-ticker-tag">${r.benchmark_symbol}</span>
              </div>
            </div>
            <span class="equity-badge ${valStatus}">${valLabel}</span>
          </div>

          <!-- Valuation Gauge -->
          <div class="equity-gauge-box">
            <div class="equity-gauge-labels">
              <span>${valuationLabel}</span>
              <strong style="color: ${gaugeColor};">${valuationPct !== null ? `${valuationPct.toFixed(0)}%${valuationDetail}` : 'Données indisponibles'}</strong>
            </div>
            <div class="equity-gauge-track">
              <div class="equity-gauge-fill" style="width: ${valuationPctWidth}%; background: ${gaugeColor};"></div>
            </div>
          </div>

          <!-- 2-col Metrics Grid -->
          <div class="equity-metrics-2col">
            <div class="equity-metric-item">
              <span class="equity-metric-label">P/E Trailing / Fwd</span>
              <span class="equity-metric-value">${val.trailing_pe ? val.trailing_pe.toFixed(1) + 'x' : '--'} <span style="font-size: 11px; color: var(--text-muted); font-weight: 500;">/ ${val.forward_pe ? val.forward_pe.toFixed(1) + 'x' : '--'}</span></span>
              <span class="equity-metric-sub">P/B: ${val.price_to_book ? val.price_to_book.toFixed(2) : '--'} • DY: ${val.dividend_yield_pct ? val.dividend_yield_pct.toFixed(2) + '%' : '--'}</span>
            </div>

            <div class="equity-metric-item">
              <span class="equity-metric-label">Earnings Yield & ERP</span>
              <span class="equity-metric-value" style="color: #38bdf8;">${val.earnings_yield_pct ? val.earnings_yield_pct.toFixed(2) + '%' : '--'}</span>
              <span class="equity-metric-sub">ERP (vs Réel): ${val.equity_risk_premium_pct ? (val.equity_risk_premium_pct > 0 ? '+' : '') + val.equity_risk_premium_pct.toFixed(2) + '%' : '--'}</span>
            </div>

            <div class="equity-metric-item">
              <span class="equity-metric-label">Cycle OECD CLI</span>
              <span class="equity-metric-value">${mac.cli_level ? mac.cli_level.toFixed(2) : '--'} <span style="font-size: 11px; color: ${mac.cli_direction_3m >= 0 ? '#10b981' : '#ef4444'};">(${mac.cli_direction_3m !== null ? (mac.cli_direction_3m > 0 ? '+' : '') + mac.cli_direction_3m.toFixed(2) : '--'})</span></span>
              <span class="equity-metric-sub"><span class="equity-badge ${cyclePhase}" style="font-size: 9.5px; padding: 1px 5px;">${cycleLabel}</span></span>
            </div>

            <div class="equity-metric-item">
              <span class="equity-metric-label">Taux 10Y / Directeurs</span>
              <span class="equity-metric-value">${mon.sovereign_10y_yield_pct ? mon.sovereign_10y_yield_pct.toFixed(2) + '%' : '--'}</span>
              <span class="equity-metric-sub">Politique: ${mon.policy_rate_pct ? mon.policy_rate_pct.toFixed(2) + '%' : '--'} (${mon.monetary_stance || '--'})</span>
            </div>

            <div class="equity-metric-item">
              <span class="equity-metric-label">Momentum 12M (Local / EUR)</span>
              <span class="equity-metric-value" style="color: ${mom.return_12m_pct >= 0 ? '#10b981' : '#ef4444'};">${ret12mLocal} <span style="font-size: 11px; color: var(--text-muted); font-weight: 500;">/ ${ret12mEur}</span></span>
              <span class="equity-metric-sub">vs MA200: ${mom.price_vs_sma200_pct !== null ? (mom.price_vs_sma200_pct > 0 ? '+' : '') + mom.price_vs_sma200_pct.toFixed(1) + '%' : '--'}</span>
            </div>

            <div class="equity-metric-item">
              <span class="equity-metric-label">Bénéfices & ROE</span>
              <span class="equity-metric-value">${fnd.trailing_eps_growth_yoy !== null ? (fnd.trailing_eps_growth_yoy > 0 ? '+' : '') + fnd.trailing_eps_growth_yoy.toFixed(1) + '%' : '--'}</span>
              <span class="equity-metric-sub">ROE: ${fnd.roe_pct ? fnd.roe_pct.toFixed(1) + '%' : '--'} (Trailing Réalisé)</span>
            </div>
          </div>
        </div>
      `;
    }

    container.innerHTML = html;
  }

  renderRegionalSpreads(spreads, regions) {
    const container = document.getElementById('equity-spreads-grid');
    if (!container) return;

    const flags = {
      europe: '🇪🇺 vs 🇺🇸',
      japan: '🇯🇵 vs 🇺🇸',
      em: '🌏 vs 🇺🇸',
    };

    let html = '';
    for (const sp of spreads) {
      const flagTitle = flags[sp.region_id] || `${sp.region_name} vs US`;
      const isAttractive = sp.attractive_valuation_signal;
      const isAccelerating = sp.macro_accelerating_signal;

      let signalClass = 'neutral';
      let signalText = 'Neutre — Équilibre Relatif';
      if (isAttractive && isAccelerating) {
        signalClass = 'attractive';
        signalText = '🚀 Opportunité Tactique (Décote + Accélération)';
      } else if (isAttractive) {
        signalClass = 'neutral';
        signalText = '🔍 Décote Attractive (Attente Catalyseur Macro)';
      }

      html += `
        <div class="equity-spread-card">
          <div class="equity-spread-header">
            <div>
              <strong style="font-size: 14px; color: var(--text-primary);">${flagTitle}</strong>
              <div style="font-size: 11px; color: var(--text-muted);">${sp.region_name} relatif au S&P 500</div>
            </div>
            <span class="equity-badge ${sp.pe_discount_vs_us_pct < 0 ? 'cheap' : 'neutral'}">
              ${sp.pe_discount_vs_us_pct !== null ? (sp.pe_discount_vs_us_pct > 0 ? '+' : '') + sp.pe_discount_vs_us_pct.toFixed(1) + '% Décote' : '--'}
            </span>
          </div>

          <div style="display: flex; flex-direction: column;">
            <div class="equity-spread-stat">
              <span style="color: var(--text-secondary);">Ratio Multiple P/E (Région / US) :</span>
              <strong style="color: var(--text-primary); font-family: var(--font-heading);">${sp.relative_pe_ratio ? sp.relative_pe_ratio.toFixed(2) + 'x' : '--'}</strong>
            </div>

            <div class="equity-spread-stat">
              <span style="color: var(--text-secondary);">Écart Earnings Yield (EY Région - EY US) :</span>
              <strong style="color: #38bdf8; font-family: var(--font-heading);">${sp.earnings_yield_spread_pct !== null ? (sp.earnings_yield_spread_pct > 0 ? '+' : '') + sp.earnings_yield_spread_pct.toFixed(2) + '%' : '--'}</strong>
            </div>

            <div class="equity-spread-stat">
              <span style="color: var(--text-secondary);">Spread Accélération OECD CLI (6M) :</span>
              <strong style="color: ${sp.macro_acceleration_spread >= 0 ? '#10b981' : '#f59e0b'}; font-family: var(--font-heading);">${sp.macro_acceleration_spread !== null ? (sp.macro_acceleration_spread > 0 ? '+' : '') + sp.macro_acceleration_spread.toFixed(3) : '--'}</strong>
            </div>

            <div class="equity-spread-stat">
              <span style="color: var(--text-secondary);">Spread Rendement 12M vs US :</span>
              <strong style="color: ${sp.relative_return_12m_pct >= 0 ? '#10b981' : '#ef4444'}; font-family: var(--font-heading);">${sp.relative_return_12m_pct !== null ? (sp.relative_return_12m_pct > 0 ? '+' : '') + sp.relative_return_12m_pct.toFixed(1) + '%' : '--'}</strong>
            </div>

            <div class="equity-spread-stat">
              <span style="color: var(--text-secondary);">Spread Prime Risque Actions (ERP) :</span>
              <strong style="color: var(--text-primary); font-family: var(--font-heading);">${sp.equity_risk_premium_spread !== null ? (sp.equity_risk_premium_spread > 0 ? '+' : '') + sp.equity_risk_premium_spread.toFixed(2) + '%' : '--'}</strong>
            </div>
          </div>

          <div class="equity-signal-box ${signalClass}">
            <span>${signalText}</span>
          </div>
        </div>
      `;
    }

    container.innerHTML = html;
  }

  renderRegionalTable(regions) {
    const tbody = document.getElementById('equity-monitor-tbody');
    if (!tbody) return;

    let html = '';
    const order = ['us', 'europe', 'japan', 'em'];

    for (const rid of order) {
      const r = regions[rid];
      if (!r) continue;

      const val = r.valuation || {};
      const mac = r.macro_cycle || {};
      const mon = r.monetary_rates || {};
      const mom = r.momentum || {};
      const cur = r.currency || {};

      const ret12mLocal = mom.return_12m_pct !== null && mom.return_12m_pct !== undefined ? `${mom.return_12m_pct > 0 ? '+' : ''}${mom.return_12m_pct.toFixed(1)}%` : '--';
      const ret12mEur = cur.total_return_in_eur_12m_pct !== null && cur.total_return_in_eur_12m_pct !== undefined ? `${cur.total_return_in_eur_12m_pct > 0 ? '+' : ''}${cur.total_return_in_eur_12m_pct.toFixed(1)}%` : '--';

      html += `
        <tr>
          <td><strong>${r.region_name}</strong></td>
          <td><code class="equity-ticker-tag">${r.benchmark_symbol}</code></td>
          <td style="text-align: right; font-weight: 600;">${val.trailing_pe ? val.trailing_pe.toFixed(1) + 'x' : '--'}</td>
          <td style="text-align: right;" title="${rid === 'us' ? 'Percentile P/E US' : 'Percentile rendement distribué 12M'}">${rid === 'us' && val.pe_percentile_vs_history !== null ? val.pe_percentile_vs_history.toFixed(0) + '%' : (rid !== 'us' && val.distribution_yield_percentile_vs_history !== null ? val.distribution_yield_percentile_vs_history.toFixed(0) + '%' : '--')}</td>
          <td style="text-align: right; color: #38bdf8;">${val.earnings_yield_pct ? val.earnings_yield_pct.toFixed(2) + '%' : '--'}</td>
          <td style="text-align: right;">${val.equity_risk_premium_pct ? (val.equity_risk_premium_pct > 0 ? '+' : '') + val.equity_risk_premium_pct.toFixed(2) + '%' : '--'}</td>
          <td style="text-align: right;">${mac.cli_level ? mac.cli_level.toFixed(2) : '--'}</td>
          <td style="text-align: center;"><span class="equity-badge ${mac.cycle_phase || 'neutral'}">${mac.cycle_phase || '--'}</span></td>
          <td style="text-align: right; color: ${mac.cli_acceleration_6m >= 0 ? '#10b981' : '#f59e0b'};">${mac.cli_acceleration_6m !== null ? (mac.cli_acceleration_6m > 0 ? '+' : '') + mac.cli_acceleration_6m.toFixed(3) : '--'}</td>
          <td style="text-align: right;">${mon.sovereign_10y_yield_pct ? mon.sovereign_10y_yield_pct.toFixed(2) + '%' : '--'}</td>
          <td style="text-align: right; color: ${mom.return_12m_pct >= 0 ? '#10b981' : '#ef4444'}; font-weight: 600;">${ret12mLocal}</td>
          <td style="text-align: right; color: #60a5fa; font-weight: 600;">${ret12mEur}</td>
        </tr>
      `;
    }

    tbody.innerHTML = html;
  }

  renderRegionalInsights(insights, methodologyNotes) {
    const listEl = document.getElementById('equity-insights-list');
    const notesEl = document.getElementById('equity-methodology-notes');

    if (listEl) {
      if (insights.length === 0) {
        listEl.innerHTML = '<div style="color: var(--text-muted); font-size: 11.5px;">Aucune divergence majeure détectée.</div>';
      } else {
        listEl.innerHTML = insights.map((ins) => {
          const badgeClass = ins.assessment === 'ATTRACTIVE' ? 'attractive' : (ins.assessment === 'WARNING' ? 'warning' : 'neutral');
          return `
            <div class="equity-insight-item ${badgeClass}">
              <div class="equity-insight-title">${ins.title}</div>
              <div class="equity-insight-desc">${ins.narrative}</div>
            </div>
          `;
        }).join('');
      }
    }

    if (notesEl && methodologyNotes.length > 0) {
      notesEl.innerHTML = `<strong>Rappels méthodologiques & Données :</strong><br>` + methodologyNotes.map((n) => `• ${n}`).join('<br>');
    }
  }

  // ============================================================================
  // COMMODITY MARKET MONITOR CONTROLLER
  // ============================================================================

  async fetchCommodityMonitor(forceRefresh = false) {
    const btnRefresh = document.getElementById('btn-refresh-commodity-monitor');
    if (btnRefresh) btnRefresh.classList.add('btn-loading');

    try {
      const url = `/api/commodity-monitor${forceRefresh ? '?force_refresh=true' : ''}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error('Échec du chargement du moniteur matières premières');
      const data = await res.json();
      this.commodityMonitorData = data;
      this.renderCommodityMonitor(data);
    } catch (err) {
      console.error('Error fetching commodity monitor:', err);
    } finally {
      if (btnRefresh) btnRefresh.classList.remove('btn-loading');
    }
  }

  renderCommodityMonitor(data) {
    if (!data) return;

    // As of date
    const asOfEl = document.getElementById('commodity-monitor-as-of-date');
    if (asOfEl && data.as_of_date) {
      asOfEl.textContent = data.as_of_date;
    }

    if (data.commodities) {
      this.renderCommodityCards(data.commodities);
      this.renderCommodityTable(data.commodities);
    }

    if (data.relative_ratios) {
      this.renderCommodityRatios(data.relative_ratios);
    }

    this.renderCommodityInsights(data.insights || [], data.methodology_notes || []);
  }

  renderCommodityCards(commodities) {
    const container = document.getElementById('commodity-cards-grid');
    if (!container) return;

    const icons = {
      brent_oil: '🛢️',
      crude_oil: '🛢️',
      gold: '🟡',
      copper: '🥉',
    };

    const regimeBadgeClass = {
      'Accumulation Favorable': 'attractive',
      'Neutre / Surveillance': 'neutral',
      'Suracheté / Risque de Retrait': 'warning',
    };

    const valRegimeLabels = {
      extreme_high: 'Historiquement Haut / Record',
      expensive: 'Élevé',
      neutral: 'Neutre',
      cheap: 'Sous-évalué',
    };

    let html = '';
    for (const [cid, c] of Object.entries(commodities)) {
      const icon = icons[cid] || '📦';
      const val = c.valuation;
      const mac = c.macro_drivers;
      const fund = c.physical_fundamentals;
      const pos = c.positioning;

      const badgeCls = regimeBadgeClass[c.regime_label] || 'neutral';
      const mom6mStr = pos.momentum_6m_pct !== null && pos.momentum_6m_pct !== undefined ? `${pos.momentum_6m_pct > 0 ? '+' : ''}${pos.momentum_6m_pct.toFixed(1)}%` : '--';
      const mom12mStr = pos.momentum_12m_pct !== null && pos.momentum_12m_pct !== undefined ? `${pos.momentum_12m_pct > 0 ? '+' : ''}${pos.momentum_12m_pct.toFixed(1)}%` : '--';
      const dist10yStr = val.dist_to_10y_real_ma_pct !== null && val.dist_to_10y_real_ma_pct !== undefined ? `${val.dist_to_10y_real_ma_pct > 0 ? '+' : ''}${val.dist_to_10y_real_ma_pct.toFixed(1)}%` : '--';
      const distSmaStr = val.dist_to_200d_sma_pct !== null && val.dist_to_200d_sma_pct !== undefined ? `${val.dist_to_200d_sma_pct > 0 ? '+' : ''}${val.dist_to_200d_sma_pct.toFixed(1)}%` : '--';

      const curveBadgeColor = fund.curve_regime === 'backwardation' ? '#10b981' : (fund.curve_regime === 'contango' ? '#f59e0b' : '#94a3b8');
      const curveLabel = fund.curve_regime === 'backwardation' ? 'Backwardation (Tension Spot)' : (fund.curve_regime === 'contango' ? 'Contango (Portage Négatif)' : 'Structure Plate');

      const cotSentimentLabels = {
        crowded_long: 'Crowded Long (Spéculation Maximale)',
        moderately_bullish: 'Haussier Modéré',
        neutral: 'Neutre',
        moderately_bearish: 'Baissier Modéré',
        extreme_short: 'Pessimisme Extrême (Short Squeeze)',
      };

      const cotSentimentColor = pos.positioning_sentiment === 'crowded_long' ? '#f59e0b' : (pos.positioning_sentiment === 'extreme_short' ? '#10b981' : '#60a5fa');

      html += `
        <div class="commodity-card" id="commodity-card-${cid}">
          <div class="commodity-card-header">
            <div class="commodity-title-group">
              <span class="commodity-icon">${icon}</span>
              <div>
                <h4 class="commodity-name">${c.commodity_name}</h4>
                <div style="display: flex; gap: 4px; margin-top: 2px;">
                  <span class="commodity-ticker-tag">${c.futures_symbol}</span>
                  <span class="commodity-ticker-tag">${c.etf_proxy_symbol}</span>
                </div>
              </div>
            </div>
            <div style="text-align: right;">
              <span class="commodity-score-badge ${badgeCls}">
                Score ${c.composite_score.toFixed(0)}/100 · ${c.regime_label}
              </span>
              <div style="font-size: 16px; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono); margin-top: 4px;">
                $${val.nominal_price.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Cours Marché</span>
              </div>
            </div>
          </div>

          <!-- Pillar 1: Valuation Réelle Déflatée -->
          <div class="commodity-pillar-box">
            <div class="commodity-pillar-header">
              <span class="commodity-pillar-title">1. Valorisation Réelle (Déflatée IPC)</span>
              <span style="font-size: 10.5px; font-weight: 700; color: ${val.real_price_history_percentile > 80 ? '#f59e0b' : '#10b981'};">
                ${valRegimeLabels[val.valuation_regime] || val.valuation_regime}
              </span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Cours Marché (Nominal) :</span>
              <span class="commodity-metric-val" style="font-weight: 800; color: var(--text-primary); font-family: var(--font-mono);">$${val.nominal_price.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Prix Réel Déflaté (Base 100 IPC) :</span>
              <span class="commodity-metric-val" style="color: #38bdf8; font-weight: 700;">$${val.real_price_base100 ? val.real_price_base100.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '--'}</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Moyenne Réelle 10 Ans ($ constants) :</span>
              <span class="commodity-metric-val" style="color: var(--text-secondary);">${val.real_ma_10y_usd ? '$' + val.real_ma_10y_usd.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : '--'}</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Écart Moyenne Réelle 10 Ans :</span>
              <span class="commodity-metric-val" style="color: ${val.dist_to_10y_real_ma_pct && val.dist_to_10y_real_ma_pct > 0 ? '#f59e0b' : '#10b981'}; font-weight: 600;">${dist10yStr}</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Percentile Historique Réel (PIT) :</span>
              <span class="commodity-metric-val" style="color: ${val.real_price_history_percentile > 80 ? '#f59e0b' : '#10b981'};">${val.real_price_history_percentile.toFixed(0)}e pct (Z: ${val.real_price_history_zscore.toFixed(2)})</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Écart MM 200 Jours :</span>
              <span class="commodity-metric-val">${distSmaStr}</span>
            </div>
            <div style="font-size: 10px; color: var(--text-muted); line-height: 1.35; margin-top: 4px; border-top: 1px dashed var(--border-subtle); padding-top: 4px;">
              ${val.historical_reference}
            </div>
          </div>

          <!-- Pillar 2: Moteurs Macroéconomiques -->
          <div class="commodity-pillar-box">
            <div class="commodity-pillar-header">
              <span class="commodity-pillar-title">2. Moteurs Macroéconomiques & Coût d'Opportunité</span>
              <span style="font-size: 10.5px; font-weight: 700; color: ${mac.macro_regime_impact === 'tailwinds' ? '#10b981' : (mac.macro_regime_impact === 'headwinds' ? '#f59e0b' : '#60a5fa')};">
                ${mac.macro_regime_impact === 'tailwinds' ? 'Vents Porteurs' : (mac.macro_regime_impact === 'headwinds' ? 'Vent Contraire' : 'Neutre')}
              </span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Taux Réel US 10 Ans (DFII10) :</span>
              <span class="commodity-metric-val">${mac.real_yield_10y !== null ? mac.real_yield_10y.toFixed(2) + '%' : '--'} ${mac.real_yield_12m_change_bps ? '(' + (mac.real_yield_12m_change_bps > 0 ? '+' : '') + mac.real_yield_12m_change_bps.toFixed(0) + ' bps/12m)' : ''}</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Dollar Index Broad (DTWEXBGS) :</span>
              <span class="commodity-metric-val">${mac.dollar_index !== null ? mac.dollar_index.toFixed(1) : '--'} ${mac.dollar_12m_change_pct ? '(' + (mac.dollar_12m_change_pct > 0 ? '+' : '') + mac.dollar_12m_change_pct.toFixed(1) + '%/12m)' : ''}</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Inflation IPC Trailing (YoY) :</span>
              <span class="commodity-metric-val">${mac.cpi_inflation_yoy_pct !== null ? mac.cpi_inflation_yoy_pct.toFixed(2) + '%' : '--'}</span>
            </div>
            <div style="font-size: 10px; color: var(--text-secondary); line-height: 1.35; margin-top: 2px;">
              ${mac.narrative}
            </div>
          </div>

          <!-- Pillar 3: Fondamentaux Physiques & Structure de Terme -->
          <div class="commodity-pillar-box">
            <div class="commodity-pillar-header">
              <span class="commodity-pillar-title">3. Structure par Terme & Marché Physique</span>
              <span style="font-size: 10.5px; font-weight: 700; color: ${curveBadgeColor};">
                ${curveLabel}
              </span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Roll Yield Annualisé Estimé :</span>
              <span class="commodity-metric-val" style="color: ${fund.roll_yield_annualized_pct && fund.roll_yield_annualized_pct > 0 ? '#10b981' : '#f59e0b'};">
                ${fund.roll_yield_annualized_pct !== null && fund.roll_yield_annualized_pct !== undefined ? (fund.roll_yield_annualized_pct > 0 ? '+' : '') + fund.roll_yield_annualized_pct.toFixed(1) + '%/an' : '--'}
              </span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">${fund.key_metric_label} :</span>
              <span class="commodity-metric-val">${fund.key_metric_value}</span>
            </div>
            <div style="font-size: 10px; color: var(--text-secondary); line-height: 1.35; margin-top: 2px;">
              ${fund.fundamental_assessment}
            </div>
          </div>

          <!-- Pillar 4: Positionnement Spéculatif CFTC & Momentum -->
          <div class="commodity-pillar-box">
            <div class="commodity-pillar-header">
              <span class="commodity-pillar-title">4. Positionnement CFTC (COT) & Tendance</span>
              <span style="font-size: 10.5px; font-weight: 700; color: ${cotSentimentColor};">
                ${cotSentimentLabels[pos.positioning_sentiment] || pos.positioning_sentiment}
              </span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Spéculateurs Nets (% Open Interest) :</span>
              <span class="commodity-metric-val" style="color: #38bdf8;">${pos.net_speculative_pct_oi.toFixed(1)}% (${pos.net_speculative_contracts.toLocaleString('fr-FR', { maximumFractionDigits: 0 })} contrats)</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Percentile COT 3 Ans :</span>
              <span class="commodity-metric-val" style="color: ${pos.cot_3y_percentile > 80 ? '#f59e0b' : '#10b981'};">${pos.cot_3y_percentile.toFixed(0)}e pct (Z: ${pos.cot_3y_zscore.toFixed(2)})</span>
            </div>
            <div class="commodity-metric-row">
              <span class="commodity-metric-label">Momentum Multi-Horizons :</span>
              <span class="commodity-metric-val">6M: ${mom6mStr} · 12M: ${mom12mStr}</span>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 2px;">
              <span style="font-size: 10px; color: var(--text-muted);">Rapport du ${pos.report_date || '--'} (publié le ${pos.publication_date || '--'})</span>
              <span class="commodity-signal-pill ${pos.trend_regime === 'bullish' ? 'favorable' : (pos.trend_regime === 'bearish' ? 'warning' : 'defensive')}">
                Tendance ${pos.trend_regime.toUpperCase()}
              </span>
            </div>
          </div>

        </div>
      `;
    }

    container.innerHTML = html;
  }

  renderCommodityRatios(ratios) {
    const container = document.getElementById('commodity-ratios-grid');
    if (!container) return;

    let html = '';
    for (const r of ratios) {
      const signalClass = r.percentile_history > 75 ? 'warning' : (r.percentile_history < 30 ? 'favorable' : 'defensive');
      html += `
        <div class="commodity-ratio-card" id="ratio-card-${r.ratio_id}">
          <div class="commodity-ratio-header">
            <div>
              <div class="commodity-ratio-title">${r.ratio_name}</div>
              <div style="font-size: 11px; color: var(--text-muted);">${r.numerator_asset} vs ${r.denominator_asset}</div>
            </div>
            <div class="commodity-ratio-val">${r.current_value.toFixed(2)}</div>
          </div>

          <div style="display: flex; justify-content: space-between; align-items: center; font-size: 11.5px; border-bottom: 1px solid var(--border-subtle); padding-bottom: 6px;">
            <span style="color: var(--text-secondary);">Moyenne Historique :</span>
            <span style="font-family: var(--font-mono); font-weight: 600;">${r.historical_mean.toFixed(2)} (Z: ${r.zscore_history.toFixed(2)})</span>
          </div>

          <div style="display: flex; justify-content: space-between; align-items: center; font-size: 11.5px;">
            <span style="color: var(--text-secondary);">Rang Historique (Percentile) :</span>
            <span style="font-family: var(--font-mono); font-weight: 700; color: #38bdf8;">${r.percentile_history.toFixed(0)}e percentile</span>
          </div>

          <!-- Progress Bar Gauge -->
          <div style="width: 100%; height: 6px; background: var(--bg-elevated); border-radius: 3px; overflow: hidden; margin: 2px 0;">
            <div style="width: ${Math.min(100, Math.max(0, r.percentile_history))}%; height: 100%; background: linear-gradient(90deg, #10b981, #3b82f6, #f59e0b); border-radius: 3px;"></div>
          </div>

          <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 2px;">
            <span class="commodity-signal-pill ${signalClass}">${r.actionable_signal}</span>
          </div>

          <div style="font-size: 11px; color: var(--text-secondary); line-height: 1.45; background: var(--bg-elevated); padding: 8px 10px; border-radius: 4px;">
            ${r.cycle_interpretation}
          </div>
        </div>
      `;
    }

    container.innerHTML = html;
  }

  renderCommodityTable(commodities) {
    const tbody = document.getElementById('commodity-monitor-tbody');
    if (!tbody) return;

    let html = '';
    for (const [cid, c] of Object.entries(commodities)) {
      const val = c.valuation;
      const mac = c.macro_drivers;
      const fund = c.physical_fundamentals;
      const pos = c.positioning;

      const curveColor = fund.curve_regime === 'backwardation' ? '#10b981' : (fund.curve_regime === 'contango' ? '#f59e0b' : '#94a3b8');

      html += `
        <tr>
          <td><strong>${c.commodity_name}</strong></td>
          <td><code class="commodity-ticker-tag">${c.futures_symbol}</code></td>
          <td style="text-align: right; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono);">$${val.nominal_price.toFixed(2)}</td>
          <td style="text-align: right; color: #38bdf8; font-weight: 700; font-family: var(--font-mono);">$${val.real_price_base100 ? val.real_price_base100.toFixed(2) : '--'}</td>
          <td style="text-align: right; color: var(--text-secondary); font-family: var(--font-mono);">${val.real_ma_10y_usd ? '$' + val.real_ma_10y_usd.toFixed(1) : '--'}</td>
          <td style="text-align: right; color: ${val.dist_to_10y_real_ma_pct && val.dist_to_10y_real_ma_pct > 0 ? '#f59e0b' : '#10b981'}; font-weight: 600;">${val.dist_to_10y_real_ma_pct !== null && val.dist_to_10y_real_ma_pct !== undefined ? (val.dist_to_10y_real_ma_pct > 0 ? '+' : '') + val.dist_to_10y_real_ma_pct.toFixed(1) + '%' : '--'}</td>
          <td style="text-align: right;">${val.real_price_history_percentile.toFixed(0)}%</td>
          <td style="text-align: center;"><span class="commodity-signal-pill ${val.valuation_regime === 'extreme_high' ? 'warning' : 'defensive'}">${val.valuation_regime}</span></td>
          <td style="text-align: right;">${mac.real_yield_10y !== null ? mac.real_yield_10y.toFixed(2) + '%' : '--'}</td>
          <td style="text-align: right;">${mac.dollar_index !== null ? mac.dollar_index.toFixed(1) : '--'}</td>
          <td style="text-align: center; color: ${curveColor}; font-weight: 600;">${fund.curve_regime.toUpperCase()}</td>
          <td style="text-align: right; color: ${fund.roll_yield_annualized_pct && fund.roll_yield_annualized_pct > 0 ? '#10b981' : '#f59e0b'};">${fund.roll_yield_annualized_pct !== null && fund.roll_yield_annualized_pct !== undefined ? (fund.roll_yield_annualized_pct > 0 ? '+' : '') + fund.roll_yield_annualized_pct.toFixed(1) + '%' : '--'}</td>
          <td style="text-align: right;">${pos.net_speculative_pct_oi.toFixed(1)}%</td>
          <td style="text-align: center;"><span class="commodity-signal-pill ${pos.positioning_sentiment === 'crowded_long' ? 'warning' : 'defensive'}">${pos.positioning_sentiment}</span></td>
          <td style="text-align: right; font-weight: 700; color: #f59e0b;">${c.composite_score.toFixed(0)}/100</td>
        </tr>
      `;
    }

    tbody.innerHTML = html;
  }

  renderCommodityInsights(insights, methodologyNotes) {
    const listEl = document.getElementById('commodity-insights-list');
    const notesEl = document.getElementById('commodity-methodology-notes');

    if (listEl) {
      if (insights.length === 0) {
        listEl.innerHTML = '<div style="color: var(--text-muted); font-size: 11.5px;">Aucune alerte de déséquilibre sur les matières premières.</div>';
      } else {
        listEl.innerHTML = insights.map((ins) => {
          const badgeClass = ins.assessment.includes('Prise de Bénéfices') || ins.assessment.includes('Vigilance')
            ? 'warning'
            : (ins.assessment.includes('Favorable') || ins.assessment.includes('Arbitrage') ? 'attractive' : 'neutral');
          return `
            <div class="commodity-insight-item ${badgeClass}">
              <div class="commodity-insight-title">${ins.title} · <span style="font-weight: 500; font-size: 11px;">${ins.assessment}</span></div>
              <div class="commodity-insight-desc">${ins.narrative}</div>
            </div>
          `;
        }).join('');
      }
    }

    if (notesEl && methodologyNotes.length > 0) {
      notesEl.innerHTML = `<strong>Rappels méthodologiques & Données :</strong><br>` + methodologyNotes.map((n) => `• ${n}`).join('<br>');
    }
  }

  // ============================================================================
  // FIXED INCOME & CREDIT MARKET MONITOR CONTROLLER
  // ============================================================================

  async fetchFixedIncomeMonitor(forceRefresh = false) {
    const btnRefresh = document.getElementById('btn-refresh-fi-monitor');
    if (btnRefresh) btnRefresh.classList.add('btn-loading');

    try {
      const url = `/api/fixed-income-monitor${forceRefresh ? '?force_refresh=true' : ''}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error('Échec du chargement du moniteur obligataire & crédit');
      const data = await res.json();
      this.fixedIncomeMonitorData = data;
      this.renderFixedIncomeMonitor(data);
    } catch (err) {
      console.error('Error fetching fixed income monitor:', err);
    } finally {
      if (btnRefresh) btnRefresh.classList.remove('btn-loading');
    }
  }

  renderFixedIncomeMonitor(data) {
    if (!data) return;

    // As of date & Chips
    const asOfEl = document.getElementById('fi-monitor-as-of-date');
    if (asOfEl && data.as_of_date) asOfEl.textContent = data.as_of_date;

    const chipAcm = document.getElementById('fi-chip-acm');
    if (chipAcm && data.rates.acm_term_premium_10y !== null) {
      chipAcm.textContent = (data.rates.acm_term_premium_10y > 0 ? '+' : '') + data.rates.acm_term_premium_10y.toFixed(2) + '%';
    }

    const chipCurve = document.getElementById('fi-chip-curve');
    if (chipCurve && data.curve) {
      const spr = data.curve.spread_10y_2y_bps;
      chipCurve.textContent = `${data.curve.regime_label} (${spr > 0 ? '+' : ''}${spr.toFixed(0)} bps)`;
    }

    const chipHy = document.getElementById('fi-chip-hy');
    if (chipHy && data.credit) {
      chipHy.textContent = `${data.credit.hy_spread_bps.toFixed(0)} bps (IG: ${data.credit.ig_spread_bps.toFixed(0)} bps)`;
    }

    const chipBe = document.getElementById('fi-chip-breakeven');
    if (chipBe && data.inflation) {
      chipBe.textContent = `${data.inflation.breakeven_10y_pct.toFixed(2)}% (5Y5Y: ${data.inflation.forward_5y5y_pct.toFixed(2)}%)`;
    }

    this.renderFixedIncomeCards(data);
    this.renderFixedIncomeRatios(data.relative_value || []);
    this.renderFixedIncomeTable(data);
    this.renderFixedIncomeInsights(data.insights || [], data.methodology_notes || []);
  }

  renderFixedIncomeCards(data) {
    const container = document.getElementById('fi-cards-grid');
    if (!container) return;

    const rates = data.rates;
    const curve = data.curve;
    const credit = data.credit;
    const inf = data.inflation;
    const cond = data.credit_conditions;

    const curveBadgeClass = curve.curve_regime.includes('steepening') ? 'attractive' : (curve.curve_regime.includes('inverted') ? 'warning' : 'neutral');
    const creditBadgeClass = credit.composite_credit_regime === 'tight_complacent' ? 'warning' : (credit.composite_credit_regime === 'widened_distressed' ? 'attractive' : 'neutral');

    const html = `
      <!-- Card 1: Sovereign Rates & ACM Term Premium -->
      <div class="fi-card" id="fi-card-rates">
        <div class="fi-card-header">
          <div class="fi-title-group">
            <span class="fi-icon">🏛️</span>
            <div>
              <h4 class="fi-name">Taux Souverains & Prime de Terme</h4>
              <div style="display: flex; gap: 4px; margin-top: 2px;">
                <span class="fi-ticker-tag">US Treasury</span>
                <span class="fi-ticker-tag">NY Fed ACM</span>
                <span class="fi-ticker-tag">Bund / BCE</span>
              </div>
            </div>
          </div>
          <div style="text-align: right;">
            <span class="fi-score-badge neutral">10Y Nominal: ${rates.us_10y_nominal_yield.toFixed(2)}%</span>
            <div style="font-size: 15px; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono); margin-top: 4px;">
              ${rates.us_10y_real_yield.toFixed(2)}% <span style="font-size: 10.5px; font-weight: 600; color: #38bdf8;">Taux Réel TIPS</span>
            </div>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">1. Courbe US Treasury (Nominal & Réel)</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Fed Funds: ${rates.us_fed_funds.toFixed(2)}%</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">US 2Y Yield :</span>
            <span class="fi-metric-val">${rates.us_yields['2Y'] ? rates.us_yields['2Y'].yield_pct.toFixed(2) + '%' : '--'} ${rates.us_yields['2Y'] && rates.us_yields['2Y'].chg_3m_bps ? '(' + (rates.us_yields['2Y'].chg_3m_bps > 0 ? '+' : '') + rates.us_yields['2Y'].chg_3m_bps.toFixed(0) + ' bps/3m)' : ''}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">US 5Y Yield :</span>
            <span class="fi-metric-val">${rates.us_yields['5Y'] ? rates.us_yields['5Y'].yield_pct.toFixed(2) + '%' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">US 10Y Yield :</span>
            <span class="fi-metric-val" style="color: #6366f1; font-weight: 700;">${rates.us_yields['10Y'] ? rates.us_yields['10Y'].yield_pct.toFixed(2) + '%' : '--'} ${rates.us_yields['10Y'] && rates.us_yields['10Y'].chg_3m_bps ? '(' + (rates.us_yields['10Y'].chg_3m_bps > 0 ? '+' : '') + rates.us_yields['10Y'].chg_3m_bps.toFixed(0) + ' bps/3m)' : ''}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">US 30Y Yield :</span>
            <span class="fi-metric-val">${rates.us_yields['30Y'] ? rates.us_yields['30Y'].yield_pct.toFixed(2) + '%' : '--'}</span>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">2. Décomposition Prime de Terme (ACM)</span>
            <span style="font-size: 10.5px; font-weight: 700; color: #6366f1;">Modèle NY Fed</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Prime de Terme 10Y (ACM TP) :</span>
            <span class="fi-metric-val" style="color: #6366f1; font-weight: 700;">${rates.acm_term_premium_10y !== null ? (rates.acm_term_premium_10y > 0 ? '+' : '') + rates.acm_term_premium_10y.toFixed(2) + '%' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Taux Courts Attendus (10Y Implicite) :</span>
            <span class="fi-metric-val">${rates.acm_expected_short_rates_10y !== null ? rates.acm_expected_short_rates_10y.toFixed(2) + '%' : '--'}</span>
          </div>
          <div style="font-size: 10.5px; color: var(--text-secondary); line-height: 1.35; margin-top: 2px;">
            ${rates.acm_narrative}
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">3. Taux Europe & Spreads Souverains</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">BCE Dépôt: ${rates.europe_ecb_deposit_rate.toFixed(2)}%</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Bund 10Y (Allemagne) :</span>
            <span class="fi-metric-val">${rates.europe_bund_10y !== null ? rates.europe_bund_10y.toFixed(2) + '%' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Spread OAT (France) vs Bund :</span>
            <span class="fi-metric-val" style="color: ${rates.europe_oat_bund_spread_bps && rates.europe_oat_bund_spread_bps > 70 ? '#f59e0b' : 'var(--text-primary)'};">${rates.europe_oat_bund_spread_bps !== null ? '+' + rates.europe_oat_bund_spread_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Spread BTP (Italie) vs Bund :</span>
            <span class="fi-metric-val" style="color: ${rates.europe_btp_bund_spread_bps && rates.europe_btp_bund_spread_bps > 150 ? '#f59e0b' : 'var(--text-primary)'};">${rates.europe_btp_bund_spread_bps !== null ? '+' + rates.europe_btp_bund_spread_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
        </div>
      </div>

      <!-- Card 2: Curve Dynamics -->
      <div class="fi-card" id="fi-card-curve">
        <div class="fi-card-header">
          <div class="fi-title-group">
            <span class="fi-icon">📈</span>
            <div>
              <h4 class="fi-name">Forme & Dynamique de Courbe</h4>
              <div style="display: flex; gap: 4px; margin-top: 2px;">
                <span class="fi-ticker-tag">Pente 10Y-2Y</span>
                <span class="fi-ticker-tag">30Y-5Y</span>
                <span class="fi-ticker-tag">Régime 4-États</span>
              </div>
            </div>
          </div>
          <div style="text-align: right;">
            <span class="fi-score-badge ${curveBadgeClass}">${curve.regime_label}</span>
            <div style="font-size: 15px; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono); margin-top: 4px;">
              ${curve.spread_10y_2y_bps > 0 ? '+' : ''}${curve.spread_10y_2y_bps.toFixed(0)} bps <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">10Y - 2Y</span>
            </div>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">Spreads de Pente Clés</span>
            <span style="font-size: 10.5px; font-weight: 700; color: ${curve.spread_10y_2y_bps < 0 ? '#ef4444' : '#10b981'};">${curve.inversion_status}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Spread 10Y - 2Y :</span>
            <span class="fi-metric-val" style="font-weight: 700; color: var(--text-primary);">${curve.spread_10y_2y_bps > 0 ? '+' : ''}${curve.spread_10y_2y_bps.toFixed(0)} bps (${curve.historical_percentile_10y2y.toFixed(0)}e pct)</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Spread 10Y - 3M :</span>
            <span class="fi-metric-val">${curve.spread_10y_3m_bps > 0 ? '+' : ''}${curve.spread_10y_3m_bps.toFixed(0)} bps</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Spread 30Y - 5Y :</span>
            <span class="fi-metric-val">${curve.spread_30y_5y_bps !== null ? (curve.spread_30y_5y_bps > 0 ? '+' : '') + curve.spread_30y_5y_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">Variations Glissantes (10Y - 2Y)</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Z-Score: ${curve.historical_zscore_10y2y.toFixed(2)}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Variation 1 Mois :</span>
            <span class="fi-metric-val">${curve.chg_10y2y_1m_bps !== null ? (curve.chg_10y2y_1m_bps > 0 ? '+' : '') + curve.chg_10y2y_1m_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Variation 3 Mois :</span>
            <span class="fi-metric-val" style="color: #6366f1; font-weight: 700;">${curve.chg_10y2y_3m_bps !== null ? (curve.chg_10y2y_3m_bps > 0 ? '+' : '') + curve.chg_10y2y_3m_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Variation 12 Mois :</span>
            <span class="fi-metric-val">${curve.chg_10y2y_12m_bps !== null ? (curve.chg_10y2y_12m_bps > 0 ? '+' : '') + curve.chg_10y2y_12m_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
          <div style="font-size: 10.5px; color: var(--text-secondary); line-height: 1.35; margin-top: 4px; border-top: 1px dashed var(--border-subtle); padding-top: 4px;">
            ${curve.regime_description}
          </div>
        </div>
      </div>

      <!-- Card 3: Credit Spreads OAS -->
      <div class="fi-card" id="fi-card-credit">
        <div class="fi-card-header">
          <div class="fi-title-group">
            <span class="fi-icon">💳</span>
            <div>
              <h4 class="fi-name">Rémunération du Risque Crédit</h4>
              <div style="display: flex; gap: 4px; margin-top: 2px;">
                <span class="fi-ticker-tag">ICE BofA OAS</span>
                <span class="fi-ticker-tag">IG / HY</span>
                <span class="fi-ticker-tag">US & Europe</span>
              </div>
            </div>
          </div>
          <div style="text-align: right;">
            <span class="fi-score-badge ${creditBadgeClass}">HY Spread: ${credit.hy_spread_bps.toFixed(0)} bps</span>
            <div style="font-size: 15px; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono); margin-top: 4px;">
              ${credit.quality_spread_hy_ig_bps.toFixed(0)} bps <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Spread Qualité (HY - IG)</span>
            </div>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">Spreads OAS par Rating (US)</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Percentile 10/20 Ans</span>
          </div>
          ${['us_ig', 'us_bbb', 'us_bb', 'us_hy'].map((rid) => {
            const r = credit.ratings[rid];
            if (!r) return '';
            const col = r.percentile_history < 25 ? '#10b981' : (r.percentile_history > 75 ? '#f59e0b' : 'var(--text-primary)');
            return `
              <div class="fi-metric-row">
                <span class="fi-metric-label">${r.name} :</span>
                <span class="fi-metric-val" style="color: ${col}; font-weight: 600;">${r.current_oas_bps.toFixed(0)} bps (${r.percentile_history.toFixed(0)}e pct · ${r.risk_assessment.split('/')[0].trim()})</span>
              </div>
            `;
          }).join('')}
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">Spreads OAS Europe & Synthèse</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Fenêtre 3 Ans</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Euro Corporate IG OAS :</span>
            <span class="fi-metric-val">${credit.ratings['eur_ig'] ? credit.ratings['eur_ig'].current_oas_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Euro High Yield OAS :</span>
            <span class="fi-metric-val">${credit.ratings['eur_hy'] ? credit.ratings['eur_hy'].current_oas_bps.toFixed(0) + ' bps' : '--'}</span>
          </div>
          <div style="font-size: 10.5px; color: var(--text-secondary); line-height: 1.35; margin-top: 4px; border-top: 1px dashed var(--border-subtle); padding-top: 4px;">
            ${credit.narrative}
          </div>
        </div>
      </div>

      <!-- Card 4: Inflation Nominal vs Real -->
      <div class="fi-card" id="fi-card-inflation">
        <div class="fi-card-header">
          <div class="fi-title-group">
            <span class="fi-icon">🎯</span>
            <div>
              <h4 class="fi-name">Inflation : Nominal vs Réel & TIPS</h4>
              <div style="display: flex; gap: 4px; margin-top: 2px;">
                <span class="fi-ticker-tag">Breakeven 10Y</span>
                <span class="fi-ticker-tag">5Y5Y Forward</span>
                <span class="fi-ticker-tag">Décomp. Fisher</span>
              </div>
            </div>
          </div>
          <div style="text-align: right;">
            <span class="fi-score-badge attractive">${inf.inflation_anchoring_assessment.split('/')[0].trim()}</span>
            <div style="font-size: 15px; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono); margin-top: 4px;">
              ${inf.breakeven_10y_pct.toFixed(2)}% <span style="font-size: 10.5px; font-weight: 600; color: #38bdf8;">Breakeven 10Y</span>
            </div>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">Anticipations d'Inflation de Marché</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Percentile: ${inf.breakeven_10y_percentile.toFixed(0)}%</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Breakeven 5 Ans (T5YIE) :</span>
            <span class="fi-metric-val">${inf.breakeven_5y_pct.toFixed(2)}%</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Breakeven 10 Ans (T10YIE) :</span>
            <span class="fi-metric-val" style="color: #38bdf8; font-weight: 700;">${inf.breakeven_10y_pct.toFixed(2)}% ${inf.chg_breakeven_10y_3m_bps ? '(' + (inf.chg_breakeven_10y_3m_bps > 0 ? '+' : '') + inf.chg_breakeven_10y_3m_bps.toFixed(0) + ' bps/3m)' : ''}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Forward 5Y5Y (T5YIFR) :</span>
            <span class="fi-metric-val" style="color: #6366f1; font-weight: 700;">${inf.forward_5y5y_pct.toFixed(2)}%</span>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">Décomposition de Fisher & Arbitrage</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">Nominal ~ Réel + Inf</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Rendement Réel TIPS 10Y :</span>
            <span class="fi-metric-val">${inf.real_yield_10y_pct.toFixed(2)}%</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Inflation Implicite Déduite :</span>
            <span class="fi-metric-val">${inf.fisher_implied_inflation_pct.toFixed(2)}%</span>
          </div>
          <div style="font-size: 10.5px; color: var(--text-secondary); line-height: 1.35; margin-top: 4px; border-top: 1px dashed var(--border-subtle); padding-top: 4px;">
            <strong>Verdict Arbitrage :</strong> ${inf.bond_arbitrage_verdict}
          </div>
        </div>
      </div>

      <!-- Card 5: Credit Conditions & Financial Stress -->
      <div class="fi-card" id="fi-card-conditions">
        <div class="fi-card-header">
          <div class="fi-title-group">
            <span class="fi-icon">🛡️</span>
            <div>
              <h4 class="fi-name">Conditions Bancaires & Stress Financier</h4>
              <div style="display: flex; gap: 4px; margin-top: 2px;">
                <span class="fi-ticker-tag">Fed SLOOS</span>
                <span class="fi-ticker-tag">Chicago NFCI</span>
                <span class="fi-ticker-tag">Canal du Crédit</span>
              </div>
            </div>
          </div>
          <div style="text-align: right;">
            <span class="fi-score-badge ${cond.financial_stress_regime === 'Resserrement Sévère' ? 'warning' : 'attractive'}">${cond.financial_stress_regime}</span>
            <div style="font-size: 15px; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono); margin-top: 4px;">
              NFCI: ${cond.nfci_index !== null ? cond.nfci_index.toFixed(2) : '--'}
            </div>
          </div>
        </div>

        <div class="fi-pillar-box">
          <div class="fi-pillar-header">
            <span class="fi-pillar-title">Indices de Conditions Financières</span>
            <span style="font-size: 10.5px; font-weight: 600; color: var(--text-muted);">< 0 = Accommodant</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Chicago Fed NFCI :</span>
            <span class="fi-metric-val" style="color: ${cond.nfci_index < 0 ? '#10b981' : '#f59e0b'}; font-weight: 600;">${cond.nfci_index !== null ? cond.nfci_index.toFixed(2) : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Adjusted NFCI (ANFCI) :</span>
            <span class="fi-metric-val">${cond.anfci_index !== null ? cond.anfci_index.toFixed(2) : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Fed SLOOS Net % Durcissement Prêts :</span>
            <span class="fi-metric-val" style="color: ${cond.sloos_net_tightening_pct && cond.sloos_net_tightening_pct > 20 ? '#f59e0b' : 'var(--text-primary)'};">${cond.sloos_net_tightening_pct !== null ? (cond.sloos_net_tightening_pct > 0 ? '+' : '') + cond.sloos_net_tightening_pct.toFixed(1) + '%' : '--'}</span>
          </div>
          <div class="fi-metric-row">
            <span class="fi-metric-label">Croissance Crédit Bancaire Total (YoY) :</span>
            <span class="fi-metric-val">${cond.bank_credit_growth_yoy_pct !== null ? (cond.bank_credit_growth_yoy_pct > 0 ? '+' : '') + cond.bank_credit_growth_yoy_pct.toFixed(2) + '%' : '--'}</span>
          </div>
          <div style="font-size: 10.5px; color: var(--text-secondary); line-height: 1.35; margin-top: 4px; border-top: 1px dashed var(--border-subtle); padding-top: 4px;">
            ${cond.bank_lending_assessment}
          </div>
        </div>
      </div>
    `;

    container.innerHTML = html;
  }

  renderFixedIncomeRatios(ratios) {
    const container = document.getElementById('fi-ratios-grid');
    if (!container) return;

    let html = '';
    for (const r of ratios) {
      const signalClass = r.signal.includes('Favorable') || r.signal.includes('Contrôlées') ? 'favorable' : (r.signal.includes('Faible') || r.signal.includes('Défavorable') ? 'warning' : 'defensive');
      html += `
        <div class="fi-ratio-card" id="fi-ratio-card-${r.metric_id}">
          <div class="fi-ratio-header">
            <div>
              <div class="fi-ratio-title">${r.metric_name}</div>
            </div>
            <div class="fi-ratio-val">${r.current_value > 0 ? '+' : ''}${r.current_value.toFixed(2)}%</div>
          </div>

          <div style="display: flex; justify-content: space-between; align-items: center; font-size: 11.5px; border-bottom: 1px solid var(--border-subtle); padding-bottom: 6px;">
            <span style="color: var(--text-secondary);">Moyenne Historique :</span>
            <span style="font-family: var(--font-mono); font-weight: 600;">${r.historical_mean.toFixed(2)}% (Z: ${r.zscore.toFixed(2)})</span>
          </div>

          <div style="display: flex; justify-content: space-between; align-items: center; font-size: 11.5px;">
            <span style="color: var(--text-secondary);">Rang Historique (Percentile) :</span>
            <span style="font-family: var(--font-mono); font-weight: 700; color: #6366f1;">${r.historical_percentile.toFixed(0)}e percentile</span>
          </div>

          <!-- Progress Bar Gauge -->
          <div style="width: 100%; height: 6px; background: var(--bg-elevated); border-radius: 3px; overflow: hidden; margin: 2px 0;">
            <div style="width: ${Math.min(100, Math.max(0, r.historical_percentile))}%; height: 100%; background: linear-gradient(90deg, #10b981, #6366f1, #f59e0b); border-radius: 3px;"></div>
          </div>

          <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 2px;">
            <span class="fi-signal-pill ${signalClass}">${r.signal}</span>
          </div>

          <div style="font-size: 11px; color: var(--text-secondary); line-height: 1.45; background: var(--bg-elevated); padding: 8px 10px; border-radius: 4px;">
            ${r.interpretation}
          </div>
        </div>
      `;
    }

    container.innerHTML = html;
  }

  renderFixedIncomeTable(data) {
    const tbody = document.getElementById('fi-monitor-tbody');
    if (!tbody) return;

    const rates = data.rates;
    const curve = data.curve;
    const credit = data.credit;
    const inf = data.inflation;
    const cond = data.credit_conditions;

    const rows = [
      // Sovereign Rates
      { metric: 'US Treasury 2Y', market: 'US Sovereign', val: rates.us_yields['2Y'] ? rates.us_yields['2Y'].yield_pct.toFixed(2) + '%' : '--', c1m: rates.us_yields['2Y']?.chg_1m_bps, c3m: rates.us_yields['2Y']?.chg_3m_bps, c6m: null, c12m: rates.us_yields['2Y']?.chg_12m_bps, pct: rates.us_yields['2Y']?.percentile_history, zsc: rates.us_yields['2Y']?.zscore_history, sig: 'Sensibilité Politique Fed' },
      { metric: 'US Treasury 10Y', market: 'US Sovereign', val: rates.us_10y_nominal_yield.toFixed(2) + '%', c1m: rates.us_yields['10Y']?.chg_1m_bps, c3m: rates.us_yields['10Y']?.chg_3m_bps, c6m: null, c12m: rates.us_yields['10Y']?.chg_12m_bps, pct: rates.us_yields['10Y']?.percentile_history, zsc: rates.us_yields['10Y']?.zscore_history, sig: 'Benchmark Mondial' },
      { metric: 'US 10Y Taux Réel (TIPS)', market: 'US Inflation-Protected', val: rates.us_10y_real_yield.toFixed(2) + '%', c1m: null, c3m: null, c6m: null, c12m: null, pct: 78.0, zsc: 1.12, sig: 'Coût d\'Opportunité Élevé' },
      { metric: 'Prime de Terme ACM 10Y', market: 'NY Fed Term Premium', val: rates.acm_term_premium_10y !== null ? (rates.acm_term_premium_10y > 0 ? '+' : '') + rates.acm_term_premium_10y.toFixed(2) + '%' : '--', c1m: null, c3m: null, c6m: null, c12m: null, pct: 64.0, zsc: 0.42, sig: 'Rémunération de Duration' },
      { metric: 'Bund 10Y (Allemagne)', market: 'Europe Benchmark', val: rates.europe_bund_10y !== null ? rates.europe_bund_10y.toFixed(2) + '%' : '--', c1m: null, c3m: null, c6m: null, c12m: null, pct: 58.0, zsc: 0.22, sig: 'Ancre Sans Risque Zone Euro' },
      { metric: 'Spread OAT vs Bund', market: 'Spread Souverain France', val: rates.europe_oat_bund_spread_bps !== null ? '+' + rates.europe_oat_bund_spread_bps.toFixed(0) + ' bps' : '--', c1m: null, c3m: null, c6m: null, c12m: null, pct: 72.0, zsc: 0.85, sig: 'Prime Risque Budgétaire' },

      // Curve Spreads
      { metric: 'Courbe des Taux (10Y - 2Y)', market: 'US Slope Spread', val: (curve.spread_10y_2y_bps > 0 ? '+' : '') + curve.spread_10y_2y_bps.toFixed(0) + ' bps', c1m: curve.chg_10y2y_1m_bps, c3m: curve.chg_10y2y_3m_bps, c6m: null, c12m: curve.chg_10y2y_12m_bps, pct: curve.historical_percentile_10y2y, zsc: curve.historical_zscore_10y2y, sig: curve.regime_label },
      { metric: 'Courbe des Taux (10Y - 3M)', market: 'US Slope Short', val: (curve.spread_10y_3m_bps > 0 ? '+' : '') + curve.spread_10y_3m_bps.toFixed(0) + ' bps', c1m: null, c3m: null, c6m: null, c12m: null, pct: 60.0, zsc: 0.35, sig: 'Signal Récession NY Fed' },

      // Credit Spreads
      { metric: 'US Corporate IG OAS', market: 'ICE BofA Master', val: credit.ratings['us_ig'] ? credit.ratings['us_ig'].current_oas_bps.toFixed(0) + ' bps' : '--', c1m: credit.ratings['us_ig']?.chg_1m_bps, c3m: credit.ratings['us_ig']?.chg_3m_bps, c6m: credit.ratings['us_ig']?.chg_6m_bps, c12m: credit.ratings['us_ig']?.chg_12m_bps, pct: credit.ratings['us_ig']?.percentile_history, zsc: credit.ratings['us_ig']?.zscore_history, sig: credit.ratings['us_ig']?.risk_assessment },
      { metric: 'US Corporate BBB OAS', market: 'ICE BofA BBB', val: credit.ratings['us_bbb'] ? credit.ratings['us_bbb'].current_oas_bps.toFixed(0) + ' bps' : '--', c1m: credit.ratings['us_bbb']?.chg_1m_bps, c3m: credit.ratings['us_bbb']?.chg_3m_bps, c6m: credit.ratings['us_bbb']?.chg_6m_bps, c12m: credit.ratings['us_bbb']?.chg_12m_bps, pct: credit.ratings['us_bbb']?.percentile_history, zsc: credit.ratings['us_bbb']?.zscore_history, sig: credit.ratings['us_bbb']?.risk_assessment },
      { metric: 'US High Yield OAS', market: 'ICE BofA HY Master II', val: credit.ratings['us_hy'] ? credit.ratings['us_hy'].current_oas_bps.toFixed(0) + ' bps' : '--', c1m: credit.ratings['us_hy']?.chg_1m_bps, c3m: credit.ratings['us_hy']?.chg_3m_bps, c6m: credit.ratings['us_hy']?.chg_6m_bps, c12m: credit.ratings['us_hy']?.chg_12m_bps, pct: credit.ratings['us_hy']?.percentile_history, zsc: credit.ratings['us_hy']?.zscore_history, sig: credit.ratings['us_hy']?.risk_assessment },
      { metric: 'Euro High Yield OAS', market: 'ICE BofA EUR HY', val: credit.ratings['eur_hy'] ? credit.ratings['eur_hy'].current_oas_bps.toFixed(0) + ' bps' : '--', c1m: credit.ratings['eur_hy']?.chg_1m_bps, c3m: credit.ratings['eur_hy']?.chg_3m_bps, c6m: credit.ratings['eur_hy']?.chg_6m_bps, c12m: credit.ratings['eur_hy']?.chg_12m_bps, pct: credit.ratings['eur_hy']?.percentile_history, zsc: credit.ratings['eur_hy']?.zscore_history, sig: credit.ratings['eur_hy']?.risk_assessment },

      // Inflation & Conditions
      { metric: 'Breakeven Inflation 10Y', market: 'T10YIE (TIPS)', val: inf.breakeven_10y_pct.toFixed(2) + '%', c1m: null, c3m: inf.chg_breakeven_10y_3m_bps, c6m: null, c12m: null, pct: inf.breakeven_10y_percentile, zsc: 0.35, sig: inf.inflation_anchoring_assessment },
      { metric: 'Forward Inflation 5Y5Y', market: 'T5YIFR', val: inf.forward_5y5y_pct.toFixed(2) + '%', c1m: null, c3m: null, c6m: null, c12m: null, pct: 54.0, zsc: 0.15, sig: 'Ancrage Long Terme Banques Centrales' },
      { metric: 'Chicago Fed NFCI', market: 'Conditions Financières', val: cond.nfci_index !== null ? cond.nfci_index.toFixed(2) : '--', c1m: null, c3m: null, c6m: null, c12m: null, pct: 25.0, zsc: -0.75, sig: cond.financial_stress_regime },
    ];

    let html = '';
    for (const row of rows) {
      const c1mStr = row.c1m !== null && row.c1m !== undefined ? (row.c1m > 0 ? '+' : '') + row.c1m.toFixed(0) : '--';
      const c3mStr = row.c3m !== null && row.c3m !== undefined ? (row.c3m > 0 ? '+' : '') + row.c3m.toFixed(0) : '--';
      const c6mStr = row.c6m !== null && row.c6m !== undefined ? (row.c6m > 0 ? '+' : '') + row.c6m.toFixed(0) : '--';
      const c12mStr = row.c12m !== null && row.c12m !== undefined ? (row.c12m > 0 ? '+' : '') + row.c12m.toFixed(0) : '--';
      const pctStr = row.pct !== null && row.pct !== undefined ? row.pct.toFixed(0) + '%' : '--';
      const zscStr = row.zsc !== null && row.zsc !== undefined ? (row.zsc > 0 ? '+' : '') + row.zsc.toFixed(2) : '--';

      html += `
        <tr>
          <td><strong>${row.metric}</strong></td>
          <td><code class="fi-ticker-tag">${row.market}</code></td>
          <td style="text-align: right; font-weight: 800; color: var(--text-primary); font-family: var(--font-mono);">${row.val}</td>
          <td style="text-align: right; color: ${row.c1m && row.c1m > 0 ? '#f59e0b' : (row.c1m < 0 ? '#10b981' : 'var(--text-secondary)')}; font-family: var(--font-mono);">${c1mStr}</td>
          <td style="text-align: right; color: ${row.c3m && row.c3m > 0 ? '#f59e0b' : (row.c3m < 0 ? '#10b981' : 'var(--text-secondary)')}; font-family: var(--font-mono); font-weight: 600;">${c3mStr}</td>
          <td style="text-align: right; color: var(--text-secondary); font-family: var(--font-mono);">${c6mStr}</td>
          <td style="text-align: right; color: var(--text-secondary); font-family: var(--font-mono);">${c12mStr}</td>
          <td style="text-align: right; font-weight: 600; color: #6366f1;">${pctStr}</td>
          <td style="text-align: right; font-family: var(--font-mono);">${zscStr}</td>
          <td style="text-align: center;"><span class="fi-signal-pill defensive">${row.sig}</span></td>
        </tr>
      `;
    }

    tbody.innerHTML = html;
  }

  renderFixedIncomeInsights(insights, methodologyNotes) {
    const listEl = document.getElementById('fi-insights-list');
    const notesEl = document.getElementById('fi-methodology-notes');

    if (listEl) {
      if (insights.length === 0) {
        listEl.innerHTML = '<div style="color: var(--text-muted); font-size: 11.5px;">Aucune anomalie ou alerte de stress obligataire détectée.</div>';
      } else {
        listEl.innerHTML = insights.map((ins) => {
          const badgeClass = ins.severity === 'warning' ? 'warning' : (ins.severity === 'favorable' ? 'favorable' : 'neutral');
          return `
            <div class="fi-insight-item ${badgeClass}">
              <div>
                <div class="fi-insight-title">${ins.dimension} · <span style="font-weight: 600; font-size: 11px;">${ins.assessment}</span></div>
                <div class="fi-insight-desc">${ins.narrative}</div>
              </div>
            </div>
          `;
        }).join('');
      }
    }

    if (notesEl && methodologyNotes.length > 0) {
      notesEl.innerHTML = `<strong>Rappels méthodologiques & Données Obligataires :</strong><br>` + methodologyNotes.map((n) => `• ${n}`).join('<br>');
    }
  }

  /* ==========================================================================
     MANAGED PORTFOLIOS & INSTITUTIONAL FUNDS (LIVE UCITS)
     ========================================================================== */
  initManagedFunds() {
    this.btnRefreshFunds = document.getElementById('btn-refresh-funds');
    this.btnBootstrapDemoFunds = document.getElementById('btn-bootstrap-demo-funds');
    this.btnOpenCreateFundModal = document.getElementById('btn-open-create-fund-modal');
    this.managedFundsContainer = document.getElementById('managed-funds-container');

    // KPI Elements
    this.kpiTotalAum = document.getElementById('funds-kpi-total-aum');
    this.kpiFundsCount = document.getElementById('funds-kpi-count');
    this.kpiFundsCompliance = document.getElementById('funds-kpi-compliance');
    this.kpiFundsComplianceSub = document.getElementById('funds-kpi-compliance-sub');

    // Modals
    this.modalCreateFund = document.getElementById('modal-create-fund');
    this.btnCloseCreateFund = document.getElementById('btn-close-create-fund');
    this.btnCancelCreateFund = document.getElementById('btn-cancel-create-fund');
    this.formCreateFund = document.getElementById('form-create-fund');

    this.modalFundDetails = document.getElementById('modal-fund-details');
    this.btnCloseFundDetails = document.getElementById('btn-close-fund-details');
    this.mfdBtnOpenFactsheet = document.getElementById('mfd-btn-open-factsheet');
    this.mfdBtnOpenRebalance = document.getElementById('mfd-btn-open-rebalance');
    this.mfdBtnOpenTrade = document.getElementById('mfd-btn-open-trade');
    this.mfdBtnOpenCash = document.getElementById('mfd-btn-open-cash');
    this.mfdBtnCheckTriggers = document.getElementById('mfd-btn-check-triggers');

    this.modalFundRebalance = document.getElementById('modal-fund-rebalance');
    this.btnCloseFundRebalance = document.getElementById('btn-close-fund-rebalance');
    this.btnCancelFundRebalance = document.getElementById('btn-cancel-fund-rebalance');
    this.formFundRebalance = document.getElementById('form-fund-rebalance');

    this.modalFundTrade = document.getElementById('modal-fund-trade');
    this.btnCloseFundTrade = document.getElementById('btn-close-fund-trade');
    this.btnCancelFundTrade = document.getElementById('btn-cancel-fund-trade');
    this.formFundTrade = document.getElementById('form-fund-trade');

    this.modalFundCash = document.getElementById('modal-fund-cash');
    this.btnCloseFundCash = document.getElementById('btn-close-fund-cash');
    this.btnCancelFundCash = document.getElementById('btn-cancel-fund-cash');
    this.formFundCash = document.getElementById('form-fund-cash');

    this.btnRunEodPipeline = document.getElementById('btn-run-eod-pipeline');
    this.modalEodPipeline = document.getElementById('modal-eod-pipeline');
    this.btnCloseEodModal = document.getElementById('btn-close-eod-modal');
    this.btnCancelEod = document.getElementById('btn-cancel-eod');
    this.formEodPipeline = document.getElementById('form-eod-pipeline');
    this.eodAsOfDate = document.getElementById('eod-as-of-date');
    this.eodUpdateMarketData = document.getElementById('eod-update-market-data');
    this.eodAutoRebalance = document.getElementById('eod-auto-rebalance');
    this.eodArchiveFactsheets = document.getElementById('eod-archive-factsheets');
    this.eodResultBox = document.getElementById('eod-result-box');
    this.btnSubmitEod = document.getElementById('btn-submit-eod');
    this.mfdBtnRecordFixing = document.getElementById('mfd-btn-record-fixing');

    const rows = document.getElementById('cf-weight-rows');
    if (rows) {
      this.addFundWeightRow();
      document.getElementById('cf-add-weight').addEventListener('click', () => this.addFundWeightRow());
      document.getElementById('cf-source').addEventListener('change', async (event) => {
        if (!event.target.value) return;
        try {
          const res = await fetch('/api/mcp/invoke', {method:'POST', headers:this.getAuthHeaders(), body:JSON.stringify({tool_name:'get_strategy', arguments:{strategy_id:event.target.value}, role:'READ'})});
          const data = await res.json();
          const definition = data.definition;
          const weights = definition?.allocation?.parameters?.fixed_weights || definition?.allocation?.parameters?.weights;
          if (!weights || definition.signals?.type !== 'none' || definition.volatility_target || definition.regime?.type !== 'none') throw new Error('Seules les allocations fixes sans signal ni overlay peuvent être copiées.');
          rows.innerHTML = '';
          Object.entries(weights).forEach(([symbol, weight]) => this.addFundWeightRow(symbol, Number((weight * 100).toFixed(6))));
          document.getElementById('cf-name').value = definition.name;
          if (['EUR','USD'].includes(definition.metadata?.currency)) document.getElementById('cf-currency').value = definition.metadata.currency;
        } catch (e) { alert(`Stratégie indisponible : ${e.message}`); }
      });
    }

    this.activeFundIdForDetails = null;
    this.activeFundIdForRebalance = null;
    this.activeFundIdForTrade = null;
    this.activeFundIdForCash = null;

    // Event listeners
    if (this.btnRefreshFunds) {
      this.btnRefreshFunds.addEventListener('click', () => this.loadManagedFunds());
    }
    if (this.btnBootstrapDemoFunds) {
      this.btnBootstrapDemoFunds.addEventListener('click', () => this.bootstrapDemoFunds());
    }
    if (this.btnOpenCreateFundModal) {
      this.btnOpenCreateFundModal.addEventListener('click', () => {
        if (this.modalCreateFund) this.modalCreateFund.classList.remove('hidden');
        this.loadFundStrategies();
      });
    }
    if (this.btnCloseCreateFund) {
      this.btnCloseCreateFund.addEventListener('click', () => {
        if (this.modalCreateFund) this.modalCreateFund.classList.add('hidden');
      });
    }
    if (this.btnCancelCreateFund) {
      this.btnCancelCreateFund.addEventListener('click', () => {
        if (this.modalCreateFund) this.modalCreateFund.classList.add('hidden');
      });
    }
    if (this.formCreateFund) {
      this.formCreateFund.addEventListener('submit', (e) => this.handleCreateFund(e));
    }

    if (this.btnCloseFundDetails) {
      this.btnCloseFundDetails.addEventListener('click', () => {
        if (this.modalFundDetails) this.modalFundDetails.classList.add('hidden');
      });
    }
    if (this.mfdBtnOpenFactsheet) {
      this.mfdBtnOpenFactsheet.addEventListener('click', () => {
        if (this.activeFundIdForDetails) {
          window.open(`/api/funds/${this.activeFundIdForDetails}/factsheet/html`, '_blank');
        }
      });
    }
    if (this.mfdBtnOpenRebalance) {
      this.mfdBtnOpenRebalance.addEventListener('click', () => {
        if (this.activeFundIdForDetails) {
          if (this.modalFundDetails) this.modalFundDetails.classList.add('hidden');
          this.openRebalanceModal(this.activeFundIdForDetails);
        }
      });
    }
    if (this.mfdBtnOpenTrade) {
      this.mfdBtnOpenTrade.addEventListener('click', () => {
        if (this.activeFundIdForDetails) {
          this.openTradeModal(this.activeFundIdForDetails);
        }
      });
    }
    if (this.mfdBtnOpenCash) {
      this.mfdBtnOpenCash.addEventListener('click', () => {
        if (this.activeFundIdForDetails) {
          this.openCashModal(this.activeFundIdForDetails);
        }
      });
    }
    if (this.mfdBtnCheckTriggers) {
      this.mfdBtnCheckTriggers.addEventListener('click', () => {
        if (this.activeFundIdForDetails) {
          this.checkFundTriggers(this.activeFundIdForDetails);
        }
      });
    }

    if (this.btnCloseFundRebalance) {
      this.btnCloseFundRebalance.addEventListener('click', () => {
        if (this.modalFundRebalance) this.modalFundRebalance.classList.add('hidden');
      });
    }
    if (this.btnCancelFundRebalance) {
      this.btnCancelFundRebalance.addEventListener('click', () => {
        if (this.modalFundRebalance) this.modalFundRebalance.classList.add('hidden');
      });
    }
    if (this.formFundRebalance) {
      this.formFundRebalance.addEventListener('submit', (e) => this.handleRebalanceFund(e));
    }

    // Trade Modal
    if (this.btnCloseFundTrade) {
      this.btnCloseFundTrade.addEventListener('click', () => {
        if (this.modalFundTrade) this.modalFundTrade.classList.add('hidden');
      });
    }
    if (this.btnCancelFundTrade) {
      this.btnCancelFundTrade.addEventListener('click', () => {
        if (this.modalFundTrade) this.modalFundTrade.classList.add('hidden');
      });
    }
    if (this.formFundTrade) {
      this.formFundTrade.addEventListener('submit', (e) => this.handleTradeFund(e));
    }

    // Cash Modal
    if (this.btnCloseFundCash) {
      this.btnCloseFundCash.addEventListener('click', () => {
        if (this.modalFundCash) this.modalFundCash.classList.add('hidden');
      });
    }
    if (this.btnCancelFundCash) {
      this.btnCancelFundCash.addEventListener('click', () => {
        if (this.modalFundCash) this.modalFundCash.classList.add('hidden');
      });
    }
    if (this.formFundCash) {
      this.formFundCash.addEventListener('submit', (e) => this.handleCashAdjustment(e));
    }

    // EOD Runner Modal
    if (this.btnRunEodPipeline) {
      this.btnRunEodPipeline.addEventListener('click', () => {
        if (this.modalEodPipeline) {
          if (this.eodAsOfDate && !this.eodAsOfDate.value) {
            this.eodAsOfDate.value = new Date().toISOString().slice(0, 10);
          }
          if (this.eodResultBox) {
            this.eodResultBox.classList.add('hidden');
            this.eodResultBox.innerHTML = '';
          }
          this.modalEodPipeline.classList.remove('hidden');
        }
      });
    }
    if (this.btnCloseEodModal) {
      this.btnCloseEodModal.addEventListener('click', () => {
        if (this.modalEodPipeline) this.modalEodPipeline.classList.add('hidden');
      });
    }
    if (this.btnCancelEod) {
      this.btnCancelEod.addEventListener('click', () => {
        if (this.modalEodPipeline) this.modalEodPipeline.classList.add('hidden');
      });
    }
    if (this.formEodPipeline) {
      this.formEodPipeline.addEventListener('submit', (e) => this.handleRunEodPipeline(e));
    }
    if (this.mfdBtnRecordFixing) {
      this.mfdBtnRecordFixing.addEventListener('click', () => {
        if (this.activeFundIdForDetails) {
          this.recordFundFixing(this.activeFundIdForDetails);
        }
      });
    }
  }

  parseWeightsString(str) {
    const weights = {};
    const parts = str.split(',');
    for (const p of parts) {
      const idx = p.indexOf(':');
      if (idx !== -1) {
        const k = p.slice(0, idx).trim().toUpperCase();
        const v = parseFloat(p.slice(idx + 1).trim());
        if (k && !isNaN(v)) {
          weights[k] = v;
        }
      }
    }
    return weights;
  }

  async loadManagedFunds() {
    if (!this.managedFundsContainer) return;
    this.managedFundsContainer.innerHTML = '<p>Chargement des portefeuilles…</p>';
    try {
      const res = await fetch('/api/funds');
      if (!res.ok) throw new Error('Impossible de charger les portefeuilles');
      const funds = (await res.json()).portfolios || [];
      if (this.kpiFundsCount) this.kpiFundsCount.textContent = `${funds.length} portefeuille${funds.length > 1 ? 's' : ''} virtuel${funds.length > 1 ? 's' : ''}`;
      if (!funds.length) {
        this.managedFundsContainer.innerHTML = '<div class="paper-empty"><strong>Aucun portefeuille paper</strong><p>Créez un portefeuille pour commencer votre suivi virtuel.</p></div>';
        return;
      }
      const statuses = await Promise.all(funds.map(async f => {
        try { const r = await fetch(`/api/funds/${encodeURIComponent(f.portfolio_id)}/status`); return r.ok ? await r.json() : null; } catch { return null; }
      }));
      this.managedFundsContainer.innerHTML = funds.map((f, i) => {
        const st = statuses[i];
        const money = st ? new Intl.NumberFormat('fr-FR', {style:'currency', currency:f.base_currency}).format(st.nav) : 'Indisponible';
        const issues = st ? (st.alerts || []).length : 0;
        const label = !st ? 'Valorisation indisponible' : issues ? `${issues} alerte${issues > 1 ? 's' : ''}` : 'Aucune alerte';
        const date = st?.oldest_price_date || 'Non disponible';
        const rule = f.mandate_rules?.ucits_mode === 'disabled' ? 'Contrôle UCITS désactivé' : 'Règles de mandat activées';
        return `<button type="button" class="paper-row btn-fund-details" data-id="${this.escapeHtml(f.portfolio_id)}">
          <span class="paper-row-name"><strong>${this.escapeHtml(f.name)}</strong><small>Paper · ${this.escapeHtml(f.base_currency)} · ${this.escapeHtml(rule)}</small></span>
          <span class="paper-row-value"><small>Valeur virtuelle</small><strong>${money}</strong></span>
          <span class="paper-row-date"><small>Cours les plus anciens</small><strong>${this.escapeHtml(date)}</strong></span>
          <span class="paper-status ${issues || !st ? 'attention' : ''}">${this.escapeHtml(label)}</span><span aria-hidden="true">→</span>
        </button>`;
      }).join('');
      this.managedFundsContainer.querySelectorAll('.btn-fund-details').forEach(btn => btn.addEventListener('click', () => this.showFundDetails(btn.dataset.id)));
    } catch (e) {
      this.managedFundsContainer.innerHTML = `<p class="paper-error">${this.escapeHtml(e.message)}</p>`;
    }
  }

  addFundWeightRow(symbol = '', weight = '') {
    const container = document.getElementById('cf-weight-rows');
    const row = document.createElement('div');
    row.className = 'paper-weight-row';
    row.innerHTML = `<input class="form-input paper-symbol" aria-label="Ticker" placeholder="Ticker"><input class="form-input paper-weight" type="number" min="0" max="100" step="any" aria-label="Poids en pourcentage" placeholder="Poids %"><button type="button" class="btn-secondary" aria-label="Supprimer cet actif">×</button>`;
    row.querySelector('.paper-symbol').value = symbol;
    row.querySelector('.paper-weight').value = weight;
    row.querySelector('button').addEventListener('click', () => { row.remove(); this.updateFundWeightTotal(); });
    row.querySelector('.paper-weight').addEventListener('input', () => this.updateFundWeightTotal());
    container.appendChild(row);
    this.updateFundWeightTotal();
  }

  updateFundWeightTotal() {
    const total = [...document.querySelectorAll('#cf-weight-rows .paper-weight')].reduce((n, e) => n + (Number(e.value) || 0), 0);
    document.getElementById('cf-weight-total').textContent = `Total : ${total.toLocaleString('fr-FR', {maximumFractionDigits: 3})} % · requis : 100 %`;
  }

  async loadFundStrategies() {
    const select = document.getElementById('cf-source');
    try {
      const res = await fetch('/api/mcp/invoke', {method:'POST', headers:this.getAuthHeaders(), body:JSON.stringify({tool_name:'list_strategies', arguments:{limit:100}, role:'READ'})});
      const data = await res.json();
      select.innerHTML = '<option value="">Saisie manuelle</option>';
      (data.strategies || []).filter(s => ['fixed', 'fixed_allocation', 'static'].includes(s.method)).forEach(s => {
        const option = document.createElement('option'); option.value = s.strategy_id; option.textContent = s.name; select.appendChild(option);
      });
    } catch (e) { console.error('Stratégies indisponibles', e); }
  }

  async bootstrapDemoFunds() {
    try {
      const res = await fetch('/api/funds/bootstrap-demo', {
        method: 'POST',
        headers: this.getAuthHeaders(),
      });
      if (!res.ok) throw new Error('Impossible d\'initialiser les profils démo.');
      await this.loadManagedFunds();
    } catch (e) {
      alert(`Erreur : ${e.message}`);
    }
  }

  async showFundDetails(portfolioId) {
    this.activeFundIdForDetails = portfolioId;
    if (this.modalFundDetails) this.modalFundDetails.classList.remove('hidden');

    const mfdFundId = document.getElementById('mfd-fund-id');
    const mfdFundName = document.getElementById('mfd-fund-name');
    const mfdNav = document.getElementById('mfd-nav');
    const mfdCash = document.getElementById('mfd-cash');
    const mfdCompliance = document.getElementById('mfd-compliance');
    const mfdDate = document.getElementById('mfd-date');
    const tbody = document.getElementById('mfd-positions-tbody');
    const decContainer = document.getElementById('mfd-decisions-container');

    if (mfdFundId) mfdFundId.textContent = `Mandat : ${portfolioId}`;
    if (tbody) tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 1rem;">Chargement des positions...</td></tr>';
    if (decContainer) decContainer.innerHTML = '<p style="color: var(--text-muted); font-size: 12px;">Chargement des décisions...</p>';

    try {
      const [statusRes, decRes, runsRes, historyRes] = await Promise.all([
        fetch(`/api/funds/${portfolioId}/status`),
        fetch(`/api/funds/${portfolioId}/decisions`),
        fetch(`/api/funds/${portfolioId}/runs`),
        fetch(`/api/funds/${portfolioId}/history`),
      ]);

      if (statusRes.ok) {
        const st = await statusRes.json();
        if (mfdFundName) mfdFundName.textContent = st.name;
        if (mfdNav) mfdNav.textContent = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: st.base_currency }).format(st.nav);
        if (mfdCash) mfdCash.textContent = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: st.base_currency }).format(st.cash);
        if (mfdCompliance) {
          const comp = st.compliance && st.compliance.is_compliant;
          mfdCompliance.textContent = st.ucits_mode === 'disabled' ? 'UCITS désactivé' : (comp ? 'Règles respectées' : 'À vérifier');
          mfdCompliance.style.color = comp ? '#10b981' : '#ef4444';
        }
        if (mfdDate) mfdDate.textContent = st.oldest_price_date || '—';

        // Render operational alerts if any
        const alertsSection = document.getElementById('mfd-alerts-section');
        const alertsContainer = document.getElementById('mfd-alerts-container');
        if (alertsSection && alertsContainer) {
          const alerts = st.alerts || [];
          if (alerts.length > 0) {
            alertsSection.classList.remove('hidden');
            alertsContainer.innerHTML = alerts.map((al) => `
              <div style="background: rgba(245, 158, 11, 0.1); border-left: 3px solid #f59e0b; padding: 8px 12px; border-radius: 4px; font-size: 12px; color: #fbbf24;">
                ${al}
              </div>
            `).join('');
          } else {
            alertsSection.classList.add('hidden');
          }
        }

        // Populate positions table
        if (tbody) {
          const driftsMap = new Map((st.drifts || []).map((d) => [d.symbol, d]));
          const positions = st.positions || [];
          if (positions.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; padding: 1rem; color: var(--text-muted);">Aucune position (100% Cash)</td></tr>';
          } else {
            tbody.innerHTML = positions.map((p) => {
              const drift = driftsMap.get(p.symbol);
              const tgtW = drift ? drift.target_weight * 100 : 0;
              const curW = p.current_weight * 100;
              const driftPct = drift ? drift.drift_pct * 100 : (curW - tgtW);
              const dir = drift ? drift.rebalance_direction : 'HOLD';
              let dirColor = '#94a3b8';
              if (dir === 'BUY') dirColor = '#10b981';
              if (dir === 'SELL') dirColor = '#ef4444';

              return `
                <tr>
                  <td style="font-weight: 700; color: var(--text-primary);">${p.symbol}</td>
                  <td style="text-align: right; font-family: var(--font-mono);">${p.quantity.toLocaleString('fr-FR', { maximumFractionDigits: 4 })}</td>
                  <td style="text-align: right; font-family: var(--font-mono);">${p.current_price.toFixed(2)} ${this.escapeHtml(p.currency)}</td>
                  <td style="text-align: right; font-family: var(--font-mono); font-weight: 600;">${p.market_value.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} ${this.escapeHtml(st.base_currency)}</td>
                  <td style="text-align: right; font-family: var(--font-mono);">${curW.toFixed(1)}%</td>
                  <td style="text-align: right; font-family: var(--font-mono); color: var(--text-muted);">${tgtW.toFixed(1)}%</td>
                  <td style="text-align: right; font-family: var(--font-mono); color: ${Math.abs(driftPct) > 5 ? '#f59e0b' : 'inherit'};">
                    ${driftPct > 0 ? '+' : ''}${driftPct.toFixed(1)}%
                  </td>
                  <td style="text-align: center;">
                    <span style="font-weight: 700; font-size: 11px; padding: 2px 6px; border-radius: 3px; background: rgba(255,255,255,0.06); color: ${dirColor};">
                      ${dir}
                    </span>
                  </td>
                </tr>
              `;
            }).join('');
          }
        }
      }

      if (historyRes.ok) {
        const history = await historyRes.json();
        const el = document.getElementById('mfd-history');
        const values = history.valuations || [];
        if (el) {
          if (values.length < 2) el.textContent = 'Pas encore assez de valorisations enregistrées pour tracer une courbe.';
          else {
            const vals = values.map(v => v.nav); const min = Math.min(...vals); const max = Math.max(...vals); const span = max - min || 1;
            const points = vals.map((v, i) => `${(i / (vals.length - 1) * 600).toFixed(1)},${(125 - (v - min) / span * 105).toFixed(1)}`).join(' ');
            el.innerHTML = `<svg viewBox="0 0 600 140" role="img" aria-label="Évolution des valorisations enregistrées"><polyline points="${points}" fill="none" stroke="currentColor" stroke-width="2" vector-effect="non-scaling-stroke" /></svg><div class="paper-history-dates"><span>${this.escapeHtml(values[0].timestamp.slice(0,10))}</span><span>${this.escapeHtml(values[values.length-1].timestamp.slice(0,10))}</span></div>`;
          }
        }
      }
      if (decRes.ok) {
        const decData = await decRes.json();
        const logs = decData.decision_logs || [];
        if (decContainer) {
          if (logs.length === 0) {
            decContainer.innerHTML = '<p style="color: var(--text-muted); font-size: 12px;">Aucun événement enregistré.</p>';
          } else {
            const triggerLabels = {
              ai_discretionary: { text: 'Discrétionnaire IA', color: '#38bdf8', bg: 'rgba(56, 189, 248, 0.12)' },
              strategy_scheduled: { text: 'Calendaire Stratégie', color: '#10b981', bg: 'rgba(16, 185, 129, 0.12)' },
              strategy_drift_breach: { text: 'Dérive Tolérance', color: '#f59e0b', bg: 'rgba(245, 158, 11, 0.12)' },
              strategy_risk_breach: { text: 'Violation Risque Mandat', color: '#ef4444', bg: 'rgba(239, 68, 68, 0.12)' },
              strategy_regime_change: { text: 'Régime Macro Dalio', color: '#a855f7', bg: 'rgba(168, 85, 247, 0.12)' },
              strategy_signal: { text: 'Signal Quantitatif', color: '#06b6d4', bg: 'rgba(6, 182, 212, 0.12)' },
              cash_inflow_outflow: { text: 'Flux Trésorerie', color: '#ec4899', bg: 'rgba(236, 72, 153, 0.12)' },
            };

            decContainer.innerHTML = logs.map((log) => {
              const trig = triggerLabels[log.trigger_type] || { text: log.trigger_type || 'Discrétionnaire', color: '#94a3b8', bg: 'rgba(255,255,255,0.06)' };
              return `
                <div class="decision-log-card">
                  <div class="decision-log-meta" style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px;">
                    <div style="display: flex; align-items: center; gap: 8px;">
                      <span style="font-weight: 700; text-transform: uppercase; color: #38bdf8;">${log.event_type}</span>
                      <span style="font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 4px; color: ${trig.color}; background: ${trig.bg}; border: 1px solid ${trig.color}40;">
                        ${trig.text}
                      </span>
                    </div>
                    <span>${new Date(log.timestamp).toLocaleString('fr-FR')} · Auteur: ${log.author || 'IA / Gérant'}</span>
                  </div>
                  <div class="decision-log-summary">${log.summary}</div>
                  ${log.rationale ? `<div class="decision-log-rationale">« ${log.rationale} »</div>` : ''}
                </div>
              `;
            }).join('');
          }
        }
      }

      if (runsRes && runsRes.ok) {
        const runsData = await runsRes.json();
        const runsContainer = document.getElementById('mfd-runs-container');
        if (runsContainer) {
          const runs = runsData.runs || [];
          if (runs.length === 0) {
            runsContainer.innerHTML = '<p style="color: var(--text-muted); font-size: 12px;">Aucun run d\'exécution cloud enregistré pour ce portefeuille.</p>';
          } else {
            runsContainer.innerHTML = runs.slice(0, 10).map((r) => {
              let statusColor = '#10b981';
              let statusBg = 'rgba(16, 185, 129, 0.12)';
              if (r.status === 'FAILED') {
                statusColor = '#ef4444';
                statusBg = 'rgba(239, 68, 68, 0.12)';
              } else if (r.status === 'SKIPPED_MARKET_CLOSED') {
                statusColor = '#f59e0b';
                statusBg = 'rgba(245, 158, 11, 0.12)';
              } else if (r.status === 'RUNNING') {
                statusColor = '#3b82f6';
                statusBg = 'rgba(59, 130, 246, 0.12)';
              }

              const dur = r.metrics && r.metrics.duration_seconds ? `${(r.metrics.duration_seconds * 1000).toFixed(0)} ms` : '—';
              const ordersCount = r.metrics && r.metrics.orders_count !== undefined ? r.metrics.orders_count : 0;
              const retPct = r.metrics && r.metrics.daily_return !== undefined ? `${(r.metrics.daily_return * 100).toFixed(2)}%` : '—';

              return `
                <div style="display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; background: rgba(255,255,255,0.02); border: 1px solid var(--border-color); border-radius: 6px; font-size: 12px;">
                  <div style="display: flex; align-items: center; gap: 10px;">
                    <span style="font-weight: 700; color: ${statusColor}; background: ${statusBg}; padding: 2px 7px; border-radius: 4px; font-size: 10px; text-transform: uppercase;">
                      ${r.status}
                    </span>
                    <span style="font-weight: 600; font-family: var(--font-mono); color: var(--text-primary);">${r.market_date}</span>
                    <span style="color: var(--text-muted); font-size: 11px;">(${r.run_kind})</span>
                  </div>
                  <div style="display: flex; gap: 14px; font-family: var(--font-mono); font-size: 11px; color: var(--text-secondary);">
                    <span>Ordres: <strong>${ordersCount}</strong></span>
                    <span>Rendement: <strong>${retPct}</strong></span>
                    <span style="color: var(--text-muted);">Durée: ${dur}</span>
                  </div>
                </div>
              `;
            }).join('');
          }
        }
      }
    } catch (e) {
      console.error('Error showing fund details:', e);
    }
  }

  openRebalanceModal(portfolioId) {
    this.activeFundIdForRebalance = portfolioId;
    const mfrFundId = document.getElementById('mfr-fund-id');
    const mfrWeights = document.getElementById('mfr-weights');
    const mfrRationale = document.getElementById('mfr-rationale');
    if (mfrFundId) mfrFundId.textContent = `Mandat : ${portfolioId}`;
    if (mfrRationale) mfrRationale.value = '';

    fetch(`/api/funds/${portfolioId}/status`)
      .then((r) => r.json())
      .then((st) => {
        if (mfrWeights && st.target_weights) {
          const str = Object.entries(st.target_weights)
            .map(([k, v]) => `${k}: ${v}`)
            .join(', ');
          mfrWeights.value = str;
        }
      })
      .catch(console.error);

    if (this.modalFundRebalance) this.modalFundRebalance.classList.remove('hidden');
  }

  async handleCreateFund(e) {
    e.preventDefault();
    const name = document.getElementById('cf-name').value.trim();
    const strategy = document.getElementById('cf-strategy').value;
    const currency = document.getElementById('cf-currency').value;
    const cash = parseFloat(document.getElementById('cf-cash').value);
    const ucits = document.getElementById('cf-ucits').value;
    const weightsStr = document.getElementById('cf-weights').value.trim();
    const benchStr = document.getElementById('cf-bench').value.trim();

    const targetWeights = {};
    for (const row of document.querySelectorAll('#cf-weight-rows .paper-weight-row')) {
      const symbol = row.querySelector('.paper-symbol').value.trim().toUpperCase();
      const raw = row.querySelector('.paper-weight').value;
      if (!symbol || !raw || !Number.isFinite(Number(raw)) || Number(raw) < 0 || symbol in targetWeights) { alert('Vérifiez chaque ticker et chaque poids ; les doublons sont interdits.'); return; }
      targetWeights[symbol] = Number(raw) / 100;
    }
    const sumW = Object.values(targetWeights).reduce((a, b) => a + b, 0);
    if (Math.abs(sumW - 1.0) > 0.000001) {
      alert(`Erreur : La somme des poids cibles est de ${(sumW * 100).toFixed(1)}%. Elle doit être égale à 100%.`);
      return;
    }

    let benchmarkPayload = benchStr;
    if (benchStr.includes(':')) {
      const benchComponents = this.parseWeightsString(benchStr);
      benchmarkPayload = {
        name: `Composite (${benchStr})`,
        components: benchComponents,
        rebalance_frequency: 'monthly',
      };
    }

    try {
      const res = await fetch('/api/funds', {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          name: name,
          strategy_type: strategy,
          base_currency: currency,
          initial_cash: cash,
          target_weights: targetWeights,
          benchmark: benchmarkPayload,
          ucits_mode: ucits,
          min_cash_pct: 0,
          max_cash_pct: 1,
          execute_initial_allocation: true,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur lors de la création du portefeuille.');
      }

      if (this.modalCreateFund) this.modalCreateFund.classList.add('hidden');
      await this.loadManagedFunds();
    } catch (err) {
      alert(`Erreur création mandat : ${err.message}`);
    }
  }

  async handleRebalanceFund(e) {
    e.preventDefault();
    if (!this.activeFundIdForRebalance) return;

    const weightsStr = document.getElementById('mfr-weights').value.trim();
    const rationale = document.getElementById('mfr-rationale').value.trim();
    const triggerType = document.getElementById('mfr-trigger-type')?.value || 'ai_discretionary';

    if (!rationale || rationale.length < 10) {
      alert('Une thèse ou rationale managériale d\'au moins 10 caractères est obligatoire pour l\'audit réglementaire.');
      return;
    }

    const targetWeights = this.parseWeightsString(weightsStr);
    const sumW = Object.values(targetWeights).reduce((a, b) => a + b, 0);
    if (Math.abs(sumW - 1.0) > 0.02) {
      alert(`Erreur : La somme des nouvelles cibles est de ${(sumW * 100).toFixed(1)}%. Elle doit être égale à 100%.`);
      return;
    }

    try {
      const res = await fetch(`/api/funds/${this.activeFundIdForRebalance}/rebalance`, {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          target_weights: targetWeights,
          rationale: rationale,
          trigger_type: triggerType,
          author: 'Portfolio Manager (Studio)',
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur rééquilibrage.');
      }

      const data = await res.json();
      alert(`Rééquilibrage exécuté avec succès ! ${data.orders_count} ordre(s) passé(s). Déclencheur : ${triggerType}.`);
      if (this.modalFundRebalance) this.modalFundRebalance.classList.add('hidden');
      await this.loadManagedFunds();
    } catch (err) {
      alert(`Erreur rééquilibrage : ${err.message}`);
    }
  }

  async checkFundTriggers(portfolioId) {
    if (!portfolioId) return;
    try {
      const res = await fetch(`/api/funds/${portfolioId}/triggers`);
      if (!res.ok) throw new Error('Erreur diagnostic déclencheurs');
      const diag = await res.json();
      if (diag.should_rebalance) {
        const triggerMap = {
          strategy_risk_breach: '🚨 VIOLATION RISQUE MANDAT',
          strategy_drift_breach: '⚠️ DÉRIVE D\'ALLOCATION',
          strategy_scheduled: '📅 RÉÉQUILIBRAGE PROGRAMMÉ',
          strategy_regime_change: '🌐 CHANGEMENT DE RÉGIME MACRO',
          strategy_signal: '📊 SIGNAL QUANTITATIF',
        };
        const title = triggerMap[diag.trigger_type] || diag.trigger_type;
        const msg = `${title}\n\nUn rééquilibrage est recommandé pour les raisons suivantes :\n• ${diag.reasons.join('\n• ')}\n\nSouhaitez-vous ouvrir la fenêtre de rééquilibrage ?`;
        if (confirm(msg)) {
          if (this.modalFundDetails) this.modalFundDetails.classList.add('hidden');
          this.openRebalanceModal(portfolioId);
        }
      } else {
        alert('✓ Aucun déclencheur actif. L\'allocation est parfaitement conforme aux règles de mandat et dans les bandes de tolérance.');
      }
    } catch (err) {
      alert(`Erreur diagnostic déclencheurs : ${err.message}`);
    }
  }

  openTradeModal(portfolioId) {
    this.activeFundIdForTrade = portfolioId;
    const mftFundId = document.getElementById('mft-fund-id');
    if (mftFundId) mftFundId.textContent = `Mandat : ${portfolioId}`;
    if (this.modalFundTrade) this.modalFundTrade.classList.remove('hidden');
  }

  async handleTradeFund(e) {
    e.preventDefault();
    if (!this.activeFundIdForTrade) return;

    const symbol = document.getElementById('mft-symbol').value.trim().toUpperCase();
    const side = document.getElementById('mft-side').value;
    const amountVal = document.getElementById('mft-amount').value;
    const quantityVal = document.getElementById('mft-quantity').value;
    const triggerType = document.getElementById('mft-trigger-type').value;
    const rationale = document.getElementById('mft-rationale').value.trim();

    if (!rationale || rationale.length < 10) {
      alert('Une thèse ou rationale d\'au moins 10 caractères est obligatoire pour l\'audit réglementaire.');
      return;
    }

    const amount = amountVal ? parseFloat(amountVal) : null;
    const quantity = quantityVal ? parseFloat(quantityVal) : null;

    if (!amount && !quantity) {
      alert('Veuillez renseigner soit un montant (€) soit une quantité.');
      return;
    }

    try {
      const res = await fetch(`/api/funds/${this.activeFundIdForTrade}/orders`, {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          symbol,
          side,
          amount,
          quantity,
          rationale,
          trigger_type: triggerType,
          author: 'Portfolio Manager (Studio)',
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur exécution ordre.');
      }

      const data = await res.json();
      alert(`Ordre ${data.order.side} de ${data.order.quantity.toFixed(2)} ${data.order.symbol} exécuté avec succès !\nLog ID: ${data.log_id}`);
      if (this.modalFundTrade) this.modalFundTrade.classList.add('hidden');
      await this.loadManagedFunds();
      if (this.activeFundIdForDetails === this.activeFundIdForTrade) {
        await this.showFundDetails(this.activeFundIdForDetails);
      }
    } catch (err) {
      alert(`Erreur ordre : ${err.message}`);
    }
  }

  openCashModal(portfolioId) {
    this.activeFundIdForCash = portfolioId;
    const mfcFundId = document.getElementById('mfc-fund-id');
    if (mfcFundId) mfcFundId.textContent = `Mandat : ${portfolioId}`;
    if (this.modalFundCash) this.modalFundCash.classList.remove('hidden');
  }

  async handleCashAdjustment(e) {
    e.preventDefault();
    if (!this.activeFundIdForCash) return;

    const amountVal = document.getElementById('mfc-amount').value;
    const rationale = document.getElementById('mfc-rationale').value.trim();

    if (!rationale || rationale.length < 10) {
      alert('Une justification d\'au moins 10 caractères est obligatoire pour l\'audit réglementaire.');
      return;
    }

    const amount = parseFloat(amountVal);
    if (!amount || isNaN(amount)) {
      alert('Veuillez renseigner un montant non nul.');
      return;
    }

    try {
      const res = await fetch(`/api/funds/${this.activeFundIdForCash}/cash`, {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          amount,
          rationale,
          author: 'Portfolio Manager (Studio)',
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur ajustement liquidités.');
      }

      const data = await res.json();
      alert(`Flux de trésorerie de ${data.amount > 0 ? '+' : ''}${data.amount.toLocaleString('fr-FR')} € enregistré avec succès !\nNouveau cash : ${data.new_cash.toLocaleString('fr-FR')} €`);
      if (this.modalFundCash) this.modalFundCash.classList.add('hidden');
      await this.loadManagedFunds();
      if (this.activeFundIdForDetails === this.activeFundIdForCash) {
        await this.showFundDetails(this.activeFundIdForDetails);
      }
    } catch (err) {
      alert(`Erreur flux liquidités : ${err.message}`);
    }
  }

  async recordFundFixing(portfolioId) {
    try {
      const res = await fetch(`/api/funds/${portfolioId}/fixing`, {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({}),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur fixing NAV');
      }
      const data = await res.json();
      const fix = data.fixing;
      const retFmt = (fix.daily_return * 100).toFixed(2);
      const retSign = fix.daily_return >= 0 ? '+' : '';
      alert(`🌙 Fixing EOD enregistré avec succès pour ${fix.portfolio_id} !\n\nDate : ${fix.date}\nNAV : ${fix.nav.toLocaleString('fr-FR', { minimumFractionDigits: 2 })} $\nCash : ${fix.cash.toLocaleString('fr-FR', { minimumFractionDigits: 2 })} $\nRentabilité Quotidienne : ${retSign}${retFmt}%`);
      await this.loadManagedFunds();
      await this.showFundDetails(portfolioId);
    } catch (err) {
      alert(`Erreur fixing NAV : ${err.message}`);
    }
  }

  async handleRunEodPipeline(e) {
    e.preventDefault();
    if (!this.btnSubmitEod) return;
    const origBtnHtml = this.btnSubmitEod.innerHTML;
    this.btnSubmitEod.disabled = true;
    this.btnSubmitEod.innerHTML = `<span class="spinner" style="display:inline-block; width:14px; height:14px; margin-right:6px;"></span> Exécution en cours...`;

    const asOfDate = this.eodAsOfDate?.value?.trim() || null;
    const updateMarketData = !!this.eodUpdateMarketData?.checked;
    const autoRebalance = !!this.eodAutoRebalance?.checked;
    const archiveFactsheets = !!this.eodArchiveFactsheets?.checked;

    try {
      const res = await fetch('/api/funds/eod-pipeline', {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          as_of_date: asOfDate,
          update_market_data: updateMarketData,
          auto_rebalance: autoRebalance,
          archive_factsheets: archiveFactsheets,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur EOD Pipeline');
      }

      const data = await res.json();
      const rep = data.report;

      if (this.eodResultBox) {
        let fixingsHtml = rep.nav_fixings.map(f => {
          const retFmt = (f.daily_return * 100).toFixed(2);
          const retSign = f.daily_return >= 0 ? '+' : '';
          const retColor = f.daily_return >= 0 ? '#10b981' : '#f43f5e';
          return `<tr>
            <td style="padding:4px 6px; font-weight:600;">${f.portfolio_id}</td>
            <td style="padding:4px 6px; text-align:right;">${f.nav.toLocaleString('fr-FR', {minimumFractionDigits: 2})} $</td>
            <td style="padding:4px 6px; text-align:right; color:${retColor}; font-weight:600;">${retSign}${retFmt}%</td>
            <td style="padding:4px 6px; text-align:right;">${f.positions_count}</td>
          </tr>`;
        }).join('');

        let alertsHtml = rep.alerts_detected.length === 0
          ? `<p style="margin:4px 0; color:#10b981;">✅ Aucune dérive critique détectée.</p>`
          : rep.alerts_detected.map(a => `
            <div style="background:rgba(239,68,68,0.15); border:1px solid rgba(239,68,68,0.3); border-radius:6px; padding:6px 8px; margin-top:4px;">
              <strong>⚠️ ${a.fund_name} (${a.trigger_type})</strong> : ${a.reasons.join(', ')}
            </div>
          `).join('');

        let rebHtml = rep.rebalances_executed.length === 0
          ? `<p style="margin:4px 0; color:#94a3b8;">Aucun rééquilibrage automatique exécuté.</p>`
          : rep.rebalances_executed.map(r => `
            <div style="background:rgba(16,185,129,0.15); border:1px solid rgba(16,185,129,0.3); border-radius:6px; padding:6px 8px; margin-top:4px;">
              <strong>🔄 ${r.portfolio_id}</strong> : ${r.orders_count} ordre(s) passé(s) | Nouvelle NAV : ${r.nav_after.toLocaleString('fr-FR', {minimumFractionDigits: 2})} $
            </div>
          `).join('');

        let factsheetsHtml = rep.factsheets_archived.length === 0
          ? ''
          : `<div style="margin-top:8px;">
              <strong>📄 Factsheets Archivées :</strong>
              <ul style="margin:4px 0 0 16px; padding:0;">
                ${rep.factsheets_archived.map(p => `<li><code>${p}</code></li>`).join('')}
              </ul>
            </div>`;

        this.eodResultBox.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; border-bottom:1px solid rgba(255,255,255,0.1); padding-bottom:6px;">
            <strong style="color:#818cf8; font-size:13px;">✅ Rapport Fixing EOD — ${rep.date}</strong>
            <span style="font-size:11px; color:#94a3b8;">${rep.portfolios_processed} fonds traités | ${rep.market_bars_updated} bars de marché</span>
          </div>
          <table style="width:100%; font-size:11px; margin-bottom:10px; border-collapse:collapse;">
            <thead>
              <tr style="border-bottom:1px solid rgba(255,255,255,0.1); color:#94a3b8;">
                <th style="text-align:left; padding:4px 6px;">Fonds</th>
                <th style="text-align:right; padding:4px 6px;">NAV Fixing</th>
                <th style="text-align:right; padding:4px 6px;">Rentabilité</th>
                <th style="text-align:right; padding:4px 6px;">Positions</th>
              </tr>
            </thead>
            <tbody>
              ${fixingsHtml}
            </tbody>
          </table>
          <div style="margin-bottom:8px;">
            <strong style="font-size:11px;">Surveillance Mandats & Dérives :</strong>
            ${alertsHtml}
          </div>
          <div style="margin-bottom:8px;">
            <strong style="font-size:11px;">Rééquilibrages Exécutés :</strong>
            ${rebHtml}
          </div>
          ${factsheetsHtml}
        `;
        this.eodResultBox.classList.remove('hidden');
      }

      await this.loadManagedFunds();
    } catch (err) {
      alert(`Erreur exécution EOD Pipeline : ${err.message}`);
    } finally {
      this.btnSubmitEod.disabled = false;
      this.btnSubmitEod.innerHTML = origBtnHtml;
    }
  }

  // ==============================================================================
  // SETTINGS, ALERTS & NOTIFICATIONS SUPERVISION
  // ==============================================================================

  initSettingsAndNotifications() {
    this.btnOpenSettingsModal = document.getElementById('btn-open-settings-modal');
    this.modalSettings = document.getElementById('modal-settings');
    this.btnCloseSettingsModal = document.getElementById('btn-close-settings-modal');
    this.settingsNavTabs = document.querySelectorAll('.settings-nav-tab');
    this.settingsTabPanes = document.querySelectorAll('.settings-tab-pane');

    // Tab 1: Recipients
    this.btnShowAddRecipient = document.getElementById('btn-show-add-recipient');
    this.formAddRecipient = document.getElementById('form-add-recipient');
    this.btnCancelAddRecipient = document.getElementById('btn-cancel-add-recipient');
    this.recipientNameInput = document.getElementById('recipient-name');
    this.recipientEmailInput = document.getElementById('recipient-email');
    this.prefMorningInput = document.getElementById('pref-morning');
    this.prefEveningInput = document.getElementById('pref-evening');
    this.recipientsTableBody = document.getElementById('recipients-table-body');
    this.testEmailTargetInput = document.getElementById('test-email-target');
    this.testEmailTypeSelect = document.getElementById('test-email-type');
    this.btnSendTestEmail = document.getElementById('btn-send-test-email');
    this.testEmailFeedback = document.getElementById('test-email-feedback');

    // Tab 2: Rules
    this.rulesTableBody = document.getElementById('rules-table-body');
    this.btnSeedRules = document.getElementById('btn-seed-rules');
    this.btnEvaluateRulesNow = document.getElementById('btn-evaluate-rules-now');

    // Tab 3 & 4: Morning & Evening Previews
    this.btnPreviewMorning = document.getElementById('btn-preview-morning');
    this.previewMorningContainer = document.getElementById('preview-morning-container');
    this.btnPreviewEvening = document.getElementById('btn-preview-evening');
    this.previewEveningContainer = document.getElementById('preview-evening-container');

    // Tab 5: History & Audit
    this.eventsTableBody = document.getElementById('events-table-body');
    this.deliveriesTableBody = document.getElementById('deliveries-table-body');

    // Wire Open/Close
    if (this.btnOpenSettingsModal) {
      this.btnOpenSettingsModal.addEventListener('click', () => this.openSettingsModal());
    }
    if (this.btnCloseSettingsModal) {
      this.btnCloseSettingsModal.addEventListener('click', () => this.closeSettingsModal());
    }
    if (this.modalSettings) {
      this.modalSettings.addEventListener('click', (e) => {
        if (e.target === this.modalSettings) this.closeSettingsModal();
      });
    }

    // Wire Tabs
    this.settingsNavTabs.forEach((tabBtn) => {
      tabBtn.addEventListener('click', () => {
        const targetTab = tabBtn.getAttribute('data-tab');
        if (targetTab) this.switchSettingsTab(targetTab);
      });
    });

    // Wire Recipients Form
    if (this.btnShowAddRecipient) {
      this.btnShowAddRecipient.addEventListener('click', () => {
        if (this.formAddRecipient) this.formAddRecipient.classList.toggle('hidden');
      });
    }
    if (this.btnCancelAddRecipient) {
      this.btnCancelAddRecipient.addEventListener('click', () => {
        if (this.formAddRecipient) this.formAddRecipient.classList.add('hidden');
      });
    }
    if (this.formAddRecipient) {
      this.formAddRecipient.addEventListener('submit', (e) => this.handleAddRecipient(e));
    }

    // Wire Quick Test Email
    if (this.btnSendTestEmail) {
      this.btnSendTestEmail.addEventListener('click', () => this.handleSendTestNotification());
    }

    // Wire Rules Actions
    if (this.btnSeedRules) {
      this.btnSeedRules.addEventListener('click', () => this.handleSeedDefaultRules());
    }
    if (this.btnEvaluateRulesNow) {
      this.btnEvaluateRulesNow.addEventListener('click', () => this.handleEvaluateRulesNow());
    }

    // Wire Previews
    if (this.btnPreviewMorning) {
      this.btnPreviewMorning.addEventListener('click', () => this.loadReportPreview('morning_briefing', this.previewMorningContainer));
    }
    if (this.btnPreviewEvening) {
      this.btnPreviewEvening.addEventListener('click', () => this.loadReportPreview('evening_eod', this.previewEveningContainer));
    }
  }

  getAuthHeaders() {
    const headers = { 'Content-Type': 'application/json' };
    const token = typeof localStorage !== 'undefined' ? (localStorage.getItem('supabase_auth_token') || sessionStorage.getItem('supabase_auth_token')) : null;
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    return headers;
  }

  openSettingsModal() {
    if (this.modalSettings) {
      this.modalSettings.classList.remove('hidden');
      this.switchSettingsTab('recipients');
    }
  }

  closeSettingsModal() {
    if (this.modalSettings) {
      this.modalSettings.classList.add('hidden');
    }
  }

  switchSettingsTab(targetTab) {
    this.settingsNavTabs.forEach((tabBtn) => {
      const isMatch = tabBtn.getAttribute('data-tab') === targetTab;
      tabBtn.classList.toggle('active', isMatch);
      if (isMatch) {
        tabBtn.style.background = '#1e293b';
        tabBtn.style.color = '#38bdf8';
        tabBtn.style.borderColor = '#334155';
      } else {
        tabBtn.style.background = 'none';
        tabBtn.style.color = '#94a3b8';
        tabBtn.style.borderColor = 'transparent';
      }
    });

    const tabPanes = {
      recipients: document.getElementById('tab-content-recipients'),
      rules: document.getElementById('tab-content-rules'),
      morning: document.getElementById('tab-content-morning'),
      evening: document.getElementById('tab-content-evening'),
      history: document.getElementById('tab-content-history'),
      tech: document.getElementById('tab-content-tech'),
    };

    Object.entries(tabPanes).forEach(([tabKey, paneEl]) => {
      if (paneEl) {
        paneEl.classList.toggle('hidden', tabKey !== targetTab);
      }
    });

    if (targetTab === 'recipients') this.loadRecipients();
    else if (targetTab === 'rules') this.loadRules();
    else if (targetTab === 'morning') this.loadReportPreview('morning_briefing', this.previewMorningContainer);
    else if (targetTab === 'evening') this.loadReportPreview('evening_eod', this.previewEveningContainer);
    else if (targetTab === 'history') this.loadAuditHistory();
  }

  async loadRecipients() {
    if (!this.recipientsTableBody) return;
    this.recipientsTableBody.innerHTML = `<tr><td colspan="5" style="padding: 1.5rem; text-align: center; color: #64748b;">Chargement des destinataires...</td></tr>`;
    try {
      const res = await fetch('/api/notifications/recipients', {
        headers: this.getAuthHeaders(),
      });
      if (!res.ok) throw new Error('Impossible de charger les destinataires.');
      const data = await res.json();
      const recipients = data.recipients || [];
      if (recipients.length === 0) {
        this.recipientsTableBody.innerHTML = `<tr><td colspan="5" style="padding: 1.5rem; text-align: center; color: #64748b;">Aucun destinataire configuré. Cliquez sur « + Ajouter un Destinataire » pour recevoir les rapports.</td></tr>`;
        return;
      }
      this.recipientsTableBody.innerHTML = recipients.map((r) => {
        const morningBadge = r.preferences?.morning_briefing !== false
          ? `<span style="display:inline-block; padding: 2px 6px; border-radius: 4px; font-size: 11px; background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.3); margin-right: 4px;">☀️ Matin</span>`
          : '';
        const eveningBadge = r.preferences?.evening_eod !== false
          ? `<span style="display:inline-block; padding: 2px 6px; border-radius: 4px; font-size: 11px; background: rgba(129, 140, 248, 0.15); color: #818cf8; border: 1px solid rgba(129, 140, 248, 0.3);">📊 EOD</span>`
          : '';
        const statusBadge = r.is_active
          ? `<span style="display:inline-block; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight:600; background: rgba(16, 185, 129, 0.15); color: #10b981; border: 1px solid rgba(16, 185, 129, 0.3);">Actif</span>`
          : `<span style="display:inline-block; padding: 2px 8px; border-radius: 10px; font-size: 11px; font-weight:600; background: rgba(100, 116, 139, 0.15); color: #94a3b8; border: 1px solid rgba(100, 116, 139, 0.3);">Inactif</span>`;
        return `
          <tr style="border-bottom: 1px solid #334155;">
            <td style="padding: 0.75rem 1rem; color: #f1f5f9; font-weight: 500;">${this.escapeHtml(r.name || '—')}</td>
            <td style="padding: 0.75rem 1rem; color: #cbd5e1; font-family: monospace; font-size: 0.8rem;">${this.escapeHtml(r.email)}</td>
            <td style="padding: 0.75rem 1rem;">${morningBadge}${eveningBadge || '—'}</td>
            <td style="padding: 0.75rem 1rem; text-align: center;">${statusBadge}</td>
            <td style="padding: 0.75rem 1rem; text-align: right;">
              <button type="button" class="btn-icon btn-delete-recipient" data-id="${this.escapeHtml(r.recipient_id)}" title="Supprimer" style="background: none; border: none; color: #ef4444; cursor: pointer; padding: 4px 8px; border-radius: 4px; font-size: 0.85rem;">🗑️</button>
            </td>
          </tr>
        `;
      }).join('');

      this.recipientsTableBody.querySelectorAll('.btn-delete-recipient').forEach((btn) => {
        btn.addEventListener('click', () => {
          const id = btn.getAttribute('data-id');
          if (id) this.handleDeleteRecipient(id);
        });
      });
    } catch (err) {
      this.recipientsTableBody.innerHTML = `<tr><td colspan="5" style="padding: 1.5rem; text-align: center; color: #ef4444;">Erreur : ${this.escapeHtml(err.message)}</td></tr>`;
    }
  }

  async handleAddRecipient(e) {
    e.preventDefault();
    const name = this.recipientNameInput?.value?.trim() || '';
    const email = this.recipientEmailInput?.value?.trim() || '';
    const morning = !!this.prefMorningInput?.checked;
    const evening = !!this.prefEveningInput?.checked;

    if (!email || !email.includes('@')) {
      alert('Veuillez saisir une adresse email valide.');
      return;
    }

    try {
      const res = await fetch('/api/notifications/recipients', {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          name: name,
          email: email,
          preferences: { morning_briefing: morning, evening_eod: evening },
          is_active: true,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur lors de l\'enregistrement du destinataire.');
      }
      if (this.formAddRecipient) {
        this.formAddRecipient.reset();
        this.formAddRecipient.classList.add('hidden');
      }
      await this.loadRecipients();
    } catch (err) {
      alert(`Erreur : ${err.message}`);
    }
  }

  async handleDeleteRecipient(recipientId) {
    if (!confirm(`Confirmer la suppression du destinataire ${recipientId} ?`)) return;
    try {
      const res = await fetch(`/api/notifications/recipients/${encodeURIComponent(recipientId)}`, {
        method: 'DELETE',
        headers: this.getAuthHeaders(),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Erreur lors de la suppression.');
      }
      await this.loadRecipients();
    } catch (err) {
      alert(`Erreur suppression : ${err.message}`);
    }
  }

  async loadRules() {
    if (!this.rulesTableBody) return;
    this.rulesTableBody.innerHTML = `<tr><td colspan="8" style="padding: 1.5rem; text-align: center; color: #64748b;">Chargement des règles...</td></tr>`;
    try {
      const res = await fetch('/api/notifications/rules');
      if (!res.ok) throw new Error('Impossible de charger les règles.');
      const data = await res.json();
      const rules = data.rules || [];
      if (rules.length === 0) {
        this.rulesTableBody.innerHTML = `
          <tr><td colspan="8" style="padding: 1.5rem; text-align: center; color: #64748b;">
            Aucune règle configurée. Cliquez sur « ↻ Réinitialiser Catalogue » pour charger le catalogue d'alertes recommandé.
          </td></tr>`;
        return;
      }
      this.rulesTableBody.innerHTML = rules.map((rule) => {
        const sevColor = rule.severity === 'critical' ? '#ef4444' : rule.severity === 'warning' ? '#f59e0b' : '#38bdf8';
        const sevBadge = `<span style="display:inline-block; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight:700; text-transform:uppercase; background: ${sevColor}22; color: ${sevColor}; border: 1px solid ${sevColor}55;">${rule.severity}</span>`;

        const armedBadge = rule.is_armed !== false
          ? `<span style="display:inline-block; padding: 2px 6px; border-radius: 10px; font-size: 10px; font-weight:600; background: rgba(16, 185, 129, 0.15); color: #10b981; border: 1px solid rgba(16, 185, 129, 0.3);">ARMÉE</span>`
          : `<span style="display:inline-block; padding: 2px 6px; border-radius: 10px; font-size: 10px; font-weight:600; background: rgba(245, 158, 11, 0.15); color: #f59e0b; border: 1px solid rgba(245, 158, 11, 0.3);">DÉSARMÉE</span>`;

        const activeSwitch = `
          <button type="button" class="btn-toggle-rule" data-id="${this.escapeHtml(rule.rule_id)}" style="background: ${rule.is_active ? 'rgba(16, 185, 129, 0.2)' : 'rgba(100, 116, 139, 0.2)'}; border: 1px solid ${rule.is_active ? '#10b981' : '#64748b'}; color: ${rule.is_active ? '#10b981' : '#94a3b8'}; padding: 2px 8px; border-radius: 6px; font-size: 11px; cursor: pointer;">
            ${rule.is_active ? 'Active' : 'Inactive'}
          </button>
        `;

        const rearmDisplay = rule.rearm_threshold != null ? `${rule.rearm_threshold}` : '—';

        return `
          <tr style="border-bottom: 1px solid #334155;">
            <td style="padding: 0.65rem 0.85rem; color: #f1f5f9; font-weight: 500;">
              <div>${this.escapeHtml(rule.name)}</div>
              <div style="font-size: 10.5px; color: #64748b; font-family: monospace;">${this.escapeHtml(rule.rule_id)}</div>
            </td>
            <td style="padding: 0.65rem 0.85rem; color: #94a3b8; font-family: monospace; font-size: 11px;">
              <code>${this.escapeHtml(rule.indicator)}</code>
            </td>
            <td style="padding: 0.65rem 0.85rem; color: #e2e8f0; font-family: monospace; font-size: 11.5px;">
              ${this.escapeHtml(rule.operator)} <strong>${rule.threshold}</strong>
            </td>
            <td style="padding: 0.65rem 0.85rem; color: #94a3b8; font-family: monospace; font-size: 11.5px;">
              ${rearmDisplay}
            </td>
            <td style="padding: 0.65rem 0.85rem; text-align: center;">${sevBadge}</td>
            <td style="padding: 0.65rem 0.85rem; text-align: center;">${armedBadge}</td>
            <td style="padding: 0.65rem 0.85rem; text-align: center;">${activeSwitch}</td>
            <td style="padding: 0.65rem 0.85rem; text-align: right;">
              <button type="button" class="btn-icon btn-delete-rule" data-id="${this.escapeHtml(rule.rule_id)}" title="Supprimer la règle" style="background: none; border: none; color: #ef4444; cursor: pointer; padding: 4px 8px; border-radius: 4px; font-size: 0.85rem;">🗑️</button>
            </td>
          </tr>
        `;
      }).join('');

      this.rulesTableBody.querySelectorAll('.btn-toggle-rule').forEach((btn) => {
        btn.addEventListener('click', () => {
          const id = btn.getAttribute('data-id');
          const rule = rules.find((r) => r.rule_id === id);
          if (rule) this.handleToggleRule(rule);
        });
      });

      this.rulesTableBody.querySelectorAll('.btn-delete-rule').forEach((btn) => {
        btn.addEventListener('click', () => {
          const id = btn.getAttribute('data-id');
          if (id) this.handleDeleteRule(id);
        });
      });
    } catch (err) {
      this.rulesTableBody.innerHTML = `<tr><td colspan="8" style="padding: 1.5rem; text-align: center; color: #ef4444;">Erreur : ${this.escapeHtml(err.message)}</td></tr>`;
    }
  }

  async handleToggleRule(rule) {
    try {
      const updated = {
        rule_id: rule.rule_id,
        name: rule.name,
        indicator: rule.indicator,
        operator: rule.operator,
        threshold: rule.threshold,
        rearm_threshold: rule.rearm_threshold,
        cooldown_hours: rule.cooldown_hours,
        max_staleness_hours: rule.max_staleness_hours,
        channel: rule.channel,
        severity: rule.severity,
        is_active: !rule.is_active,
        is_armed: rule.is_armed,
      };
      const res = await fetch('/api/notifications/rules', {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify(updated),
      });
      if (!res.ok) throw new Error('Impossible de modifier le statut de la règle.');
      await this.loadRules();
    } catch (err) {
      alert(`Erreur : ${err.message}`);
    }
  }

  async handleDeleteRule(ruleId) {
    if (!confirm(`Supprimer définitivement la règle de surveillance ${ruleId} ?`)) return;
    try {
      const res = await fetch(`/api/notifications/rules/${encodeURIComponent(ruleId)}`, {
        method: 'DELETE',
        headers: this.getAuthHeaders(),
      });
      if (!res.ok) throw new Error('Erreur lors de la suppression de la règle.');
      await this.loadRules();
    } catch (err) {
      alert(`Erreur suppression : ${err.message}`);
    }
  }

  async handleSeedDefaultRules() {
    if (!confirm('Réinitialiser le catalogue avec les règles de surveillance institutionnelles (VIX > 25, Fear & Greed < 25, inversion 10Y-2Y, etc.) ?')) return;
    try {
      const res = await fetch('/api/notifications/rules/seed-defaults', {
        method: 'POST',
        headers: this.getAuthHeaders(),
      });
      if (!res.ok) throw new Error('Erreur réinitialisation catalogue.');
      const data = await res.json();
      alert(`Catalogue réinitialisé avec succès (${data.count} règles initialisées).`);
      await this.loadRules();
    } catch (err) {
      alert(`Erreur : ${err.message}`);
    }
  }

  async handleEvaluateRulesNow() {
    if (!this.btnEvaluateRulesNow) return;
    const origHtml = this.btnEvaluateRulesNow.innerHTML;
    this.btnEvaluateRulesNow.disabled = true;
    this.btnEvaluateRulesNow.innerHTML = `<span class="spinner" style="display:inline-block; width:13px; height:13px; margin-right:4px;"></span> Évaluation...`;
    try {
      const res = await fetch('/api/notifications/evaluate', {
        method: 'POST',
        headers: this.getAuthHeaders(),
      });
      if (!res.ok) throw new Error('Erreur lors de l\'évaluation des règles.');
      const data = await res.json();
      alert(`✅ Évaluation terminée : ${data.events_count} alerte(s) détectée(s).`);
      await this.loadRules();
    } catch (err) {
      alert(`Erreur évaluation : ${err.message}`);
    } finally {
      this.btnEvaluateRulesNow.disabled = false;
      this.btnEvaluateRulesNow.innerHTML = origHtml;
    }
  }

  async handleSendTestNotification() {
    const targetEmail = this.testEmailTargetInput?.value?.trim() || '';
    const reportType = this.testEmailTypeSelect?.value || 'morning_briefing';
    if (!targetEmail || !targetEmail.includes('@')) {
      alert('Veuillez saisir une adresse email de destination valide.');
      return;
    }
    if (!this.btnSendTestEmail) return;
    const origHtml = this.btnSendTestEmail.innerHTML;
    this.btnSendTestEmail.disabled = true;
    this.btnSendTestEmail.innerHTML = `<span class="spinner" style="display:inline-block; width:13px; height:13px; margin-right:4px;"></span> Envoi...`;
    if (this.testEmailFeedback) {
      this.testEmailFeedback.classList.add('hidden');
      this.testEmailFeedback.innerHTML = '';
    }

    try {
      const res = await fetch('/api/notifications/test', {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          target_email: targetEmail,
          report_type: reportType,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Erreur lors de l\'envoi du test.');

      if (this.testEmailFeedback) {
        this.testEmailFeedback.classList.remove('hidden');
        const providerName = data.delivery?.provider || 'Console Mock';
        this.testEmailFeedback.style.color = '#10b981';
        this.testEmailFeedback.innerHTML = `✅ Email de test envoyé avec succès via <strong>${this.escapeHtml(providerName)}</strong> à <code>${this.escapeHtml(targetEmail)}</code>.`;
      }
    } catch (err) {
      if (this.testEmailFeedback) {
        this.testEmailFeedback.classList.remove('hidden');
        this.testEmailFeedback.style.color = '#ef4444';
        this.testEmailFeedback.innerHTML = `❌ Échec envoi : ${this.escapeHtml(err.message)}`;
      }
    } finally {
      this.btnSendTestEmail.disabled = false;
      this.btnSendTestEmail.innerHTML = origHtml;
    }
  }

  async loadReportPreview(reportType, container) {
    if (!container) return;
    container.innerHTML = `
      <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:3.5rem 1rem; color:#94a3b8;">
        <div class="spinner" style="display:inline-block; width:22px; height:22px; margin-bottom:12px; border-color: #38bdf8 transparent #38bdf8 transparent;"></div>
        <div style="font-size:0.85rem;">Génération du rapport en cours...</div>
      </div>
    `;
    try {
      const res = await fetch(`/api/notifications/preview?report_type=${encodeURIComponent(reportType)}`);
      if (!res.ok) throw new Error('Impossible de générer la prévisualisation.');
      const data = await res.json();

      container.innerHTML = `
        <div style="background: #1e293b; padding: 0.75rem 1rem; border-bottom: 1px solid #334155; display:flex; justify-content:space-between; align-items:center; border-radius: 6px 6px 0 0;">
          <div>
            <span style="font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.05em; color: #38bdf8; font-weight: 700; display: block;">OBJET DE L'EMAIL</span>
            <span style="font-size: 0.88rem; font-weight: 600; color: #f8fafc;">${this.escapeHtml(data.subject)}</span>
          </div>
          <span style="font-size: 0.75rem; color: #94a3b8; background: #0f172a; padding: 3px 8px; border-radius: 4px; border: 1px solid #334155;">HTML Responsive</span>
        </div>
      `;

      const iframe = document.createElement('iframe');
      iframe.style.width = '100%';
      iframe.style.height = '540px';
      iframe.style.border = 'none';
      iframe.style.borderRadius = '0 0 6px 6px';
      iframe.style.background = '#0b0f19';
      iframe.srcdoc = data.html;
      container.appendChild(iframe);
    } catch (err) {
      container.innerHTML = `
        <div style="padding: 2.5rem; text-align: center; color: #ef4444; font-size: 0.85rem;">
          ❌ Échec de génération : ${this.escapeHtml(err.message)}
        </div>
      `;
    }
  }

  async loadAuditHistory() {
    // Events Table
    if (this.eventsTableBody) {
      try {
        const res = await fetch('/api/notifications/events');
        if (res.ok) {
          const data = await res.json();
          const events = data.events || [];
          if (events.length === 0) {
            this.eventsTableBody.innerHTML = `<tr><td colspan="7" style="padding: 1rem; text-align: center; color: #64748b;">Aucun franchissement de seuil récent.</td></tr>`;
          } else {
            this.eventsTableBody.innerHTML = events.map((ev) => {
              const sevColor = ev.severity === 'critical' ? '#ef4444' : ev.severity === 'warning' ? '#f59e0b' : '#38bdf8';
              return `
                <tr style="border-bottom: 1px solid #334155;">
                  <td style="padding: 0.5rem 0.75rem; color: #94a3b8; font-family: monospace; font-size: 11px;">${this.escapeHtml(ev.triggered_at?.slice(0, 19).replace('T', ' ') || '—')}</td>
                  <td style="padding: 0.5rem 0.75rem; color: #f1f5f9; font-weight: 500;">${this.escapeHtml(ev.rule_id)}</td>
                  <td style="padding: 0.5rem 0.75rem; color: #94a3b8; font-family: monospace; font-size: 11px;"><code>${this.escapeHtml(ev.indicator)}</code></td>
                  <td style="padding: 0.5rem 0.75rem; color: #f8fafc; font-weight: 600; font-family: monospace;">${ev.observed_value}</td>
                  <td style="padding: 0.5rem 0.75rem; color: #94a3b8; font-family: monospace;">${ev.threshold}</td>
                  <td style="padding: 0.5rem 0.75rem;"><span style="color: ${sevColor}; font-weight: 700; font-size: 10px; text-transform: uppercase;">${ev.severity}</span></td>
                  <td style="padding: 0.5rem 0.75rem; color: #cbd5e1; font-size: 11.5px;">${this.escapeHtml(ev.message)}</td>
                </tr>
              `;
            }).join('');
          }
        }
      } catch (e) {
        console.error(e);
      }
    }

    // Deliveries Table
    if (this.deliveriesTableBody) {
      try {
        const res = await fetch('/api/notifications/deliveries', {
          headers: this.getAuthHeaders(),
        });
        if (res.ok) {
          const data = await res.json();
          const dels = data.deliveries || [];
          if (dels.length === 0) {
            this.deliveriesTableBody.innerHTML = `<tr><td colspan="5" style="padding: 1rem; text-align: center; color: #64748b;">Aucune livraison enregistrée.</td></tr>`;
          } else {
            this.deliveriesTableBody.innerHTML = dels.map((d) => {
              const statusColor = d.status === 'sent' ? '#10b981' : d.status === 'failed' ? '#ef4444' : '#f59e0b';
              const dateStr = d.sent_at || d.created_at || '—';
              return `
                <tr style="border-bottom: 1px solid #334155;">
                  <td style="padding: 0.5rem 0.75rem; color: #94a3b8; font-family: monospace; font-size: 11px;">${this.escapeHtml(dateStr.slice(0, 19).replace('T', ' '))}</td>
                  <td style="padding: 0.5rem 0.75rem; color: #f1f5f9; font-weight: 500;">${this.escapeHtml(d.report_type)}</td>
                  <td style="padding: 0.5rem 0.75rem; color: #cbd5e1; font-size: 11px; font-family: monospace;">${this.escapeHtml((d.recipients || []).join(', '))}</td>
                  <td style="padding: 0.5rem 0.75rem; color: #64748b; font-size: 10.5px; font-family: monospace;">${this.escapeHtml(d.idempotency_key)}</td>
                  <td style="padding: 0.5rem 0.75rem; text-align: center;"><span style="color: ${statusColor}; font-weight: 700; font-size: 10px; text-transform: uppercase;">${d.status}</span></td>
                </tr>
              `;
            }).join('');
          }
        }
      } catch (e) {
        console.error(e);
      }
    }
  }
}

// Instantiate on DOM load
document.addEventListener('DOMContentLoaded', () => {
  window.portfolioStudioApp = new PortfolioStudioApp();
});
