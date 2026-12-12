"""Deterministic DAG daily valuation engine with retroactive J-1/J-2 catch-up."""

from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from portfolio_engine import data
from portfolio_engine.live.contracts import RefreshPortfolioResult, RefreshResponse
from portfolio_engine.live.store import LiveStore

# Signature: (series_id, target_currency) -> (Series indexed by datetime.date, display_label)
PriceLoader = Callable[[str, str], tuple[pd.Series, str]]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_date_series(raw: pd.Series) -> pd.Series:
    s = pd.to_numeric(raw, errors="coerce").dropna()
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    dates = [ts.date() for ts in idx]
    out = pd.Series(s.to_numpy(dtype=float), index=dates)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out[np.isfinite(out.to_numpy(dtype=float)) & (out > 0)]


def _convert_series_currency(
    prices: pd.Series,
    source_ccy: str | None,
    target_ccy: str,
    *,
    label: str,
    fx_loader: Callable[[str], pd.Series] | None = None,
) -> pd.Series:
    """Convert a date-indexed positive series into target_ccy via documented daily ECB FX."""
    target = target_ccy.upper()
    if not source_ccy or source_ccy.upper() == target or prices.empty:
        return prices
    fx_spec = data._fx_spec(source_ccy, target)
    if fx_spec is None:
        raise ValueError(
            f"No documented daily ECB FX rate from {source_ccy!r} to {target!r} for {label!r}"
        )
    fx_id, op, divisor = fx_spec
    loader = fx_loader or data.get
    fx_raw = _clean_date_series(loader(fx_id))
    if fx_raw.empty:
        raise ValueError(f"FX series {fx_id!r} has no valid observations")
    # Align FX by carry-forward on or before each price date (never look ahead).
    all_dates = sorted(set(prices.index) | set(fx_raw.index))
    fx_aligned = fx_raw.reindex(all_dates).ffill().reindex(prices.index)
    valid = fx_aligned.notna()
    prices = prices[valid]
    fx_aligned = fx_aligned[valid]
    if op == "div":
        return (prices / divisor) / fx_aligned
    return (prices / divisor) * fx_aligned


def fde_price_loader(series_id: str, target_currency: str) -> tuple[pd.Series, str]:
    """Load one FDE series converted into target_currency using documented daily ECB FX rates."""
    meta = data.metadata(series_id)
    label = str(meta.get("name") or series_id)
    if meta.get("kind") == "market":
        frame = data.get_prices(series_id)
        if "adjusted_close" in frame.columns and frame["adjusted_close"].notna().any():
            raw = frame["adjusted_close"]
        elif "close" in frame.columns and frame["close"].notna().any():
            raw = frame["close"]
        else:
            raw = frame.iloc[:, 0]
    else:
        raw = data.get(series_id)

    prices = _clean_date_series(raw)
    if prices.empty:
        raise ValueError(f"Series {series_id!r} has no valid positive observations")

    prices = _convert_series_currency(
        prices, meta.get("currency"), target_currency, label=series_id
    )
    return prices, label


def topological_order(graph: dict[str, set[str]]) -> list[str]:
    """Return portfolio IDs ordered so every child sleeve precedes its parents."""
    in_degree: dict[str, int] = {node: 0 for node in graph}
    parents_of: dict[str, list[str]] = {node: [] for node in graph}
    for parent, children in graph.items():
        for child in children:
            if child in graph:
                in_degree[parent] += 1
                parents_of[child].append(parent)

    queue = sorted(node for node, deg in in_degree.items() if deg == 0)
    ordered: list[str] = []
    while queue:
        node = queue.pop(0)
        ordered.append(node)
        for parent in sorted(parents_of[node]):
            in_degree[parent] -= 1
            if in_degree[parent] == 0:
                queue.append(parent)
                queue.sort()

    if len(ordered) != len(graph):
        raise ValueError("Cyclic sleeve dependency detected in live portfolio graph")
    return ordered


def _latest_on_or_before(
    series: pd.Series, target: date
) -> tuple[float, date] | None:
    """Return (value, observation_date) for the latest observation <= target."""
    if series.empty:
        return None
    idx = series.index
    # Index is sorted list of datetime.date
    pos = int(idx.searchsorted(target, side="right")) - 1
    if pos < 0:
        return None
    obs_date = idx[pos]
    return float(series.iloc[pos]), obs_date


def _business_dates(start: date, end: date, extra_dates: set[date]) -> list[date]:
    if end < start:
        return []
    bdays = {ts.date() for ts in pd.bdate_range(start=start, end=end)}
    bdays.add(start)
    for d in extra_dates:
        if start <= d <= end:
            bdays.add(d)
    return sorted(bdays)


def refresh_portfolios(
    store: LiveStore,
    *,
    portfolio_ids: list[str] | None = None,
    as_of: str | None = None,
    price_loader: PriceLoader = fde_price_loader,
    fx_loader: Callable[[str], pd.Series] | None = None,
    include_dependents: bool = True,
) -> RefreshResponse:
    """Value active portfolios in topological order, catching up any unvalued days."""
    as_of_date = date.fromisoformat(as_of) if as_of else None
    all_portfolios = {p["id"]: p for p in store.list_portfolios()}
    full_graph = store.dependency_graph()

    if portfolio_ids is not None:
        # Collect requested portfolios, optionally expanding upward to active parent
        # portfolios that hold them as sleeves, then downward to all child sleeves.
        seeds = [pid for pid in portfolio_ids if pid in all_portfolios]
        needed: set[str] = set()
        if include_dependents:
            reverse_graph: dict[str, set[str]] = {}
            for parent_id, children in full_graph.items():
                if all_portfolios.get(parent_id, {}).get("status") != "active":
                    continue
                for child_id in children:
                    reverse_graph.setdefault(child_id, set()).add(parent_id)
            up_stack = list(seeds)
            up_seen: set[str] = set()
            while up_stack:
                pid = up_stack.pop()
                if pid in up_seen:
                    continue
                up_seen.add(pid)
                up_stack.extend(reverse_graph.get(pid, ()))
            down_stack = list(up_seen)
        else:
            down_stack = list(seeds)

        while down_stack:
            pid = down_stack.pop()
            if pid in needed:
                continue
            needed.add(pid)
            down_stack.extend(full_graph.get(pid, ()))
        sub_graph = {pid: full_graph.get(pid, set()) & needed for pid in needed}
    else:
        active_ids = {pid for pid, p in all_portfolios.items() if p["status"] == "active"}
        sub_graph = {pid: full_graph.get(pid, set()) & active_ids for pid in active_ids}

    order = topological_order(sub_graph)
    price_cache: dict[tuple[str, str], tuple[pd.Series, str]] = {}
    sleeve_nav_cache: dict[tuple[str, str], tuple[pd.Series, dict[date, bool], str]] = {}
    dirty_from: dict[str, date] = {}
    results: list[RefreshPortfolioResult] = []

    def get_fund_series(series_id: str, currency: str) -> tuple[pd.Series, str]:
        key = (series_id, currency.upper())
        if key not in price_cache:
            price_cache[key] = price_loader(series_id, currency.upper())
        return price_cache[key]

    def get_sleeve_series(
        sleeve_id: str, target_currency: str
    ) -> tuple[pd.Series, dict[date, bool], str]:
        cache_key = (sleeve_id, target_currency.upper())
        if cache_key not in sleeve_nav_cache:
            sleeve_meta = all_portfolios[sleeve_id]
            vals = store.get_valuations(sleeve_id)
            if not vals:
                sleeve_nav_cache[cache_key] = (pd.Series(dtype=float), {}, sleeve_meta["name"])
            else:
                dates = [date.fromisoformat(v["val_date"]) for v in vals]
                navs = [float(v["nav_gross"]) for v in vals]
                prov = {date.fromisoformat(v["val_date"]): bool(v["is_provisional"]) for v in vals}
                series = pd.Series(navs, index=dates).sort_index()
                series = _convert_series_currency(
                    series,
                    sleeve_meta.get("currency"),
                    target_currency,
                    label=f"sleeve:{sleeve_id}",
                    fx_loader=fx_loader,
                )
                sleeve_nav_cache[cache_key] = (series, prov, sleeve_meta["name"])
        return sleeve_nav_cache[cache_key]

    for pid in order:
        portfolio = all_portfolios[pid]
        try:
            computed_rows, replace_from = _value_one_portfolio(
                store=store,
                portfolio=portfolio,
                as_of_date=as_of_date,
                forced_dirty_from=dirty_from.get(pid),
                get_fund_series=get_fund_series,
                get_sleeve_series=get_sleeve_series,
            )
            if computed_rows:
                store.save_valuations(pid, computed_rows, replace_from=replace_from)
                # Refresh sleeve cache and propagate dirty_from to parent portfolios.
                for key in [k for k in sleeve_nav_cache if k[0] == pid]:
                    sleeve_nav_cache.pop(key, None)
                changed_from = replace_from or computed_rows[0]["val_date"]
                r_date = date.fromisoformat(changed_from)
                for parent_id, children in sub_graph.items():
                    if pid in children:
                        prev = dirty_from.get(parent_id)
                        dirty_from[parent_id] = r_date if prev is None else min(prev, r_date)

            all_vals = store.get_valuations(pid)
            last = all_vals[-1] if all_vals else None
            results.append(
                RefreshPortfolioResult(
                    portfolio_id=pid,
                    name=portfolio["name"],
                    days_computed=len(computed_rows),
                    last_val_date=last["val_date"] if last else None,
                    nav_net=last["nav_net"] if last else None,
                    is_provisional=last["is_provisional"] if last else False,
                )
            )
        except Exception as exc:
            results.append(
                RefreshPortfolioResult(
                    portfolio_id=pid,
                    name=portfolio["name"],
                    days_computed=0,
                    error=str(exc),
                )
            )

    return RefreshResponse(
        refreshed_at=_utc_now(),
        as_of=as_of,
        results=results,
    )


def _value_one_portfolio(
    *,
    store: LiveStore,
    portfolio: dict[str, Any],
    as_of_date: date | None,
    forced_dirty_from: date | None,
    get_fund_series: Callable[[str, str], tuple[pd.Series, str]],
    get_sleeve_series: Callable[[str, str], tuple[pd.Series, dict[date, bool], str]],
) -> tuple[list[dict[str, Any]], str | None]:
    pid = portfolio["id"]
    currency = portfolio["currency"]
    inception = date.fromisoformat(portfolio["inception_date"])
    initial_nav = float(portfolio["initial_nav"])
    mgmt_fee_rate = float(portfolio["management_fee_bps"]) / 10_000.0
    tx_fee_rate = float(portfolio["transaction_fee_bps"]) / 10_000.0

    events = store.list_rebalances(pid, executed_only=True)
    if not events:
        return [], None

    events_by_date: dict[date, list[dict[str, Any]]] = {}
    all_holdings: dict[tuple[str, str], dict[str, Any]] = {}
    for ev in events:
        td = date.fromisoformat(ev["trade_date"])
        events_by_date[td] = ev["holdings"]
        for h in ev["holdings"]:
            all_holdings[(h["kind"], h["id"])] = h

    # Load all referenced price / sleeve NAV series and find latest available date.
    series_map: dict[tuple[str, str], tuple[pd.Series, dict[date, bool], str]] = {}
    max_available: date | None = None
    for kind, hid in all_holdings:
        if kind == "fund":
            ser, label = get_fund_series(hid, currency)
            series_map[(kind, hid)] = (ser, {}, label)
        else:
            ser, prov_map, label = get_sleeve_series(hid, currency)
            if ser.empty:
                raise ValueError(f"Child sleeve {hid!r} has no valuations yet")
            series_map[(kind, hid)] = (ser, prov_map, label)
        last_dt = ser.index[-1]
        if max_available is None or last_dt > max_available:
            max_available = last_dt

    if max_available is None:
        return [], None

    end_date = min(max_available, as_of_date) if as_of_date is not None else max_available
    if end_date < inception:
        return [], None

    existing = store.get_valuations(pid)
    # Find where to resume: first provisional row, or forced_dirty_from, or after last row.
    resume_from_idx = len(existing)
    for idx, row in enumerate(existing):
        row_date = date.fromisoformat(row["val_date"])
        if row["is_provisional"] or (forced_dirty_from is not None and row_date >= forced_dirty_from):
            resume_from_idx = idx
            break

    # Also ensure we recompute if any executed rebalance happened on or before last existing date
    # after existing rows were saved (store already deletes >= trade_date, this is defensive).
    if resume_from_idx == 0:
        prev_row = None
        start_date = inception
        replace_from = inception.isoformat()
    else:
        prev_row = existing[resume_from_idx - 1]
        prev_date = date.fromisoformat(prev_row["val_date"])
        if prev_date >= end_date:
            return [], None
        start_date = date.fromordinal(prev_date.toordinal() + 1)
        replace_from = start_date.isoformat()

    schedule = _business_dates(start_date, end_date, set(events_by_date.keys()))
    if not schedule:
        return [], None

    # Restore running state from prev_row (if any) or initialize before inception.
    shares: dict[tuple[str, str], float] = {}
    cash: float = initial_nav
    fee_factor: float = 1.0
    prev_val_date: date | None = None

    if prev_row is not None:
        prev_val_date = date.fromisoformat(prev_row["val_date"])
        prev_gross = float(prev_row["nav_gross"])
        prev_net = float(prev_row["nav_net"])
        fee_factor = (prev_net / prev_gross) if prev_gross > 0 else 1.0
        cash = prev_gross * float(prev_row["cash_weight"])
        for pos in prev_row["positions"]:
            shares[(pos["kind"], pos["id"])] = float(pos["shares"])

    computed: list[dict[str, Any]] = []
    for day in schedule:
        # 1. Determine current prices for all currently held lines + any incoming rebalance lines.
        active_keys = set(shares.keys())
        rebalance_targets = events_by_date.get(day)
        if rebalance_targets is not None:
            for h in rebalance_targets:
                active_keys.add((h["kind"], h["id"]))

        day_prices: dict[tuple[str, str], tuple[float, date, bool, str]] = {}
        for key in active_keys:
            ser, prov_map, label = series_map[key]
            found = _latest_on_or_before(ser, day)
            if found is None:
                raise ValueError(
                    f"No price available for {key[0]}:{key[1]} on or before {day.isoformat()}"
                )
            px, px_date = found
            child_prov = bool(prov_map.get(px_date, False))
            day_prices[key] = (px, px_date, child_prov, label)

        # 2. Mark-to-market pre-trade gross value.
        if prev_val_date is None and day == inception:
            pre_trade_gross = initial_nav
            before_weights: dict[tuple[str, str] | str, float] = {"__cash__": 1.0}
        else:
            holdings_val = sum(
                qty * day_prices[key][0] for key, qty in shares.items() if qty > 0.0
            )
            pre_trade_gross = cash + holdings_val
            before_weights = {
                key: (qty * day_prices[key][0]) / pre_trade_gross
                for key, qty in shares.items()
                if qty > 0.0 and pre_trade_gross > 0.0
            }
            before_weights["__cash__"] = (cash / pre_trade_gross) if pre_trade_gross > 0.0 else 1.0

        # 3. Execute rebalance if scheduled on this day.
        if rebalance_targets is not None:
            target_map: dict[tuple[str, str] | str, float] = {
                (h["kind"], h["id"]): float(h["weight"]) for h in rebalance_targets
            }
            invested_w = sum(target_map.values())
            target_map["__cash__"] = max(0.0, 1.0 - invested_w)

            if prev_val_date is None and day == inception:
                turnover = invested_w
            else:
                all_w_keys = set(before_weights.keys()) | set(target_map.keys())
                turnover = 0.5 * sum(
                    abs(target_map.get(k, 0.0) - before_weights.get(k, 0.0)) for k in all_w_keys
                )

            tx_fee = pre_trade_gross * turnover * tx_fee_rate
            post_trade_gross = max(1e-9, pre_trade_gross - tx_fee)

            shares = {}
            for h in rebalance_targets:
                key = (h["kind"], h["id"])
                w = float(h["weight"])
                px = day_prices[key][0]
                shares[key] = (post_trade_gross * w) / px
            cash = post_trade_gross * target_map["__cash__"]
            nav_gross = post_trade_gross
        else:
            nav_gross = pre_trade_gross

        # 4. Accrue daily prorated management fee on nav_net.
        if prev_val_date is not None and mgmt_fee_rate > 0.0:
            dt_days = max(0, (day - prev_val_date).days)
            fee_factor *= max(0.0, 1.0 - mgmt_fee_rate * (dt_days / 365.25))
        nav_net = nav_gross * fee_factor

        # 5. Build position snapshots & provisional/staleness flags.
        positions_out: list[dict[str, Any]] = []
        is_provisional = False
        max_staleness = 0
        for key, qty in sorted(shares.items()):
            if qty <= 0.0:
                continue
            px, px_date, child_prov, label = day_prices[key]
            val = qty * px
            staleness = max(0, (day - px_date).days)
            if staleness > 0 or child_prov:
                is_provisional = True
            if staleness > max_staleness:
                max_staleness = staleness
            positions_out.append(
                {
                    "id": key[1],
                    "kind": key[0],
                    "label": label,
                    "shares": qty,
                    "price": px,
                    "price_date": px_date.isoformat(),
                    "staleness_days": staleness,
                    "fx_rate": 1.0,
                    "value": val,
                    "weight": val / nav_gross if nav_gross > 0 else 0.0,
                }
            )

        cash_weight = cash / nav_gross if nav_gross > 0 else 0.0
        computed.append(
            {
                "val_date": day.isoformat(),
                "nav_gross": nav_gross,
                "nav_net": nav_net,
                "cash_weight": cash_weight,
                "is_provisional": is_provisional,
                "max_staleness_days": max_staleness,
                "positions": positions_out,
            }
        )
        prev_val_date = day

    return computed, replace_from
