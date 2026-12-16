#!/usr/bin/env python3
"""
录音分析助手 — 轻量补丁包打包脚本（~1MB，双端通用，零个人数据）

用法：
    python portable/build_patch.py

产物：
    dist_portable/RecordingAssistant-Patch-v<version>.zip

说明：
    仅打包热更新白名单内的程序代码文件（server.py、web_updater.py、version.json、
    static/、skills/、portable/start_web.py），不包含 Python 运行时，也不包含任何个人数据。
    同事收到此 ~1MB zip 后，在「设置 → 备份与系统 → 导入本地补丁包」一键上传即可完成升级。
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "dist_portable"

PATCH_ROOT_FILES = ("server.py", "web_updater.py", "version.json")
PATCH_DIRS = ("static", "skills")
PATCH_SUBFILES = ("portable/start_web.py",)

FORBIDDEN_PARTS = {"data", "models", "config.json", ".git", ".env", ".update_backup", "__pycache__", "dist_portable"}
FORBIDDEN_SUFFIXES = {".key", ".pem", ".pyc", ".log"}
# 离线轻量补丁默认跳过体积大且极少变动的静态教程图/Word（原地覆盖热更新不会删除客户端已有文件）
SKIP_LARGE_STATIC_PARTS = {"manual_assets"}
SKIP_LARGE_STATIC_SUFFIXES = {".docx", ".pdf", ".mp4"}


def _is_forbidden(path: Path, include_media: bool = False) -> bool:
    if any(part in FORBIDDEN_PARTS for part in path.parts):
        return True
    if path.name.startswith(".DS_Store") or path.name.startswith("._"):
        return True
    if path.suffix.lower() in FORBIDDEN_SUFFIXES:
        return True
    if not include_media:
        if any(part in SKIP_LARGE_STATIC_PARTS for part in path.parts):
            return True
        if path.suffix.lower() in SKIP_LARGE_STATIC_SUFFIXES:
            return True
    return False


def build_patch(include_media: bool = False) -> Path:
    ver_data = json.loads((ROOT / "version.json").read_text(encoding="utf-8"))
    ver = str(ver_data.get("version") or "1.0.0").strip()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_zip = OUT_DIR / f"RecordingAssistant-Patch-v{ver}.zip"
    prefix = f"recording-assistant-patch-v{ver}"

    file_count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fname in PATCH_ROOT_FILES:
            p = ROOT / fname
            if p.is_file() and not _is_forbidden(p, include_media=include_media):
                zf.write(p, f"{prefix}/{fname}")
                file_count += 1
        for dname in PATCH_DIRS:
            d = ROOT / dname
            if not d.is_dir():
                continue
            for f in sorted(d.rglob("*")):
                if f.is_file() and not _is_forbidden(f, include_media=include_media):
                    rel = f.relative_to(ROOT).as_posix()
                    zf.write(f, f"{prefix}/{rel}")
                    file_count += 1
        for rel_path in PATCH_SUBFILES:
            p = ROOT / rel_path
            if p.is_file() and not _is_forbidden(p, include_media=include_media):
                zf.write(p, f"{prefix}/{rel_path}")
                file_count += 1

    size_kb = out_zip.stat().st_size / 1024.0
    print(f"已生成轻量补丁包：{out_zip}（共 {file_count} 个文件，{size_kb:.1f} KB）")
    return out_zip


if __name__ == "__main__":
    build_patch(include_media="--include-media" in sys.argv[1:])
