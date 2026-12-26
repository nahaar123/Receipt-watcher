# Receipt Watcher

Drop a receipt (PDF or photo) into a folder and get a tidy, renamed PDF and a new row in your expense sheet.

```
incoming_receipts/IMG_4821.jpg
        │
        ├─► processed/2026-03-14_FreshMart-Superstore_5.78.pdf
        └─► expenses.csv  (new row)
```

Everything runs locally. No receipt data leaves your computer.

## Features

- Watches a folder with [`watchdog`](https://pypi.org/project/watchdog/), and also processes files already waiting at startup
- Reads text PDFs directly and uses Tesseract OCR for photos and scanned PDFs
- Extracts date, merchant and total
- Converts images to real PDFs
- Waits for files to finish copying
- Skips exact duplicate files and never overwrites an existing file
- Moves bad files to `failed/` with a note explaining why

## Requirements

- Python 3.10 or newer
- [Tesseract OCR](https://github.com/tesseract-ocr/tesseract):

| System | Command |
|---|---|
| Ubuntu / Debian | `sudo apt install tesseract-ocr` |
| macOS | `brew install tesseract` |
| Windows | Use the [UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki), then add it to PATH or pass `--tesseract-cmd` |

Poppler is **not** required.

## Installation

From the project folder:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```bash
python -m receipt_watcher
```

The folders are created on first run. Drop files into `incoming_receipts/` and press `Ctrl+C` to stop.

| Option | Meaning | Default |
|---|---|---|
| `--base-dir PATH` | Where the folders and CSV live | current folder |
| `--date-order DMY\|MDY` | How to read `03/04/2026` | `DMY` (3 April) |
| `--lang CODE` | Tesseract language(s), e.g. `eng+deu` | `eng` |
| `--tesseract-cmd PATH` | Location of the Tesseract program | found on PATH |
| `--once` | Process waiting files and exit (for cron or Task Scheduler) | off |
| `--verbose` | Debug logging | off |

> **US receipts:** use `--date-order MDY`. A date such as `25/03/2026` is unambiguous and is read correctly either way.

Supported input: `.pdf .png .jpg .jpeg .tif .tiff .bmp .webp`. HEIC (the iPhone default) is not supported, so export those as JPEG. Other file types are ignored.

## Output

`expenses.csv`:

```csv
date,merchant,amount,filename,source_file,sha256,processed_at
2026-03-14,FreshMart Superstore,5.78,2026-03-14_FreshMart-Superstore_5.78.pdf,IMG_4821.jpg,9f2c…,2026-03-15T10:22:04
```

The amount has no currency symbol, so keep one currency per CSV (use separate `--base-dir` folders otherwise). `sha256` identifies duplicate files.

## When something goes wrong

| Situation | What happens |
|---|---|
| Corrupt, empty, password-protected or blank file | Moved to `failed/` with `<name>.error.txt` |
| Date, merchant or total not found | Moved to `failed/`, and the note names the missing field |
| Same file added twice | Second copy moved to `failed/` as a duplicate |
| CSV open in Excel, disk full, OCR language missing | File stays in `incoming_receipts/`; fix the problem and restart |

To retry a failed file, move it back into `incoming_receipts/`. To reprocess a logged file, delete its CSV row first.

## Accuracy and limits

Parsing is rule-based, so **check the CSV before using it for accounting or tax**.

- **Total:** taken from a line labelled *Grand Total*, *Total Due*, *Amount Due*, *Net Amount*, *Total* and similar. It never guesses the largest number.
- **Merchant:** the first name-like line near the top. A logo or slogan can mislead it.
- **Date:** the first valid date, preferring lines that say "Date". Due and expiry dates are skipped.
- **Photos:** use a flat, well-lit, in-focus shot. Handwriting is unreliable.
- A photo of a receipt you already logged is a different file, so it is not detected as a duplicate.
- Negative totals (refunds) are not supported.

## Project structure

```
receipt_watcher/
├── __main__.py     # command line
├── config.py       # settings and folder paths
├── watcher.py      # folder events, queue, file stability
├── processor.py    # pipeline and error handling
├── extractor.py    # PDF text and OCR
├── parser.py       # date, merchant, total (pure functions)
├── storage.py      # naming, PDF conversion, CSV
└── exceptions.py
tests/
```

To support a new receipt layout, edit the patterns in `parser.py` and add a case to `tests/test_parser.py`.

## Testing

```bash
pip install -r requirements-dev.txt
pytest
```

OCR tests are skipped if Tesseract is not installed.

## Privacy

`.gitignore` excludes the receipt folders and `expenses.csv`. If you use a different `--base-dir` inside the repository, add it too.

## License

[MIT](LICENSE)
