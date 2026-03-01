from __future__ import annotations

import hashlib
import json
import zlib
from pathlib import Path

from click.testing import CliRunner

from helix_hxb.cli import cli


def _build_riff_wav(ir_name: str, data_bytes: bytes) -> bytes:
    fmt_body = (
        b"\x01\x00"
        b"\x01\x00"
        b"\x44\xAC\x00\x00"
        b"\x88\x58\x01\x00"
        b"\x02\x00"
        b"\x10\x00"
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


def _build_hxb(ir_name: str) -> bytes:
    data_bytes = (ir_name.encode("utf-8") + b"-data") * 20
    uuid = hashlib.md5(data_bytes).hexdigest()
    riff = _build_riff_wav(ir_name, data_bytes)

    preset_doc = {
        "data": {
            "meta": {"name": "SETLIST"},
            "presets": [
                {
                    "meta": {"name": "Preset 1"},
                    "tone": {
                        "irUuidTable": {"023": uuid},
                        "dsp0": {
                            "block1": {
                                "@model": "HD2_ImpulseResponse1024",
                                "@enabled": True,
                                "Index": 24,
                            }
                        },
                    },
                }
            ],
        }
    }

    return b"AF6L" + (b"\x00" * 16) + zlib.compress(riff) + zlib.compress(json.dumps(preset_doc).encode("utf-8"))


def test_cli_process_directory(tmp_path: Path) -> None:
    input_dir = tmp_path / "inputs"
    output_dir = tmp_path / "out"
    input_dir.mkdir()

    backup_a = input_dir / "a.hxb"
    backup_b = input_dir / "b.hxb"
    backup_a.write_bytes(_build_hxb("IR A"))
    backup_b.write_bytes(_build_hxb("IR B"))

    runner = CliRunner()
    result = runner.invoke(cli, ["process", str(input_dir), "--out", str(output_dir)])

    assert result.exit_code == 0, result.output
    assert (output_dir / "a.csv").exists()
    assert (output_dir / "b.csv").exists()
    assert not (output_dir / "a").exists()
    assert not (output_dir / "b").exists()
    assert "Processed 2 backup file(s)." in result.output


def test_cli_default_writes_sidecar_csv(tmp_path: Path) -> None:
    backup = tmp_path / "single.hxb"
    backup.write_bytes(_build_hxb("IR A"))

    runner = CliRunner()
    result = runner.invoke(cli, ["process", str(backup)])

    assert result.exit_code == 0, result.output
    assert (tmp_path / "single.csv").exists()


def test_cli_single_file_out_override(tmp_path: Path) -> None:
    backup = tmp_path / "single.hxb"
    backup.write_bytes(_build_hxb("IR A"))
    target = tmp_path / "custom-name.csv"

    runner = CliRunner()
    result = runner.invoke(cli, ["process", str(backup), "--out", str(target)])

    assert result.exit_code == 0, result.output
    assert target.exists()


def test_cli_multi_input_rejects_single_csv_out(tmp_path: Path) -> None:
    input_dir = tmp_path / "inputs"
    input_dir.mkdir()
    (input_dir / "a.hxb").write_bytes(_build_hxb("IR A"))
    (input_dir / "b.hxb").write_bytes(_build_hxb("IR B"))
    out_file = tmp_path / "all.csv"

    runner = CliRunner()
    result = runner.invoke(cli, ["process", str(input_dir), "--out", str(out_file)])

    assert result.exit_code != 0
    assert "cannot be a single CSV file" in result.output
