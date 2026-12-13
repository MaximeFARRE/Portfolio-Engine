"""Reproduce the two ten-sector development panels and the input qualification tables."""

from pathlib import Path
import json
import sys

import pandas as pd

from portfolio_engine import data
from portfolio_engine.terminal.indicators import resolve_indicator
from portfolio_engine.terminal.views.sectors import (
    _SECTOR_KEYS,
    _UNIVERSES,
    _sector_sid,
)

START = "2000-12-29"
END = "2026-12-11"
PILOT = {
    "2001-12-28": "FRED_PIT_INDPRO_BASE_1992",
    "2008-09-29": "FRED_PIT_INDPRO_BASE_2002",
    "2022-09-29": "FRED_PIT_INDPRO",
    "2026-11-27": "FRED_PIT_INDPRO_BASE_2022",
}


def panel(region):
    """Last column is the full regional benchmark, never a portfolio constituent."""
    _, currency, parent = _UNIVERSES[region]
    assets = [_sector_sid(region, k) for k, _ in _SECTOR_KEYS if k != "REAL_ESTATE"]
    if len(set(assets)) != 10 or parent not in {
        "MSCI_USA_NET_USD",
        "MSCI_EUROPE_NET_EUR",
    }:
        raise ValueError("Unexpected sector universe")
    inputs = data.load_market_inputs(
        assets,
        START,
        END,
        currency,
        benchmark=parent,
        allow_index_proxy=True,
        calendar_policy="intersection",
    )
    for sid, meta in inputs.series.items():
        if (
            meta["provider"] != "msci"
            or meta["currency"] != currency
            or meta["adjustment"] != "net total return"
            or not meta["provider_code"].endswith("/NETR/" + currency)
        ):
            raise ValueError(f"Unexpected series definition for {sid}")
    return inputs


def schedule(index, reference):
    """Require an observed next session in another month, including for the last order."""
    index = index.intersection(reference).sort_values()
    months = index.to_period("M").unique()
    if len(months) < 2 or not months.equals(
        pd.period_range(months[0], months[-1], freq="M")
    ):
        raise ValueError("Incomplete monthly coverage")
    rows = []
    for before, day, after in zip(index, index[1:], index[2:]):
        if day >= pd.Timestamp("2001-12-28") and day.month != after.month:
            rows.append((before.date(), day.date(), after.date(), day.month % 3 == 0))
    return pd.DataFrame(rows, columns=["cutoff", "decision", "execution", "quarterly"])


def audit(out):
    out.mkdir()
    panels = {}
    inventory = []
    for region in ("US", "EU"):
        p = panel(region)
        levels = p.levels
        panels[region] = p.provenance(START, END)["coverage"]
        panels[region]["hash"] = p.provenance(START, END)["input_hash_sha256"]
        proxy = "SP500_TOTAL_RETURN" if region == "US" else "STOXX_EUROPE600_NET_EUR"
        reference = data.get(proxy, start=START, end=END).dropna().index
        tradable = levels.index.intersection(reference)
        parent_change = levels.iloc[:, -1].diff()
        dates = schedule(levels.index, reference)
        if not set(PILOT).issubset(set(dates.cutoff.astype(str))):
            raise ValueError("Pilot cutoffs differ from regional calendar")
        panels[region].update(
            {
                "calendar_proxy": proxy,
                "proxy_sessions": len(tradable),
                "excluded_unchanged_parent": int(
                    parent_change.loc[levels.index.difference(reference)].eq(0).sum()
                ),
                "retained_unchanged_parent": int(
                    parent_change.loc[tradable].eq(0).sum()
                ),
                "execution_dates_changed": int(
                    (
                        schedule(levels.index, levels.index).execution
                        != dates.execution
                    ).sum()
                ),
            }
        )
        dates.to_csv(out / f"{region}_dates.csv", index=False)
        for sid, meta in p.series.items():
            ret = levels[sid].pct_change(fill_method=None).abs()
            inventory.append(
                {
                    "series_id": sid,
                    "code": meta["provider_code"],
                    "publication_time": meta["metadata"].get("publication_time"),
                    "missing_dates": "|".join(p.calendar_exclusions[sid]),
                    "max_abs_change_pct": round(ret.max() * 100, 4),
                    "date_max": ret.idxmax().date(),
                    **meta["data_quality"],
                }
            )
    (out / "panels.json").write_text(json.dumps(panels, indent=2) + "\n")
    pd.DataFrame(inventory).to_csv(out / "series.csv", index=False)
    indicators = []
    for key in (
        "vix",
        "brent_usd",
        "us_10y",
        "bund_10y",
        "ratio_copper_gold_daily",
        "spread_btp_bund_10y",
        "ea_sahm",
        "custom_sahm_us",
        "FRED_PUBLIC_INDPRO",
        "FRED_PUBLIC_CPIAUCSL",
        "FRED_PUBLIC_BAA10Y",
    ):
        if key.startswith("FRED_"):
            sources, freq, values = (
                (key,),
                data.metadata(key)["frequency"],
                data.get(key),
            )
        else:
            resolved = resolve_indicator(key)
            sources, freq, values = (
                resolved.source_series,
                resolved.frequency,
                resolved.values,
            )
        seen = values.loc[START:END].dropna()
        indicators.append(
            [
                key,
                "|".join(sources),
                freq,
                seen.index.min().date(),
                seen.index.max().date(),
                len(seen),
            ]
        )
    pd.DataFrame(
        indicators, columns=["input", "sources", "frequency", "first", "last", "n"]
    ).to_csv(out / "macro.csv", index=False)
    rows = []
    for cutoff, industrial in PILOT.items():
        for sid in (industrial, "FRED_PIT_UNRATE", "FRED_PIT_CPIAUCSL"):
            s = data.get(sid, as_of=cutoff).dropna()
            if s.empty or s.index.max() > pd.Timestamp(cutoff):
                raise ValueError(f"Invalid snapshot {sid} at {cutoff}")
            rows.append(
                [cutoff, sid, data.metadata(sid)["unit"], len(s), s.index.max().date()]
            )
    pd.DataFrame(
        rows, columns=["as_of", "series", "unit", "non_null", "latest_period"]
    ).to_csv(out / "vintages.csv", index=False)


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
