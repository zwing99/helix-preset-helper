from __future__ import annotations

import hashlib
import json
import zlib

from helix_hxb.parser import (
    build_ir_catalog,
    classify_payload,
    extract_ir_usage_rows,
    extract_streams,
    parse_riff_wav_metadata,
    resolve_block_uuid,
)


def _build_riff_wav(ir_name: str, data_bytes: bytes) -> bytes:
    fmt_body = (
        b"\x01\x00"  # PCM
        b"\x01\x00"  # mono
        b"\x44\xAC\x00\x00"  # sample rate
        b"\x88\x58\x01\x00"  # byte rate
        b"\x02\x00"  # block align
        b"\x10\x00"  # bits/sample
    )
    fmt_chunk = b"fmt " + len(fmt_body).to_bytes(4, "little") + fmt_body

    data_chunk = b"data" + len(data_bytes).to_bytes(4, "little") + data_bytes
    if len(data_bytes) % 2:
        data_chunk += b"\x00"

    inam_bytes = ir_name.encode("utf-8") + b"\x00"
    inam_chunk = b"INAM" + len(inam_bytes).to_bytes(4, "little") + inam_bytes
    if len(inam_bytes) % 2:
        inam_chunk += b"\x00"

    list_payload = b"INFO" + inam_chunk
    list_chunk = b"LIST" + len(list_payload).to_bytes(4, "little") + list_payload
    if len(list_payload) % 2:
        list_chunk += b"\x00"

    riff_size = 4 + len(fmt_chunk) + len(data_chunk) + len(list_chunk)
    return b"RIFF" + riff_size.to_bytes(4, "little") + b"WAVE" + fmt_chunk + data_chunk + list_chunk


def _build_setlist_json(ir_uuid: str, include_block_uuid: bool = False) -> bytes:
    block: dict[str, object] = {
        "@model": "HD2_ImpulseResponse1024",
        "@enabled": True,
        "Index": 24,
    }
    if include_block_uuid:
        block["@uuid"] = ir_uuid

    doc = {
        "data": {
            "meta": {"name": "SETLIST"},
            "presets": [
                {
                    "meta": {"name": "Preset A"},
                    "tone": {
                        "irUuidTable": {"023": ir_uuid},
                        "dsp0": {"block1": block},
                    },
                }
            ],
        }
    }
    return json.dumps(doc).encode("utf-8")


def test_extract_streams_and_catalog_from_synthetic_hxb() -> None:
    ir_name = "DH 2X12 Green 545 3-4in"
    data_bytes = b"\x11\x22\x33\x44" * 128
    riff = _build_riff_wav(ir_name, data_bytes)
    uuid = hashlib.md5(data_bytes).hexdigest()

    blob = b"AF6L" + (b"\x00" * 40) + zlib.compress(riff) + zlib.compress(_build_setlist_json(uuid))

    streams = extract_streams(blob)
    assert len(streams) == 2
    assert classify_payload(streams[0].payload) == "riff_wav"
    assert classify_payload(streams[1].payload) == "json"

    catalog = build_ir_catalog(streams)
    assert catalog[uuid] == ir_name


def test_parse_riff_wav_metadata_extracts_inam_and_data() -> None:
    ir_name = "Example IR"
    data_bytes = b"\xAA\xBB\xCC" * 64
    riff = _build_riff_wav(ir_name, data_bytes)

    parsed_data, parsed_name = parse_riff_wav_metadata(riff)
    assert parsed_data == data_bytes
    assert parsed_name == ir_name


def test_resolve_block_uuid_precedence_and_fallback() -> None:
    block_with_uuid = {"Index": 24, "@uuid": "from-block"}
    table = {"023": "from-table"}

    resolved, slot, index = resolve_block_uuid(block_with_uuid, table)
    assert resolved == "from-block"
    assert slot == "023"
    assert index == 24

    block_without_uuid = {"Index": 24}
    resolved2, slot2, index2 = resolve_block_uuid(block_without_uuid, table)
    assert resolved2 == "from-table"
    assert slot2 == "023"
    assert index2 == 24


def test_extract_ir_usage_rows_uses_index_minus_one_slot() -> None:
    ir_name = "Slot check"
    data_bytes = b"\x99" * 256
    riff = _build_riff_wav(ir_name, data_bytes)
    uuid = hashlib.md5(data_bytes).hexdigest()

    blob = b"AF6L" + (b"\x00" * 20) + zlib.compress(riff) + zlib.compress(_build_setlist_json(uuid))
    streams = extract_streams(blob)
    catalog = build_ir_catalog(streams)

    rows, presets_scanned = extract_ir_usage_rows(
        streams=streams,
        ir_catalog=catalog,
        backup_file="synthetic.hxb",
        enabled_only=True,
    )

    assert presets_scanned == 1
    assert len(rows) == 1
    row = rows[0]
    assert row.block_index == 24
    assert row.table_slot == "023"
    assert row.resolved_uuid == uuid
    assert row.ir_name == ir_name
