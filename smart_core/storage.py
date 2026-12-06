"""
Thread-safe atomic JSON storage utilities (`smart_core.storage`).
"""

import json
import logging
import os
import shutil
import threading

logger = logging.getLogger("SmartServicesBot")

# قفل واحد لكل عمليات القراءة والكتابة (يمنع تضارب تحديث الأرصدة والطلبات)
DB_LOCK = threading.RLock()

_NON_EMPTY_PROTECTED_FILES = ("users_db.json", "user_orders.json", "transactions.json")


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
    """كتابة ذرية آمنة مع إنشاء `.bak` ومنع مسح ملفات الأرصدة/الطلبات غير الفارغة بالخطأ."""
    try:
        with DB_LOCK:
            bname = os.path.basename(filename)
            if bname in _NON_EMPTY_PROTECTED_FILES and isinstance(data, (dict, list)) and len(data) == 0:
                if os.path.exists(filename) and os.path.getsize(filename) > 10:
                    logger.warning("Blocked empty overwrite on non-empty critical file: %s", filename)
                    return
            if os.path.exists(filename) and os.path.getsize(filename) > 2:
                try:
                    shutil.copy2(filename, f"{filename}.bak")
                except Exception:
                    pass
            tmp = f"{filename}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, filename)
    except Exception as exc:
        print(f"Save error ({filename}): {exc}")
