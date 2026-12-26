# -*- coding: utf-8 -*-
"""「大霄智投」独立桌面窗口启动器（pywebview + 自动回退浏览器）。"""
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


def _wait_ready(host: str, port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.15)
    return False


def main() -> None:
    port = _find_free_port(DEFAULT_PORT)
    url = f"http://{DEFAULT_HOST}:{port}"

    config = uvicorn.Config(app, host=DEFAULT_HOST, port=port, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()

    _wait_ready(DEFAULT_HOST, port)
    print(f"大霄智投服务已启动：{url}")

    try:
        import webview

        webview.create_window(
            title="大霄智投 · 价值投资实时智能体",
            url=url,
            width=1360,
            height=860,
            min_size=(960, 640),
        )
        webview.start()
    except Exception as exc:
        print(f"桌面窗口初始化失败（{exc}），已自动切换至系统浏览器打开。")
        webbrowser.open(url)
        try:
            while t.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    finally:
        server.should_exit = True


if __name__ == "__main__":
    main()
