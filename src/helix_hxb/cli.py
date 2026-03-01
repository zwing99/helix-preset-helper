from __future__ import annotations

from pathlib import Path

import click

from .parser import build_ir_catalog, extract_ir_usage_rows, extract_streams, read_backup
from .report import BackupReport, build_backup_report, write_ir_usage_csv


@click.group()
def cli() -> None:
    """Tools for unpacking Helix HXB backups and reporting IR usage."""


@cli.command()
@click.argument("input_path", type=click.Path(path_type=Path, exists=True))
@click.option(
    "--out",
    "out_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Optional output CSV file (single input) or output directory (multiple inputs).",
)
@click.option(
    "--enabled-only/--all-ir-blocks",
    default=True,
    show_default=True,
    help="Only include enabled IR blocks.",
)
def process(input_path: Path, out_path: Path | None, enabled_only: bool) -> None:
    """Process one .hxb file or a directory of .hxb files."""
    backup_paths = _collect_backup_paths(input_path)
    output_paths = _resolve_output_paths(backup_paths, out_path)

    failures: list[tuple[Path, str]] = []
    reports: list[BackupReport] = []

    for backup_path, csv_path in zip(backup_paths, output_paths):
        try:
            report = _process_backup(backup_path, csv_path, enabled_only)
            reports.append(report)
            _print_report(report)
        except Exception as exc:  # pragma: no cover - defensive CLI boundary
            failures.append((backup_path, str(exc)))
            click.echo(f"ERROR: {backup_path}: {exc}", err=True)

    click.echo(f"Processed {len(reports)} backup file(s).")

    if failures:
        click.echo(f"Failed: {len(failures)} backup file(s).", err=True)
        raise SystemExit(1)


def _collect_backup_paths(input_path: Path) -> list[Path]:
    if input_path.is_file():
        if input_path.suffix.lower() != ".hxb":
            raise click.ClickException("Input file must have .hxb extension.")
        return [input_path]

    if not input_path.is_dir():
        raise click.ClickException("Input path must be a .hxb file or directory.")

    backups = sorted(path for path in input_path.rglob("*") if path.is_file() and path.suffix.lower() == ".hxb")
    if not backups:
        raise click.ClickException("No .hxb files found in input directory.")

    return backups


def _resolve_output_paths(backup_paths: list[Path], out_path: Path | None) -> list[Path]:
    if out_path is None:
        return [path.with_suffix(".csv") for path in backup_paths]

    if len(backup_paths) == 1:
        backup_path = backup_paths[0]
        if out_path.exists() and out_path.is_dir():
            return [out_path / f"{backup_path.stem}.csv"]
        if out_path.suffix.lower() == ".csv":
            return [out_path]
        return [out_path / f"{backup_path.stem}.csv"]

    if out_path.suffix.lower() == ".csv":
        raise click.ClickException(
            "--out cannot be a single CSV file when processing multiple backups; provide an output directory."
        )
    return [out_path / f"{path.stem}.csv" for path in backup_paths]


def _process_backup(backup_path: Path, csv_path: Path, enabled_only: bool) -> BackupReport:
    blob = read_backup(backup_path)
    streams = extract_streams(blob)
    if not streams:
        raise RuntimeError("No zlib streams could be extracted.")

    ir_catalog = build_ir_catalog(streams)
    rows, presets_scanned = extract_ir_usage_rows(
        streams=streams,
        ir_catalog=ir_catalog,
        backup_file=backup_path.name,
        enabled_only=enabled_only,
    )

    write_ir_usage_csv(rows, csv_path)
    return build_backup_report(
        backup_file=backup_path.name,
        presets_scanned=presets_scanned,
        rows=rows,
        csv_path=csv_path,
    )


def _print_report(report: BackupReport) -> None:
    click.echo(f"Backup: {report.backup_file}")
    click.echo(f"  Presets scanned: {report.presets_scanned}")
    click.echo(f"  IR blocks found: {report.ir_blocks_found}")
    click.echo(f"  Unique IR UUIDs: {report.unique_uuids}")
    click.echo(f"  Unresolved IR names: {report.unresolved_names}")
    if report.unresolved_names:
        click.echo("  WARNING: Some IR UUIDs did not have embedded INAM names.")
    click.echo(f"  CSV: {report.csv_path}")
