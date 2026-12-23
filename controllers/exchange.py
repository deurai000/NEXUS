"""Only files deliberately placed in Outbox are available for download."""
import os
import shutil
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "Transfer"
LIMIT = 50 * 1024 * 1024
QUOTA = 1024 * 1024 * 1024
lock = threading.Lock()
TYPES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".mp4", ".mov", ".mp3",
         ".m4a", ".wav", ".pdf", ".txt", ".csv", ".docx", ".xlsx", ".pptx", ".zip"}


def folder(name):
    for p in (ROOT.parent, ROOT, ROOT / name):
        if p.is_symlink() or p.is_junction():
            raise ValueError("Use a regular transfer folder.")
        p.mkdir(exist_ok=True)
    return ROOT / name


def valid(name):
    return (isinstance(name, str) and 0 < len(name) <= 140 and name.isprintable() and not name.startswith((".", " "))
            and not os.path.isreserved(name) and not any(c in name for c in "/\\:")
            and Path(name).suffix.lower() in TYPES)


def available(p):
    if not valid(p.name) or p.is_symlink() or not p.is_file():
        return False
    info = p.stat()
    return info.st_nlink == 1 and 0 < info.st_size <= LIMIT


def listing():
    return [{"name": p.name, "size": p.stat().st_size}
            for p in sorted(folder("Outbox").iterdir()) if available(p)]


def receive(name, stream, size):
    if not valid(name):
        raise ValueError("Choose a supported file with a valid Windows filename.")
    if type(size) is not int or not 0 < size <= LIMIT:
        raise ValueError("Use a nonempty file up to 50 MiB.")
    with lock:
        inbox = folder("Inbox")
        used = sum(p.stat().st_size for p in inbox.iterdir() if not p.is_symlink() and p.is_file())
        if used + size > QUOTA or shutil.disk_usage(inbox).free < size + QUOTA:
            raise ValueError("Free space on the PC or empty the Inbox.")
        target = inbox / name
        if target.exists() or target.is_symlink():
            raise ValueError("That name already exists. Rename the file and retry.")
        temp = tempfile.NamedTemporaryFile(dir=inbox, delete=False, suffix=".part")
        try:
            with temp:
                remaining = size
                while remaining:
                    block = stream.read(min(65536, remaining))
                    if not block:
                        raise ValueError("Incomplete upload.")
                    temp.write(block)
                    remaining -= len(block)
                if stream.read(1):
                    raise ValueError("Upload exceeded the declared size.")
                if temp.tell() != size:
                    raise ValueError("Incomplete upload.")
            # On Windows rename refuses to replace an existing destination.
            os.rename(temp.name, target)
        finally:
            Path(temp.name).unlink(missing_ok=True)
