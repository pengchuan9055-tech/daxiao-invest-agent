# -*- coding: utf-8 -*-
"""弹性 HTTP 客户端：国内行情/新闻优先直连，失败回退代理；内置线程安全 TTL 缓存。"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, Optional

import requests

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}

_DIRECT_SESSION: Optional[requests.Session] = None
_PROXY_SESSION: Optional[requests.Session] = None
_SESSION_LOCK = threading.Lock()


def _get_sessions() -> tuple[requests.Session, requests.Session]:
    global _DIRECT_SESSION, _PROXY_SESSION
    with _SESSION_LOCK:
        if _DIRECT_SESSION is None:
            _DIRECT_SESSION = requests.Session()
            _DIRECT_SESSION.trust_env = False
            _DIRECT_SESSION.headers.update(DEFAULT_HEADERS)
        if _PROXY_SESSION is None:
            _PROXY_SESSION = requests.Session()
            _PROXY_SESSION.trust_env = True
            _PROXY_SESSION.headers.update(DEFAULT_HEADERS)
        return _DIRECT_SESSION, _PROXY_SESSION


def resilient_get(
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 6.0,
    prefer_direct: bool = True,
) -> requests.Response:
    """优先直连（规避本机代理对国内站点的 TLS 超时），失败自动回退系统代理。"""
    direct, proxied = _get_sessions()
    order = (direct, proxied) if prefer_direct else (proxied, direct)
    last_err: Optional[Exception] = None
    for idx, sess in enumerate(order):
        try:
            resp = sess.get(url, params=params, headers=headers, timeout=timeout)
            if resp.status_code == 200:
                return resp
            last_err = RuntimeError(f"HTTP {resp.status_code} for {url}")
            if idx == 0:
                continue
            return resp
        except Exception as exc:
            last_err = exc
            continue
    if last_err is not None:
        raise last_err
    raise RuntimeError(f"Request failed for {url}")


class TTLCache:
    """简单线程安全内存 TTL 缓存。"""

    def __init__(self) -> None:
        self._store: Dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any:
        with self._lock:
            item = self._store.get(key)
            if not item:
                return None
            expire_at, value = item
            if time.monotonic() > expire_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: float) -> None:
        with self._lock:
            self._store[key] = (time.monotonic() + ttl_seconds, value)

    def get_or_set(self, key: str, ttl_seconds: float, loader: Callable[[], Any]) -> Any:
        cached = self.get(key)
        if cached is not None:
            return cached
        val = loader()
        self.set(key, val, ttl_seconds)
        return val

    def clear(self, prefix: str = "") -> None:
        with self._lock:
            if not prefix:
                self._store.clear()
                return
            for k in list(self._store.keys()):
                if k.startswith(prefix):
                    self._store.pop(k, None)


CACHE = TTLCache()
