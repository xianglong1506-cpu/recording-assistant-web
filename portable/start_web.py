#!/usr/bin/env python3
"""
录音分析助手 — 网页版非阻塞一键启动器（支持热更新后自动重启）
用法：python portable/start_web.py
特点：
1. 启动零阻塞：立即启动本地服务并自动打开浏览器，进入页面后后台静默检查更新（3 秒超时兜底）。
2. 自动重启：网页端点击「一键更新并重启」后，服务以退出码 42 退出，本启动器 1 秒内自动拉起新版。
3. 数据隔离：默认使用本目录旁边的 data/ 目录，更新代码绝不影响个人会议、文档与配置。
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
PORT = int(os.environ.get("WORKBENCH_PORT", "8765"))
URL = f"http://{HOST}:{PORT}"
RESTART_EXIT_CODE = 42


def _open_browser_later() -> None:
    time.sleep(1.8)
    try:
        webbrowser.open(URL)
    except Exception:
        pass


def _is_already_running() -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(f"{URL}/api/health", timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def main() -> int:
    if _is_already_running():
        print(f"录音分析助手已在运行，直接打开：{URL}")
        try:
            webbrowser.open(URL)
        except Exception:
            pass
        return 0

    env = os.environ.copy()
    env["WORKBENCH_AUTO_RESTART"] = "1"
    env.setdefault("WORKBENCH_DATA_DIR", str(ROOT / "data"))

    threading.Thread(target=_open_browser_later, daemon=True).start()
    print(f"正在启动录音分析助手网页版：{URL}")
    print("（启动不阻塞，进入网页后将自动在后台检查更新；按 Ctrl+C 退出）")

    while True:
        cmd = [sys.executable, "-m", "uvicorn", "server:app", "--host", HOST, "--port", str(PORT)]
        proc = subprocess.run(cmd, cwd=str(ROOT), env=env)
        if proc.returncode == RESTART_EXIT_CODE:
            print("检测到服务重启请求，正在自动重新拉起...")
            time.sleep(1.0)
            continue
        return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
