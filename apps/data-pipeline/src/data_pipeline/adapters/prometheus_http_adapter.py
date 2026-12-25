"""Prometheus HTTP API adapter implementing ``PrometheusQueryPort`` with safe chunking.

Automatically partitions long ``query_range`` windows into chunks well below
Prometheus's built-in 11,000 points-per-timeseries resolution ceiling (Phase 2 risk).
"""

from __future__ import annotations

import math
from typing import Any, Protocol

import requests

_MAX_POINTS_PER_CHUNK = 5_000
_HTTP_OK = 200


class _HttpResponse(Protocol):
    status_code: int
    text: str

    def json(self) -> dict[str, Any]: ...


class _HttpGetClient(Protocol):
    def get(self, url: str, *, params: dict[str, str], timeout: float) -> _HttpResponse: ...


class PrometheusHttpAdapter:
    """Query a live Prometheus HTTP API ``/api/v1/query_range`` endpoint."""

    def __init__(
        self,
        base_url: str,
        *,
        session: _HttpGetClient | None = None,
        timeout_sec: float = 30.0,
        max_points_per_chunk: int = _MAX_POINTS_PER_CHUNK,
    ) -> None:
        """Initialize the Prometheus HTTP range query adapter.

        Args:
            base_url: Prometheus base URL (e.g. ``http://localhost:9090``).
            session: Optional injected ``requests.Session`` for connection pooling/mocking.
            timeout_sec: HTTP timeout per chunk request in seconds.
            max_points_per_chunk: Upper bound on steps per ``query_range`` request (< 11,000).
        """
        self._base_url = base_url.rstrip("/")
        self._session = session or requests.Session()
        self._timeout = timeout_sec
        self._max_points = max_points_per_chunk

    def _query_chunk(
        self,
        promql: str,
        start_ts: int,
        end_ts: int,
        step_sec: int,
    ) -> dict[int, float]:
        """Execute one ``/api/v1/query_range`` HTTP GET for a single bounded chunk.

        Args:
            promql: PromQL query string.
            start_ts: Chunk start epoch seconds (inclusive).
            end_ts: Chunk end epoch seconds (inclusive).
            step_sec: Resolution step in seconds.

        Returns:
            Mapping of integer UTC epoch second to float sample value.

        Raises:
            RuntimeError: If Prometheus returns non-200 status or ``status != "success"``.
        """
        resp = self._session.get(
            f"{self._base_url}/api/v1/query_range",
            params={
                "query": promql,
                "start": str(start_ts),
                "end": str(end_ts),
                "step": f"{step_sec}s",
            },
            timeout=self._timeout,
        )
        if resp.status_code != _HTTP_OK:
            raise RuntimeError(f"Prometheus query_range HTTP {resp.status_code}: {resp.text[:300]}")
        payload = resp.json()
        if payload.get("status") != "success":
            raise RuntimeError(f"Prometheus query_range error: {payload}")

        series_list = (payload.get("data") or {}).get("result") or []
        points: dict[int, float] = {}
        for series in series_list:
            for ts_raw, val_raw in series.get("values") or []:
                val = float(val_raw)
                if not math.isnan(val):
                    points[int(round(float(ts_raw)))] = val
        return points

    def query_range(
        self,
        promql: str,
        start_ts_sec: int,
        end_ts_sec: int,
        step_sec: int,
    ) -> dict[int, float]:
        """Query full historical window by chunking below Prometheus's 11,000-point limit.

        Args:
            promql: PromQL selector expression.
            start_ts_sec: Inclusive start timestamp in UTC epoch seconds.
            end_ts_sec: Inclusive end timestamp in UTC epoch seconds.
            step_sec: Query step resolution in seconds.

        Returns:
            Merged mapping of UTC epoch second to float sample value across all chunks.
        """
        if end_ts_sec < start_ts_sec:
            return {}
        chunk_span_sec = max(step_sec, (self._max_points - 1) * step_sec)
        merged: dict[int, float] = {}
        cursor = start_ts_sec
        while cursor <= end_ts_sec:
            chunk_end = min(end_ts_sec, cursor + chunk_span_sec)
            merged.update(self._query_chunk(promql, cursor, chunk_end, step_sec))
            cursor = chunk_end + step_sec
        return merged
