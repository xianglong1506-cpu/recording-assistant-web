#!/usr/bin/env python3
"""
录音分析助手 — 网页版非阻塞后台静默检查与白名单一键热更新模块

设计原则：
1. 启动不阻塞：由网页加载完成后后台异步请求 /api/web-update/check，后端严格 3 秒超时，
   网络不通时安静降级（reachable=False），不抛 500、不影响本地使用。
2. 严格白名单覆盖：仅允许更新程序代码文件（server.py、web_updater.py、version.json、static/），
   严禁触碰 data/、config.json、models/、*.key 等任何个人数据与密钥文件。
3. 失败自动回滚：覆盖前备份至 .update_backup/，任意异常自动还原。
"""

from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from fastapi import FastAPI, HTTPException

DEFAULT_REPO = "xianglong1506-cpu/recording-assistant-web"
DEFAULT_BRANCH = "main"
# Gitee 镜像默认留空（未配置则不启用）。配置后作为国内容灾源，格式如 "用户名/仓库名"。
DEFAULT_GITEE_REPO = ""
CHECK_TIMEOUT_SECONDS = 3.0
DOWNLOAD_TIMEOUT_SECONDS = 30.0
RESTART_EXIT_CODE = 42

# 严格白名单：热更新只允许覆盖以下程序文件，绝对不触碰任何个人数据目录或配置文件
ALLOWED_ROOT_FILES = ("server.py", "web_updater.py", "version.json")
ALLOWED_DIRS = ("static", "skills")
ALLOWED_SUBFILES = ("portable/start_web.py",)


def _parse_version(ver: str) -> Tuple[int, ...]:
    cleaned = (ver or "0.0.0").strip().lstrip("vV")
    parts: List[int] = []
    for seg in cleaned.split("."):
        num = "".join(ch for ch in seg if ch.isdigit())
        parts.append(int(num) if num else 0)
    return tuple(parts or [0])


def _get_local_version(app_root: Path, fallback_version: str) -> str:
    vf = app_root / "version.json"
    if vf.is_file():
        try:
            data = json.loads(vf.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("version"):
                return str(data["version"]).strip()
        except Exception:
            pass
    return (fallback_version or "1.0.0").strip()


def _build_sources() -> List[Tuple[str, str]]:
    """返回更新源列表 [(kind, version_url), ...]，按优先级排序：
    GitHub（官方源）优先，Gitee 镜像作为国内容灾兜底，custom 覆盖源最优先。
    kind 用于在 apply 阶段派生对应源的源码压缩包地址。
    """
    sources: List[Tuple[str, str]] = []
    custom = os.environ.get("WORKBENCH_UPDATE_URL", "").strip()
    if custom:
        sources.append(("custom", custom))
    repo = os.environ.get("WORKBENCH_GITHUB_REPO", DEFAULT_REPO).strip()
    branch = os.environ.get("WORKBENCH_GITHUB_BRANCH", DEFAULT_BRANCH).strip()
    sources.append(("github", f"https://raw.githubusercontent.com/{repo}/{branch}/version.json"))
    gitee = os.environ.get("WORKBENCH_GITEE_REPO", DEFAULT_GITEE_REPO).strip()
    if gitee:
        sources.append(("gitee", f"https://gitee.com/{gitee}/raw/{branch}/version.json"))
    return sources


def _fetch_remote_manifest(
    timeout: float = CHECK_TIMEOUT_SECONDS,
) -> Tuple[Dict[str, Any], str]:
    """拉取远端清单，命中即返回 (manifest, kind)；全部源失败则抛异常。"""
    last_err: Any = None
    for kind, url in _build_sources():
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "RecordingAnalysisAssistant-WebUpdater/1.0"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)
                if isinstance(data, dict) and data.get("version"):
                    return data, kind
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"无法连接更新源: {last_err}")


def _build_zip_url(kind: str, manifest: Dict[str, Any]) -> str:
    """根据命中的更新源类型派生对应源码压缩包地址；manifest 显式 zip_url 优先。"""
    explicit = str(manifest.get("zip_url") or "").strip()
    if explicit:
        return explicit
    branch = os.environ.get("WORKBENCH_GITHUB_BRANCH", DEFAULT_BRANCH).strip()
    if kind == "gitee":
        gitee = os.environ.get("WORKBENCH_GITEE_REPO", DEFAULT_GITEE_REPO).strip()
        return f"https://gitee.com/{gitee}/repository/archive/{branch}.zip"
    repo = os.environ.get("WORKBENCH_GITHUB_REPO", DEFAULT_REPO).strip()
    return f"https://github.com/{repo}/archive/refs/heads/{branch}.zip"


def _safe_replace_from_dir(src_root: Path, app_root: Path) -> List[str]:
    backup_dir = app_root / ".update_backup"
    if backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)
    backup_dir.mkdir(parents=True, exist_ok=True)

    updated: List[str] = []
    try:
        for fname in ALLOWED_ROOT_FILES:
            src_file = src_root / fname
            if not src_file.is_file():
                continue
            dst_file = app_root / fname
            if dst_file.exists():
                shutil.copy2(dst_file, backup_dir / fname)
            shutil.copy2(src_file, dst_file)
            updated.append(fname)

        for dname in ALLOWED_DIRS:
            src_dir = src_root / dname
            if not src_dir.is_dir():
                continue
            dst_dir = app_root / dname
            if dst_dir.exists():
                shutil.copytree(dst_dir, backup_dir / dname)
                shutil.rmtree(dst_dir)
            shutil.copytree(src_dir, dst_dir)
            updated.append(f"{dname}/")

        for rel_path in ALLOWED_SUBFILES:
            src_sub = src_root / rel_path
            if not src_sub.is_file():
                continue
            dst_sub = app_root / rel_path
            dst_sub.parent.mkdir(parents=True, exist_ok=True)
            if dst_sub.exists():
                b_sub = backup_dir / rel_path
                b_sub.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst_sub, b_sub)
            shutil.copy2(src_sub, dst_sub)
            updated.append(rel_path)

        shutil.rmtree(backup_dir, ignore_errors=True)
        return updated
    except Exception:
        # 发生任意异常时自动还原备份，保证原程序可用
        for fname in ALLOWED_ROOT_FILES:
            bfile = backup_dir / fname
            if bfile.is_file():
                shutil.copy2(bfile, app_root / fname)
        for dname in ALLOWED_DIRS:
            bdir = backup_dir / dname
            if bdir.is_dir():
                dst_dir = app_root / dname
                if dst_dir.exists():
                    shutil.rmtree(dst_dir, ignore_errors=True)
                shutil.copytree(bdir, dst_dir)
        for rel_path in ALLOWED_SUBFILES:
            b_sub = backup_dir / rel_path
            if b_sub.is_file():
                dst_sub = app_root / rel_path
                dst_sub.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(b_sub, dst_sub)
        raise


def register_web_update_routes(app: FastAPI, app_root: Path, current_version: str) -> None:
    @app.get("/api/web-update/check")
    def api_web_update_check():
        local_ver = _get_local_version(app_root, current_version)
        if getattr(sys, "frozen", False):
            return {
                "reachable": False,
                "frozen": True,
                "current_version": local_ver,
                "latest_version": local_ver,
                "has_update": False,
                "notes": "",
                "auto_restart": False,
            }
        try:
            manifest, _kind = _fetch_remote_manifest(timeout=CHECK_TIMEOUT_SECONDS)
            remote_ver = str(manifest.get("version", "")).strip()
            has_update = _parse_version(remote_ver) > _parse_version(local_ver)
            return {
                "reachable": True,
                "frozen": False,
                "current_version": local_ver,
                "latest_version": remote_ver or local_ver,
                "has_update": has_update,
                "notes": str(manifest.get("notes") or "").strip(),
                "updated_at": str(manifest.get("updated_at") or "").strip(),
                "auto_restart": os.environ.get("WORKBENCH_AUTO_RESTART") == "1",
            }
        except Exception:
            # 严格 3 秒超时静默降级，绝不阻塞前端使用
            return {
                "reachable": False,
                "frozen": False,
                "current_version": local_ver,
                "latest_version": local_ver,
                "has_update": False,
                "notes": "",
                "auto_restart": os.environ.get("WORKBENCH_AUTO_RESTART") == "1",
            }

    @app.post("/api/web-update/apply")
    def api_web_update_apply():
        if getattr(sys, "frozen", False):
            raise HTTPException(status_code=400, detail="当前为独立客户端模式，请使用内置更新功能。")

        try:
            manifest, kind = _fetch_remote_manifest(timeout=8.0)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"连接更新源失败，请稍后重试：{exc}")

        zip_url = _build_zip_url(kind, manifest)

        try:
            req = urllib.request.Request(
                zip_url,
                headers={"User-Agent": "RecordingAnalysisAssistant-WebUpdater/1.0"},
            )
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT_SECONDS) as resp:
                zip_bytes = resp.read()
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"下载更新包失败：{exc}")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            try:
                with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                    zf.extractall(tmp_path)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"更新包解压失败：{exc}")

            extracted_root = tmp_path
            entries = [p for p in tmp_path.iterdir() if p.is_dir()]
            if len(entries) == 1 and (entries[0] / "server.py").is_file():
                extracted_root = entries[0]

            if not (extracted_root / "server.py").is_file() or not (extracted_root / "static").is_dir():
                raise HTTPException(status_code=400, detail="更新包结构无效，已取消覆盖。")

            updated_items = _safe_replace_from_dir(extracted_root, app_root)

        auto_restart = os.environ.get("WORKBENCH_AUTO_RESTART") == "1"
        if auto_restart:
            def _delayed_exit():
                time.sleep(0.8)
                os._exit(RESTART_EXIT_CODE)

            threading.Thread(target=_delayed_exit, daemon=True).start()

        return {
            "ok": True,
            "new_version": str(manifest.get("version") or "").strip(),
            "updated": updated_items,
            "restarting": auto_restart,
            "message": "更新完成，正在自动重启服务..." if auto_restart else "更新完成，请重新运行启动脚本生效。",
        }
