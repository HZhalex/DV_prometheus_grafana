"""UC-03: Gold analytical enrichment, dual anomaly scoring, and cross-correlation lags."""

from __future__ import annotations

from data_pipeline.domain.entities import (
    AnomalyCandidate,
    AnomalyRuleConfig,
    CrossCorrelationResult,
    EnrichedMetricScores,
    GoldAnalysisSummary,
    TelemetryContract,
    TelemetryRow,
)
from data_pipeline.domain.ports import GoldRepositoryPort, SilverRepositoryPort
from data_pipeline.domain.rules import (
    compute_cross_correlation_lags,
    compute_derived_metrics,
    compute_rolling_robust_mad,
    compute_rolling_zscore,
)


def _score_one_metric(
    rows: list[TelemetryRow],
    metric: str,
    rules: AnomalyRuleConfig,
) -> tuple[EnrichedMetricScores, list[AnomalyCandidate]]:
    """Compute short/long Z-score & Robust MAD-Z arrays and flag anomaly candidates.

    Args:
        rows: Ordered validated Silver rows.
        metric: Source column name.
        rules: Statistical anomaly rules loaded from ``anomaly_rules.yaml``.

    Returns:
        Tuple of ``(EnrichedMetricScores, list_of_AnomalyCandidate)``.
    """
    series = [row.values.get(metric) for row in rows]
    z_cfg = rules.rolling_zscore
    mad_cfg = rules.rolling_robust_mad
    short_w = z_cfg.windows_minutes[0]
    long_w = z_cfg.windows_minutes[-1]

    z_short = compute_rolling_zscore(series, window=short_w, min_periods=z_cfg.min_periods)
    z_long = compute_rolling_zscore(series, window=long_w, min_periods=z_cfg.min_periods)
    mad_short = compute_rolling_robust_mad(
        series,
        window=mad_cfg.windows_minutes[0],
        min_periods=mad_cfg.min_periods,
        scale_factor=mad_cfg.scale_factor,
        eps=mad_cfg.eps,
    )
    mad_long = compute_rolling_robust_mad(
        series,
        window=mad_cfg.windows_minutes[-1],
        min_periods=mad_cfg.min_periods,
        scale_factor=mad_cfg.scale_factor,
        eps=mad_cfg.eps,
    )

    flags: list[int] = []
    candidates: list[AnomalyCandidate] = []
    for idx, row in enumerate(rows):
        val = series[idx]
        triggers = _collect_triggers(
            z_short[idx],
            mad_short[idx],
            z_long[idx],
            mad_long[idx],
            z_cfg.threshold_abs,
            mad_cfg.threshold_abs,
        )
        if triggers and val is not None:
            flags.append(1)
            candidates.append(
                AnomalyCandidate(
                    timestamp_utc_sec=row.timestamp_utc_sec,
                    metric=metric,
                    value=val,
                    zscore_short=z_short[idx],
                    mad_score_short=mad_short[idx],
                    zscore_long=z_long[idx],
                    mad_score_long=mad_long[idx],
                    triggered_by=triggers,
                )
            )
        else:
            flags.append(0)

    bundle = EnrichedMetricScores(
        metric=metric,
        zscore_short=tuple(z_short),
        mad_score_short=tuple(mad_short),
        zscore_long=tuple(z_long),
        mad_score_long=tuple(mad_long),
        candidate_flags=tuple(flags),
    )
    return bundle, candidates


def _collect_triggers(
    z_short: float | None,
    mad_short: float | None,
    z_long: float | None,
    mad_long: float | None,
    z_thresh: float,
    mad_thresh: float,
) -> tuple[str, ...]:
    """Identify which configured statistical detectors exceeded their thresholds.

    Args:
        z_short: Short-window rolling Z-score.
        mad_short: Short-window rolling Robust MAD-Z score.
        z_long: Long-window rolling Z-score.
        mad_long: Long-window rolling Robust MAD-Z score.
        z_thresh: Absolute Z-score threshold.
        mad_thresh: Absolute Robust MAD-Z threshold.

    Returns:
        Tuple of detector tag strings that triggered.
    """
    triggered: list[str] = []
    if z_short is not None and abs(z_short) >= z_thresh:
        triggered.append("zscore_short")
    if mad_short is not None and abs(mad_short) >= mad_thresh:
        triggered.append("robust_mad_short")
    if z_long is not None and abs(z_long) >= z_thresh:
        triggered.append("zscore_long")
    if mad_long is not None and abs(mad_long) >= mad_thresh:
        triggered.append("robust_mad_long")
    return tuple(triggered)


class AnalyzeGoldUseCase:
    """Compute Gold derived indicators, anomaly candidates, and cross-correlation lags."""

    def __init__(
        self,
        silver_port: SilverRepositoryPort,
        gold_port: GoldRepositoryPort,
        contract: TelemetryContract,
        rules: AnomalyRuleConfig,
    ) -> None:
        """Initialize UC-03 with injected ports and contract configurations.

        Args:
            silver_port: Read port for validated Silver rows.
            gold_port: Persistence port for Gold tables.
            contract: Shared ``TelemetryContract``.
            rules: Shared ``AnomalyRuleConfig``.
        """
        self._silver = silver_port
        self._gold = gold_port
        self._contract = contract
        self._rules = rules

    def execute(self) -> GoldAnalysisSummary:
        """Run Gold enrichment, anomaly detection, and lag correlation analysis.

        Returns:
            ``GoldAnalysisSummary`` with per-metric score arrays and candidates.
        """
        rows = self._silver.read_validated_rows()

        derived_rows: list[dict[str, float | None]] = []
        prev_celery: float | None = None
        for row in rows:
            derived_rows.append(compute_derived_metrics(row, prev_celery_depth=prev_celery))
            prev_celery = row.values.get("celery_queue_depth")

        scores: dict[str, EnrichedMetricScores] = {}
        all_candidates: list[AnomalyCandidate] = []
        per_metric_counts: dict[str, int] = {}
        for spec in self._contract.raw_metrics:
            bundle, metric_candidates = _score_one_metric(rows, spec.source_column, self._rules)
            scores[spec.source_column] = bundle
            all_candidates.extend(metric_candidates)
            per_metric_counts[spec.source_column] = len(metric_candidates)

        series_cache = {
            spec.source_column: [row.values.get(spec.source_column) for row in rows]
            for spec in self._contract.raw_metrics
        }
        correlations: list[CrossCorrelationResult] = []
        for metric_a, metric_b in self._rules.cross_correlation_pairs:
            best_lag, best_r, zero_r, valid_pairs = compute_cross_correlation_lags(
                series_cache[metric_a],
                series_cache[metric_b],
                max_lag=self._rules.max_lag_minutes,
            )
            correlations.append(
                CrossCorrelationResult(
                    metric_a=metric_a,
                    metric_b=metric_b,
                    best_lag_minutes=best_lag,
                    best_correlation=best_r,
                    zero_lag_correlation=zero_r,
                    valid_pairs_at_best_lag=valid_pairs,
                )
            )

        self._gold.write_enriched_table(rows, derived_rows, scores)
        self._gold.write_anomaly_candidates(all_candidates)
        self._gold.write_cross_correlations(tuple(correlations))

        return GoldAnalysisSummary(
            row_count=len(rows),
            total_candidates=len(all_candidates),
            candidates_per_metric=per_metric_counts,
            cross_correlations=tuple(correlations),
            metric_scores=scores,
            candidates=all_candidates,
        )
