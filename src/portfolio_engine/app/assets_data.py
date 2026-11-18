"""Static assets and preset portfolios database for Portfolio Engine.

Decoupled from heavy scientific analytics to support serverless cloud runtime.
"""

from __future__ import annotations

from portfolio_engine.app.schemas import AssetInfo, PresetPortfolio

ASSET_DATABASE: list[AssetInfo] = [
    AssetInfo(
        ticker="LQQ-FR", name="FactSet Nasdaq x2 LQQ (EUR)", asset_class="ETF à levier"
    ),
    AssetInfo(
        ticker="DBPG-DE",
        name="FactSet S&P 500 x2 DBPG (EUR)",
        asset_class="ETF à levier",
    ),
    AssetInfo(
        ticker="MS139003",
        name="FactSet World x2 (USD, indice non négociable : proxy)",
        asset_class="Indice de recherche",
    ),
    AssetInfo(
        ticker="CASH",
        name="Liquidités (devise du portefeuille)",
        asset_class="Liquidités",
    ),
    AssetInfo(
        ticker="SPY", name="SPDR S&P 500 ETF Trust", asset_class="Actions US Large Cap"
    ),
    AssetInfo(
        ticker="QQQ",
        name="Invesco QQQ Trust (Nasdaq 100)",
        asset_class="Actions US Tech",
    ),
    AssetInfo(
        ticker="IWM",
        name="iShares Russell 2000 ETF",
        asset_class="Actions US Small Cap",
    ),
    AssetInfo(
        ticker="VTI",
        name="Vanguard Total Stock Market ETF",
        asset_class="Actions US Large/Mid/Small",
    ),
    AssetInfo(
        ticker="VGK", name="Vanguard FTSE Europe ETF", asset_class="Actions Europe"
    ),
    AssetInfo(
        ticker="EEM",
        name="iShares MSCI Emerging Markets ETF",
        asset_class="Actions Marchés Émergents",
    ),
    AssetInfo(
        ticker="TLT",
        name="iShares 20+ Year Treasury Bond ETF",
        asset_class="Obligations US Long Terme",
    ),
    AssetInfo(
        ticker="IEF",
        name="iShares 7-10 Year Treasury Bond ETF",
        asset_class="Obligations US Moyen Terme",
    ),
    AssetInfo(
        ticker="SHY",
        name="iShares 1-3 Year Treasury Bond ETF",
        asset_class="Obligations US Court Terme",
    ),
    AssetInfo(
        ticker="AGG",
        name="iShares Core U.S. Aggregate Bond ETF",
        asset_class="Obligations US Globales",
    ),
    AssetInfo(
        ticker="BND",
        name="Vanguard Total Bond Market ETF",
        asset_class="Obligations Marché Total",
    ),
    AssetInfo(
        ticker="TIP",
        name="iShares TIPS Bond ETF",
        asset_class="Obligations US Inflation",
    ),
    AssetInfo(
        ticker="LQD",
        name="iShares iBoxx $ Investment Grade Corporate Bond ETF",
        asset_class="Obligations Crédit IG",
    ),
    AssetInfo(
        ticker="HYG",
        name="iShares iBoxx $ High Yield Corporate Bond ETF",
        asset_class="Obligations Haut Rendement",
    ),
    AssetInfo(
        ticker="GLD", name="SPDR Gold Shares", asset_class="Matières Premières (Or)"
    ),
    AssetInfo(
        ticker="DBC",
        name="Invesco DB Commodity Index Tracking Fund",
        asset_class="Matières Premières Diversifiées",
    ),
    AssetInfo(
        ticker="VNQ",
        name="Vanguard Real Estate ETF",
        asset_class="Immobilier US (REITs)",
    ),
    AssetInfo(ticker="AAPL", name="Apple Inc.", asset_class="Actions Individuelles US"),
    AssetInfo(
        ticker="MSFT",
        name="Microsoft Corporation",
        asset_class="Actions Individuelles US",
    ),
    AssetInfo(
        ticker="NVDA", name="NVIDIA Corporation", asset_class="Actions Individuelles US"
    ),
    AssetInfo(
        ticker="AMZN", name="Amazon.com Inc.", asset_class="Actions Individuelles US"
    ),
    AssetInfo(
        ticker="GOOGL", name="Alphabet Inc.", asset_class="Actions Individuelles US"
    ),
    AssetInfo(
        ticker="META",
        name="Meta Platforms Inc.",
        asset_class="Actions Individuelles US",
    ),
    AssetInfo(
        ticker="BRK-B",
        name="Berkshire Hathaway Inc.",
        asset_class="Actions Individuelles US",
    ),
    AssetInfo(ticker="BTC-USD", name="Bitcoin USD", asset_class="Crypto-actifs"),
    AssetInfo(ticker="ETH-USD", name="Ethereum USD", asset_class="Crypto-actifs"),
]

ASSET_NAMES: dict[str, str] = {item.ticker: item.name for item in ASSET_DATABASE}


def _get_asset_name(ticker: str) -> str:
    """Return friendly name for ticker or ticker symbol if uncatalogued."""
    return ASSET_NAMES.get(ticker.upper(), ticker.upper())


PRESET_PORTFOLIOS: list[PresetPortfolio] = [
    PresetPortfolio(
        id="all_weather",
        name="Ray Dalio All-Weather",
        description=(
            "Balanced risk parity across equities, long-term bonds, "
            "intermediate bonds, and commodities."
        ),
        tickers=["SPY", "TLT", "IEF", "GLD", "DBC"],
        default_strategy="equal_risk_contribution",
        tags=["Balanced", "Risk Parity", "Macro Resilient"],
    ),
    PresetPortfolio(
        id="classic_60_40",
        name="Classique 60/40 Portfolio",
        description=(
            "Traditional benchmark allocation: 60% US Equities and "
            "40% US Aggregate/Treasury Bonds."
        ),
        tickers=["SPY", "TLT"],
        default_strategy="equal_weight",
        custom_weights={"SPY": 0.60, "TLT": 0.40},
        tags=["Classic", "Core", "Benchmark"],
    ),
    PresetPortfolio(
        id="permanent_portfolio",
        name="Harry Browne Permanent Portfolio",
        description=(
            "Designed to preserve wealth across Prosperity, Deflation, "
            "Inflation, and Recession."
        ),
        tickers=["SPY", "TLT", "GLD", "SHY"],
        default_strategy="equal_weight",
        tags=["Defensive", "Multi-Cycle", "Wealth Preservation"],
    ),
    PresetPortfolio(
        id="core_growth_diversified",
        name="Global Growth & Real Assets",
        description=(
            "Diversified equity, tech, international, fixed income, and "
            "commodities allocation."
        ),
        tickers=["SPY", "QQQ", "EEM", "TLT", "GLD", "VNQ"],
        default_strategy="hierarchical_risk_parity",
        tags=["Growth", "HRP", "Multi-Asset"],
    ),
]

STRATEGY_LABELS: dict[str, str] = {
    "equal_risk_contribution": "Equal Risk Contribution (Risk Parity)",
    "hierarchical_risk_parity": "Hierarchical Risk Parity (HRP)",
    "maximum_sharpe": "Maximum Sharpe Ratio",
    "minimum_variance": "Minimum Variance",
    "minimum_cvar": "Minimum CVaR (95%)",
    "maximum_diversification": "Maximum Diversification",
    "mean_variance": "Mean-Variance (Markowitz)",
    "equal_weight": "Equal Weight (1/N)",
}
