"""The pipeline for one file: extract, parse, file away, log."""

import logging
import shutil
from pathlib import Path

from . import storage
from .config import Config
from .exceptions import ReceiptError, UnreadableFileError
from .extractor import extract_text
from .parser import parse_receipt

log = logging.getLogger(__name__)


def process_file(path: Path, config: Config) -> Path | None:
    """Process one receipt.

    Returns the new path on success. Returns None if the file was rejected
    (moved to failed/) or hit a temporary problem (left in incoming/).
    """
    if not path.is_file():
        return None
    try:
        return _process(path, config)
    except ReceiptError as exc:
        _reject(path, config, str(exc))
    except Exception:
        # Disk full, CSV open in Excel, Tesseract missing: not the file's fault.
        log.exception("Could not process %s; left in incoming for retry", path.name)
    return None


def _process(path: Path, config: Config) -> Path:
    if path.stat().st_size == 0:
        raise UnreadableFileError("File is empty")

    sha256 = storage.file_hash(path)
    if storage.already_logged(config.csv_path, sha256):
        raise ReceiptError("Duplicate: this exact file is already in expenses.csv")

    receipt = parse_receipt(extract_text(path, config), config.date_order)
    destination = storage.unique_path(config.processed, storage.target_name(receipt))
    storage.save_as_pdf(path, destination)
    try:
        storage.append_expense(config.csv_path, receipt, destination.name, path.name, sha256)
    except Exception:
        destination.unlink(missing_ok=True)  # roll back; the original is untouched
        raise
    path.unlink()
    log.info("%s -> %s", path.name, destination.name)
    return destination


def _reject(path: Path, config: Config, reason: str) -> None:
    log.warning("Rejected %s: %s", path.name, reason)
    try:
        destination = storage.unique_path(config.failed, path.name)
        shutil.move(path, destination)
        destination.with_name(destination.name + ".error.txt").write_text(
            reason + "\n", encoding="utf-8")
    except OSError:
        log.exception("Could not move %s to the failed folder", path.name)
