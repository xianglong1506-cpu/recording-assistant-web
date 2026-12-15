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
WIN_LAUNCHER_SRC = ROOT / "portable" / "win_launcher" / "Launcher.cs"
WIN_LAUNCHER_NAME = "录音分析助手.exe"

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


def _copy_launchers(app_root: Path, target: str) -> None:
    """将备用排障脚本放入内部 app 目录，保持外层根目录极简。"""
    if target == "win":
        # 排障专用：保留控制台窗口，异常时 pause（放在 app/ 内部，不干扰根目录）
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
        (app_root / "start_debug.bat").write_text(debug_bat, encoding="utf-8", newline="")
        print("已生成内部排障脚本 app/start_debug.bat")
    else:
        src = ROOT / "portable" / "start_mac.command"
        dst = app_root / "start.command"
        if src.is_file():
            shutil.copy2(src, dst)
            os.chmod(dst, 0o755)
            print("已生成内部排障脚本 Resources/app/start.command")


def _find_csc() -> str:
    """查找 Windows 系统自带的 .NET Framework C# 编译器 csc.exe。"""
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    candidates = [
        windir / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe",
        windir / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe",
    ]
    for p in candidates:
        if p.is_file():
            return str(p)
    found = shutil.which("csc") or shutil.which("csc.exe")
    if found:
        return found
    raise SystemExit("未找到 Windows .NET 编译器 csc.exe，无法编译原生启动器。")


def _build_win_launcher(pkg_root: Path) -> Path:
    """编译带图标、无黑框的 Windows 原生启动器 录音分析助手.exe。"""
    if not WIN_LAUNCHER_SRC.is_file():
        raise SystemExit(f"缺少 Windows 启动器源码：{WIN_LAUNCHER_SRC}")
    ico = ASSETS_DIR / "app_icon.ico"
    if not ico.is_file():
        raise SystemExit(f"缺少 Windows 应用图标：{ico}")
    out_exe = pkg_root / WIN_LAUNCHER_NAME
    csc = _find_csc()
    print(f"编译 Windows 原生启动器：{WIN_LAUNCHER_NAME}")
    _run([
        csc,
        "/nologo",
        "/target:winexe",
        "/optimize+",
        "/codepage:65001",
        f"/win32icon:{ico}",
        "/r:System.Windows.Forms.dll",
        f"/out:{out_exe}",
        str(WIN_LAUNCHER_SRC),
    ])
    return out_exe


def _write_win_readme(pkg_root: Path, version: str) -> None:
    readme = (
        f"录音分析助手 v{version}（Windows 免安装版）\r\n"
        "========================================\r\n\r\n"
        "1. 快速开始\r\n"
        "   - 请先右键压缩包选择「全部解压缩」，不要在压缩包预览窗口里直接双击。\r\n"
        "   - 解压后直接双击「录音分析助手.exe」即可打开独立应用窗口。\r\n"
        "   - 首次打开会自动在桌面生成「录音分析助手」快捷方式，以后直接点桌面图标即可。\r\n\r\n"
        "2. 首次运行若弹出「Windows 已保护你的电脑」\r\n"
        "   - 这是未购买商业代码签名证书的正常提示。\r\n"
        "   - 点击弹窗里的「更多信息」→「仍要运行」即可正常使用。\r\n\r\n"
        "3. 数据与排障\r\n"
        "   - 您的录音、纪要与 API Key 均只保存在本机 app\\data\\ 目录中，不会上传到第三方。\r\n"
        "   - 升级或替换版本时，将旧版 data 目录复制覆盖到 app\\data\\ 即可无缝保留全部记录。\r\n"
        "   - 若双击后无反应，可查看 app\\data\\startup.log，或双击 app\\start_debug.bat 查看报错信息。\r\n"
    )
    (pkg_root / "使用说明.txt").write_text(readme, encoding="utf-8-sig", newline="")


def _prepare_mac_app_bundle(pkg_root: Path, version: str) -> Path:
    """在 pkg_root 下创建自包含 录音助手.app 骨架，返回内部 Resources/app 路径。"""
    app = pkg_root / f"{MAC_APP_NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    macos = app / "Contents" / "MacOS"
    resources = app / "Contents" / "Resources"
    app_root = resources / "app"
    macos.mkdir(parents=True, exist_ok=True)
    app_root.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ASSETS_DIR / "AppIcon.icns", resources / "AppIcon.icns")
    (app / "Contents" / "Info.plist").write_text(
        _info_plist(version), encoding="utf-8"
    )
    launcher = macos / "launcher"
    launcher.write_text(_launcher_script(), encoding="utf-8")
    launcher.chmod(0o755)
    print(f"已创建自包含应用骨架 {MAC_APP_NAME}.app（Finder 显示「录音分析助手」）")
    return app_root


def _make_zip(pkg_root: Path, zip_path: Path, target: str) -> Path:
    print(f"打包：{zip_path.name}")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(pkg_root.rglob("*")):
            if f.is_file():
                rel = f.relative_to(pkg_root)
                if target == "mac":
                    # Mac zip 解压后直接呈现 录音助手.app，无多余外层目录
                    arcname = str(rel)
                else:
                    # Windows zip 保留一层清晰的中文目录，避免“解压到当前文件夹”散落
                    arcname = str(Path("录音分析助手") / rel)
                zf.write(f, arcname=arcname)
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

    if target == "mac":
        app_root = _prepare_mac_app_bundle(pkg_root, version)
    else:
        app_root = pkg_root / "app"
        app_root.mkdir(parents=True, exist_ok=True)

    # 1. 内置便携 Python（放进内部 app 目录）
    if python_dir:
        src_python = _standalone_root(Path(python_dir))
        if not src_python.is_dir():
            raise SystemExit(f"--python 指定路径不存在：{python_dir}")
    else:
        uv = _find_uv()
        src_python = _ensure_standalone_python(uv)
    pkg_python = app_root / "python"
    _copy_standalone_python(src_python, pkg_python)
    _install_deps(_python_bin(pkg_python, target))

    # 2. 白名单拷贝程序代码
    count = _copy_app(app_root)
    print(f"已拷贝程序文件 {count} 个（严格白名单，零个人数据）")

    # 3. Mac 系统端侧识别助手
    _compile_speech_helper(app_root, target)

    # 4. 内部备用排障脚本
    _copy_launchers(app_root, target)

    # 5. Windows 原生启动器 exe 与极简使用说明
    if target == "win":
        _build_win_launcher(pkg_root)
        _write_win_readme(pkg_root, version)

    # 6. 打 zip
    if not no_zip:
        zip_path = _make_zip(pkg_root, OUT_DIR / f"{pkg_name}.zip", target)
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
