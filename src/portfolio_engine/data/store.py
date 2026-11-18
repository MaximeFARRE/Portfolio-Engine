"""DuckDB-backed persistent storage for financial market data and macro series."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from threading import Lock, local
from typing import TYPE_CHECKING, Any, cast

import duckdb
import pandas as pd

from portfolio_engine.data.types import (
    CorporateAction,
    InstrumentRecord,
    MacroPoint,
    MarketBar,
)

if TYPE_CHECKING:
    from portfolio_engine.data.providers import BaseDataProvider


class MacroProviderConflict(ValueError):
    """A macro observation key is already owned by another provider."""


class DataStore:
    """Unified DuckDB-backed analytical store for market data."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        """Initialize connection to DuckDB database.

        Args:
            db_path: Path to database file, or None / ':memory:' for in-memory.
        """
        self._connection_local = local()
        self._connections_lock = Lock()
        self._connections: list[duckdb.DuckDBPyConnection] = []
        self._closed = False

        if db_path is None or str(db_path) == ":memory:":
            root_connection = duckdb.connect(":memory:")
            self._db_path: Path | None = None
        else:
            path = Path(db_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                root_connection = duckdb.connect(str(path))
            except duckdb.IOException as exc:
                if "Could not set lock on file" in str(
                    exc
                ) or "Conflicting lock" in str(exc):
                    raise RuntimeError(
                        f"DuckDB database lock conflict on '{path}'.\n"
                        "Another process is currently holding an exclusive lock "
                        "on this database file.\n"
                        "To resolve this:\n"
                        "1. Stop the conflicting process, or\n"
                        "2. Set PORTFOLIO_ENGINE_DB=':memory:' or specify another path."
                    ) from exc
                raise
            self._db_path = path

        self._root_connection = root_connection
        self._connections.append(root_connection)
        self._connection_local.connection = root_connection
        self._init_schema()

    @property
    def _conn(self) -> duckdb.DuckDBPyConnection:
        """Return an isolated DuckDB connection for the current thread."""
        connection = getattr(self._connection_local, "connection", None)
        if connection is not None:
            return cast("duckdb.DuckDBPyConnection", connection)

        with self._connections_lock:
            if self._closed:
                raise RuntimeError("DataStore connection is closed")
            connection = self._root_connection.cursor()
            self._connections.append(connection)
            self._connection_local.connection = connection
        return connection

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS instruments (
                symbol VARCHAR PRIMARY KEY,
                name VARCHAR,
                asset_class VARCHAR,
                currency VARCHAR,
                exchange VARCHAR,
                isin VARCHAR
            );
            ALTER TABLE instruments ADD COLUMN IF NOT EXISTS isin VARCHAR;
            CREATE TABLE IF NOT EXISTS market_bars (
                symbol VARCHAR,
                timestamp TIMESTAMPTZ,
                open DOUBLE,
                high DOUBLE,
                low DOUBLE,
                close DOUBLE,
                volume DOUBLE,
                provider VARCHAR,
                PRIMARY KEY (symbol, timestamp)
            );
            CREATE TABLE IF NOT EXISTS corporate_actions (
                symbol VARCHAR,
                timestamp TIMESTAMPTZ,
                action_type VARCHAR,
                value DOUBLE,
                provider VARCHAR,
                PRIMARY KEY (symbol, timestamp, action_type)
            );
            CREATE TABLE IF NOT EXISTS corporate_actions_sync (
                symbol VARCHAR PRIMARY KEY,
                history_start DATE NOT NULL,
                last_synced_date DATE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS macro_series (
                series_id VARCHAR,
                observation_date DATE,
                publication_date TIMESTAMPTZ,
                value DOUBLE,
                provider VARCHAR,
                PRIMARY KEY (series_id, observation_date, publication_date)
            );
            CREATE TABLE IF NOT EXISTS market_feature_values (
                feature_key VARCHAR,
                observation_date DATE,
                available_at TIMESTAMPTZ,
                value DOUBLE,
                unit VARCHAR,
                source_series VARCHAR,
                calculation_version VARCHAR,
                computed_at TIMESTAMPTZ,
                PRIMARY KEY (feature_key, observation_date, calculation_version)
            );
            CREATE TABLE IF NOT EXISTS managed_portfolios (
                portfolio_id VARCHAR PRIMARY KEY,
                name VARCHAR NOT NULL,
                strategy_type VARCHAR NOT NULL,
                base_currency VARCHAR DEFAULT 'EUR',
                initial_cash DOUBLE NOT NULL,
                current_cash DOUBLE NOT NULL,
                benchmark_spec VARCHAR NOT NULL,
                mandate_rules VARCHAR NOT NULL,
                target_weights VARCHAR NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,
                status VARCHAR DEFAULT 'ACTIVE'
            );
            CREATE TABLE IF NOT EXISTS managed_portfolio_positions (
                portfolio_id VARCHAR,
                symbol VARCHAR,
                quantity DOUBLE NOT NULL,
                average_cost DOUBLE NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL,
                PRIMARY KEY (portfolio_id, symbol)
            );
            CREATE TABLE IF NOT EXISTS managed_portfolio_nav_history (
                portfolio_id VARCHAR,
                timestamp TIMESTAMPTZ NOT NULL,
                nav DOUBLE NOT NULL,
                cash DOUBLE NOT NULL,
                invested_value DOUBLE NOT NULL,
                daily_return DOUBLE DEFAULT 0.0,
                PRIMARY KEY (portfolio_id, timestamp)
            );
            CREATE TABLE IF NOT EXISTS managed_portfolio_orders (
                order_id VARCHAR PRIMARY KEY,
                portfolio_id VARCHAR NOT NULL,
                timestamp TIMESTAMPTZ NOT NULL,
                symbol VARCHAR NOT NULL,
                side VARCHAR NOT NULL,
                quantity DOUBLE NOT NULL,
                price DOUBLE NOT NULL,
                fees DOUBLE DEFAULT 0.0,
                rationale TEXT,
                trigger_type VARCHAR DEFAULT 'ai_discretionary',
                log_id VARCHAR
            );
            CREATE TABLE IF NOT EXISTS managed_portfolio_decision_logs (
                log_id VARCHAR PRIMARY KEY,
                portfolio_id VARCHAR NOT NULL,
                timestamp TIMESTAMPTZ NOT NULL,
                author VARCHAR NOT NULL,
                event_type VARCHAR NOT NULL,
                trigger_type VARCHAR DEFAULT 'ai_discretionary',
                summary TEXT NOT NULL,
                rationale TEXT NOT NULL,
                macro_context VARCHAR,
                trigger_details VARCHAR
            );
            ALTER TABLE managed_portfolio_orders ADD COLUMN IF NOT EXISTS trigger_type VARCHAR DEFAULT 'ai_discretionary';
            ALTER TABLE managed_portfolio_orders ADD COLUMN IF NOT EXISTS log_id VARCHAR;
            ALTER TABLE managed_portfolio_decision_logs ADD COLUMN IF NOT EXISTS trigger_type VARCHAR DEFAULT 'ai_discretionary';
            ALTER TABLE managed_portfolio_decision_logs ADD COLUMN IF NOT EXISTS trigger_details VARCHAR;
            """
        )

    def insert_instruments(
        self, records: Sequence[InstrumentRecord] | pd.DataFrame
    ) -> None:
        """Insert or update instrument records."""
        if isinstance(records, pd.DataFrame):
            df = records
        else:
            df = pd.DataFrame([r.__dict__ for r in records])
        if df.empty:
            return
        self._conn.register("temp_instruments", df)
        if "isin" in df.columns:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO instruments
                SELECT
                    symbol, name, asset_class, currency, exchange, isin
                FROM temp_instruments;
                """
            )
        else:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO instruments (
                    symbol, name, asset_class, currency, exchange
                )
                SELECT
                    symbol, name, asset_class, currency, exchange
                FROM temp_instruments;
                """
            )
        self._conn.unregister("temp_instruments")

    def insert_market_bars(self, bars: Sequence[MarketBar] | pd.DataFrame) -> None:
        """Insert or update market bars."""
        if isinstance(bars, pd.DataFrame):
            df = bars.copy()
        else:
            df = pd.DataFrame([b.__dict__ for b in bars])
        if df.empty:
            return
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        self._conn.register("temp_market_bars", df)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO market_bars
            SELECT symbol, timestamp, open, high, low, close, volume, provider
            FROM temp_market_bars;
            """
        )
        self._conn.unregister("temp_market_bars")

    def insert_corporate_actions(
        self, actions: Sequence[CorporateAction] | pd.DataFrame
    ) -> None:
        """Insert or update corporate actions."""
        if isinstance(actions, pd.DataFrame):
            df = actions.copy()
        else:
            df = pd.DataFrame([a.__dict__ for a in actions])
        if df.empty:
            return
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        self._conn.register("temp_corporate_actions", df)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO corporate_actions
            SELECT symbol, timestamp, action_type, value, provider
            FROM temp_corporate_actions;
            """
        )
        self._conn.unregister("temp_corporate_actions")

    def insert_macro_series(self, points: Sequence[MacroPoint] | pd.DataFrame) -> None:
        """Insert or update macroeconomic series points."""
        if isinstance(points, pd.DataFrame):
            df = points.copy()
        else:
            df = pd.DataFrame([p.__dict__ for p in points])
        if df.empty:
            return
        df["observation_date"] = pd.to_datetime(df["observation_date"]).dt.date
        df["publication_date"] = pd.to_datetime(df["publication_date"], utc=True)
        self._conn.register("temp_macro_series", df)
        try:
            conflict = self._conn.execute(
                """
                SELECT 1 FROM temp_macro_series incoming
                JOIN macro_series stored
                  ON incoming.series_id = stored.series_id
                 AND incoming.observation_date = stored.observation_date
                 AND incoming.publication_date = stored.publication_date
                WHERE incoming.provider IS DISTINCT FROM stored.provider
                UNION ALL
                SELECT 1 FROM temp_macro_series
                GROUP BY series_id, observation_date, publication_date
                HAVING count(DISTINCT coalesce(provider, '')) > 1
                LIMIT 1
                """
            ).fetchone()
            if conflict:
                raise MacroProviderConflict("macro observation conflicts with another provider")
            self._conn.execute(
                """
                INSERT OR REPLACE INTO macro_series
                SELECT series_id, observation_date, publication_date, value, provider
                FROM temp_macro_series;
                """
            )
        finally:
            self._conn.unregister("temp_macro_series")

    def insert_market_feature_values(self, values: pd.DataFrame) -> None:
        """Insert deterministic point-in-time market feature observations.

        ``available_at`` is the earliest timestamp at which a backtest may use
        the value. Rows with missing feature values are deliberately omitted.
        """
        required_columns = {
            "feature_key",
            "observation_date",
            "available_at",
            "value",
            "unit",
            "source_series",
            "calculation_version",
            "computed_at",
        }
        missing = required_columns.difference(values.columns)
        if missing:
            raise ValueError(f"Missing market feature columns: {sorted(missing)}")
        if values.empty:
            return

        frame = values.loc[:, sorted(required_columns)].copy()
        frame = frame.dropna(subset=["feature_key", "observation_date", "available_at", "value"])
        if frame.empty:
            return
        frame["observation_date"] = pd.to_datetime(frame["observation_date"]).dt.date
        frame["available_at"] = pd.to_datetime(frame["available_at"], utc=True)
        frame["computed_at"] = pd.to_datetime(frame["computed_at"], utc=True)
        frame["value"] = pd.to_numeric(frame["value"], errors="coerce")
        frame = frame.dropna(subset=["value"])
        if frame.empty:
            return

        self._conn.register("temp_market_feature_values", frame)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO market_feature_values
            SELECT
                feature_key, observation_date, available_at, value, unit,
                source_series, calculation_version, computed_at
            FROM temp_market_feature_values;
            """
        )
        self._conn.unregister("temp_market_feature_values")

    def get_market_feature_values(
        self,
        *,
        feature_keys: Sequence[str] | None = None,
        start: date | datetime | str | None = None,
        end: date | datetime | str | None = None,
        available_at: datetime | str | None = None,
        calculation_version: str | None = None,
    ) -> pd.DataFrame:
        """Return market feature observations with an optional PIT availability cut-off."""
        query = "SELECT * FROM market_feature_values WHERE 1 = 1"
        params: list[object] = []
        if feature_keys is not None:
            if not feature_keys:
                return pd.DataFrame()
            query += f" AND feature_key IN ({','.join(['?'] * len(feature_keys))})"
            params.extend(feature_keys)
        if start is not None:
            query += " AND observation_date >= ?"
            params.append(pd.Timestamp(start).date())
        if end is not None:
            query += " AND observation_date < ?"
            params.append(pd.Timestamp(end).date())
        if available_at is not None:
            query += " AND available_at <= ?"
            params.append(pd.to_datetime(available_at, utc=True))
        if calculation_version is not None:
            query += " AND calculation_version = ?"
            params.append(calculation_version)
        query += " ORDER BY observation_date, feature_key"
        frame = self._conn.execute(query, params).df()
        if not frame.empty:
            frame["observation_date"] = pd.to_datetime(frame["observation_date"]).dt.date
            frame["available_at"] = pd.to_datetime(frame["available_at"], utc=True)
            frame["computed_at"] = pd.to_datetime(frame["computed_at"], utc=True)
        return frame

    def get_latest_market_feature_observation(
        self, calculation_version: str
    ) -> date | None:
        """Return the latest observation materialized for a feature version."""
        row = self._conn.execute(
            """
            SELECT MAX(observation_date)
            FROM market_feature_values
            WHERE calculation_version = ?
            """,
            [calculation_version],
        ).fetchone()
        return pd.Timestamp(row[0]).date() if row and row[0] is not None else None

    def get_prices(
        self,
        symbols: str | Sequence[str],
        *,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
        field: str = "close",
    ) -> pd.DataFrame | pd.Series[float]:
        """Fetch pivot price table or single series indexed by timestamp.

        Args:
            symbols: One symbol or collection of symbols.
            start: Optional inclusive start date/time.
            end: Optional exclusive end date/time.
            field: Column to retrieve ('open', 'high', 'low', 'close', 'volume').
        """
        is_single = isinstance(symbols, str)
        symbol_list = [symbols] if is_single else list(symbols)
        if not symbol_list:
            return pd.Series(dtype=float) if is_single else pd.DataFrame()

        valid_fields = {"open", "high", "low", "close", "volume"}
        if field.lower() not in valid_fields:
            raise ValueError(f"field must be one of {valid_fields}")

        query = f"""
            SELECT symbol, timestamp, {field.lower()} as price
            FROM market_bars
            WHERE symbol IN ({",".join(["?"] * len(symbol_list))})
        """
        params: list[object] = list(symbol_list)

        if start is not None:
            start_ts = pd.to_datetime(start, utc=True)
            query += " AND timestamp >= ?"
            params.append(start_ts)
        if end is not None:
            end_ts = pd.to_datetime(end, utc=True)
            query += " AND timestamp < ?"
            params.append(end_ts)

        query += " ORDER BY timestamp ASC, symbol ASC"

        res_df = self._conn.execute(query, params).df()
        if res_df.empty:
            if is_single:
                return pd.Series(dtype=float, name=symbol_list[0])
            return pd.DataFrame(columns=symbol_list)

        pivoted = res_df.pivot(index="timestamp", columns="symbol", values="price")
        pivoted.index = pd.to_datetime(pivoted.index, utc=True)

        if is_single:
            sym = symbol_list[0]
            if sym in pivoted:
                return cast("pd.Series[float]", pivoted[sym].dropna())
            return pd.Series(dtype=float, name=sym)

        return pivoted.reindex(columns=symbol_list)

    def get_market_bars(
        self,
        symbols: str | Sequence[str],
        *,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
    ) -> pd.DataFrame:
        """Fetch complete OHLCV market bars."""
        symbol_list = [symbols] if isinstance(symbols, str) else list(symbols)
        if not symbol_list:
            return pd.DataFrame()

        query = f"""
            SELECT symbol, timestamp, open, high, low, close, volume, provider
            FROM market_bars
            WHERE symbol IN ({",".join(["?"] * len(symbol_list))})
        """
        params: list[object] = list(symbol_list)

        if start is not None:
            start_ts = pd.to_datetime(start, utc=True)
            query += " AND timestamp >= ?"
            params.append(start_ts)
        if end is not None:
            end_ts = pd.to_datetime(end, utc=True)
            query += " AND timestamp < ?"
            params.append(end_ts)

        query += " ORDER BY timestamp ASC, symbol ASC"
        res_df = self._conn.execute(query, params).df()
        if not res_df.empty:
            res_df["timestamp"] = pd.to_datetime(res_df["timestamp"], utc=True)
        return res_df

    def get_corporate_actions(
        self,
        symbols: str | Sequence[str],
        *,
        start: str | date | datetime | None = None,
        end: str | date | datetime | None = None,
    ) -> pd.DataFrame:
        """Fetch corporate action records (dividends, splits)."""
        symbol_list = [symbols] if isinstance(symbols, str) else list(symbols)
        if not symbol_list:
            return pd.DataFrame()

        query = f"""
            SELECT symbol, timestamp, action_type, value, provider
            FROM corporate_actions
            WHERE symbol IN ({",".join(["?"] * len(symbol_list))})
        """
        params: list[object] = list(symbol_list)

        if start is not None:
            start_ts = pd.to_datetime(start, utc=True)
            query += " AND timestamp >= ?"
            params.append(start_ts)
        if end is not None:
            end_ts = pd.to_datetime(end, utc=True)
            query += " AND timestamp < ?"
            params.append(end_ts)

        query += " ORDER BY timestamp ASC, symbol ASC"
        res_df = self._conn.execute(query, params).df()
        if not res_df.empty:
            res_df["timestamp"] = pd.to_datetime(res_df["timestamp"], utc=True)
        return res_df

    def get_macro_series(
        self,
        series_ids: str | Sequence[str],
        *,
        as_of: str | date | datetime | None = None,
        provider: str | None = None,
    ) -> pd.DataFrame:
        """Fetch point-in-time macroeconomic observations.

        With ``as_of``, select only rows whose stored availability timestamp is
        not later than that date. This is point-in-time only if the timestamps
        and values themselves have reliable historical provenance. If multiple
        revisions exist, the most recent available revision is returned.
        """
        series_list = [series_ids] if isinstance(series_ids, str) else list(series_ids)
        if not series_list:
            return pd.DataFrame()

        params: list[object] = list(series_list)
        as_of_clause = ""
        if as_of is not None:
            as_of_ts = pd.to_datetime(as_of, utc=True)
            as_of_clause = " AND publication_date <= ?"
            params.append(as_of_ts)
        provider_clause = ""
        if provider is not None:
            provider_clause = " AND provider = ?"
            params.append(provider)

        query = f"""
            WITH ranked AS (
                SELECT
                    series_id,
                    observation_date,
                    publication_date,
                    value,
                    provider,
                    ROW_NUMBER() OVER (
                        PARTITION BY series_id, observation_date
                        ORDER BY publication_date DESC
                    ) as rank_num
                FROM macro_series
                WHERE series_id IN ({",".join(["?"] * len(series_list))})
                {as_of_clause}
                {provider_clause}
            )
            SELECT series_id, observation_date, publication_date, value, provider
            FROM ranked
            WHERE rank_num = 1
            ORDER BY observation_date ASC, series_id ASC;
        """
        res_df = self._conn.execute(query, params).df()
        if not res_df.empty:
            res_df["publication_date"] = pd.to_datetime(
                res_df["publication_date"], utc=True
            )
        return res_df

    def import_alfred_vintages(
        self,
        series_ids: Sequence[str],
        start: date,
        end: date,
        vintage_dates: Sequence[date],
    ) -> int:
        """Import explicit ALFRED snapshots; ``end`` is exclusive.

        Each date is a snapshot, not proof that earlier missing snapshots did
        not exist. Callers must select a schedule adequate for their research.
        """
        from portfolio_engine.data.providers import AlfredProvider

        if not series_ids or not vintage_dates or start >= end:
            raise ValueError("series, vintage dates, and a valid date range are required")
        provider = AlfredProvider()
        points: list[MacroPoint] = []
        for series_id in dict.fromkeys(series_ids):
            for vintage_date in sorted(set(vintage_dates)):
                points.extend(provider.fetch_macro_series(
                    series_id, start, end, vintage_date=vintage_date
                ))
        self.insert_macro_series(points)
        return len(points)

    def ensure_macro_series(
        self,
        series_ids: str | Sequence[str],
        start: str | date | datetime,
        end: str | date | datetime,
        *,
        provider: BaseDataProvider | None = None,
        force: bool = False,
    ) -> None:
        """Ensure macroeconomic series observations are cached in DuckDB.

        Queries the current-data provider (default: FredProvider) for missing,
        historical, or stale observations and persists them into the `macro_series`
        table. Use ``import_alfred_vintages`` for explicit historical snapshots;
        this current-data cache does not infer vintage dates.
        """
        from portfolio_engine.data.providers import CboeProvider, EcbProvider, FredProvider

        series_list: list[str] = (
            [series_ids] if isinstance(series_ids, str) else [str(s) for s in series_ids]
        )
        if not series_list:
            return

        start_date = pd.Timestamp(start).date()
        end_date = pd.Timestamp(end).date()

        active_provider: BaseDataProvider | None = None

        for sid in series_list:
            clean_id = sid.strip().upper()
            row = self._conn.execute(
                """
                SELECT COUNT(*), MIN(observation_date), MAX(observation_date)
                FROM macro_series
                WHERE series_id = ?
                """,
                [clean_id],
            ).fetchone()
            count = row[0] if row else 0
            min_obs = row[1] if row else None
            max_obs = row[2] if row else None

            needs_history = (
                count < 5
                or min_obs is None
                or start_date < min_obs
            )
            if force or needs_history or (max_obs is not None and max_obs < end_date):
                if provider is not None:
                    fetcher = provider
                elif clean_id.startswith("SHILLER_") or clean_id.startswith("SP500_") or clean_id == "CAPE":
                    from portfolio_engine.data.providers import ShillerProvider

                    fetcher = ShillerProvider()
                elif clean_id in {"ESTR", "EURUSD", "ECB_EUR_YC_2Y", "ECB_EUR_YC_10Y"}:
                    fetcher = EcbProvider()
                elif clean_id in {"VIX", "VIX3M", "VIX9D", "VVIX"}:
                    fetcher = CboeProvider()
                else:
                    if active_provider is None:
                        active_provider = FredProvider()
                    fetcher = active_provider
                try:
                    fetch_start = start_date if force or needs_history else max_obs
                    pts = fetcher.fetch_macro_series(clean_id, fetch_start, end_date)
                    if pts:
                        self.insert_macro_series(pts)
                except MacroProviderConflict:
                    raise
                except Exception as err:
                    if count == 0:
                        raise RuntimeError(
                            f"Failed to fetch macroeconomic series '{clean_id}' and no cached data exists: {err}"
                        ) from err

    def ensure_market_data(
        self,
        symbols: str | Sequence[str],
        start: str | date | datetime,
        end: str | date | datetime,
        *,
        provider: BaseDataProvider | None = None,
    ) -> None:
        """Ensure market bars and corporate actions are present in the database.

        If cached observations are missing or insufficient, queries the data provider
        and inserts the resulting market bars and corporate actions into DuckDB.
        """
        from portfolio_engine.data.providers import YahooProvider

        symbol_list: list[str] = (
            [symbols] if isinstance(symbols, str) else [str(s) for s in symbols]
        )
        if not symbol_list:
            return

        start_date = pd.Timestamp(start).date()
        end_date = pd.Timestamp(end).date()
        start_ts = pd.to_datetime(start, utc=True)
        end_ts = pd.to_datetime(end, utc=True)

        active_provider: BaseDataProvider | None = None

        for sym in symbol_list:
            clean_sym = sym.strip().upper()
            row = self._conn.execute(
                """
                SELECT COUNT(*), MIN(timestamp), MAX(timestamp)
                FROM market_bars
                WHERE symbol = ? AND timestamp >= ? AND timestamp < ?
                """,
                [clean_sym, start_ts, end_ts],
            ).fetchone()
            count = row[0] if row else 0
            min_timestamp = row[1] if row else None
            max_timestamp = row[2] if row else None
            min_date = pd.Timestamp(min_timestamp).date() if min_timestamp else None
            max_date = pd.Timestamp(max_timestamp).date() if max_timestamp else None
            needs_history = count < 2 or min_date is None or start_date < min_date
            needs_refresh = max_date is not None and max_date < end_date

            if needs_history or needs_refresh:
                if active_provider is None:
                    active_provider = provider or YahooProvider()
                fetch_start = start_date if needs_history else max_date
                if fetch_start < end_date:
                    bars = active_provider.fetch_bars(clean_sym, fetch_start, end_date)
                    if bars:
                        self.insert_market_bars(bars)

            sync_row = self._conn.execute(
                """
                SELECT history_start FROM corporate_actions_sync WHERE symbol = ?
                """,
                [clean_sym],
            ).fetchone()
            synced_history_start = (
                pd.Timestamp(sync_row[0]).date() if sync_row is not None else None
            )
            actions_start = (
                start_date
                if synced_history_start is None or start_date < synced_history_start
                else max_date
            )
            if actions_start is not None and actions_start < end_date:
                if active_provider is None:
                    active_provider = provider or YahooProvider()
                actions = active_provider.fetch_corporate_actions(
                    clean_sym, actions_start, end_date
                )
                if actions:
                    self.insert_corporate_actions(actions)
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO corporate_actions_sync
                    VALUES (?, ?, ?)
                    """,
                    [clean_sym, start_date, end_date],
                )

    def get_aligned_prices(
        self,
        symbols: str | Sequence[str],
        start: str | date | datetime,
        end: str | date | datetime,
        *,
        ensure_cached: bool = True,
        provider: BaseDataProvider | None = None,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Fetch synchronized market closing prices and total-return series.

        Returns:
            Tuple of (market_prices, total_return_prices) with identical indices.
        """
        from portfolio_engine.data.total_return import compute_total_return_series

        symbol_list: list[str] = (
            [symbols] if isinstance(symbols, str) else [str(s) for s in symbols]
        )
        if not symbol_list:
            return pd.DataFrame(), pd.DataFrame()

        clean_symbols = [s.strip().upper() for s in symbol_list]

        if ensure_cached:
            self.ensure_market_data(clean_symbols, start, end, provider=provider)

        raw_prices = self.get_prices(clean_symbols, start=start, end=end, field="close")
        if isinstance(raw_prices, pd.Series):
            raw_prices = raw_prices.to_frame()
        if raw_prices.empty or len(raw_prices) < 2:
            raise ValueError(
                f"Insufficient market price data for symbols: {clean_symbols}"
            )

        tr_dict: dict[str, pd.Series[float]] = {}
        for sym in clean_symbols:
            if sym not in raw_prices.columns:
                raise ValueError(f"Missing price series for symbol: {sym}")
            s_raw = cast("pd.Series[float]", raw_prices[sym].dropna())
            if len(s_raw) < 2:
                raise ValueError(f"Insufficient price points for symbol: {sym}")
            actions = self.get_corporate_actions(sym, start=start, end=end)
            bars = self.get_market_bars(sym, start=start, end=end)
            providers = set(bars["provider"].unique())
            if "yahoo" in providers:
                if providers != {"yahoo"}:
                    raise ValueError(
                        f"Mixed price bases for {sym}: Yahoo split-adjusted "
                        "prices cannot be combined with other providers."
                    )
                # Yahoo Close and dividends are already split-adjusted, even
                # with auto_adjust=False. Keep the stored split audit records,
                # but never apply those splits again to the return series.
                actions = actions.loc[actions["action_type"] != "split"]
            tr = compute_total_return_series(
                s_raw, actions, initial_value=float(s_raw.iloc[0])
            )
            tr_dict[sym] = tr

        tr_df = pd.DataFrame(tr_dict)
        common_idx = raw_prices.index.intersection(tr_df.index)
        aligned_market = raw_prices.loc[common_idx, clean_symbols].dropna()
        aligned_tr = tr_df.loc[common_idx, clean_symbols].dropna()
        final_idx = aligned_market.index.intersection(aligned_tr.index)
        if len(final_idx) < 2:
            raise ValueError(
                "Insufficient common observations across assets after alignment."
            )
        return aligned_market.loc[final_idx], aligned_tr.loc[final_idx]

    def get_instrument(self, identifier: str) -> dict[str, Any] | None:
        """Fetch instrument metadata by symbol or ISIN."""
        clean_id = identifier.strip().upper()
        row = self._conn.execute(
            """
            SELECT symbol, name, asset_class, currency, exchange, isin
            FROM instruments
            WHERE UPPER(symbol) = ? OR UPPER(COALESCE(isin, '')) = ?
            LIMIT 1
            """,
            [clean_id, clean_id],
        ).fetchone()
        if not row:
            return None
        return {
            "symbol": row[0],
            "name": row[1],
            "asset_class": row[2],
            "currency": row[3],
            "exchange": row[4],
            "isin": row[5],
        }

    def remove_instrument(self, symbol: str) -> bool:
        """Remove instrument and its associated market bars and corporate actions."""
        clean_sym = symbol.strip().upper()
        row = self._conn.execute(
            "SELECT COUNT(*) FROM instruments WHERE UPPER(symbol) = ?", [clean_sym]
        ).fetchone()
        if not row or row[0] == 0:
            return False
        self._conn.execute(
            "DELETE FROM instruments WHERE UPPER(symbol) = ?", [clean_sym]
        )
        self._conn.execute(
            "DELETE FROM market_bars WHERE UPPER(symbol) = ?", [clean_sym]
        )
        self._conn.execute(
            "DELETE FROM corporate_actions WHERE UPPER(symbol) = ?", [clean_sym]
        )
        return True

    def export_to_parquet(self, directory: str | Path) -> None:
        """Export all database tables to parquet files in the given directory."""
        dir_path = Path(directory)
        dir_path.mkdir(parents=True, exist_ok=True)
        for table in [
            "instruments",
            "market_bars",
            "corporate_actions",
            "macro_series",
        ]:
            out_file = dir_path / f"{table}.parquet"
            self._conn.execute(
                f"COPY {table} TO '{out_file.as_posix()}' (FORMAT PARQUET)"
            )

    def close(self) -> None:
        """Close all thread-local connections owned by this store."""
        with self._connections_lock:
            if self._closed:
                return
            self._closed = True
            connections = list(reversed(self._connections))
            self._connections.clear()

        for connection in connections:
            connection.close()


_DEFAULT_DATASTORE: DataStore | None = None


def get_default_datastore(db_path: str | Path | None = None) -> DataStore:
    """Return the shared DataStore instance for the application."""
    global _DEFAULT_DATASTORE
    if _DEFAULT_DATASTORE is None or db_path is not None:
        import os

        target_path = (
            db_path
            or os.environ.get("PORTFOLIO_ENGINE_DB")
            or (Path("data") / "portfolio_engine.duckdb")
        )
        _DEFAULT_DATASTORE = DataStore(target_path)
    return _DEFAULT_DATASTORE


def reset_default_datastore() -> None:
    """Reset the default datastore singleton."""
    global _DEFAULT_DATASTORE
    if _DEFAULT_DATASTORE is not None:
        try:
            _DEFAULT_DATASTORE.close()
        except Exception:
            pass
        _DEFAULT_DATASTORE = None
