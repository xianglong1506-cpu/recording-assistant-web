#!/usr/bin/env python3
"""
生成发给同事的纯净网页版代码压缩包（严格白名单打包）。
绝不包含 data/、models/、config.json、*.key、*.exe、*.msi、.git/ 等任何个人数据或大文件。
"""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "dist_portable"
OUT_ZIP = OUT_DIR / "recording-assistant-web-clean.zip"

INCLUDE_FILES = (
    "server.py",
    "web_updater.py",
    "version.json",
    "requirements-web.txt",
    "网页版使用说明.md",
    "portable/start_web.py",
    "portable/start_mac.command",
    "portable/start_windows.bat",
    "portable/make_app_icon.py",
)
INCLUDE_DIRS = ("static", "skills", "portable/assets")

# 双重保险黑名单：即使误放进白名单子目录也绝不打包
FORBIDDEN_PARTS = {"data", "models", "config.json", ".git", ".env", ".update_backup", "__pycache__", "dist_portable"}
FORBIDDEN_SUFFIXES = {".key", ".pem", ".exe", ".msi", ".dmg", ".pyc", ".log"}


def _is_forbidden(path: Path) -> bool:
    if any(part in FORBIDDEN_PARTS for part in path.parts):
        return True
    if path.name.startswith(".DS_Store") or path.name.startswith("._"):
        return True
    if path.suffix.lower() in FORBIDDEN_SUFFIXES:
        return True
    return False


def build_clean_zip() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in INCLUDE_FILES:
            p = ROOT / rel
            if p.is_file() and not _is_forbidden(p):
                zf.write(p, arcname=rel)
                count += 1
        for rel_dir in INCLUDE_DIRS:
            d = ROOT / rel_dir
            if not d.is_dir():
                continue
            for f in sorted(d.rglob("*")):
                if f.is_file() and not _is_forbidden(f):
                    zf.write(f, arcname=str(f.relative_to(ROOT)))
                    count += 1
    print(f"纯净代码包已生成（共 {count} 个程序文件，不含任何个人数据）: {OUT_ZIP}")
    return OUT_ZIP


if __name__ == "__main__":
    build_clean_zip()
