from __future__ import annotations

import os
from pathlib import Path

import pytest

from helix_hxb.parser import build_ir_catalog, extract_ir_usage_rows, extract_streams, read_backup

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_REAL_BACKUP_ENV = os.environ.get("HELIX_REAL_BACKUP", "").strip()
if _REAL_BACKUP_ENV:
    REAL_BACKUP = Path(_REAL_BACKUP_ENV).expanduser()
else:
    candidates = (
        PROJECT_ROOT / "helix-feb2026.hxb",
        PROJECT_ROOT / "Helix Floor Backup 2026-Feb-15(1).hxb",
    )
    REAL_BACKUP = next((candidate for candidate in candidates if candidate.exists()), candidates[0])

TARGET_NAME = "DH 2X12 Green 545 3-4in"


@pytest.mark.skipif(not REAL_BACKUP.exists(), reason="Real backup fixture not available")
def test_real_backup_contains_expected_ir_name_and_slot_mapping() -> None:
    blob = read_backup(REAL_BACKUP)
    streams = extract_streams(blob)
    catalog = build_ir_catalog(streams)

    target_uuids = [uuid for uuid, name in catalog.items() if name == TARGET_NAME]
    assert target_uuids, "Expected embedded IR name was not found in RIFF INAM metadata"
    target_uuid = target_uuids[0]

    rows, _ = extract_ir_usage_rows(
        streams=streams,
        ir_catalog=catalog,
        backup_file=REAL_BACKUP.name,
        enabled_only=False,
    )

    matches = [
        row
        for row in rows
        if row.resolved_uuid == target_uuid and row.ir_name == TARGET_NAME and row.table_slot == "023" and row.block_index == 24
    ]
    assert matches, "Expected UUID/name mapping was not observed at table slot 023 and block Index 24"
