#!/usr/bin/env python3
"""
生成「录音分析助手」macOS App 图标（.icns）与可双击启动的 App bundle。

用法：
    python portable/make_app_icon.py --out <输出目录> [--version 1.0.0]

产出：
    <输出目录>/录音助手.app/   标准 macOS 应用包，双击即启动网页版
图标主题：复刻此前使用的深蓝圆角方形 + 五根白/蓝均衡器竖条图标。
Finder 中显示名称使用「录音分析助手」，与旧版图标文案保持一致。
本脚本只依赖 Pillow（构建机自带），不引入任何个人数据。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "录音助手"          # App bundle 目录名，保持兼容
DISPLAY_NAME = "录音分析助手"  # Finder / 关于本机中显示的名称
BUNDLE_ID = "com.recording.assistant.web"


def _pil():
    """延迟导入 Pillow：仅重绘图标时才需要，打包组装脚本可安全 import 本模块。"""
    try:
        from PIL import Image, ImageDraw
        return Image, ImageDraw
    except ImportError as exc:
        raise SystemExit("生成图标需要 Pillow，请先安装：pip install pillow") from exc


def _mac_icon_base(size: int = 1024) -> Image.Image:
    """绘制 macOS 风格圆角方形图标：深蓝渐变底 + 五根白/蓝均衡器竖条。

    复刻此前图标：深蓝圆角方形，内部居中五根圆头竖条，左右短、次长、
    中间最长且为蓝色，整体严格左右对称（按原图像素测量比例换算）。
    """
    Image, ImageDraw = _pil()
    margin = int(size * 0.10)
    box = size - 2 * margin
    radius = int(box * 0.23)

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # 深蓝竖向渐变底（采样自原图：上 #202940，下 #293961）
    top = (0x20, 0x29, 0x40)
    bottom = (0x29, 0x39, 0x61)
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(margin, size - margin):
        t = (y - margin) / max(1, box - 1)
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        gd.line([(margin, y), (size - margin, y)], fill=(r, g, b, 255))

    # 圆角遮罩（macOS squircle 近似）
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle(
        [margin, margin, size - margin, size - margin], radius=radius, fill=255
    )
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    cx = size // 2
    cy = size // 2
    s = size / 1024.0

    def px(v: float) -> int:
        return max(1, int(v * s))

    white = (255, 255, 255, 255)
    blue = (112, 163, 243, 255)  # 原图中心竖条取样色 #70A3F3

    # (相对中心横向偏移 / box, 宽度 / box, 高度 / box, 颜色)
    # 偏移、宽高均按原图 122×120 图标区域逐像素测量后换算
    bars = (
        (-0.235, 0.055, 0.150, white),
        (-0.117, 0.049, 0.333, white),
        (0.000, 0.066, 0.492, blue),
        (0.117, 0.049, 0.283, white),
        (0.235, 0.055, 0.167, white),
    )
    for offset, width_ratio, height_ratio, color in bars:
        bw = px(width_ratio * box)
        bh = px(height_ratio * box)
        bx = cx + int(offset * box)
        d.rounded_rectangle(
            [bx - bw // 2, cy - bh // 2, bx - bw // 2 + bw, cy - bh // 2 + bh],
            radius=bw // 2,
            fill=color,
        )
    return img


def _make_icns(iconset_dir: Path) -> Path:
    """用 macOS iconutil 把 iconset 转为 .icns。"""
    icns = iconset_dir.parent / "AppIcon.icns"
    if icns.exists():
        icns.unlink()
    subprocess.run(
        ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(icns)],
        check=True,
    )
    return icns


def _launcher_script() -> str:
    """App 内启动脚本：优先识别自包含 .app/Contents/Resources/app，回退旧版同级目录。"""
    return """#!/bin/bash
# 录音助手 — 双击启动网页版（支持自包含 .app 与旧版便携目录）
SELF="$(cd "$(dirname "$0")" && pwd)"
BUNDLED_APP="$SELF/../Resources/app"

if [ -f "$BUNDLED_APP/portable/start_web.py" ]; then
  ROOT="$(cd "$BUNDLED_APP" && pwd)"
  if [ -z "$WORKBENCH_DATA_DIR" ]; then
    export WORKBENCH_DATA_DIR="$HOME/Library/Application Support/录音分析助手/data"
  fi
  mkdir -p "$WORKBENCH_DATA_DIR"
else
  ROOT="$(cd "$SELF/../../.." && pwd)"
fi

cd "$ROOT" || exit 1

if [ -x "$ROOT/python/bin/python3" ]; then
  PY="$ROOT/python/bin/python3"
elif [ -x "$ROOT/python/bin/python" ]; then
  PY="$ROOT/python/bin/python"
elif [ -x "$ROOT/../meeting-tools-venv/bin/python" ]; then
  PY="$ROOT/../meeting-tools-venv/bin/python"
elif [ -x "$ROOT/.venv/bin/python" ]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="$(command -v python3)"
fi

if [ -z "$PY" ]; then
  /usr/bin/osascript -e 'display dialog "未找到可用的运行环境，请重新下载完整包。" buttons {"好"} default button 1' >/dev/null 2>&1
  exit 1
fi

exec "$PY" "$ROOT/portable/start_web.py" "$@"
"""


def _info_plist(version: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>{DISPLAY_NAME}</string>
  <key>CFBundleDisplayName</key>
  <string>{DISPLAY_NAME}</string>
  <key>CFBundleIdentifier</key>
  <string>{BUNDLE_ID}</string>
  <key>CFBundleVersion</key>
  <string>{version}</string>
  <key>CFBundleShortVersionString</key>
  <string>{version}</string>
  <key>CFBundleExecutable</key>
  <string>launcher</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>LSMinimumSystemVersion</key>
  <string>11.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSMicrophoneUsageDescription</key>
  <string>录音分析助手需要访问麦克风以录制会议音频。</string>
  <key>NSSpeechRecognitionUsageDescription</key>
  <string>录音分析助手需要使用系统端侧语音识别进行实时转写。</string>
</dict>
</plist>
"""


def build_app_bundle(out_dir: Path, version: str = "1.0.0") -> Path:
    """在 out_dir 下生成 录音助手.app（Finder 显示「录音分析助手」），返回 App 包路径。"""
    app = out_dir / f"{APP_NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    macos = app / "Contents" / "MacOS"
    resources = app / "Contents" / "Resources"
    macos.mkdir(parents=True, exist_ok=True)
    resources.mkdir(parents=True, exist_ok=True)

    # 图标（iconset -> icns）
    Image, _ = _pil()
    base = _mac_icon_base(1024)
    with tempfile.TemporaryDirectory(prefix="ra_iconset_") as tmp:
        iconset = Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        specs = {
            "icon_16x16.png": 16,
            "icon_16x16@2x.png": 32,
            "icon_32x32.png": 32,
            "icon_32x32@2x.png": 64,
            "icon_128x128.png": 128,
            "icon_128x128@2x.png": 256,
            "icon_256x256.png": 256,
            "icon_256x256@2x.png": 512,
            "icon_512x512.png": 512,
            "icon_512x512@2x.png": 1024,
        }
        for name, size in specs.items():
            base.resize((size, size), Image.LANCZOS).save(iconset / name)
        icns = _make_icns(iconset)
        shutil.copy2(icns, resources / "AppIcon.icns")

    # Info.plist
    (app / "Contents" / "Info.plist").write_text(
        _info_plist(version), encoding="utf-8"
    )
    # 启动脚本
    launcher = macos / "launcher"
    launcher.write_text(_launcher_script(), encoding="utf-8")
    launcher.chmod(0o755)
    return app


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--version", default=None, help="版本号，默认读 version.json")
    args = ap.parse_args()

    version = args.version
    if not version:
        try:
            version = json.loads((ROOT / "version.json").read_text("utf-8"))["version"]
        except Exception:
            version = "1.0.0"

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    app = build_app_bundle(out, version)
    print(f"✅ App 已生成：{app}（版本 {version}）")


if __name__ == "__main__":
    main()
