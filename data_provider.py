"""Data access helpers that wrap the ClickHouse fetcher."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Optional

import pandas as pd

from data_fetcher.query_model import CHConfig, ch_client, q_range


NUMERIC_COLUMNS = ["open", "high", "low", "close", "volume", "funding_rate"]
INT_COLUMNS = ["trades"]


@dataclass
class MarketDataProvider:
    ch_config: CHConfig
    timezone: tzinfo

    def __post_init__(self) -> None:
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = ch_client(self.ch_config)
        return self._client

    def load_minutes(self, symbol: str, end_time: Optional[datetime], hours: int) -> pd.DataFrame:
        tz = self.timezone
        end_time = (end_time or datetime.now(tz)).astimezone(tz)
        start_time = end_time - timedelta(hours=hours)

        start_naive = start_time.replace(tzinfo=None)
        end_naive = end_time.replace(tzinfo=None)
        limit = max(int(hours * 60 + 1000), 2000)

        rows, cols = q_range(self.client, symbol, start_naive, end_naive, limit=limit)
        frame = pd.DataFrame(rows, columns=cols)
        if frame.empty:
            raise ValueError(f"No ClickHouse data returned for {symbol} between {start_naive} and {end_naive}")

        frame = frame.sort_values("open_time").reset_index(drop=True)
        frame["open_time"] = pd.to_datetime(frame["open_time"])
        if frame["open_time"].dt.tz is None:
            frame["open_time"] = frame["open_time"].dt.tz_localize(
                tz, nonexistent="shift_forward", ambiguous="NaT"
            )
        else:
            frame["open_time"] = frame["open_time"].dt.tz_convert(tz)

        for col in NUMERIC_COLUMNS:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
        for col in INT_COLUMNS:
            frame[col] = pd.to_numeric(frame[col], errors="coerce", downcast="integer")

        frame = frame.set_index("open_time")
        frame = frame.dropna(subset=["close", "funding_rate"])
        return frame

    @staticmethod
    def to_hourly(frame: pd.DataFrame) -> pd.DataFrame:
        hourly = frame.resample("1h").agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "volume": "sum",
                "trades": "sum",
                "funding_rate": "mean",
            }
        )
        return hourly.dropna(subset=["close"])
