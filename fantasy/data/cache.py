"""整個 App 共用的記憶體快取：關掉手機再打開，資料還在就不用重抓。"""
from __future__ import annotations

import threading
import time

_store: dict[str, tuple[float, object]] = {}
_lock = threading.Lock()
_errors: dict[str, tuple[float, str]] = {}


def get_or_fetch(key: str, ttl: float, fn, stale_ok: bool = True):
    now = time.time()
    with _lock:
        hit = _store.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    try:
        val = fn()
    except Exception as e:  # 抓不到時先用舊資料
        with _lock:
            _errors[key] = (now, f"{type(e).__name__}: {e}")
        if hit and stale_ok:
            return hit[1]
        raise
    with _lock:
        _store[key] = (now, val)
        _errors.pop(key, None)
    return val


def clear(prefix: str | None = None) -> None:
    with _lock:
        if prefix is None:
            _store.clear()
        else:
            for k in [k for k in _store if k.startswith(prefix)]:
                _store.pop(k, None)


def age(key: str) -> float | None:
    with _lock:
        hit = _store.get(key)
    return None if not hit else time.time() - hit[0]


def recent_errors() -> dict[str, str]:
    with _lock:
        return {k: v[1] for k, v in _errors.items()}
