"""
Atomic filesystem write utilities (standard library only, strictly zero emojis).
"""

import json
import os
import tempfile


def atomic_write_bytes(path, data):
    """Atomically write bytes to path via a same-directory temp file."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=parent, prefix=".tmp_", suffix=".part", delete=False
        ) as tmp:
            tmp_path = tmp.name
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def atomic_write_text(path, text, encoding="utf-8"):
    """Atomically write text to path via a same-directory temp file."""
    atomic_write_bytes(path, text.encode(encoding))


def atomic_write_json(path, obj, **json_kwargs):
    """Atomically write JSON to path via a same-directory temp file."""
    payload = json.dumps(obj, **json_kwargs)
    atomic_write_text(path, payload, encoding="utf-8")
