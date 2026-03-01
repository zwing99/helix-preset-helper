# helix-hxb

Generate IR usage reports from Line 6 Helix `.hxb` backups.

## Usage

Run on a single backup:

```bash
uv run helix-hxb process /path/to/HelixBackup.hxb
```

Default output is a sidecar CSV with the same basename:

- `/path/to/HelixBackup.hxb` -> `/path/to/HelixBackup.csv`

Run on a directory (recursively processes all `.hxb` files):

```bash
uv run helix-hxb process /path/to/backups
```

When processing a directory, each backup gets its own CSV beside the input file by default.

Override output with `--out`:

```bash
# Single input: explicit CSV filename
uv run helix-hxb process /path/to/HelixBackup.hxb --out /tmp/my-report.csv

# Single input: output directory
uv run helix-hxb process /path/to/HelixBackup.hxb --out /tmp/reports
# writes /tmp/reports/HelixBackup.csv

# Multiple inputs: output directory required
uv run helix-hxb process /path/to/backups --out /tmp/reports
```

Control block filtering:

```bash
# Default: only enabled IR blocks
uv run helix-hxb process /path/to/HelixBackup.hxb --enabled-only

# Include all IR blocks
uv run helix-hxb process /path/to/HelixBackup.hxb --all-ir-blocks
```

## What The CSV Contains

One row per IR block usage:

- backup file, setlist, preset index/name
- DSP path and block name
- model, block `Index`, and `table_slot` (`Index - 1`)
- resolved IR UUID
- resolved IR name from embedded WAV metadata (`LIST/INFO/INAM`)
- output IR filename (`<name>.wav` or `<uuid>.wav` fallback)

## Install / Dev

Install dependencies:

```bash
uv sync
```

Run tests:

```bash
uv run pytest
```

## License

MIT. See [LICENSE](LICENSE).
