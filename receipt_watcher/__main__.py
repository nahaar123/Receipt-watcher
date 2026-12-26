"""Command line entry point: python -m receipt_watcher"""

import argparse
import logging
from pathlib import Path

import pytesseract

from .config import Config
from .processor import process_file
from .watcher import run, scan_existing


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(prog="receipt_watcher", description=__doc__)
    cli.add_argument("--base-dir", type=Path, default=Path.cwd(),
                     help="folder that holds incoming_receipts/, processed/ and expenses.csv")
    cli.add_argument("--date-order", choices=["DMY", "MDY"], default="DMY",
                     help="how to read dates like 03/04/2026 (default: DMY)")
    cli.add_argument("--lang", default="eng", help="Tesseract language, e.g. eng+deu")
    cli.add_argument("--tesseract-cmd", help="path to the tesseract executable")
    cli.add_argument("--once", action="store_true", help="process waiting files, then exit")
    cli.add_argument("--verbose", action="store_true")
    args = cli.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    if args.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = args.tesseract_cmd
    try:
        pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError:
        logging.error("Tesseract is not installed or not on PATH. See README.md.")
        return 2

    config = Config(args.base_dir.resolve(), date_order=args.date_order, ocr_lang=args.lang)
    if args.once:
        config.ensure_dirs()
        for path in scan_existing(config):
            process_file(path, config)
    else:
        run(config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
