"""Descriptive, non-actionable ranges for the market monitor."""

from __future__ import annotations

from dataclasses import dataclass
from math import inf


@dataclass(frozen=True)
class MarketZone:
    """A documented range label; never an allocation instruction."""

    id: str
    label: str
    description: str
    tone: str

    def to_dict(self) -> dict[str, str]:
        return self.__dict__.copy()


# upper_bound|id|label|description|tone; each final range ends with ``inf``.
_RULES = {
    "vix": "15|complacency|Complaisance (<15)|Volatilité implicite basse.|calm;"
    "20|normal|Volatilité normale (15–20)|Plage implicite usuelle.|neutral;"
    "30|tension|Tension / nervosité (20–30)|Volatilité implicite élevée.|caution;"
    "inf|extreme_stress|Stress extrême (>30)|Volatilité implicite très élevée.|stress",
    "vix_percentile": "20|low|Bas (<20e)|Niveau bas dans son historique récent.|calm;"
    "80|typical|Usuel (20e–80e)|Plage historique centrale.|neutral;"
    "95|elevated|Élevé (80e–95e)|Niveau haut dans son historique récent.|caution;"
    "inf|extreme|Extrême (>95e)|Niveau exceptionnel dans son historique récent.|stress",
    "vix_to_sp500_rv20": "0.8|discount|Décote (<0,8x)|Implicite sous la réalisée S&P 500.|calm;"
    "1.2|aligned|Aligné (0,8–1,2x)|Implicite proche de la réalisée S&P 500.|neutral;"
    "1.5|premium|Prime élevée (1,2–1,5x)|Implicite au-dessus de la réalisée S&P 500.|caution;"
    "inf|high_premium|Prime forte (>1,5x)|Implicite très au-dessus de la réalisée S&P 500.|stress",
    "ratio": "0.9|below_one|Sous 1 (<0,9x)|Ratio inférieur à un.|calm;"
    "1.1|near_one|Proche de 1 (0,9–1,1x)|Ratio proche de l'équilibre.|neutral;"
    "inf|above_one|Au-dessus de 1 (>1,1x)|Ratio supérieur à un.|caution",
    "rsi_14d": "30|oversold|Survente (<30)|RSI Wilder en zone basse.|caution;"
    "70|balanced|Zone centrale (30–70)|RSI Wilder hors extrêmes conventionnels.|neutral;"
    "inf|overbought|Surachat (>70)|RSI Wilder en zone haute.|caution",
    "distance_sma_200d": "-0.1|far_below|Éloigné sous SMA200 (<−10 %)|Niveau sous sa tendance longue.|stress;"
    "0|below|Sous SMA200|Niveau sous sa tendance longue.|caution;"
    "0.1|above|Au-dessus de SMA200|Niveau au-dessus de sa tendance longue.|neutral;"
    "inf|far_above|Éloigné au-dessus SMA200 (>10 %)|Niveau au-dessus de sa tendance longue.|caution",
    "sma_200_slope": "-0.01|falling|Tendance baissière|La SMA200 diminue sur l'horizon.|caution;"
    "0.01|flat|Tendance stable|La SMA200 évolue peu sur l'horizon.|neutral;"
    "inf|rising|Tendance haussière|La SMA200 augmente sur l'horizon.|neutral",
    "momentum_12_1m": "0|negative|Momentum négatif|Le rendement 12–1 mois est inférieur à zéro.|caution;"
    "inf|positive|Momentum positif|Le rendement 12–1 mois est positif.|neutral",
    "drawdown": "-0.2|deep|Drawdown profond (<−20 %)|Écart important au plus haut.|stress;"
    "-0.1|material|Drawdown marqué (−20 % à −10 %)|Écart significatif au plus haut.|caution;"
    "-0.02|moderate|Drawdown modéré (−10 % à −2 %)|Écart modéré au plus haut.|neutral;"
    "inf|near_high|Proche du plus haut (≥−2 %)|Niveau proche du plus haut.|neutral",
    "adx_14d": "20|weak|Tendance faible (<20)|Force directionnelle limitée.|neutral;"
    "40|established|Tendance établie (20–40)|Force directionnelle mesurable.|neutral;"
    "inf|strong|Tendance forte (>40)|Force directionnelle élevée.|caution",
    "euro_curve_10y2y_level": "-0.25|inverted|Inversée (<−0,25 pt)|Le 10 ans est sous le 2 ans.|caution;"
    "0.25|flat|Plate (−0,25 à +0,25 pt)|Écart 10Y–2Y proche de zéro.|neutral;"
    "inf|positive|Pentue (>+0,25 pt)|Le 10 ans est au-dessus du 2 ans.|neutral",
}


def classify_market_zone(key: str, value: float | None) -> MarketZone | None:
    """Return the documented zone for a qualifying metric, if any."""
    if value is None:
        return None
    rule_key = _rule_key(key)
    if rule_key is None:
        return None
    for specification in _RULES[rule_key].split(";"):
        upper, zone_id, label, description, tone = specification.split("|")
        if value < (inf if upper == "inf" else float(upper)):
            return MarketZone(zone_id, label, description, tone)
    raise RuntimeError("A market-zone definition must end with infinity.")


def _rule_key(key: str) -> str | None:
    if key.startswith("vix_percentile_"):
        return "vix_percentile"
    if key in {"vix9d_to_vix", "vix_to_vix3m"}:
        return "ratio"
    if key.startswith("sma_200_slope_"):
        return "sma_200_slope"
    if key in {"drawdown_ath", "drawdown_252d", "distance_high_252d"}:
        return "drawdown"
    return key if key in _RULES else None
