"""Integration tests for PromtoolDockerAdapter using an injectable mock runner."""

from __future__ import annotations

from pathlib import Path

import pytest

from data_pipeline.adapters.promtool_docker_adapter import (
    CommandResult,
    PromtoolDockerAdapter,
    clean_tsdb_directory,
)

pytestmark = pytest.mark.integration


class _RecordingRunner:
    def __init__(self, returncode: int = 0, stderr: str = "") -> None:
        self.returncode = returncode
        self.stderr = stderr
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> CommandResult:
        self.calls.append(args)
        # Simulate block creation when running create-blocks-from openmetrics
        if "openmetrics" in args:
            for idx, item in enumerate(args):
                if item == "-v" and args[idx + 1].endswith(":/tsdb:rw"):
                    host_tsdb = Path(args[idx + 1].rsplit(":/tsdb:rw", maxsplit=1)[0])
                    (host_tsdb / f"01JTESTBLOCK000000000000{len(self.calls):02d}").mkdir(
                        exist_ok=True
                    )
        return CommandResult(
            returncode=self.returncode,
            stdout="SUCCESS",
            stderr=self.stderr,
            args=tuple(args),
        )


def _setup_prom_dir(tmp_path: Path) -> Path:
    prom_dir = tmp_path / "infra" / "prometheus"
    rules_dir = prom_dir / "rules"
    rules_dir.mkdir(parents=True)
    (prom_dir / "prometheus.yml").write_text("global: {}\n", encoding="utf-8")
    (rules_dir / "recording_rules.yml").write_text("groups: []\n", encoding="utf-8")
    (rules_dir / "alerting_rules.yml").write_text("groups: []\n", encoding="utf-8")
    (rules_dir / "rules_test.yml").write_text("tests: []\n", encoding="utf-8")
    return prom_dir


def test_check_config_rules_and_test_rules_assemble_expected_docker_commands(
    tmp_path: Path,
) -> None:
    prom_dir = _setup_prom_dir(tmp_path)
    runner = _RecordingRunner()
    adapter = PromtoolDockerAdapter(prom_dir, runner=runner)

    adapter.check_config()
    adapter.check_rules()
    adapter.test_rules()

    assert len(runner.calls) == 3
    assert runner.calls[0][-3:] == ["check", "config", "/etc/prometheus/prometheus.yml"]
    assert runner.calls[1][-4:] == [
        "check",
        "rules",
        "/etc/prometheus/rules/alerting_rules.yml",
        "/etc/prometheus/rules/recording_rules.yml",
    ]
    assert runner.calls[2][-3:] == ["test", "rules", "/etc/prometheus/rules/rules_test.yml"]


def test_backfill_openmetrics_cleans_stale_tsdb_preserves_gitkeep_and_loads_files(
    tmp_path: Path,
) -> None:
    prom_dir = _setup_prom_dir(tmp_path)
    om_dir = tmp_path / "openmetrics"
    om_dir.mkdir()
    (om_dir / "raw_metrics.om").write_text("# EOF\n", encoding="utf-8")
    (om_dir / "derived_metrics.om").write_text("# EOF\n", encoding="utf-8")

    tsdb_dir = tmp_path / "tsdb_data"
    tsdb_dir.mkdir()
    (tsdb_dir / ".gitkeep").write_text("", encoding="utf-8")
    stale_block = tsdb_dir / "01JSTALEBLOCK"
    stale_block.mkdir()
    (stale_block / "meta.json").write_text("{}", encoding="utf-8")
    (tsdb_dir / "lock").write_text("", encoding="utf-8")

    runner = _RecordingRunner()
    adapter = PromtoolDockerAdapter(prom_dir, runner=runner)
    summary = adapter.backfill_openmetrics(om_dir, tsdb_dir)

    assert summary.removed_entries == 2
    assert summary.block_dirs_created == 2
    assert (tsdb_dir / ".gitkeep").exists()
    assert not stale_block.exists()
    assert len(runner.calls) == 2
    assert runner.calls[0][-4:] == [
        "create-blocks-from",
        "openmetrics",
        "/openmetrics/raw_metrics.om",
        "/tsdb",
    ]
    assert runner.calls[1][-4:] == [
        "create-blocks-from",
        "openmetrics",
        "/openmetrics/derived_metrics.om",
        "/tsdb",
    ]


def test_backfill_openmetrics_raises_when_file_missing(tmp_path: Path) -> None:
    prom_dir = _setup_prom_dir(tmp_path)
    om_dir = tmp_path / "empty_om"
    om_dir.mkdir()
    adapter = PromtoolDockerAdapter(prom_dir, runner=_RecordingRunner())

    with pytest.raises(FileNotFoundError, match="raw_metrics.om"):
        adapter.backfill_openmetrics(om_dir, tmp_path / "tsdb")


def test_promtool_nonzero_exit_raises_runtime_error_with_stderr(tmp_path: Path) -> None:
    prom_dir = _setup_prom_dir(tmp_path)
    runner = _RecordingRunner(returncode=1, stderr="parse error in recording_rules.yml")
    adapter = PromtoolDockerAdapter(prom_dir, runner=runner)

    with pytest.raises(RuntimeError, match="parse error in recording_rules.yml"):
        adapter.check_rules()


def test_backfill_recording_rules_validates_time_bounds_and_passes_flags(tmp_path: Path) -> None:
    prom_dir = _setup_prom_dir(tmp_path)
    runner = _RecordingRunner()
    adapter = PromtoolDockerAdapter(prom_dir, runner=runner)

    with pytest.raises(ValueError, match="must exceed"):
        adapter.backfill_recording_rules(tmp_path / "tsdb", start_ts_sec=1000, end_ts_sec=1000)

    adapter.backfill_recording_rules(
        tmp_path / "tsdb",
        start_ts_sec=1780185600,
        end_ts_sec=1780941360,
        prometheus_url="http://prometheus:9090",
    )
    cmd = runner.calls[0]
    assert "--network" in cmd
    assert "--start=1780185600" in cmd
    assert "--end=1780941360" in cmd
    assert "--url=http://prometheus:9090" in cmd
    assert "/etc/prometheus/rules/recording_rules.yml" in cmd


def test_clean_tsdb_directory_preserves_gitkeep(tmp_path: Path) -> None:
    tsdb = tmp_path / "tsdb"
    tsdb.mkdir()
    (tsdb / ".gitkeep").write_text("", encoding="utf-8")
    (tsdb / "wal").mkdir()
    (tsdb / "queries.active").write_text("", encoding="utf-8")

    removed = clean_tsdb_directory(tsdb)
    assert removed == 2
    assert (tsdb / ".gitkeep").exists()
