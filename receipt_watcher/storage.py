"""File naming, moving and the CSV ledger."""

import csv
import hashlib
import re
import shutil
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps, ImageSequence

from .parser import Receipt

CSV_FIELDS = ["date", "merchant", "amount", "filename", "source_file", "sha256", "processed_at"]


def safe_merchant(merchant: str, max_length: int = 40) -> str:
    """Make a merchant name safe for file names on Windows, macOS and Linux."""
    cleaned = re.sub(r"['’]", "", merchant)
    cleaned = re.sub(r"[^\w]+", "-", cleaned).replace("_", "-")
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    return cleaned[:max_length].rstrip("-") or "Unknown"


def unique_path(folder: Path, name: str) -> Path:
    """Return a path in folder that does not exist yet (adds _2, _3, ...)."""
    candidate = folder / name
    stem, suffix = candidate.stem, candidate.suffix
    counter = 2
    while candidate.exists():
        candidate = folder / f"{stem}_{counter}{suffix}"
        counter += 1
    return candidate


def target_name(receipt: Receipt) -> str:
    return f"{receipt.date:%Y-%m-%d}_{safe_merchant(receipt.merchant)}_{receipt.amount:.2f}.pdf"


def save_as_pdf(source: Path, destination: Path) -> None:
    """Copy a PDF, or convert an image to a real PDF. The source is kept."""
    try:
        if source.suffix.lower() == ".pdf":
            shutil.copy2(source, destination)
            return
        with Image.open(source) as image:
            pages = [ImageOps.exif_transpose(frame.copy()).convert("RGB")
                     for frame in ImageSequence.Iterator(image)]
        pages[0].save(destination, "PDF", save_all=True, append_images=pages[1:])
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def already_logged(csv_path: Path, sha256: str) -> bool:
    if not csv_path.exists():
        return False
    with csv_path.open(newline="", encoding="utf-8") as handle:
        return any(row.get("sha256") == sha256 for row in csv.DictReader(handle))


def _no_formula(value: str) -> str:
    """Stop spreadsheet apps from running OCR'd text as a formula."""
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def append_expense(csv_path: Path, receipt: Receipt, filename: str,
                   source_file: str, sha256: str) -> None:
    is_new = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow({
            "date": receipt.date.isoformat(),
            "merchant": _no_formula(receipt.merchant),
            "amount": f"{receipt.amount:.2f}",
            "filename": filename,
            "source_file": _no_formula(source_file),
            "sha256": sha256,
            "processed_at": datetime.now().isoformat(timespec="seconds"),
        })
