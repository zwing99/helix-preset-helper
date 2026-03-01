from __future__ import annotations

import hashlib
import io
import json
import re
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_ZLIB_HEADERS = (b"\x78\x01", b"\x78\x5e", b"\x78\x9c", b"\x78\xda")


@dataclass(frozen=True)
class StreamPayload:
    index: int
    offset: int
    compressed_size: int
    payload: bytes
    payload_type: str


@dataclass(frozen=True)
class IRUsageRow:
    backup_file: str
    setlist_name: str
    preset_index: int
    preset_name: str
    dsp_path: str
    block_name: str
    model: str
    block_index: int | None
    table_slot: str
    resolved_uuid: str
    ir_name: str
    ir_filename: str


def read_backup(path: Path) -> bytes:
    return path.read_bytes()


def extract_streams(blob: bytes) -> list[StreamPayload]:
    candidate_offsets = _find_candidate_offsets(blob)
    if not candidate_offsets:
        return []

    streams: list[StreamPayload] = []
    pos = candidate_offsets[0]
    stream_index = 0

    while True:
        found = _find_next_valid_stream(blob, candidate_offsets, pos)
        if found is None:
            break

        offset, consumed, payload = found
        payload_type = classify_payload(payload)
        streams.append(
            StreamPayload(
                index=stream_index,
                offset=offset,
                compressed_size=consumed,
                payload=payload,
                payload_type=payload_type,
            )
        )
        stream_index += 1
        pos = offset + consumed
        if pos >= len(blob):
            break

    return streams


def classify_payload(payload: bytes) -> str:
    if payload.startswith(b"RIFF") and payload[8:12] == b"WAVE":
        return "riff_wav"
    if parse_json_payload(payload) is not None:
        return "json"
    return "binary"


def parse_json_payload(payload: bytes) -> Any | None:
    stripped = payload.lstrip()
    if not stripped or stripped[:1] not in (b"{", b"["):
        return None

    try:
        return json.loads(stripped.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def parse_riff_wav_metadata(payload: bytes) -> tuple[bytes | None, str]:
    if not (payload.startswith(b"RIFF") and payload[8:12] == b"WAVE"):
        return None, ""

    data_chunk: bytes | None = None
    inam = ""
    reader = io.BytesIO(payload)
    reader.seek(12)

    while True:
        header = reader.read(8)
        if len(header) < 8:
            break
        chunk_id = header[:4]
        chunk_size = int.from_bytes(header[4:8], "little")
        chunk_data = reader.read(chunk_size)
        if len(chunk_data) < chunk_size:
            break
        if chunk_id == b"data" and data_chunk is None:
            data_chunk = chunk_data
        elif chunk_id == b"LIST" and len(chunk_data) >= 4 and chunk_data[:4] == b"INFO":
            inam = _parse_inam_from_info_list(chunk_data) or inam

        if chunk_size & 1:
            reader.seek(1, io.SEEK_CUR)

    return data_chunk, inam


def build_ir_catalog(streams: list[StreamPayload]) -> dict[str, str]:
    catalog: dict[str, str] = {}
    for stream in streams:
        if stream.payload_type != "riff_wav":
            continue
        data_chunk, inam = parse_riff_wav_metadata(stream.payload)
        if data_chunk is None:
            continue

        uuid = hashlib.md5(data_chunk).hexdigest()
        if uuid not in catalog:
            catalog[uuid] = inam
        elif not catalog[uuid] and inam:
            catalog[uuid] = inam

    return catalog


def extract_ir_usage_rows(
    streams: list[StreamPayload],
    ir_catalog: dict[str, str],
    backup_file: str,
    enabled_only: bool,
) -> tuple[list[IRUsageRow], int]:
    rows: list[IRUsageRow] = []
    presets_scanned = 0

    for stream in streams:
        if stream.payload_type != "json":
            continue

        doc = parse_json_payload(stream.payload)
        if not isinstance(doc, dict):
            continue

        data = doc.get("data")
        if not isinstance(data, dict):
            continue

        presets = data.get("presets")
        if not isinstance(presets, list):
            continue

        setlist_name = _safe_name(data.get("meta"), "name")

        for preset_index, preset in enumerate(presets):
            if not isinstance(preset, dict):
                continue

            presets_scanned += 1
            preset_name = _safe_name(preset.get("meta"), "name")

            tone = preset.get("tone")
            if not isinstance(tone, dict):
                continue

            ir_uuid_table = tone.get("irUuidTable")
            if not isinstance(ir_uuid_table, dict):
                ir_uuid_table = {}

            for dsp_path in ("dsp0", "dsp1"):
                dsp = tone.get(dsp_path)
                if not isinstance(dsp, dict):
                    continue

                for block_name, block in dsp.items():
                    if not isinstance(block, dict):
                        continue

                    model = block.get("@model")
                    if not isinstance(model, str) or "ImpulseResponse" not in model:
                        continue

                    if enabled_only and block.get("@enabled") is False:
                        continue

                    resolved_uuid, table_slot, block_index = resolve_block_uuid(block, ir_uuid_table)
                    if not resolved_uuid:
                        continue

                    ir_name = ir_catalog.get(resolved_uuid, "")
                    ir_filename = to_ir_filename(ir_name, resolved_uuid)

                    rows.append(
                        IRUsageRow(
                            backup_file=backup_file,
                            setlist_name=setlist_name,
                            preset_index=preset_index,
                            preset_name=preset_name,
                            dsp_path=dsp_path,
                            block_name=str(block_name),
                            model=model,
                            block_index=block_index,
                            table_slot=table_slot,
                            resolved_uuid=resolved_uuid,
                            ir_name=ir_name,
                            ir_filename=ir_filename,
                        )
                    )

    return rows, presets_scanned


def resolve_block_uuid(block: dict[str, Any], ir_uuid_table: dict[str, Any]) -> tuple[str, str, int | None]:
    block_index: int | None
    index_value = block.get("Index")
    block_index = index_value if isinstance(index_value, int) else None

    table_slot = ""
    table_uuid = ""

    if block_index is not None:
        slot_number = block_index - 1
        if slot_number >= 0:
            table_slot = f"{slot_number:03d}"
            table_candidate = ir_uuid_table.get(table_slot)
            if isinstance(table_candidate, str):
                table_uuid = table_candidate

    block_uuid = block.get("@uuid")
    if isinstance(block_uuid, str) and block_uuid:
        return block_uuid, table_slot, block_index

    if table_uuid:
        return table_uuid, table_slot, block_index

    return "", table_slot, block_index


def to_ir_filename(ir_name: str, uuid: str) -> str:
    clean = sanitize_filename_base(ir_name)
    if clean:
        return f"{clean}.wav"
    return f"{uuid}.wav"


def sanitize_filename_base(name: str) -> str:
    if not name:
        return ""
    value = re.sub(r"\s+", " ", name.strip())
    value = re.sub(r"[^A-Za-z0-9._ -]+", "_", value)
    value = value.replace(" ", "_").strip("._")
    return value


def _find_candidate_offsets(blob: bytes) -> list[int]:
    offsets: set[int] = set()
    for header in _ZLIB_HEADERS:
        offsets.update(match.start() for match in re.finditer(re.escape(header), blob))
    return sorted(offsets)


def _find_next_valid_stream(
    blob: bytes, candidate_offsets: list[int], pos: int
) -> tuple[int, int, bytes] | None:
    for offset in candidate_offsets:
        if offset < pos:
            continue
        try:
            decomp = zlib.decompressobj()
            payload = decomp.decompress(blob[offset:])
            consumed = len(blob[offset:]) - len(decomp.unused_data)
        except zlib.error:
            continue

        if consumed <= 0 or not payload:
            continue

        return offset, consumed, payload

    return None


def _parse_inam_from_info_list(info_list_chunk: bytes) -> str:
    reader = io.BytesIO(info_list_chunk)
    reader.seek(4)
    while True:
        header = reader.read(8)
        if len(header) < 8:
            break
        sub_id = header[:4]
        sub_size = int.from_bytes(header[4:8], "little")
        sub_data = reader.read(sub_size)
        if len(sub_data) < sub_size:
            break
        if sub_id == b"INAM":
            return sub_data.rstrip(b"\x00").decode("utf-8", errors="ignore")

        if sub_size & 1:
            reader.seek(1, io.SEEK_CUR)

    return ""


def _safe_name(obj: Any, key: str) -> str:
    if isinstance(obj, dict):
        value = obj.get(key)
        if isinstance(value, str):
            return value
    return ""
