"""Integration tests for PrometheusHttpAdapter chunking below 11,000 points."""

from __future__ import annotations

from typing import Any

import pytest

from data_pipeline.adapters.prometheus_http_adapter import PrometheusHttpAdapter

pytestmark = pytest.mark.integration


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self) -> dict[str, Any]:
        return self._payload


class _FakeSession:
    def __init__(self, *, fail_status: int | None = None) -> None:
        self.calls: list[dict[str, str]] = []
        self._fail_status = fail_status

    def get(self, url: str, *, params: dict[str, str], timeout: float) -> _FakeResponse:
        self.calls.append(dict(params))
        if self._fail_status is not None:
            return _FakeResponse(self._fail_status, {"status": "error"})
        start = int(params["start"])
        end = int(params["end"])
        step = int(params["step"].removesuffix("s"))
        values = [[ts, str(float(ts % 100))] for ts in range(start, end + 1, step)]
        return _FakeResponse(
            200,
            {"status": "success", "data": {"resultType": "matrix", "result": [{"values": values}]}},
        )


def test_prometheus_http_adapter_chunks_12597_points_below_11000_ceiling() -> None:
    session = _FakeSession()
    adapter = PrometheusHttpAdapter(
        "http://localhost:9090",
        session=session,
        max_points_per_chunk=5000,
    )
    start_ts = 1780185600
    end_ts = start_ts + 12596 * 60  # 12,597 minute points

    result = adapter.query_range(
        'prod_cpu_utilization_percent{source_mode="historical_backfill"}',
        start_ts,
        end_ts,
        step_sec=60,
    )

    # 12,597 points split into chunks of <= 5,000 -> exactly 3 HTTP calls
    assert len(session.calls) == 3
    assert len(result) == 12597
    assert start_ts in result
    assert end_ts in result


def test_prometheus_http_adapter_raises_runtime_error_on_http_500() -> None:
    session = _FakeSession(fail_status=500)
    adapter = PrometheusHttpAdapter("http://localhost:9090", session=session)
    with pytest.raises(RuntimeError, match="HTTP 500"):
        adapter.query_range("prod_cpu_utilization_percent", 1000, 1060, 60)
