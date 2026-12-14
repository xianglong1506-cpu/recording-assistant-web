#!/usr/bin/env python3
"""
录音分析助手 — 便携绿色包组装脚本（内置便携 Python，双击即用，零个人数据）。

用法：
    python portable/build_portable.py               # 为当前平台组装
    python portable/build_portable.py --no-zip      # 只产出解压目录，不打 zip
    python portable/build_portable.py --python <路径>  # 指定已安装的 python-build-standalone 目录

说明：
1. 仅为「当前运行平台」组装：Mac 上产出 Mac 包，Windows 上产出 Windows 包。
   Windows 包请在 Windows 机器（或 CI 的 windows runner）上运行本脚本构建。
2. 内置 python-build-standalone 便携解释器 + 预装 requirements-web.txt 依赖，
   同事解压后双击启动入口即可运行，无需自行安装 Python。
3. Mac 包内附「录音助手.app」（Finder 显示「录音分析助手」），Windows 包内附
   同款图标 app_icon.ico 与「创建带图标快捷方式.ps1」，方便一眼找到启动入口。
4. 严格白名单打包，绝不包含 data/、models/、config.json、*.key 等个人数据。
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import List, Optional

# 保证从任意 cwd 运行时都能 import 同目录的图标生成模块（其 Pillow 为延迟导入）
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_app_icon import _info_plist, _launcher_script  # noqa: E402

# Windows 控制台默认使用 cp1252/gbk 编码，打印中文会抛 UnicodeEncodeError；
# 统一将 stdout/stderr 重配为 UTF-8，保证双端构建日志正常。
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "dist_portable"
ASSETS_DIR = ROOT / "portable" / "assets"
MAC_APP_NAME = "录音助手"

# 仅打包这些程序文件/目录（白名单，绝不触碰个人数据）
APP_FILES = (
    "server.py",
    "web_updater.py",
    "version.json",
    "requirements-web.txt",
    "网页版使用说明.md",
)
APP_DIRS = ("static", "skills", "portable")

# 双重保险黑名单：即使误放进白名单子目录也绝不打包
FORBIDDEN_PARTS = {"data", "models", "config.json", ".git", ".env", ".update_backup", "__pycache__", "dist_portable"}
FORBIDDEN_SUFFIXES = {".key", ".pem", ".exe", ".msi", ".dmg", ".pyc", ".log"}

# Mac 系统端侧识别助手源码与产物
SPEECH_HELPER_SRC = ROOT / "mac_speech_helper.swift"


def _is_forbidden(path: Path) -> bool:
    if any(part in FORBIDDEN_PARTS for part in path.parts):
        return True
    if path.name.startswith(".DS_Store") or path.name.startswith("._"):
        return True
    if path.suffix.lower() in FORBIDDEN_SUFFIXES:
        return True
    return False


def _run(cmd: List[str], cwd: Optional[Path] = None, check: bool = True) -> subprocess.CompletedProcess:
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=check)


def _detect_platform() -> str:
    sysname = platform.system().lower()
    if sysname == "darwin":
        return "mac"
    if sysname == "windows":
        return "win"
    raise SystemExit(f"暂不支持平台：{platform.system()}（本脚本仅支持 mac / windows）")


def _read_version() -> str:
    data = json.loads((ROOT / "version.json").read_text(encoding="utf-8"))
    return str(data.get("version") or "1.0.0").strip()


def _find_uv() -> str:
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    if not Path(uv).exists():
        raise SystemExit("未找到 uv，请先安装：https://docs.astral.sh/uv/  （或 curl -LsSf https://astral.sh/uv/install.sh | sh）")
    return uv


def _standalone_root(path: Path) -> Path:
    """把 uv python find 返回的可执行文件路径或目录，统一解析为可搬迁的解释器根目录。
    Mac/Unix 布局为 <root>/bin/python3.x；Windows 布局为 <root>/Scripts/python.exe。
    """
    p = path.resolve()
    if p.is_dir():
        return p
    if p.parent.name in ("bin", "Scripts"):
        return p.parent.parent
    return p.parent


def _ensure_standalone_python(uv: str) -> Path:
    """确保 python-build-standalone 3.12 已安装，并返回其真实根目录（可整体搬迁）。
    注意：不能依赖 `uv python find`——在 Windows CI 上它可能返回 venv 的
    Scripts\\python.exe，复制出来缺少 Lib/pyvenv.cfg，无法运行。
    改为直接从 `uv python dir` 下 glob cpython-3.12* 并 resolve 出真实目录。"""
    _run([uv, "python", "install", "3.12"])
    base_raw = subprocess.run([uv, "python", "dir"], capture_output=True, text=True, check=True)
    base = Path(base_raw.stdout.strip())
    candidates = sorted(base.glob("cpython-3.12*"), key=lambda p: p.name, reverse=True)
    for c in candidates:
        real = c.resolve()
        if real.is_dir() and _looks_like_standalone(real):
            return real
    raise SystemExit(f"未在 {base} 找到可搬迁的 python-build-standalone 3.12")


def _looks_like_standalone(root: Path) -> bool:
    """standalone 特征：Windows 下 python.exe 在根目录，Unix 下 bin/python3 在根目录；
    且不是 venv（venv 的 Windows 布局把 python.exe 放在 Scripts/ 下并带 pyvenv.cfg）。"""
    if (root / "python.exe").is_file():
        return True
    if (root / "bin" / "python3").is_file():
        return True
    return False


def _python_bin(pkg_python: Path, target: str) -> Path:
    if target == "win":
        for name in ("python.exe", "Scripts/python.exe"):
            if (pkg_python / name).is_file():
                return pkg_python / name
        raise SystemExit(f"便携 Python 缺少可执行文件：{pkg_python}")
    for name in ("bin/python3", "bin/python"):
        if (pkg_python / name).is_file():
            return pkg_python / name
    raise SystemExit(f"便携 Python 缺少可执行文件：{pkg_python}")


def _copy_standalone_python(src: Path, dst: Path) -> None:
    print(f"复制便携 Python：{src.name} -> python/")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=False)


def _install_deps(python_bin: Path) -> None:
    """安装网页版依赖。用 uv pip 注入便携解释器（不依赖 python 自带 pip，
    python-build-standalone 裸解释器不含 pip，Windows CI 上尤其如此）；
    --break-system-packages 用于允许写入 uv 管理的 externally-managed 解释器。"""
    req = ROOT / "requirements-web.txt"
    print("安装网页版依赖（requirements-web.txt）...")
    uv = _find_uv()
    _run([
        uv, "pip", "install",
        "--python", str(python_bin),
        "--break-system-packages",
        "-r", str(req),
    ])


def _copy_app(pkg_root: Path) -> int:
    count = 0
    for rel in APP_FILES:
        src = ROOT / rel
        if src.is_file() and not _is_forbidden(src):
            shutil.copy2(src, pkg_root / rel)
            count += 1
    for rel_dir in APP_DIRS:
        src_dir = ROOT / rel_dir
        if not src_dir.is_dir():
            continue
        for f in sorted(src_dir.rglob("*")):
            if f.is_file() and not _is_forbidden(f):
                dst = pkg_root / f.relative_to(ROOT)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dst)
                count += 1
    return count


def _compile_speech_helper(pkg_root: Path, target: str) -> Optional[Path]:
    """Mac 平台编译系统端侧识别助手到包根目录；Windows 无需。"""
    if target != "mac":
        return None
    if not SPEECH_HELPER_SRC.is_file():
        print("⚠ 未找到 mac_speech_helper.swift，跳过系统端侧识别助手编译")
        return None
    out = pkg_root / "mac_speech_helper"
    print("编译系统端侧识别助手（mac_speech_helper）...")
    try:
        _run(["swiftc", "-O", str(SPEECH_HELPER_SRC), "-framework", "AVFoundation", "-framework", "Speech", "-o", str(out)])
        return out
    except Exception as exc:
        # CI 或缺少 swiftc 的环境下降级：不阻塞整包构建，仅失去系统端侧转写能力
        print(f"⚠ 系统端侧识别助手编译失败（已降级跳过）：{exc}")
        return None


def _copy_launchers(pkg_root: Path, target: str) -> None:
    """把双击启动脚本放到包根目录，便于同事一键双击启动。"""
    if target == "win":
        src = ROOT / "portable" / "start_windows.bat"
        dst = pkg_root / "start.bat"
        if src.is_file():
            # 规范：Windows 启动脚本使用 CRLF 换行 + UTF-8 编码
            content = src.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
            dst.write_text(content, encoding="utf-8", newline="")
            print("已生成 start.bat（无黑框静默优先 · CRLF）")

        # 排障专用：保留控制台窗口，异常时 pause
        debug_bat = (
            "@echo off\r\n"
            "chcp 65001 >nul\r\n"
            "cd /d \"%~dp0\"\r\n"
            "set \"PY=%~dp0python\\python.exe\"\r\n"
            "if not exist \"%PY%\" set \"PY=python\"\r\n"
            "\"%PY%\" \"%~dp0portable\\start_web.py\"\r\n"
            "echo.\r\n"
            "pause\r\n"
        )
        (pkg_root / "start_debug.bat").write_text(debug_bat, encoding="utf-8", newline="")

        # 彻底零黑框 VBS 启动器（双击直接调用 pythonw.exe，连闪窗都没有）
        vbs = (
            "Set fso = CreateObject(\"Scripting.FileSystemObject\")\r\n"
            "Set shell = CreateObject(\"WScript.Shell\")\r\n"
            "root = fso.GetParentFolderName(WScript.ScriptFullName)\r\n"
            "pyw = root & \"\\python\\pythonw.exe\"\r\n"
            "If Not fso.FileExists(pyw) Then pyw = \"pythonw.exe\"\r\n"
            "script = root & \"\\portable\\start_web.py\"\r\n"
            "shell.CurrentDirectory = root\r\n"
            "shell.Run \"\"\"\" & pyw & \"\"\" \"\"\" & script & \"\"\"\", 0, False\r\n"
        )
        (pkg_root / "启动录音分析助手.vbs").write_text(vbs, encoding="utf-8", newline="")
        print("已生成 启动录音分析助手.vbs（彻底无黑框）与 start_debug.bat")
    else:
        src = ROOT / "portable" / "start_mac.command"
        dst = pkg_root / "start.command"
        if src.is_file():
            shutil.copy2(src, dst)
            os.chmod(dst, 0o755)
            print("已生成 start.command（可执行）")


def _add_icon_launcher(pkg_root: Path, target: str, version: str) -> None:
    """把此前款式的 App 图标放进双端包，并生成易辨认的启动入口。"""
    if target == "mac":
        app = pkg_root / f"{MAC_APP_NAME}.app"
        if app.exists():
            shutil.rmtree(app)
        macos = app / "Contents" / "MacOS"
        resources = app / "Contents" / "Resources"
        macos.mkdir(parents=True, exist_ok=True)
        resources.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ASSETS_DIR / "AppIcon.icns", resources / "AppIcon.icns")
        (app / "Contents" / "Info.plist").write_text(
            _info_plist(version), encoding="utf-8"
        )
        launcher = macos / "launcher"
        launcher.write_text(_launcher_script(), encoding="utf-8")
        launcher.chmod(0o755)
        print(f"已生成 {MAC_APP_NAME}.app（Finder 显示「录音分析助手」）")
        return

    # Windows：.app 不可用，随包附带同款 ico，并提供一键创建带图标快捷方式的脚本
    for name in ("app_icon.ico", "app_icon.png"):
        src = ASSETS_DIR / name
        if src.is_file():
            shutil.copy2(src, pkg_root / name)
    ps_script = """$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$lnk = Join-Path $desktop '录音分析助手.lnk'
$vbs = Join-Path $root '启动录音分析助手.vbs'
$sc = $shell.CreateShortcut($lnk)
$sc.TargetPath = Join-Path $env:WINDIR 'System32\\wscript.exe'
$sc.Arguments = '"' + $vbs + '"'
$sc.WorkingDirectory = $root
$sc.IconLocation = (Join-Path $root 'app_icon.ico') + ',0'
$sc.Description = '录音分析助手（沉浸式应用窗口）'
$sc.Save()
Write-Host "已在桌面创建带图标快捷方式：$lnk"
"""
    (pkg_root / "创建带图标快捷方式.ps1").write_text(
        ps_script, encoding="utf-8-sig"
    )
    shortcut_bat = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "powershell -NoProfile -ExecutionPolicy Bypass -File \"%~dp0创建带图标快捷方式.ps1\"\r\n"
        "echo.\r\n"
        "echo 已在桌面生成「录音分析助手」图标，以后直接双击桌面图标即可像 App 一样打开！\r\n"
        "pause\r\n"
    )
    (pkg_root / "生成桌面图标.bat").write_text(shortcut_bat, encoding="utf-8", newline="")
    print("已放入 app_icon.ico、「生成桌面图标.bat」与「创建带图标快捷方式.ps1」")


def _make_zip(pkg_root: Path, zip_path: Path) -> Path:
    print(f"打包：{zip_path.name}")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(pkg_root.rglob("*")):
            if f.is_file():
                zf.write(f, arcname=str(f.relative_to(pkg_root.parent)))
    return zip_path


def build(target: Optional[str] = None, python_dir: Optional[str] = None, no_zip: bool = False) -> Path:
    target = target or _detect_platform()
    version = _read_version()
    pkg_name = f"recording-assistant-web-{version}-{target}"
    pkg_root = OUT_DIR / pkg_name
    if pkg_root.exists():
        shutil.rmtree(pkg_root)
    pkg_root.mkdir(parents=True, exist_ok=True)
    print(f"==> 开始组装 {pkg_name}")

    # 1. 内置便携 Python
    if python_dir:
        src_python = _standalone_root(Path(python_dir))
        if not src_python.is_dir():
            raise SystemExit(f"--python 指定路径不存在：{python_dir}")
    else:
        uv = _find_uv()
        src_python = _ensure_standalone_python(uv)
    pkg_python = pkg_root / "python"
    _copy_standalone_python(src_python, pkg_python)
    _install_deps(_python_bin(pkg_python, target))

    # 2. 白名单拷贝程序代码
    count = _copy_app(pkg_root)
    print(f"已拷贝程序文件 {count} 个（严格白名单，零个人数据）")

    # 3. Mac 系统端侧识别助手
    _compile_speech_helper(pkg_root, target)

    # 4. 双击启动脚本
    _copy_launchers(pkg_root, target)

    # 5. 同款图标与易辨认的启动入口
    _add_icon_launcher(pkg_root, target, version)

    # 6. 打 zip
    if not no_zip:
        zip_path = _make_zip(pkg_root, OUT_DIR / f"{pkg_name}.zip")
        print(f"\n✅ 便携绿色包已生成：{zip_path}")
        print(f"   解压目录：{pkg_root}")
        return zip_path
    print(f"\n✅ 便携绿色包目录已生成：{pkg_root}")
    return pkg_root


def main() -> int:
    args = sys.argv[1:]
    python_dir = None
    no_zip = False
    i = 0
    while i < len(args):
        if args[i] == "--python" and i + 1 < len(args):
            python_dir = args[i + 1]
            i += 2
        elif args[i] == "--no-zip":
            no_zip = True
            i += 1
        else:
            raise SystemExit(f"未知参数：{args[i]}")
    build(python_dir=python_dir, no_zip=no_zip)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
