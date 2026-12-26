# -*- coding: utf-8 -*-
"""「大霄智投」Web 浏览器模式启动器。"""
from __future__ import annotations

import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import uvicorn
from daxiao_agent.config import DEFAULT_HOST, DEFAULT_PORT
from daxiao_agent.server import app


def _find_free_port(preferred: int = DEFAULT_PORT) -> int:
    for port in (preferred, preferred + 1, preferred + 2, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((DEFAULT_HOST, port))
                return s.getsockname()[1]
            except OSError:
                continue
    return preferred


def main() -> None:
    port = _find_free_port(DEFAULT_PORT)
    url = f"http://{DEFAULT_HOST}:{port}"

    def _open_later() -> None:
        time.sleep(1.2)
        webbrowser.open(url)

    threading.Thread(target=_open_later, daemon=True).start()
    print("=" * 56)
    print(f"  大霄智投 Web 服务已启动：{url}")
    print("  按 Ctrl+C 停止服务")
    print("=" * 56)
    uvicorn.run(app, host=DEFAULT_HOST, port=port, log_level="warning")


if __name__ == "__main__":
    main()
