import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas

from receipt_watcher.config import Config

SAMPLE = """FreshMart Superstore
12 Main Boulevard
Date: 14/03/2026
Milk 2 x 1.50          3.00
Bread                  2.25
Subtotal               5.25
Tax 10%                0.53
TOTAL                  5.78
Thank you
"""

needs_tesseract = pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="Tesseract is not installed")


@pytest.fixture
def config(tmp_path):
    cfg = Config(tmp_path, stable_seconds=0.2, stable_timeout=5)
    cfg.ensure_dirs()
    return cfg


def make_pdf(path, text=SAMPLE):
    pdf = canvas.Canvas(str(path))
    pdf.setFont("Courier", 12)
    for i, line in enumerate(text.splitlines()):
        pdf.drawString(50, 780 - i * 18, line)
    pdf.save()
    return path


def make_image(path, text=SAMPLE):
    image = Image.new("RGB", (1200, 900), "white")
    ImageDraw.Draw(image).multiline_text(
        (60, 60), text, fill="black", font=ImageFont.load_default(size=36), spacing=16)
    image.save(path)
    return path
