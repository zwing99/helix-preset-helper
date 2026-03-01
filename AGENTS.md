# AGENTS.md

## Purpose
This project extracts and reports impulse response (IR) usage from Line 6 Helix `.hxb` backup files.

## Runtime / Tooling Standards
- Python version target for `uv`: `3.13` (set in `.python-version`).
- Dependency management and execution should use `uv`.
- Primary test command: `uv run pytest`.

## Non-Negotiable Edit Rule
- After every code edit, run `uv run pytest` before finishing work.
- Do not skip tests after edits unless explicitly instructed by the user.

## Project Learnings (Format + Mapping)
- `.hxb` contains multiple zlib streams.
- Streams include:
  - JSON payloads (global/settings/setlists/favorites metadata)
  - RIFF/WAV payloads for embedded IR assets
- Embedded IR display names are stored in WAV metadata at `LIST/INFO/INAM`.
- Canonical IR UUID mapping rule:
  - `uuid = md5(<WAV data chunk bytes>)`
- IR block detection rule:
  - Block `@model` containing `ImpulseResponse` is treated as an IR block.
- IR UUID resolution precedence:
  1. Use block `@uuid` when present/non-empty.
  2. Fallback to `tone.irUuidTable[f"{Index-1:03d}"]`.
- Slot/index relationship:
  - `table_slot = Index - 1`
  - Example validated in real backup: `DH 2X12 Green 545 3-4in` appears at table slot `023` and used by blocks with `Index=24`.

## CLI Behavior Standards
- Command entrypoint: `helix-hxb process`.
- Input supports single `.hxb` file or directory (recursive `.hxb` discovery).
- Output behavior:
  - Default: sidecar CSV next to each input (`MyBackup.hxb` -> `MyBackup.csv`).
  - `--out` with single file:
    - `.csv` path: write exactly that file.
    - directory path: write `<dir>/<input_stem>.csv`.
  - `--out` with multiple inputs: must be a directory.
- Output artifact policy:
  - Persist only CSV output files by default (no unpacked stream artifact files).

## CSV Contract
Each row represents one IR block usage with these fields:
- `backup_file`
- `setlist_name`
- `preset_index`
- `preset_name`
- `dsp_path`
- `block_name`
- `model`
- `block_index`
- `table_slot`
- `resolved_uuid`
- `ir_name`
- `ir_filename`

Fallback rule when name is missing:
- Keep row.
- Set `ir_name` to empty string.
- Set `ir_filename` to `<uuid>.wav`.

## Testing Standards
- Keep both synthetic and real-backup regression coverage.
- Real backup regression should continue validating:
  - embedded IR name extraction
  - slot/index mapping integrity
- If test fixtures are unavailable, skip tests explicitly and clearly.
