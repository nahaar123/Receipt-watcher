import csv
import shutil
import threading
import time

import pytest
from pypdf import PdfReader, PdfWriter

from receipt_watcher import storage
from receipt_watcher.processor import process_file
from receipt_watcher.watcher import is_candidate, run
from tests.conftest import SAMPLE, make_image, make_pdf, needs_tesseract

EXPECTED = "2026-03-14_FreshMart-Superstore_5.78.pdf"


def rows(config):
    with config.csv_path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_text_pdf(config):
    source = make_pdf(config.incoming / "scan.pdf")
    result = process_file(source, config)
    assert result == config.processed / EXPECTED
    assert result.exists() and not source.exists()
    assert rows(config)[0]["amount"] == "5.78"
    assert rows(config)[0]["source_file"] == "scan.pdf"


@needs_tesseract
def test_image_becomes_real_pdf(config):
    result = process_file(make_image(config.incoming / "photo.png"), config)
    assert result.name == EXPECTED
    assert len(PdfReader(result).pages) == 1


@needs_tesseract
def test_scanned_pdf_uses_ocr(config, tmp_path):
    from PIL import Image
    png = make_image(tmp_path / "page.png")
    source = config.incoming / "scanned.pdf"
    with Image.open(png) as image:
        image.save(source, "PDF")
    assert process_file(source, config).name == EXPECTED


@pytest.mark.parametrize("name,content", [
    ("empty.pdf", b""), ("broken.pdf", b"not a pdf"), ("broken.jpg", b"not an image"),
])
def test_unreadable_files_are_quarantined(config, name, content):
    source = config.incoming / name
    source.write_bytes(content)
    assert process_file(source, config) is None
    assert (config.failed / name).exists()
    assert (config.failed / f"{name}.error.txt").read_text().strip()
    assert not config.csv_path.exists()


def test_password_protected_pdf(config, tmp_path):
    writer = PdfWriter(clone_from=make_pdf(tmp_path / "plain.pdf"))
    writer.encrypt("secret", algorithm="RC4-128")
    writer.write(config.incoming / "locked.pdf")
    process_file(config.incoming / "locked.pdf", config)
    assert "password" in (config.failed / "locked.pdf.error.txt").read_text()


def test_duplicate_is_not_logged_twice(config, tmp_path):
    original = make_pdf(tmp_path / "a.pdf")
    for name in ("a.pdf", "b.pdf"):
        shutil.copy(original, config.incoming / name)
        process_file(config.incoming / name, config)
    assert len(rows(config)) == 1
    assert (config.failed / "b.pdf").exists()


def test_same_name_is_not_overwritten(config):
    process_file(make_pdf(config.incoming / "a.pdf"), config)
    process_file(make_pdf(config.incoming / "b.pdf", SAMPLE + "Table 4\n"), config)
    assert (config.processed / EXPECTED).exists()
    assert (config.processed / EXPECTED.replace(".pdf", "_2.pdf")).exists()


def test_csv_failure_rolls_back(config, monkeypatch):
    def locked(*args):
        raise PermissionError("CSV is open in another program")
    monkeypatch.setattr(storage, "append_expense", locked)
    source = make_pdf(config.incoming / "a.pdf")
    assert process_file(source, config) is None
    assert source.exists()
    assert not list(config.processed.iterdir())


def test_safe_merchant():
    assert storage.safe_merchant("Joe's Diner & Co. / #2") == "Joes-Diner-Co-2"
    assert storage.safe_merchant("../../") == "Unknown"


def test_candidate_filter(tmp_path):
    assert is_candidate(tmp_path / "a.JPG")
    for name in (".hidden.pdf", "a.pdf.crdownload", "notes.txt"):
        assert not is_candidate(tmp_path / name)


def test_watcher_end_to_end(config, tmp_path):
    existing = make_pdf(config.incoming / "before_start.pdf")
    dropped = make_pdf(tmp_path / "later.pdf", SAMPLE.replace("5.78", "9.99"))
    stop = threading.Event()
    thread = threading.Thread(target=run, args=(config, stop))
    thread.start()
    try:
        time.sleep(0.5)
        shutil.copy(dropped, config.incoming / "later.pdf")
        deadline = time.time() + 15
        while time.time() < deadline and len(list(config.processed.glob("*.pdf"))) < 2:
            time.sleep(0.1)
    finally:
        stop.set()
        thread.join(timeout=10)
    assert not existing.exists()
    assert sorted(r["amount"] for r in rows(config)) == ["5.78", "9.99"]
