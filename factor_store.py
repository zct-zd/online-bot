"""Persistent storage for factor snapshots using ClickHouse as a bridge layer."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional, Sequence

from data_fetcher.query_model import CHConfig, ch_client

from .models import FactorSnapshot


class FactorStore:
    def __init__(self, config: CHConfig, table: str = "cta_factor_cache"):
        self.config = config
        self.table = table
        self._client = ch_client(config)
        self._ensure_table()

    @property
    def client(self):
        return self._client

    def _ensure_table(self) -> None:
        ddl = f"""
        CREATE TABLE IF NOT EXISTS {self.table} (
            symbol String,
            factor String,
            as_of DateTime('UTC'),
            close Float64,
            ema_fast Float64,
            ema_slow Float64,
            signal_mom Float64,
            base_signal Float64,
            filter_weight Float64,
            funding_percentile Float64,
            funding_ma Float64,
            volatility Float64,
            vol_weight Float64
        ) ENGINE = ReplacingMergeTree()
        ORDER BY (symbol, factor, as_of)
        SETTINGS index_granularity = 8192
        """
        self.client.execute(ddl)

    def write_snapshot(self, snapshot: FactorSnapshot) -> None:
        as_of = snapshot.as_of.astimezone(timezone.utc)
        record = [
            snapshot.symbol,
            snapshot.factor,
            as_of.replace(tzinfo=None),
            snapshot.close,
            snapshot.ema_fast,
            snapshot.ema_slow,
            snapshot.signal_mom,
            snapshot.base_signal,
            snapshot.filter_weight,
            snapshot.funding_percentile,
            snapshot.funding_ma,
            snapshot.volatility,
            snapshot.vol_weight,
        ]
        sql = f"INSERT INTO {self.table} VALUES"
        self.client.execute(sql, [record])

    def latest_snapshot(
        self,
        symbol: str,
        factor: str,
        as_of: Optional[datetime] = None,
    ) -> Optional[FactorSnapshot]:
        where = "symbol = %(symbol)s AND factor = %(factor)s"
        params = {"symbol": symbol, "factor": factor.lower()}
        if as_of is not None:
            where += " AND as_of <= %(as_of)s"
            params["as_of"] = as_of.astimezone(timezone.utc).replace(tzinfo=None)
        query = f"""
        SELECT symbol, factor, as_of, close, ema_fast, ema_slow, signal_mom, base_signal,
               filter_weight, funding_percentile, funding_ma, volatility, vol_weight
        FROM {self.table}
        WHERE {where}
        ORDER BY as_of DESC
        LIMIT 1
        """
        rows = self.client.execute(query, params)
        if not rows:
            return None
        row = rows[0]
        return self._row_to_snapshot(row)

    def history(
        self,
        symbol: str,
        factor: str,
        limit: int = 100,
    ) -> List[FactorSnapshot]:
        query = f"""
        SELECT symbol, factor, as_of, close, ema_fast, ema_slow, signal_mom, base_signal,
               filter_weight, funding_percentile, funding_ma, volatility, vol_weight
        FROM {self.table}
        WHERE symbol = %(symbol)s AND factor = %(factor)s
        ORDER BY as_of DESC
        LIMIT %(limit)s
        """
        rows = self.client.execute(query, {"symbol": symbol, "factor": factor.lower(), "limit": limit})
        return [self._row_to_snapshot(row) for row in rows]

    @staticmethod
    def _row_to_snapshot(row: Sequence) -> FactorSnapshot:
        return FactorSnapshot(
            symbol=row[0],
            factor=row[1],
            as_of=row[2].replace(tzinfo=timezone.utc),
            close=row[3],
            ema_fast=row[4],
            ema_slow=row[5],
            signal_mom=row[6],
            base_signal=row[7],
            filter_weight=row[8],
            funding_percentile=row[9],
            funding_ma=row[10],
            volatility=row[11],
            vol_weight=row[12],
        )
