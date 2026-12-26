"""Runtime settings."""

from dataclasses import dataclass
from pathlib import Path

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"})
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf"}


@dataclass(frozen=True)
class Config:
    base_dir: Path
    date_order: str = "DMY"        # how to read 03/04/2026: "DMY" or "MDY"
    ocr_lang: str = "eng"
    stable_seconds: float = 1.0    # file size must stay unchanged this long
    stable_timeout: float = 60.0
    max_pages: int = 10            # limit on pages read per PDF

    @property
    def incoming(self) -> Path:
        return self.base_dir / "incoming_receipts"

    @property
    def processed(self) -> Path:
        return self.base_dir / "processed"

    @property
    def failed(self) -> Path:
        return self.base_dir / "failed"

    @property
    def csv_path(self) -> Path:
        return self.base_dir / "expenses.csv"

    def ensure_dirs(self) -> None:
        for folder in (self.incoming, self.processed, self.failed):
            folder.mkdir(parents=True, exist_ok=True)
