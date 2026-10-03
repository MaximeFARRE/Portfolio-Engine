"""DuckDB-backed persistent storage for financial market data and macro series."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import cast

import duckdb
import pandas as pd

from portfolio_engine.data.types import (
    CorporateAction,
    InstrumentRecord,
    MacroPoint,
    MarketBar,
)


class DataStore:
    """Unified DuckDB-backed analytical store for market data."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        """Initialize connection to DuckDB database.

        Args:
            db_path: Path to database file, or None / ':memory:' for in-memory.
        """
        if db_path is None or str(db_path) == ":memory:":
            self._conn = duckdb.connect(":memory:")
            self._db_path: Path | None = None
        else:
            path = Path(db_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = duckdb.connect(str(path))
            self._db_path = path

        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS instruments (
                symbol VARCHAR PRIMARY KEY,
                name VARCHAR,
                asset_class VARCHAR,
                currency VARCHAR,
                exchange VARCHAR
            );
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
            CREATE TABLE IF NOT EXISTS macro_series (
                series_id VARCHAR,
                observation_date DATE,
                publication_date TIMESTAMPTZ,
                value DOUBLE,
                provider VARCHAR,
                PRIMARY KEY (series_id, observation_date, publication_date)
            );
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
        self._conn.execute(
            """
            INSERT OR REPLACE INTO instruments
            SELECT symbol, name, asset_class, currency, exchange FROM temp_instruments;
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
        self._conn.execute(
            """
            INSERT OR REPLACE INTO macro_series
            SELECT series_id, observation_date, publication_date, value, provider
            FROM temp_macro_series;
            """
        )
        self._conn.unregister("temp_macro_series")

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
    ) -> pd.DataFrame:
        """Fetch point-in-time macroeconomic observations.

        Prevents look-ahead bias by filtering only observations where
        ``publication_date <= as_of``. If multiple revisions exist for the same
        observation_date prior to as_of, the most recently published value is returned.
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
        """Close connection."""
        self._conn.close()
