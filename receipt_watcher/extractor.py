"""Get plain text out of PDFs and images."""

from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageOps
from pypdf import PdfReader

from .config import IMAGE_EXTENSIONS, Config
from .exceptions import UnreadableFileError

MIN_TEXT_CHARS = 20  # fewer than this means the PDF is probably a scan
OCR_TIMEOUT = 120


def extract_text(path: Path, config: Config) -> str:
    """Return the text of a receipt, or raise UnreadableFileError."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            text = _from_pdf(path, config)
        elif suffix in IMAGE_EXTENSIONS:
            with Image.open(path) as image:
                text = _ocr(image, config)
        else:
            raise UnreadableFileError(f"Unsupported file type: {suffix or '(none)'}")
    except UnreadableFileError:
        raise
    except pytesseract.TesseractNotFoundError:
        raise  # a setup problem, not a bad receipt
    except Exception as exc:  # parser libraries raise many different types
        raise UnreadableFileError(f"Could not read file: {exc}") from exc

    if not text.strip():
        raise UnreadableFileError("No text found in file")
    return text


def _from_pdf(path: Path, config: Config) -> str:
    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise UnreadableFileError("PDF is password protected")
    text = "\n".join(page.extract_text() or "" for page in reader.pages[: config.max_pages])
    if len(text.strip()) >= MIN_TEXT_CHARS:
        return text

    # Scanned PDF: render each page and OCR it.
    document = pdfium.PdfDocument(path)
    try:
        pages = []
        for index in range(min(len(document), config.max_pages)):
            image = document[index].render(scale=300 / 72).to_pil()
            pages.append(_ocr(image, config))
        return "\n".join(pages)
    finally:
        document.close()


def _ocr(image: Image.Image, config: Config) -> str:
    prepared = ImageOps.exif_transpose(image).convert("L")  # fix phone rotation
    if prepared.width < 1000:  # small images OCR badly
        factor = 1000 / prepared.width
        prepared = prepared.resize((1000, round(prepared.height * factor)))
    return pytesseract.image_to_string(
        prepared, lang=config.ocr_lang, config="--psm 4", timeout=OCR_TIMEOUT
    )
