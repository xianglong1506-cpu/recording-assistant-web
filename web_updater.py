#!/usr/bin/env python3
"""
录音分析助手 — 网页版非阻塞后台静默检查与双通道白名单热更新模块

设计原则：
1. 启动不阻塞：由网页加载完成后后台异步请求 /api/web-update/check，后端严格超时，
   网络不通时安静降级（reachable=False），不抛 500、不影响本地使用。
2. 严格白名单覆盖：仅允许更新程序代码文件（server.py、web_updater.py、version.json、
   static/、skills/、portable/start_web.py），严禁触碰 data/、config.json、models/ 等任何个人数据。
3. Windows 安全原地覆盖 + 自动回滚：不再对 static/ 执行整目录 rmtree（避免 Windows 文件句柄占用报错），
   改为逐文件原地覆盖并带重试；覆盖前备份至 .update_backup/，任意异常自动还原。
4. 双通道补丁更新：
   - 在线通道：从 GitHub main（或 Gitee 镜像）拉取 ~1MB 代码补丁，无需重下 100MB 完整包；
   - 离线通道：支持在设置页直接上传本地 1MB 补丁包（RecordingAssistant-Patch-*.zip）完成热更新。
"""

from __future__ import annotations

import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI, File, HTTPException, UploadFile

DEFAULT_REPO = "xianglong1506-cpu/recording-assistant-web"
DEFAULT_BRANCH = "main"
# Gitee 镜像默认留空（未配置则不启用）。配置后作为国内容灾源，格式如 "用户名/仓库名"。
DEFAULT_GITEE_REPO = ""
CHECK_TIMEOUT_SECONDS = 5.0
DOWNLOAD_TIMEOUT_SECONDS = 45.0
RESTART_EXIT_CODE = 42
MAX_PATCH_ZIP_BYTES = 25 * 1024 * 1024  # 25MB safety cap for code-only patch zips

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


def _read_network_prefs(app_root: Path) -> Tuple[str, str]:
    env_data = os.environ.get("WORKBENCH_DATA_DIR", "").strip()
    data_dir = Path(env_data).expanduser().resolve() if env_data else (app_root / "data")
    cfg_path = data_dir / "config.json"
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(cfg, dict):
                mode = str(cfg.get("network_mode") or "auto").strip().lower()
                if mode not in ("auto", "direct", "proxy"):
                    mode = "auto"
                proxy_url = str(cfg.get("proxy_url") or "").strip()
                return mode, proxy_url
        except Exception:
            pass
    return "auto", ""


def _http_get_bytes(url: str, timeout: float, app_root: Optional[Path] = None) -> bytes:
    mode, proxy_url = _read_network_prefs(app_root) if app_root else ("auto", "")
    headers = {
        "User-Agent": "RecordingAnalysisAssistant-WebUpdater/1.1",
        "Accept-Encoding": "gzip, identity",
    }

    def _fetch(force_direct: bool) -> bytes:
        if force_direct or mode == "direct":
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        elif mode == "proxy" and proxy_url:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        else:
            opener = urllib.request.build_opener()
        req = urllib.request.Request(url, headers=headers)
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
            enc = str(resp.headers.get("Content-Encoding") or "").strip().lower() if getattr(resp, "headers", None) else ""
            if enc == "gzip" or (not enc and len(raw) >= 2 and raw[0] == 0x1F and raw[1] == 0x8B):
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            return raw

    try:
        return _fetch(force_direct=False)
    except Exception:
        if mode == "auto":
            try:
                proxies = urllib.request.getproxies()
                if proxies and any(str(v).strip() for v in proxies.values()):
                    return _fetch(force_direct=True)
            except Exception:
                pass
        raise


def _build_sources() -> List[Tuple[str, str]]:
    """返回更新源列表 [(kind, version_url), ...]，按优先级排序：
    custom 覆盖源 > GitHub（官方源）> Gitee 镜像（国内容灾兜底）。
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
    app_root: Optional[Path] = None,
) -> Tuple[Dict[str, Any], str]:
    """拉取远端清单，命中即返回 (manifest, kind)；全部源失败则抛异常。"""
    last_err: Any = None
    for kind, url in _build_sources():
        try:
            raw = _http_get_bytes(url, timeout=timeout, app_root=app_root).decode("utf-8", errors="replace")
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


def _copy_file_retry(src: Path, dst: Path, retries: int = 4) -> None:
    """Windows 友好文件覆盖：遇到浏览器/杀软短暂占用句柄时自动退避重试。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    last_err: Any = None
    for idx in range(retries):
        try:
            shutil.copy2(src, dst)
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.25 * (idx + 1))
    raise last_err


def _copy_tree_inplace(src_dir: Path, dst_dir: Path, backup_dir: Path) -> None:
    """逐文件原地覆盖目录，不调用 shutil.rmtree(dst_dir)，彻底避免 Windows 文件锁报错。"""
    dst_dir.mkdir(parents=True, exist_ok=True)
    for src_file in sorted(src_dir.rglob("*")):
        if not src_file.is_file():
            continue
        rel = src_file.relative_to(src_dir)
        dst_file = dst_dir / rel
        if dst_file.is_file():
            b_file = backup_dir / rel
            b_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst_file, b_file)
        _copy_file_retry(src_file, dst_file)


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
            _copy_file_retry(src_file, dst_file)
            updated.append(fname)

        for dname in ALLOWED_DIRS:
            src_dir = src_root / dname
            if not src_dir.is_dir():
                continue
            dst_dir = app_root / dname
            _copy_tree_inplace(src_dir, dst_dir, backup_dir / dname)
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
            _copy_file_retry(src_sub, dst_sub)
            updated.append(rel_path)

        shutil.rmtree(backup_dir, ignore_errors=True)
        return updated
    except Exception:
        # 发生任意异常时自动还原备份，保证原程序可用
        for fname in ALLOWED_ROOT_FILES:
            bfile = backup_dir / fname
            if bfile.is_file():
                try:
                    _copy_file_retry(bfile, app_root / fname)
                except Exception:
                    pass
        for dname in ALLOWED_DIRS:
            bdir = backup_dir / dname
            if bdir.is_dir():
                for bf in bdir.rglob("*"):
                    if bf.is_file():
                        rel = bf.relative_to(bdir)
                        try:
                            _copy_file_retry(bf, app_root / dname / rel)
                        except Exception:
                            pass
        for rel_path in ALLOWED_SUBFILES:
            b_sub = backup_dir / rel_path
            if b_sub.is_file():
                try:
                    _copy_file_retry(b_sub, app_root / rel_path)
                except Exception:
                    pass
        raise


def _apply_patch_zip_bytes(zip_bytes: bytes, app_root: Path, fallback_version: str = "") -> Tuple[List[str], str]:
    """校验并应用补丁 zip 字节流（兼容 GitHub 源码归档与纯补丁包），返回 (updated_items, new_version)。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                for info in zf.infolist():
                    # 防路径穿越（Zip Slip）
                    norm = Path(info.filename)
                    if norm.is_absolute() or ".." in norm.parts:
                        raise HTTPException(status_code=400, detail="补丁包包含非法路径，已拒绝导入。")
                zf.extractall(tmp_path)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"更新包解压失败：{exc}")

        extracted_root = tmp_path
        entries = [p for p in tmp_path.iterdir() if p.is_dir() and not p.name.startswith("__MACOSX")]
        if len(entries) == 1 and (
            (entries[0] / "server.py").is_file()
            or (entries[0] / "version.json").is_file()
            or (entries[0] / "static").is_dir()
        ):
            extracted_root = entries[0]

        has_valid_payload = any((extracted_root / f).is_file() for f in ALLOWED_ROOT_FILES) or any(
            (extracted_root / d).is_dir() for d in ALLOWED_DIRS
        )
        if not has_valid_payload:
            raise HTTPException(status_code=400, detail="补丁包结构无效（未检测到程序代码文件），已取消覆盖。")

        new_ver = fallback_version
        vf = extracted_root / "version.json"
        if vf.is_file():
            try:
                vdata = json.loads(vf.read_text(encoding="utf-8"))
                if isinstance(vdata, dict) and vdata.get("version"):
                    new_ver = str(vdata["version"]).strip()
            except Exception:
                pass

        updated_items = _safe_replace_from_dir(extracted_root, app_root)
        return updated_items, new_ver


def _trigger_auto_restart_if_enabled() -> bool:
    auto_restart = os.environ.get("WORKBENCH_AUTO_RESTART") == "1"
    if auto_restart:
        def _delayed_exit():
            time.sleep(0.8)
            os._exit(RESTART_EXIT_CODE)

        threading.Thread(target=_delayed_exit, daemon=True).start()
    return auto_restart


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
            manifest, _kind = _fetch_remote_manifest(timeout=CHECK_TIMEOUT_SECONDS, app_root=app_root)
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
            # 严格超时静默降级，绝不阻塞前端使用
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
            manifest, kind = _fetch_remote_manifest(timeout=8.0, app_root=app_root)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"连接更新源失败，请稍后重试（或使用「导入本地补丁包」离线升级）：{exc}")

        zip_url = _build_zip_url(kind, manifest)

        try:
            zip_bytes = _http_get_bytes(zip_url, timeout=DOWNLOAD_TIMEOUT_SECONDS, app_root=app_root)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"下载更新包失败（可尝试切直连或导入本地补丁包）：{exc}")

        updated_items, new_ver = _apply_patch_zip_bytes(
            zip_bytes,
            app_root,
            fallback_version=str(manifest.get("version") or "").strip(),
        )
        auto_restart = _trigger_auto_restart_if_enabled()

        return {
            "ok": True,
            "new_version": new_ver,
            "updated": updated_items,
            "restarting": auto_restart,
            "message": "更新完成，正在自动重启服务..." if auto_restart else "更新完成，请重新运行启动脚本生效。",
        }

    @app.post("/api/web-update/import-patch")
    async def api_web_update_import_patch(file: UploadFile = File(...)):
        """离线补丁包热更新：用户可在内网/无 GitHub 环境下直接导入 ~1MB 补丁 .zip 升级。"""
        if getattr(sys, "frozen", False):
            raise HTTPException(status_code=400, detail="当前为独立客户端模式，暂不支持离线补丁导入。")
        fname = (file.filename or "").lower()
        if not fname.endswith(".zip"):
            raise HTTPException(status_code=400, detail="请选择 .zip 格式的补丁包文件。")
        zip_bytes = await file.read()
        if not zip_bytes:
            raise HTTPException(status_code=400, detail="上传的补丁包为空。")
        if len(zip_bytes) > MAX_PATCH_ZIP_BYTES:
            raise HTTPException(status_code=400, detail="补丁包体积过大（超过 25MB），请确认未误选完整安装包。")

        updated_items, new_ver = _apply_patch_zip_bytes(
            zip_bytes,
            app_root,
            fallback_version=_get_local_version(app_root, current_version),
        )
        auto_restart = _trigger_auto_restart_if_enabled()

        return {
            "ok": True,
            "new_version": new_ver,
            "updated": updated_items,
            "restarting": auto_restart,
            "message": f"离线补丁 {new_ver} 导入成功，正在自动重启服务..." if auto_restart else f"离线补丁 {new_ver} 导入成功，请重新启动应用生效。",
        }
