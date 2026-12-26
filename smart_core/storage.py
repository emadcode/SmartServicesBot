"""
Thread-safe atomic JSON storage utilities (`smart_core.storage`).
"""

import json
import logging
import os
import shutil
import threading
import tempfile

logger = logging.getLogger("SmartServicesBot")

# قفل واحد لكل عمليات القراءة والكتابة (يمنع تضارب تحديث الأرصدة والطلبات)
DB_LOCK = threading.RLock()

_NON_EMPTY_PROTECTED_FILES = ("users_db.json", "user_orders.json", "transactions.json")


def protect_data_directory(path):
    """Restrict an explicitly configured private data directory, not the code root."""
    absolute = os.path.abspath(path)
    if absolute == os.path.abspath("."):
        return
    try:
        if os.name == "posix":
            os.chmod(absolute, 0o700)
    except OSError as exc:
        logger.warning("Could not restrict data directory permissions (%s)", type(exc).__name__)


def load_json_file(filename, default=None):
    """قراءة ملف JSON مع الرجوع التلقائي للنسخة الاحتياطية `.bak` عند التلف."""
    if default is None:
        default = {}
    for cand in (filename, f"{filename}.bak"):
        if os.path.exists(cand):
            try:
                with open(cand, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data is not None:
                    return data
            except Exception:
                continue
    return default


def save_json_file(filename, data):
    """Atomic writes and private file permissions; protect nonempty ledgers."""
    tmp = None
    try:
        with DB_LOCK:
            bname = os.path.basename(filename)
            if bname in _NON_EMPTY_PROTECTED_FILES and isinstance(data, (dict, list)) and len(data) == 0:
                if os.path.exists(filename) and os.path.getsize(filename) > 10:
                    logger.warning("Blocked empty overwrite on non-empty critical file: %s", bname)
                    return
            if os.path.exists(filename) and os.path.getsize(filename) > 2:
                try:
                    # Restrict existing data before making a backup.
                    os.chmod(filename, 0o600)
                    shutil.copy2(filename, f"{filename}.bak")
                    os.chmod(f"{filename}.bak", 0o600)
                except Exception:
                    pass
            fd,tmp = tempfile.mkstemp(prefix=f".{bname}.", suffix=".tmp", dir=os.path.dirname(os.path.abspath(filename)))
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, filename)
            tmp = None
    except Exception as exc:
        logger.error("Save error for %s (%s)", os.path.basename(filename), type(exc).__name__)
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
