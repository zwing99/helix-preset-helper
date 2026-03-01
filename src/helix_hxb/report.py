from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from .parser import IRUsageRow


@dataclass(frozen=True)
class BackupReport:
    backup_file: str
    presets_scanned: int
    ir_blocks_found: int
    unique_uuids: int
    unresolved_names: int
    csv_path: Path

def write_ir_usage_csv(rows: list[IRUsageRow], path: Path) -> None:
    fieldnames = [
        "backup_file",
        "setlist_name",
        "preset_index",
        "preset_name",
        "dsp_path",
        "block_name",
        "model",
        "block_index",
        "table_slot",
        "resolved_uuid",
        "ir_name",
        "ir_filename",
    ]

    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                "backup_file": row.backup_file,
                "setlist_name": row.setlist_name,
                "preset_index": row.preset_index,
                "preset_name": row.preset_name,
                "dsp_path": row.dsp_path,
                "block_name": row.block_name,
                "model": row.model,
                "block_index": "" if row.block_index is None else row.block_index,
                "table_slot": row.table_slot,
                "resolved_uuid": row.resolved_uuid,
                "ir_name": row.ir_name,
                "ir_filename": row.ir_filename,
            }
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(buffer.getvalue(), encoding="utf-8")


def build_backup_report(
    backup_file: str,
    presets_scanned: int,
    rows: list[IRUsageRow],
    csv_path: Path,
) -> BackupReport:
    unique_uuids = len({row.resolved_uuid for row in rows})
    unresolved_names = sum(1 for row in rows if not row.ir_name)
    return BackupReport(
        backup_file=backup_file,
        presets_scanned=presets_scanned,
        ir_blocks_found=len(rows),
        unique_uuids=unique_uuids,
        unresolved_names=unresolved_names,
        csv_path=csv_path,
    )
