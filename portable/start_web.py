#!/usr/bin/env python3
"""
录音分析助手 — 网页版非阻塞一键启动器（Mac & Windows 双端沉浸式独立窗口）
用法：python portable/start_web.py
特点：
1. 像原生 App 一样启动：优先使用 Edge/Chrome 的 --app 独立窗口模式（无地址栏、无杂乱标签页），
   未安装时自动回退系统默认浏览器；设置 WORKBENCH_BROWSER_MODE=tab 可切回普通标签页。
2. Windows 无黑框运行：配合 pythonw.exe / 启动录音分析助手.vbs 运行时自动隐藏子进程黑框，
   异常日志写入 data/startup.log 便于排障。
3. 守护热重启与安全退出：退出码 42 自动拉起新版；退出码 43 安全结束服务不再拉起。
4. 数据隔离：默认使用本目录旁边的 data/ 目录，更新代码绝不影响个人会议、文档与配置。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
PORT = int(os.environ.get("WORKBENCH_PORT", "8765"))
URL = f"http://{HOST}:{PORT}"
RESTART_EXIT_CODE = 42
SHUTDOWN_EXIT_CODE = 43
_ENV_DATA_DIR = os.environ.get("WORKBENCH_DATA_DIR", "").strip()
DATA_DIR = Path(_ENV_DATA_DIR).expanduser().resolve() if _ENV_DATA_DIR else (ROOT / "data")
LOG_FILE = DATA_DIR / "startup.log"


def _log(msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    try:
        if sys.stdout and not getattr(sys.stdout, "closed", False):
            print(line, flush=True)
    except Exception:
        pass
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def _find_windows_app_browser() -> Optional[str]:
    candidates: List[Path] = []
    for env_key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(env_key, "").strip()
        if not base:
            continue
        b = Path(base)
        candidates.append(b / "Microsoft" / "Edge" / "Application" / "msedge.exe")
        candidates.append(b / "Google" / "Chrome" / "Application" / "chrome.exe")
    for p in candidates:
        if p.is_file():
            return str(p)
    for cmd in ("msedge.exe", "msedge", "chrome.exe", "chrome"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def _find_mac_app_browser() -> Optional[str]:
    home = Path.home()
    candidates = [
        Path("/Applications/Google Chrome.app"),
        Path("/Applications/Microsoft Edge.app"),
        home / "Applications" / "Google Chrome.app",
        home / "Applications" / "Microsoft Edge.app",
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def _open_app_window(url: str) -> str:
    """优先以沉浸式独立应用窗口（--app）打开工作台；失败时自动回退默认浏览器。"""
    mode = os.environ.get("WORKBENCH_BROWSER_MODE", "app").strip().lower()
    if mode != "tab":
        try:
            if sys.platform == "win32":
                browser = _find_windows_app_browser()
                if browser:
                    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                    subprocess.Popen(
                        [browser, f"--app={url}", "--window-size=1320,840"],
                        creationflags=flags,
                        close_fds=True,
                    )
                    return f"win-app:{Path(browser).name}"
            elif sys.platform == "darwin":
                app_bundle = _find_mac_app_browser()
                if app_bundle:
                    subprocess.Popen(
                        ["open", "-na", app_bundle, "--args", f"--app={url}", "--window-size=1320,840"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return f"mac-app:{Path(app_bundle).name}"
        except Exception as exc:
            _log(f"独立应用窗口启动降级为默认浏览器：{exc}")

    try:
        webbrowser.open(url)
        return "default-browser"
    except Exception as exc:
        _log(f"打开浏览器失败：{exc}")
        return "failed"


def _is_already_running(timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"{URL}/api/health", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _wait_and_open_window() -> None:
    deadline = time.time() + 14.0
    while time.time() < deadline:
        if _is_already_running(timeout=0.8):
            break
        time.sleep(0.35)
    opened_by = _open_app_window(URL)
    _log(f"工作台窗口已打开（{opened_by}）：{URL}")


def main() -> int:
    if _is_already_running():
        opened_by = _open_app_window(URL)
        _log(f"服务已在运行，直接唤起窗口（{opened_by}）：{URL}")
        return 0

    env = os.environ.copy()
    env["WORKBENCH_AUTO_RESTART"] = "1"
    env.setdefault("WORKBENCH_DATA_DIR", str(DATA_DIR))

    threading.Thread(target=_wait_and_open_window, daemon=True).start()
    _log(f"正在启动录音分析助手本地服务：{URL}")

    # Windows 下使用 pythonw.exe 无黑框运行时，改用同级 python.exe 配合 CREATE_NO_WINDOW 拉起 uvicorn，
    # 并将 stdin/stdout/stderr 重定向到日志文件（防止 pythonw 下 sys.stdout/stderr 为 None 导致 uvicorn 日志崩溃）
    uvicorn_py = sys.executable
    popen_kwargs: dict = {"cwd": str(ROOT), "env": env}
    log_fh = None
    if sys.platform == "win32":
        py_exe = Path(sys.executable)
        if py_exe.name.lower() == "pythonw.exe" and (py_exe.parent / "python.exe").is_file():
            uvicorn_py = str(py_exe.parent / "python.exe")
        create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        is_silent = py_exe.name.lower() == "pythonw.exe" or os.environ.get("WORKBENCH_SILENT") == "1"
        if is_silent:
            popen_kwargs["creationflags"] = create_no_window
            try:
                LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
                log_fh = LOG_FILE.open("a", encoding="utf-8", buffering=1)
                popen_kwargs["stdin"] = subprocess.DEVNULL
                popen_kwargs["stdout"] = log_fh
                popen_kwargs["stderr"] = log_fh
            except Exception:
                popen_kwargs["stdin"] = subprocess.DEVNULL
                popen_kwargs["stdout"] = subprocess.DEVNULL
                popen_kwargs["stderr"] = subprocess.DEVNULL

    try:
        while True:
            cmd = [uvicorn_py, "-m", "uvicorn", "server:app", "--host", HOST, "--port", str(PORT)]
            proc = subprocess.run(cmd, **popen_kwargs)
            if proc.returncode == RESTART_EXIT_CODE:
                _log("检测到安全重启请求，1 秒后自动重新拉起服务...")
                time.sleep(1.0)
                continue
            if proc.returncode == SHUTDOWN_EXIT_CODE:
                _log("检测到安全退出请求，已关闭本地服务。")
                return 0
            if proc.returncode != 0:
                _log(f"本地服务异常退出，退出码：{proc.returncode}")
            return proc.returncode
    finally:
        if log_fh is not None:
            try:
                log_fh.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
