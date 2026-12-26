"""watchdog integration: detect new files and process them one at a time."""

import logging
import queue
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .config import SUPPORTED_EXTENSIONS, Config
from .processor import process_file

log = logging.getLogger(__name__)


def is_candidate(path: Path) -> bool:
    """Skip hidden, temporary and unsupported files (e.g. half-finished downloads)."""
    return (not path.name.startswith((".", "~$"))
            and path.suffix.lower() in SUPPORTED_EXTENSIONS)


def wait_until_stable(path: Path, stable_seconds: float, timeout: float) -> bool:
    """Wait until a file stops growing, so partial copies are not read."""
    deadline = time.monotonic() + timeout
    last_size, since = -1, time.monotonic()
    while time.monotonic() < deadline:
        try:
            size = path.stat().st_size
        except OSError:
            return False  # removed or renamed
        if size != last_size:
            last_size, since = size, time.monotonic()
        elif time.monotonic() - since >= stable_seconds:
            return True
        time.sleep(min(0.2, stable_seconds or 0.01))
    return False


class ReceiptHandler(FileSystemEventHandler):
    """Queue new files. Slow work stays off the observer thread."""

    def __init__(self, jobs: "queue.Queue[Path]"):
        self.jobs = jobs

    def on_created(self, event):
        self._enqueue(event.src_path, event.is_directory)

    def on_moved(self, event):  # downloads are often renamed into place
        self._enqueue(event.dest_path, event.is_directory)

    def _enqueue(self, raw_path: str, is_directory: bool) -> None:
        path = Path(raw_path)
        if not is_directory and is_candidate(path):
            self.jobs.put(path)


def _worker(jobs: "queue.Queue", config: Config, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            path = jobs.get(timeout=0.5)
        except queue.Empty:
            continue
        try:
            if not path.exists():
                continue  # duplicate event for a file already handled
            if path.parent.resolve() != config.incoming.resolve():
                continue
            if wait_until_stable(path, config.stable_seconds, config.stable_timeout):
                process_file(path, config)
            elif path.exists():
                log.warning("%s never finished copying; restart to retry", path.name)
        except Exception:
            log.exception("Unexpected error handling %s", path)


def scan_existing(config: Config) -> list[Path]:
    return sorted(p for p in config.incoming.iterdir() if p.is_file() and is_candidate(p))


def run(config: Config, stop: threading.Event | None = None) -> None:
    """Watch until interrupted or until stop is set."""
    stop = stop or threading.Event()
    config.ensure_dirs()
    jobs: "queue.Queue[Path]" = queue.Queue()

    observer = Observer()
    observer.schedule(ReceiptHandler(jobs), str(config.incoming), recursive=False)
    observer.start()  # start before scanning so nothing slips through
    for path in scan_existing(config):
        jobs.put(path)

    worker = threading.Thread(target=_worker, args=(jobs, config, stop), daemon=True)
    worker.start()
    log.info("Watching %s (Ctrl+C to stop)", config.incoming)
    try:
        while not stop.wait(0.5):
            pass
    except KeyboardInterrupt:
        log.info("Stopping after the current file...")
    finally:
        stop.set()
        observer.stop()
        observer.join()
        worker.join()
