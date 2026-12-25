"""Clean Architecture Adapter wrapping Dockerized Prometheus `promtool` operations.

Handles config/rule validation, PromQL unit tests (`promtool test rules`),
deterministic OpenMetrics TSDB backfill (`create-blocks-from openmetrics`), and
historical recording-rule block materialization (`create-blocks-from rules`).
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class CommandResult:
    """Captured result from executing a shell/Docker command.

    Attributes:
        returncode: Process exit code (``0`` on success).
        stdout: Captured standard output.
        stderr: Captured standard error.
        args: Exact command argument vector executed.
    """

    returncode: int
    stdout: str
    stderr: str
    args: tuple[str, ...]


class CommandRunner(Protocol):
    """Injectable command executor protocol enabling offline adapter unit tests."""

    def __call__(self, args: list[str]) -> CommandResult:
        """Run a subprocess argument vector and return its captured output.

        Args:
            args: Full command and arguments list.

        Returns:
            Populated ``CommandResult``.
        """
        ...


class _SubprocessRunner:
    """Default ``CommandRunner`` backed by ``subprocess.run`` without shell interpolation."""

    def __call__(self, args: list[str]) -> CommandResult:
        """Execute ``args`` directly via ``subprocess.run``.

        Args:
            args: Argument vector.

        Returns:
            ``CommandResult`` containing exit code, stdout, and stderr.
        """
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return CommandResult(
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
            args=tuple(args),
        )


@dataclass(frozen=True)
class BackfillSummary:
    """Summary returned after deterministic OpenMetrics TSDB block generation.

    Attributes:
        files_loaded: OpenMetrics filenames backfilled in order.
        removed_entries: Number of stale entries removed from TSDB directory prior to backfill.
        block_dirs_created: Total TSDB block directories present in ``tsdb_dir`` afterward.
        commands: Exact Docker commands executed.
    """

    files_loaded: tuple[str, ...]
    removed_entries: int
    block_dirs_created: int
    commands: tuple[tuple[str, ...], ...]


def clean_tsdb_directory(tsdb_dir: Path) -> int:
    """Remove existing TSDB blocks and WAL files while preserving ``.gitkeep``.

    Args:
        tsdb_dir: Host directory mounted to Prometheus ``/prometheus``.

    Returns:
        Count of removed top-level files and subdirectories.
    """
    tsdb_dir.mkdir(parents=True, exist_ok=True)
    removed = 0
    for child in sorted(tsdb_dir.iterdir()):
        if child.name == ".gitkeep":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
        removed += 1
    return removed


class PromtoolDockerAdapter:
    """Adapter executing Prometheus ``promtool`` commands via pinned Docker image."""

    def __init__(
        self,
        prometheus_dir: Path,
        *,
        image: str = "prom/prometheus:v3.2.1",
        runner: CommandRunner | None = None,
    ) -> None:
        """Initialize adapter targeting ``infra/prometheus``.

        Args:
            prometheus_dir: Host path to ``infra/prometheus`` containing config & rules.
            image: Pinned Prometheus Docker image tag.
            runner: Optional injectable ``CommandRunner`` for tests.
        """
        self._prom_dir = prometheus_dir
        self._image = image
        self._runner: CommandRunner = runner if runner is not None else _SubprocessRunner()

    def _run_promtool(
        self,
        mounts: list[tuple[Path, str, str]],
        promtool_args: list[str],
        *,
        network: str | None = None,
    ) -> CommandResult:
        """Run a single ``promtool`` invocation inside a transient container.

        Args:
            mounts: Sequence of ``(host_path, container_path, mode)`` bind mounts.
            promtool_args: Arguments forwarded to ``promtool``.
            network: Optional Docker network name to attach.

        Returns:
            Successful ``CommandResult``.

        Raises:
            RuntimeError: If ``promtool`` exits with a non-zero status code.
        """
        cmd: list[str] = ["docker", "run", "--rm", "--entrypoint", "promtool"]
        if network:
            cmd.extend(["--network", network])
        for host_path, container_path, mode in mounts:
            cmd.extend(["-v", f"{host_path.resolve()}:{container_path}:{mode}"])
        cmd.append(self._image)
        cmd.extend(promtool_args)

        result = self._runner(cmd)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeError(
                f"promtool command failed (exit={result.returncode}): {' '.join(cmd)}\n{detail}"
            )
        return result

    def check_config(self) -> CommandResult:
        """Validate ``prometheus.yml`` using ``promtool check config``.

        Returns:
            ``CommandResult`` from ``promtool``.
        """
        return self._run_promtool(
            [(self._prom_dir, "/etc/prometheus", "ro")],
            ["check", "config", "/etc/prometheus/prometheus.yml"],
        )

    def check_rules(self) -> CommandResult:
        """Validate all ``*_rules.yml`` files using ``promtool check rules``.

        Returns:
            ``CommandResult`` from ``promtool``.

        Raises:
            FileNotFoundError: If no ``*_rules.yml`` files exist under ``rules/``.
        """
        rules_dir = self._prom_dir / "rules"
        rule_files = sorted(rules_dir.glob("*_rules.yml"))
        if not rule_files:
            raise FileNotFoundError(f"No *_rules.yml files found under {rules_dir}")
        container_paths = [f"/etc/prometheus/rules/{path.name}" for path in rule_files]
        return self._run_promtool(
            [(self._prom_dir, "/etc/prometheus", "ro")],
            ["check", "rules", *container_paths],
        )

    def test_rules(self) -> CommandResult:
        """Execute PromQL unit tests defined in ``rules/rules_test.yml``.

        Returns:
            ``CommandResult`` from ``promtool``.

        Raises:
            FileNotFoundError: If ``rules/rules_test.yml`` is missing.
        """
        test_file = self._prom_dir / "rules" / "rules_test.yml"
        if not test_file.exists():
            raise FileNotFoundError(f"Missing Prometheus rules test file: {test_file}")
        return self._run_promtool(
            [(self._prom_dir, "/etc/prometheus", "ro")],
            ["test", "rules", "/etc/prometheus/rules/rules_test.yml"],
        )

    def backfill_openmetrics(
        self,
        openmetrics_dir: Path,
        tsdb_dir: Path,
        *,
        filenames: tuple[str, ...] = ("raw_metrics.om", "derived_metrics.om"),
        clean_tsdb: bool = True,
    ) -> BackfillSummary:
        """Generate Prometheus TSDB blocks deterministically from OpenMetrics 1.0 files.

        Args:
            openmetrics_dir: Host directory holding ``raw_metrics.om`` and ``derived_metrics.om``.
            tsdb_dir: Host TSDB output directory (``infra/prometheus/tsdb_data``).
            filenames: Ordered OpenMetrics filenames to ingest.
            clean_tsdb: Whether to wipe previous TSDB blocks first for idempotency.

        Returns:
            ``BackfillSummary`` detailing loaded files and resulting TSDB blocks.

        Raises:
            FileNotFoundError: If any expected OpenMetrics file does not exist.
        """
        for name in filenames:
            om_path = openmetrics_dir / name
            if not om_path.exists():
                raise FileNotFoundError(f"OpenMetrics file missing before backfill: {om_path}")

        removed = clean_tsdb_directory(tsdb_dir) if clean_tsdb else 0
        tsdb_dir.mkdir(parents=True, exist_ok=True)

        commands: list[tuple[str, ...]] = []
        mounts = [
            (openmetrics_dir, "/openmetrics", "ro"),
            (tsdb_dir, "/tsdb", "rw"),
        ]
        for name in filenames:
            res = self._run_promtool(
                mounts,
                ["tsdb", "create-blocks-from", "openmetrics", f"/openmetrics/{name}", "/tsdb"],
            )
            commands.append(res.args)

        block_dirs = sum(1 for child in tsdb_dir.iterdir() if child.is_dir())
        return BackfillSummary(
            files_loaded=filenames,
            removed_entries=removed,
            block_dirs_created=block_dirs,
            commands=tuple(commands),
        )

    def backfill_recording_rules(
        self,
        tsdb_dir: Path,
        *,
        start_ts_sec: int,
        end_ts_sec: int,
        prometheus_url: str = "http://prometheus:9090",
        docker_network: str | None = "dv-prometheus-grafana_observability",
    ) -> CommandResult:
        """Materialize historical recording-rule TSDB blocks over a past time window.

        Args:
            tsdb_dir: Host TSDB output directory receiving generated blocks.
            start_ts_sec: Inclusive backfill start timestamp in UTC epoch seconds.
            end_ts_sec: Inclusive backfill end timestamp in UTC epoch seconds.
            prometheus_url: Live Prometheus base URL reachable from the container.
            docker_network: Optional Docker network connecting to the Prometheus service.

        Returns:
            ``CommandResult`` from ``promtool tsdb create-blocks-from rules``.

        Raises:
            ValueError: If ``end_ts_sec <= start_ts_sec``.
        """
        if end_ts_sec <= start_ts_sec:
            raise ValueError(f"end_ts_sec ({end_ts_sec}) must exceed start_ts_sec ({start_ts_sec})")
        tsdb_dir.mkdir(parents=True, exist_ok=True)
        return self._run_promtool(
            [
                (self._prom_dir, "/etc/prometheus", "ro"),
                (tsdb_dir, "/tsdb", "rw"),
            ],
            [
                "tsdb",
                "create-blocks-from",
                "rules",
                f"--start={start_ts_sec}",
                f"--end={end_ts_sec}",
                f"--url={prometheus_url}",
                "--output-dir=/tsdb",
                "/etc/prometheus/rules/recording_rules.yml",
            ],
            network=docker_network,
        )
