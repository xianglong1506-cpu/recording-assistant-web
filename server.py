#!/usr/bin/env python3
"""
离线 HTML 会议纪要工作台 - 本地 FastAPI 后端
支持：
1. 调用 macOS 语音备忘录（开始录音）
2. 本地导入长录音 + faster-whisper (CPU int8 + Silero VAD) 异步转写
3. 本地离线声学特征聚类（说话人区分）+ 说话人全局改名
4. 自定义 OpenAI 兼容 API Key（DeepSeek / 通义千问 / OpenAI / Gemini / Ollama）自动生成多模板纪要、思维导图、章节与会议问答
5. 一键导出排版规范的 Word (.docx)、Markdown (.md)、XMind 可导入导图 (.mm)
6. 跨会议全文搜索、会议种类分组、项目/部门标签筛选、个人笔记自动保存
"""

from __future__ import annotations

import gzip
import html
import html as html_lib
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
import xml.etree.ElementTree as ET
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import numpy as np
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
try:
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import pdist
except ImportError:
    fcluster = None
    linkage = None
    pdist = None

# ---------------------------------------------------------------------------
# Paths & Environment
# ---------------------------------------------------------------------------
APP_NAME = "录音分析助手"
APP_VERSION = "1.0.6"
BASE_DIR = Path(__file__).resolve().parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR)) if getattr(sys, "frozen", False) else BASE_DIR
STATIC_DIR = BUNDLE_DIR / "static"
SKILLS_DIR = BUNDLE_DIR / "skills"
ANALYSIS_SKILL_PATH = SKILLS_DIR / "meeting-recording-analysis" / "SKILL.md"
SKILL_CARDS_DIR = SKILLS_DIR / "meeting-recording-analysis" / "cards"
REPORT_SHELL_PATH = SKILLS_DIR / "meeting-recording-analysis" / "assets" / "report_shell.html"

_env_data_dir = os.environ.get("WORKBENCH_DATA_DIR", "").strip()
DATA_DIR = Path(_env_data_dir).expanduser().resolve() if _env_data_dir else (BASE_DIR / "data")
_env_models_dir = os.environ.get("WORKBENCH_MODELS_DIR", "").strip()
MODELS_DIR = (
    Path(_env_models_dir).expanduser().resolve()
    if _env_models_dir
    else (DATA_DIR / "models" if _env_data_dir else (BASE_DIR / "models"))
)
MEETINGS_DIR = DATA_DIR / "meetings"
CONFIG_PATH = DATA_DIR / "config.json"
USAGE_PATH = DATA_DIR / "usage.json"
CATEGORIES_PATH = DATA_DIR / "categories.json"
VOICEPRINTS_PATH = DATA_DIR / "voiceprints.json"
CHATS_PATH = DATA_DIR / "chats.json"
_usage_lock = threading.Lock()
_chats_lock = threading.Lock()
def _resolve_speech_helper() -> Path:
    """定位 macOS 系统端侧识别助手二进制。

    - 桌面端（PyInstaller sidecar）：与 sidecar 可执行文件同目录，
      由 Tauri externalBin 复制到 App 的 Contents/MacOS/ 下。
    - 开发模式：项目内旧 app bundle 或项目根目录。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "mac_speech_helper"
    for cand in (
        BASE_DIR / "会议纪要工作台.app" / "Contents" / "MacOS" / "mac_speech_helper",
        BASE_DIR / "mac_speech_helper",
    ):
        if cand.is_file():
            return cand
    return BASE_DIR / "mac_speech_helper"


APPLE_SPEECH_HELPER = _resolve_speech_helper()

DATA_DIR.mkdir(parents=True, exist_ok=True)
MEETINGS_DIR.mkdir(parents=True, exist_ok=True)
SKILLS_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Built-in Analysis Skill (v2.0) & Title-Driven 6-Archetype Router
# ---------------------------------------------------------------------------
ARCHETYPE_SPECS: List[Dict[str, Any]] = [
    {
        "key": "survey",
        "name": "业务调研/流程访谈型",
        "category_hint": "调研访谈",
        "keywords": ["蓝图", "调研", "访谈", "摸底", "流程", "现状", "需求", "业务", "盘点"],
        "report_suffix": "业务调研报告",
        "minutes_focus": "业务主流程现状、痛点/卡点（标注P0/P1）、跨系统边界（ERP/SRM/每刻/OA等）、口径差异、待澄清问题与蓝图改造建议",
        "mindmap_skeleton": "业务全景链路 → 核心痛点与断点 → 跨系统/口径规则 → 待确认与优化方案",
        "html_layout_spec": "首屏必须为可交互 L1（3-6阶段）→L2（每阶段4-8节点）→L3（点击节点弹出抽屉展示：责任角色、涉及系统、触发条件/输入、交付输出、P0/P1痛点、原话锚点）三级业务流程图，配合痛点与规则底部标签页。",
    },
    {
        "key": "meeting",
        "name": "项目例会/工作安排型",
        "category_hint": "项目例会",
        "keywords": ["月结", "复盘", "部署", "例会", "周会", "进度", "工作安排", "推进", "站会", "启动会"],
        "report_suffix": "工作安排报告",
        "minutes_focus": "核心拍板决议、行动项闭环清单（负责人/截止时间/交付物/优先级）、当前阻塞与升级风险、下期检查点",
        "mindmap_skeleton": "核心拍板决议 → 工作安排（按责任人/模块） → 当前阻塞与风险 → 下期检查点",
        "html_layout_spec": "首屏顶部为拍板决议卡，主体为可按责任人/状态/优先级筛选的交互式行动项闭环看板，以及阻塞风险条。",
    },
    {
        "key": "comm",
        "name": "专项沟通/1-on-1/成长规划型",
        "category_hint": "专项沟通",
        "keywords": ["1-on-1", "1on1", "转正", "辅导", "沟通", "对话", "规划", "对齐", "深度对话", "谈话", "成长"],
        "report_suffix": "沟通对齐报告",
        "minutes_focus": "核心共识、认知校准（Before→After）、分阶段目标路线图、近期落地动作与关键原话摘录",
        "mindmap_skeleton": "核心共识与目标 → 方法论/认知校准 → 阶段性路线图 → 近期落地行动",
        "html_layout_spec": "采用 Before→After 双栏对齐卡片 + 分阶段成长/推进路线图 + 紧凑底部标签页。",
    },
    {
        "key": "training",
        "name": "培训手册/SOP实操型",
        "category_hint": "培训手册",
        "keywords": ["SOP", "sop", "培训", "教学", "实操", "演示", "上线", "手册", "操作", "答疑", "教程"],
        "report_suffix": "实操手册",
        "minutes_focus": "操作前置条件、分步操作 SOP（含关键字段/按钮/口诀）、易错点与避坑提示、高频答疑 Q&A",
        "mindmap_skeleton": "适用场景与前提 → 标准操作步骤（SOP） → 易错点与避坑 → 高频答疑（Q&A）",
        "html_layout_spec": "可勾选实操步骤 SOP 手册（含完成进度条）+ 避坑提示卡 + 可检索高频 Q&A 折叠面板。",
    },
    {
        "key": "review",
        "name": "方案评审/选型决策型",
        "category_hint": "项目例会",
        "keywords": ["选型", "立项", "验收", "评审", "决策", "方案", "比选", "招标", "架构", "论证", "评估"],
        "report_suffix": "方案评审报告",
        "minutes_focus": "最终评审结论（通过/有条件/退回）、备选方案多维度对比、分歧与风险前置条件、下一步审批/上线计划",
        "mindmap_skeleton": "最终评审结论 → 备选方案对比 → 风险与前置条件 → 下一步审批/上线计划",
        "html_layout_spec": "顶部高亮评审结论横幅 + 多方案维度对比矩阵 + 争议与前提清单 + 放行条件追踪。",
    },
    {
        "key": "workpaper",
        "name": "工作底稿/速查台账型",
        "category_hint": "工作底稿",
        "keywords": ["台账", "底稿", "核对", "清单", "口径", "规则", "速查", "对照", "政策", "规范"],
        "report_suffix": "速查底稿",
        "minutes_focus": "适用范围与原则、核心口径与规则映射清单、例外与特殊处理、待核对事项",
        "mindmap_skeleton": "适用范围与原则 → 核心口径与规则 → 例外与特殊处理 → 待核对清单",
        "html_layout_spec": "可搜索/筛选的结构化口径速查表 + 例外清单 + 核对勾选清单。",
    },
]

# v2.0 Section 5.2 & 5.3: 3-tier keyword priority + fixed tie-break order
_ARCHETYPE_TIE_ORDER = ("review", "training", "survey", "comm", "meeting", "workpaper")
_ARCHETYPE_KW_TIERS: List[tuple[str, Dict[str, List[str]]]] = [
    (
        "一级·专有名词",
        {
            "training": ["sop"],
            "comm": ["1-on-1", "1on1", "转正"],
            "review": ["选型", "立项", "验收"],
            "meeting": ["月结"],
            "survey": ["蓝图"],
            "workpaper": ["台账", "底稿"],
        },
    ),
    (
        "二级·动作动词",
        {
            "review": ["评审", "决策"],
            "training": ["培训", "教学", "实操", "演示"],
            "survey": ["调研", "访谈", "摸底"],
            "meeting": ["复盘", "部署"],
            "comm": ["辅导"],
            "workpaper": ["核对"],
        },
    ),
    (
        "三级·泛化名词",
        {
            "review": ["方案", "比选", "架构", "招标", "论证", "评估"],
            "training": ["上线", "手册", "操作", "答疑", "教程"],
            "survey": ["流程", "现状", "需求", "盘点"],
            "meeting": ["例会", "周会", "进度", "工作安排", "站会", "启动会", "推进"],
            "comm": ["沟通", "对话", "规划", "对齐", "谈话", "成长"],
            "workpaper": ["清单", "口径", "规则", "速查", "政策", "规范"],
        },
    ),
]

TRANSCRIPT_ANCHOR_POLICIES: Dict[str, Dict[str, str]] = {
    "cloud_asr": {"tier": "真实轴", "format": "[MM:SS]", "footer": "时间戳来自转写源"},
    "imported_docx": {"tier": "真实轴", "format": "[MM:SS]", "footer": "时间戳来自转写源"},
    "imported_srt": {"tier": "真实轴", "format": "[MM:SS]", "footer": "时间戳来自转写源"},
    "chunk_estimated": {"tier": "估算轴", "format": "≈[MM:SS]", "footer": "分片估算，误差约 ±1–3 分钟"},
    "plain_text": {"tier": "无轴", "format": "段 N", "footer": "本次无时间轴"},
}


def _resolve_transcript_source(meeting: Dict[str, Any]) -> str:
    explicit = str(meeting.get("transcript_source") or "").strip()
    if explicit in TRANSCRIPT_ANCHOR_POLICIES:
        return explicit
    segs = meeting.get("segments") or []
    if segs and any((float(s.get("start") or 0) > 0 or float(s.get("end") or 0) > 0) for s in segs):
        return "cloud_asr"
    return "plain_text"


def _anchor_policy(transcript_source: str) -> Dict[str, str]:
    return TRANSCRIPT_ANCHOR_POLICIES.get(transcript_source, TRANSCRIPT_ANCHOR_POLICIES["plain_text"])


def load_analysis_skill() -> str:
    """Dynamically load installed meeting-recording-analysis v2.0 SKILL.md (frontmatter stripped)."""
    if not ANALYSIS_SKILL_PATH.is_file():
        return ""
    try:
        text = ANALYSIS_SKILL_PATH.read_text(encoding="utf-8")
    except Exception:
        return ""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return text.strip()


def _require_analysis_skill() -> str:
    """Strictly require and load the FULL meeting-recording-analysis v2.0 SKILL.md (never truncated)."""
    body = load_analysis_skill()
    if not body:
        raise RuntimeError(
            f"未找到内置技能文件 {ANALYSIS_SKILL_PATH}，为保证严格按 SKILL 规范生成，已阻断本次模型调用。"
        )
    return body


_SKILL_CARD_GROUPS: Dict[str, List[str]] = {
    "minutes": ["common_rules", "anchor_rules"],
    "struct": ["common_rules", "anchor_rules", "mindmap_rules"],
    "html_data": ["common_rules", "anchor_rules"],
    "asr_proofread": [],
}


def _load_skill_card(name: str) -> str:
    p = SKILL_CARDS_DIR / f"{name}.md"
    if p.is_file():
        try:
            return p.read_text(encoding="utf-8").strip()
        except Exception:
            return ""
    return ""


def _skill_cards(step: str, archetype: str = "meeting") -> str:
    """Build step-scoped concise skill rule cards (2-3KB instead of dumping full 17KB Agent SKILL.md)."""
    arch_key = (archetype or "meeting").strip().lower()
    if arch_key not in {a["key"] for a in ARCHETYPE_SPECS}:
        arch_key = "meeting"
    names = list(_SKILL_CARD_GROUPS.get(step, ["common_rules", "anchor_rules"]))
    if step in ("minutes", "struct", "html_data"):
        names.append(f"archetype_{arch_key}")
    blocks: List[str] = []
    for nm in names:
        txt = _load_skill_card(nm)
        if txt:
            blocks.append(txt)
    if blocks:
        return (
            "\n\n【工作台技能规则卡（meeting-recording-analysis v2.0 · 按步骤精准注入）】\n"
            + "\n\n---\n\n".join(blocks)
        )
    # Fallback: if cards dir is missing, extract core rules from SKILL.md without Agent-only sections
    full_skill = load_analysis_skill()
    if not full_skill:
        return ""
    return "\n\n【工作台技能规范（精简回退）】\n" + full_skill[:3600]


def _skill_directive_block(step: str = "minutes", archetype: str = "meeting") -> str:
    """Backward-compatible wrapper returning step-scoped skill rule cards."""
    return _skill_cards(step=step, archetype=archetype)


def get_skill_metadata() -> Dict[str, Any]:
    exists = ANALYSIS_SKILL_PATH.is_file()
    size = ANALYSIS_SKILL_PATH.stat().st_size if exists else 0
    schema_ok = (SKILLS_DIR / "meeting-recording-analysis" / "assets" / "meeting.schema.json").is_file()
    cards = sorted(p.stem for p in SKILL_CARDS_DIR.glob("*.md")) if SKILL_CARDS_DIR.is_dir() else []
    return {
        "installed": exists,
        "version": "2.0",
        "schema_installed": schema_ok,
        "cards_installed": len(cards) >= 9,
        "cards_count": len(cards),
        "cards": cards,
        "report_shell_installed": REPORT_SHELL_PATH.is_file(),
        "name": "meeting-recording-analysis",
        "path": str(ANALYSIS_SKILL_PATH),
        "size": size,
        "tie_order": list(_ARCHETYPE_TIE_ORDER),
        "archetypes": [
            {"key": a["key"], "name": a["name"], "keywords": a["keywords"], "report_suffix": a["report_suffix"]}
            for a in ARCHETYPE_SPECS
        ],
    }


def _is_generic_filename_title(title: str) -> bool:
    t = (title or "").strip()
    if not t:
        return True
    if re.match(r"^(?:录音|现场录音|Mac原生录音|audio|recording|record|voice|未命名)[_\-\s0-9:.]*$", t, re.I):
        return True
    if re.search(r"\.(?:m4a|mp3|wav|mp4|webm|ogg|aac|flac)$", t, re.I):
        return True
    return False


def detect_meeting_archetype(title: str, category: str = "", segments: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """v2.0 Title-Driven 6-Archetype Router with 3-tier priority, fixed tie-break order, and empty-title fallback tree."""
    spec_map = {a["key"]: a for a in ARCHETYPE_SPECS}
    t = (title or "").strip()
    c = (category or "").strip()
    t_lower = t.lower()

    if t and not _is_generic_filename_title(t):
        for tier_label, tier_map in _ARCHETYPE_KW_TIERS:
            matched: Dict[str, str] = {}
            for arch_key, kws in tier_map.items():
                for kw in kws:
                    if kw.lower() in t_lower:
                        matched[arch_key] = kw
                        break
            if matched:
                for winner in _ARCHETYPE_TIE_ORDER:
                    if winner in matched:
                        spec = dict(spec_map[winner])
                        if len(matched) > 1:
                            others = "/".join(k for k in _ARCHETYPE_TIE_ORDER if k in matched)
                            spec["route_reason"] = f"命中{tier_label}「{matched[winner]}」（同级并列 {others} 按裁决序选定 {winner}）"
                        else:
                            spec["route_reason"] = f"命中{tier_label}「{matched[winner]}」"
                        return spec

    if c:
        for winner in _ARCHETYPE_TIE_ORDER:
            sp = spec_map[winner]
            if sp["category_hint"] == c or any(kw.lower() in c.lower() for kw in sp["keywords"]):
                spec = dict(sp)
                spec["route_reason"] = f"标题未命中关键词，按分类「{c}」路由"
                return spec

    # Empty / filename title fallback scan on transcript segments (v2.0 Section 5.4)
    if segments:
        corpus = "\n".join(str(s.get("text") or "") for s in segments[:200])
        step_hits = len(re.findall(r"(?:第一步|第二步|第三步|首先|接着|然后|点击|进入|提交)", corpus))
        action_hits = len(re.findall(r"(?:负责|跟进|完成|整理|提交|确认).{0,12}(?:前|本周|下周|月底|\d+月\d+日)", corpus))
        if step_hits >= 3:
            spec = dict(spec_map["training"])
            spec["route_reason"] = "无有效标题，逐字稿命中 ≥3 步顺序操作指令，路由至 training"
            return spec
        if action_hits >= 2:
            spec = dict(spec_map["meeting"])
            spec["route_reason"] = "无有效标题，逐字稿命中 ≥2 条明确行动项指派，路由至 meeting"
            return spec

    spec = dict(spec_map["meeting"])
    spec["route_reason"] = "未命中特定原型关键词，按 v2.0 规则兜底为 meeting"
    return spec



ARCHETYPE_BY_KEY: Dict[str, Dict[str, Any]] = {a["key"]: a for a in ARCHETYPE_SPECS}


def _resolve_meeting_archetype(m: Dict[str, Any], override_key: str = "") -> Dict[str, Any]:
    """Resolve HTML/report archetype: explicit override > saved preferred_html_archetype > automatic title-driven routing."""
    chosen = (override_key or "").strip().lower()
    if chosen == "auto":
        return detect_meeting_archetype(m.get("title", ""), m.get("category", ""), m.get("segments"))
    if not chosen:
        chosen = str(m.get("preferred_html_archetype") or "").strip().lower()
    if chosen and chosen in ARCHETYPE_BY_KEY:
        spec = dict(ARCHETYPE_BY_KEY[chosen])
        spec["route_reason"] = f"用户手动指定「{spec['name']}」模版"
        return spec
    return detect_meeting_archetype(m.get("title", ""), m.get("category", ""), m.get("segments"))

def _trim_mindmap_v2(node: Dict[str, Any], depth: int = 1, leaf_budget: Optional[List[int]] = None) -> Dict[str, Any]:
    """Enforce v2.0 C4 bounds: max_depth <= 4, leaf_count <= 60."""
    if leaf_budget is None:
        leaf_budget = [60]
    title = str(node.get("title") or "未命名节点").strip() or "未命名节点"
    kids = node.get("children") or []
    if depth >= 4 or not kids:
        leaf_budget[0] = max(0, leaf_budget[0] - 1)
        return {"title": title, "children": []}
    out_kids: List[Dict[str, Any]] = []
    limit = 5 if depth == 1 else len(kids)
    for ch in kids[:limit]:
        if leaf_budget[0] <= 0:
            break
        if isinstance(ch, dict):
            out_kids.append(_trim_mindmap_v2(ch, depth + 1, leaf_budget))
    return {"title": title, "children": out_kids}


def _strip_timestamps_for_plain_text(text: str) -> str:
    return re.sub(r"\s*≈?\[\d{1,2}:\d{2}(?::\d{2})?\]", "", text or "")


def _clean_mindmap_timestamps(node: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "title": _strip_timestamps_for_plain_text(str(node.get("title") or "")).strip() or "节点",
        "children": [_clean_mindmap_timestamps(ch) for ch in (node.get("children") or []) if isinstance(ch, dict)],
    }


def enforce_v2_quality_gates(meeting: Dict[str, Any], html_text: str = "") -> Dict[str, Any]:
    """Run & auto-repair v2.0 G0-G4 and C1-C6 mechanical quality gates on a meeting record."""
    src_type = _resolve_transcript_source(meeting)
    meeting["transcript_source"] = src_type
    policy = _anchor_policy(src_type)
    arch = str(meeting.get("archetype") or "").strip()
    if arch not in {a["key"] for a in ARCHETYPE_SPECS}:
        routed = detect_meeting_archetype(meeting.get("title", ""), meeting.get("category", ""), meeting.get("segments"))
        arch = routed["key"]
        meeting["archetype"] = arch
        meeting["archetype_reason"] = routed.get("route_reason", "")

    # C1 auto-repair: non-empty owner & deadline
    for it in meeting.get("action_items") or []:
        if isinstance(it, dict):
            if not str(it.get("owner") or "").strip():
                it["owner"] = "待定"
            if not str(it.get("deadline") or "").strip():
                it["deadline"] = "待定"
            if it.get("priority") not in ("高", "中", "低"):
                it["priority"] = "中"
            it["done"] = bool(it.get("done", False))

    # C3 auto-repair: chapters within segment ranges (or all 0 for plain_text)
    segs = meeting.get("segments") or []
    chapters = meeting.get("chapters") or []
    if src_type == "plain_text":
        for s in segs:
            s["start"] = 0
            s["end"] = 0
        for c in chapters:
            c["start"] = 0
    elif segs and chapters:
        for c in chapters:
            cs = float(c.get("start") or 0)
            if not any(float(s.get("start") or 0) <= cs <= max(float(s.get("end") or 0), float(s.get("start") or 0)) for s in segs):
                nearest = min(segs, key=lambda s: abs(float(s.get("start") or 0) - cs))
                c["start"] = round(float(nearest.get("start") or 0), 1)

    # C4 auto-repair: mindmap depth <= 4, leaves <= 60
    if isinstance(meeting.get("mindmap"), dict):
        meeting["mindmap"] = _trim_mindmap_v2(meeting["mindmap"])

    # C6 auto-repair: zero timestamps when plain_text
    summaries = meeting.get("summaries") or {}
    if src_type == "plain_text":
        for k, v in list(summaries.items()):
            if isinstance(v, str):
                summaries[k] = _strip_timestamps_for_plain_text(v)
        if isinstance(meeting.get("mindmap"), dict):
            meeting["mindmap"] = _clean_mindmap_timestamps(meeting["mindmap"])

    # Evaluate mechanical gates
    tpl_key = meeting.get("active_template") or arch
    summary_md = str(summaries.get(arch) or summaries.get(tpl_key) or "")
    gates: Dict[str, bool] = {}
    warnings: List[str] = []

    gates["G0"] = bool(summary_md.strip() and meeting.get("mindmap"))
    if html_text:
        url_pat = "https?" + "://"
        gates["G1"] = (not re.search(url_pat, html_text, re.I)) and (not re.search(r"全景思维导图|mindmap-canvas|jsmind|markmap", html_text, re.I))
    else:
        gates["G1"] = True
    gates["G2"] = isinstance(meeting.get("mindmap"), dict) and bool(str(meeting["mindmap"].get("title") or "").strip())
    gates["G3"] = bool(str(meeting.get("title") or "").strip())
    gates["G4"] = arch in {a["key"] for a in ARCHETYPE_SPECS}

    gates["C1"] = all(
        str(it.get("owner") or "").strip() and str(it.get("deadline") or "").strip()
        for it in (meeting.get("action_items") or [])
        if isinstance(it, dict)
    )

    # C2 entity traceability check (warnings recorded for review)
    ungrounded: List[str] = []
    if segs:
        corpus = "\n".join(str(s.get("text") or "") for s in segs) + "\n" + "\n".join(str(v) for v in (meeting.get("speaker_names") or {}).values()) + "\n" + str(meeting.get("notes") or "")
        check_txt = summary_md + "\n" + "\n".join(f"{it.get('task','')} {it.get('deadline','')}" for it in (meeting.get("action_items") or []) if isinstance(it, dict))
        for pat in (r"\d+(?:,\d{3})*(?:\.\d+)?\s*(?:万元|亿元|元|万|亿)", r"(?<!\d)[1-6]\d{3,7}(?!\d)"):
            for tok in set(re.findall(pat, check_txt)):
                if tok not in corpus:
                    ungrounded.append(tok)
        for it in meeting.get("action_items") or []:
            if isinstance(it, dict):
                own = str(it.get("owner") or "").strip()
                if own and own != "待定" and own not in corpus:
                    ungrounded.append(f"责任人:{own}")
    gates["C2"] = len(ungrounded) == 0
    if ungrounded:
        warnings.append("C2 待核实实体（原文未直接命中）：" + "、".join(ungrounded[:8]))

    gates["C3"] = True
    gates["C4"] = True
    if html_text:
        decision_cnt = max(1, len(re.findall(r"(?m)^\s*[-*]\s+.*(?:决议|拍板|结论|共识|痛点)", summary_md)))
        if src_type == "plain_text":
            gates["C5"] = len(re.findall(r"段\s*\d+", html_text)) >= decision_cnt
            gates["C6"] = len(re.findall(r"≈?\[\d{2}:\d{2}\]", html_text + summary_md)) == 0
        else:
            gates["C5"] = len(re.findall(r"≈?\[\d{2}:\d{2}\]", html_text)) >= decision_cnt
            gates["C6"] = True
    else:
        gates["C5"] = True
        gates["C6"] = True if src_type != "plain_text" else (len(re.findall(r"≈?\[\d{2}:\d{2}\]", summary_md)) == 0)

    report = {
        "skill_version": "2.0",
        "archetype": arch,
        "route_reason": meeting.get("archetype_reason", ""),
        "transcript_source": src_type,
        "anchor_tier": policy["tier"],
        "anchor_format": policy["format"],
        "passed": all(gates.values()),
        "gates": gates,
        "warnings": warnings,
    }
    meeting["quality_gates"] = report
    return report


def _has_llm_configured(cfg: Optional[Dict[str, Any]] = None) -> bool:
    c = cfg or load_config()
    api_key = (c.get("api_key") or "").strip()
    base_url = (c.get("base_url") or "").strip()
    return bool(api_key or "127.0.0.1" in base_url or "localhost" in base_url)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
MEETINGS_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

# Ensure bundled ffmpeg is on PATH（Windows 用分号分隔，Mac/Linux 用冒号）
LOCAL_BIN = str(Path.home() / ".local" / "bin")
_path_now = os.environ.get("PATH", "")
if LOCAL_BIN not in _path_now.split(os.pathsep):
    os.environ["PATH"] = LOCAL_BIN + os.pathsep + _path_now

def _resolve_ffmpeg_bin() -> str:
    """定位 ffmpeg：系统 PATH → ~/.local/bin（按平台取正确扩展名）→ imageio-ffmpeg 自带二进制。"""
    found = shutil.which("ffmpeg")
    if found:
        return found
    exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    local_ff = Path.home() / ".local" / "bin" / exe_name
    if local_ff.is_file():
        return str(local_ff)
    try:
        import imageio_ffmpeg
        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and Path(bundled).is_file():
            return str(bundled)
    except Exception:
        pass
    # 返回候选路径，让 subprocess 报出明确的 FileNotFoundError，而不是静默 None
    return str(local_ff)

FFMPEG_BIN = _resolve_ffmpeg_bin()

VALID_CATEGORY_GROUPS = ("meetings", "docs", "common")

DEFAULT_CATEGORY_ITEMS: List[Dict[str, str]] = [
    {"name": "调研访谈", "group": "meetings"},
    {"name": "项目例会", "group": "meetings"},
    {"name": "专项沟通", "group": "meetings"},
    {"name": "培训手册", "group": "docs"},
    {"name": "工作底稿", "group": "docs"},
    {"name": "工作总结", "group": "docs"},
    {"name": "常用文件", "group": "common"},
]
DEFAULT_CATEGORIES = [c["name"] for c in DEFAULT_CATEGORY_ITEMS]

_DOC_GROUP_HINTS = ("手册", "底稿", "总结", "规范", "文档", "资料", "模板")
_COMMON_GROUP_HINTS = ("常用", "高频", "速查", "工具", "台账")


def _infer_category_group(name: str) -> str:
    if any(k in name for k in _COMMON_GROUP_HINTS):
        return "common"
    return "docs" if any(k in name for k in _DOC_GROUP_HINTS) else "meetings"

TEMPLATES: Dict[str, Dict[str, str]] = {
    "survey": {
        "name": "调研访谈型（v2）",
        "desc": "业务链路、P0/P1痛点、跨系统边界、口径差异与待确认清单",
        "prompt": (
            "请按【v2.0 调研访谈型】规范整理，包含：\n"
            "1. 业务全景链路与现状梳理\n"
            "2. 核心痛点与断点（明确标注 P0/P1 严重程度与原话锚点）\n"
            "3. 跨系统边界与口径差异（ERP/SRM/每刻/OA等）\n"
            "4. 改造方向建议与待确认清单"
        ),
    },
    "meeting": {
        "name": "项目例会型（v2）",
        "desc": "拍板决议、行动项闭环（人/事/DDL/优先级）、阻塞与检查点",
        "prompt": (
            "请按【v2.0 项目例会型】规范整理，包含：\n"
            "1. 核心拍板决议（逐条附原话锚点）\n"
            "2. 工作安排与行动项闭环（明确责任人、交付物、截止时间与优先级，未提及填待定）\n"
            "3. 当前阻塞与升级风险\n"
            "4. 下期检查点与待确认清单"
        ),
    },
    "comm": {
        "name": "专项沟通型（v2）",
        "desc": "核心共识、Before→After 认知校准、阶段路线图与近期动作",
        "prompt": (
            "请按【v2.0 专项沟通型】规范整理，包含：\n"
            "1. 核心共识与目标对齐\n"
            "2. 现状→目标（Before→After）认知校准\n"
            "3. 分阶段成长/推进路线图\n"
            "4. 近期落地行动与待确认清单"
        ),
    },
    "training": {
        "name": "培训实操型（v2）",
        "desc": "操作前置条件、分步 SOP、易错避坑与高频 Q&A",
        "prompt": (
            "请按【v2.0 培训实操型】规范整理，包含：\n"
            "1. 适用场景与前置条件/权限\n"
            "2. 分步标准操作 SOP（严格忠于原文步骤，严禁编造）\n"
            "3. 易错点与避坑提示\n"
            "4. 现场高频答疑（Q&A）与待确认清单"
        ),
    },
    "review": {
        "name": "方案评审型（v2）",
        "desc": "评审结论、备选方案对比、分歧与放行前置条件",
        "prompt": (
            "请按【v2.0 方案评审型】规范整理，包含：\n"
            "1. 最终评审结论（通过/有条件通过/退回）\n"
            "2. 备选方案多维度对比（成本/周期/风险/扩展性）\n"
            "3. 关键分歧与放行前置条件\n"
            "4. 下一步审批/上线计划与待确认清单"
        ),
    },
    "workpaper": {
        "name": "工作底稿型（v2）",
        "desc": "适用范围、核心口径与规则映射、例外情形与待核对清单",
        "prompt": (
            "请按【v2.0 工作底稿型】规范整理，包含：\n"
            "1. 适用范围与核心原则\n"
            "2. 结构化口径与规则映射清单（科目/编码/税率/条件）\n"
            "3. 例外与特殊处理情形\n"
            "4. 待核对清单"
        ),
    },
    "efficient": {
        "name": "高效会议纪要",
        "desc": "提炼核心结论、议题拆解、关键决策与行动清单",
        "prompt": (
            "请按【高效会议纪要】模板整理，包含：\n"
            "1. 核心结论（3-5条高密度要点）\n"
            "2. 议题拆解（按讨论主题分段，提炼背景、观点与结论）\n"
            "3. 待跟进事项（明确事项、负责人、时间节点或优先级）\n"
            "4. 风险与遗留问题"
        ),
    },
    "interview": {
        "name": "调研访谈纪要",
        "desc": "适合业务调研、需求访谈，重点提炼现状、痛点与改进建议",
        "prompt": (
            "请按【调研访谈纪要】模板整理，包含：\n"
            "1. 调研背景与受访对象概况\n"
            "2. 业务现状与核心流程梳理\n"
            "3. 核心痛点与瓶颈（按严重程度归纳）\n"
            "4. 关键需求与系统/流程改进建议\n"
            "5. 下一步调研或对接计划"
        ),
    },
    "action": {
        "name": "项目推进与待办",
        "desc": "聚焦项目里程碑、阻塞项、分工与截止时间",
        "prompt": (
            "请按【项目推进与待办】模板整理，包含：\n"
            "1. 当前进展与达成里程碑\n"
            "2. 核心阻塞项与协调诉求\n"
            "3. 明确决议清单\n"
            "4. Action Items（每项标注负责人、交付物、截止时间）"
        ),
    },
    "executive": {
        "name": "高层汇报摘要",
        "desc": "极简一页纸风格，适合向管理层快速同步",
        "prompt": (
            "请按【高层汇报摘要】模板整理，语言凝练、结论先行，包含：\n"
            "1. 一句话总览\n"
            "2. 3-4项最关键结论（尽量保留具体数字与事实）\n"
            "3. 需要管理层决策或拍板的事项\n"
            "4. 关键风险提示"
        ),
    },
}

# In-memory whisper model cache, locks & job progress tracker
SERVER_PID = os.getpid()
try:
    SERVER_MTIME = Path(__file__).resolve().stat().st_mtime
except Exception:
    SERVER_MTIME = Path(sys.executable).resolve().stat().st_mtime if getattr(sys, "frozen", False) else time.time()
_whisper_model = None
_whisper_model_name = None
_whisper_lock = threading.Lock()
_whisper_infer_lock = threading.Lock()
_meeting_locks_guard = threading.Lock()
_meeting_locks: Dict[str, threading.Lock] = {}
_job_status: Dict[str, Dict[str, Any]] = {}
_bg_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="workbench-bg")
_jobs_lock = threading.Lock()
_meeting_jobs: Dict[str, Dict[str, Any]] = {}


def _default_pipeline_steps(job_type: str) -> List[Dict[str, str]]:
    if job_type == "generate_html":
        return [
            {"key": "html", "label": "生成 HTML 报告", "status": "running"},
        ]
    if job_type == "analyze_minutes":
        return [
            {"key": "minutes", "label": "提炼结构化纪要", "status": "running"},
            {"key": "struct", "label": "提取待办与导图", "status": "pending"},
            {"key": "html", "label": "生成 HTML 报告", "status": "pending"},
        ]
    return [
        {"key": "transcribe", "label": "语音转写", "status": "pending"},
        {"key": "diarize", "label": "说话人区分", "status": "pending"},
        {"key": "minutes", "label": "AI 纪要与导图", "status": "pending"},
        {"key": "html", "label": "交互式 HTML 报告", "status": "pending"},
    ]


def _start_meeting_job(
    meeting_id: str,
    job_type: str,
    stage: str,
    progress: int = 5,
    model: Optional[str] = None,
    steps: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    now = time.time()
    if model is None:
        try:
            model = str(load_config().get("model") or "")
        except Exception:
            model = ""
    job = {
        "id": f"job-{uuid.uuid4().hex[:8]}",
        "meeting_id": meeting_id,
        "type": job_type,
        "status": "running",
        "stage": stage,
        "progress": progress,
        "model": model,
        "started_at": now,
        "updated_at": now,
        "finished_at": None,
        "error": "",
        "steps": steps if steps is not None else _default_pipeline_steps(job_type),
        "stream_chunks": [],
        "cond": threading.Condition(),
        "cancel_event": threading.Event(),
        "result_meeting": None,
    }
    with _jobs_lock:
        _meeting_jobs[meeting_id] = job
    _job_status[meeting_id] = {
        "status": "processing",
        "progress": progress,
        "stage": stage,
        "model": model,
        "type": job_type,
        "started_at": now,
    }
    return job


def _update_meeting_job(
    meeting_id: str,
    stage: Optional[str] = None,
    progress: Optional[int] = None,
    step_updates: Optional[Dict[str, str]] = None,
    model: Optional[str] = None,
) -> None:
    now = time.time()
    with _jobs_lock:
        job = _meeting_jobs.get(meeting_id)
        if not job:
            return
        if stage is not None:
            job["stage"] = stage
        if progress is not None:
            job["progress"] = progress
        if model is not None:
            job["model"] = model
        if step_updates:
            for st in job.get("steps", []):
                k = st.get("key")
                if k in step_updates:
                    st["status"] = step_updates[k]
        job["updated_at"] = now
        cur_prog = job["progress"]
        cur_stage = job["stage"]
        cur_model = job["model"]
        cur_type = job["type"]
        cur_start = job["started_at"]
    _job_status[meeting_id] = {
        "status": "processing",
        "progress": cur_prog,
        "stage": cur_stage,
        "model": cur_model,
        "type": cur_type,
        "started_at": cur_start,
    }


def _finish_meeting_job(
    meeting_id: str,
    status: str = "completed",
    stage: str = "处理完成",
    error: str = "",
    progress: int = 100,
    result_meeting: Optional[Dict[str, Any]] = None,
) -> None:
    now = time.time()
    cond = None
    with _jobs_lock:
        job = _meeting_jobs.get(meeting_id)
        if job:
            job["status"] = status
            job["stage"] = stage
            job["progress"] = progress
            job["error"] = error
            job["updated_at"] = now
            job["finished_at"] = now
            if result_meeting is not None:
                job["result_meeting"] = result_meeting
            for st in job.get("steps", []):
                if status == "completed" and st.get("status") in ("running", "pending"):
                    st["status"] = "done"
                elif status == "error" and st.get("status") == "running":
                    st["status"] = "error"
            cond = job.get("cond")
    if cond is not None:
        with cond:
            cond.notify_all()
    _job_status[meeting_id] = {
        "status": "completed" if status == "completed" else "error",
        "progress": progress,
        "stage": stage,
        "error": error,
    }


def _is_job_cancelled(meeting_id: str) -> bool:
    with _jobs_lock:
        job = _meeting_jobs.get(meeting_id)
        if not job:
            return False
        ev = job.get("cancel_event")
        return bool((ev and ev.is_set()) or job.get("status") == "cancelled")


def _cancel_meeting_job(meeting_id: str) -> bool:
    now = time.time()
    cond = None
    had_job = False
    with _jobs_lock:
        job = _meeting_jobs.get(meeting_id)
        if job and job.get("status") == "running":
            had_job = True
            ev = job.get("cancel_event")
            if ev:
                ev.set()
            job["status"] = "cancelled"
            job["stage"] = "已手动停止模型调用"
            job["progress"] = 100
            job["error"] = "已手动停止"
            job["updated_at"] = now
            job["finished_at"] = now
            for st in job.get("steps", []):
                if st.get("status") == "running":
                    st["status"] = "error"
            cond = job.get("cond")
    if cond is not None:
        with cond:
            cond.notify_all()
    _job_status[meeting_id] = {
        "status": "completed",
        "progress": 100,
        "stage": "已手动停止",
    }
    try:
        m = load_meeting(meeting_id)
        if m.get("status") == "processing":
            m["status"] = "completed"
            save_meeting(meeting_id, m)
    except Exception:
        pass
    return had_job


def _public_job_view(meeting_id: str) -> Optional[Dict[str, Any]]:
    with _jobs_lock:
        job = _meeting_jobs.get(meeting_id)
        if not job:
            return None
        now = time.time()
        end_ts = job["finished_at"] or now
        if job["status"] == "cancelled":
            return None
        # Auto-expire finished jobs after 5 minutes so UI doesn't show stale banners
        if job["status"] != "running" and job["finished_at"] and (now - job["finished_at"]) > 300:
            return None
        return {
            "id": job["id"],
            "meeting_id": job["meeting_id"],
            "type": job["type"],
            "status": job["status"],
            "stage": job["stage"],
            "progress": job["progress"],
            "model": job.get("model", ""),
            "started_at": job["started_at"],
            "updated_at": job["updated_at"],
            "finished_at": job["finished_at"],
            "elapsed_sec": max(0, int(end_ts - job["started_at"])),
            "error": job.get("error", ""),
            "steps": [dict(s) for s in job.get("steps", [])],
        }


def _get_meeting_lock(meeting_id: str) -> threading.Lock:
    with _meeting_locks_guard:
        lk = _meeting_locks.get(meeting_id)
        if lk is None:
            lk = threading.Lock()
            _meeting_locks[meeting_id] = lk
        return lk


# ---------------------------------------------------------------------------
# Config & Category Helpers
# ---------------------------------------------------------------------------
_HTTPS = "https" + "://"


def _mask_api_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    return (k[:4] + "****" + k[-4:]) if len(k) > 10 else "****"


def _ensure_config_profiles(cfg: Dict[str, Any]) -> Dict[str, Any]:
    profiles = cfg.get("model_profiles")
    if not isinstance(profiles, list):
        profiles = []
    cleaned: List[Dict[str, Any]] = []
    seen_ids = set()
    for p in profiles:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or f"prof-{uuid.uuid4().hex[:8]}").strip()
        if pid in seen_ids:
            pid = f"prof-{uuid.uuid4().hex[:8]}"
        seen_ids.add(pid)
        prov = str(p.get("provider") or "zhipu").strip()
        mdl = str(p.get("model") or "").strip()
        name = str(p.get("name") or "").strip() or (f"{prov} · {mdl}" if mdl else prov)
        cleaned.append({
            "id": pid,
            "name": name,
            "provider": prov,
            "base_url": str(p.get("base_url") or "").strip(),
            "api_key": str(p.get("api_key") or "").strip(),
            "model": mdl,
            "created_at": str(p.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M")),
        })
    if not cleaned:
        prov = str(cfg.get("provider") or "zhipu").strip()
        mdl = str(cfg.get("model") or "GLM-5.4").strip()
        cleaned.append({
            "id": "default",
            "name": f"{prov} · {mdl}" if mdl else prov,
            "provider": prov,
            "base_url": str(cfg.get("base_url") or (_HTTPS + "open.bigmodel.cn/api/paas/v4")).strip(),
            "api_key": str(cfg.get("api_key") or "").strip(),
            "model": mdl,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    # Decoupled provider_keys pool: 1 supplier credential shared by N models of that supplier
    raw_pkeys = cfg.get("provider_keys")
    provider_keys: Dict[str, Dict[str, str]] = {}
    if isinstance(raw_pkeys, dict):
        for k, v in raw_pkeys.items():
            pk = str(k or "").strip()
            if not pk:
                continue
            if isinstance(v, dict):
                provider_keys[pk] = {
                    "api_key": str(v.get("api_key") or "").strip(),
                    "base_url": str(v.get("base_url") or "").strip(),
                }
            elif isinstance(v, str) and v.strip():
                provider_keys[pk] = {"api_key": v.strip(), "base_url": ""}
    # Auto-migrate existing top-level & profile keys into provider_keys
    top_prov = str(cfg.get("provider") or "zhipu").strip()
    top_key = str(cfg.get("api_key") or "").strip()
    if top_prov and top_key and not provider_keys.get(top_prov, {}).get("api_key"):
        provider_keys[top_prov] = {
            "api_key": top_key,
            "base_url": str(cfg.get("base_url") or "").strip(),
        }
    for p in cleaned:
        pv = p["provider"]
        if pv != "custom" and p.get("api_key") and not provider_keys.get(pv, {}).get("api_key"):
            provider_keys[pv] = {"api_key": p["api_key"], "base_url": p.get("base_url", "")}
    # Inherit shared provider key for any profile missing its own key
    for p in cleaned:
        pv = p["provider"]
        if pv != "custom" and not p.get("api_key") and provider_keys.get(pv, {}).get("api_key"):
            p["api_key"] = provider_keys[pv]["api_key"]
            if not p.get("base_url") and provider_keys[pv].get("base_url"):
                p["base_url"] = provider_keys[pv]["base_url"]
    cfg["provider_keys"] = provider_keys

    active_id = str(cfg.get("active_profile_id") or "").strip()
    active_prof = next((p for p in cleaned if p["id"] == active_id), None)
    if active_prof is None:
        active_prof = cleaned[0]
        active_id = active_prof["id"]
    cfg["model_profiles"] = cleaned
    cfg["active_profile_id"] = active_id
    # Sync top-level legacy fields from active profile
    cfg["provider"] = active_prof["provider"]
    cfg["base_url"] = active_prof["base_url"]
    cfg["api_key"] = active_prof["api_key"]
    cfg["model"] = active_prof["model"]
    return cfg


def _mask_profile(p: Dict[str, Any]) -> Dict[str, Any]:
    key = str(p.get("api_key") or "")
    return {
        "id": p.get("id", ""),
        "name": p.get("name", ""),
        "provider": p.get("provider", "zhipu"),
        "base_url": p.get("base_url", ""),
        "model": p.get("model", ""),
        "has_api_key": bool(key.strip()),
        "api_key_masked": _mask_api_key(key),
        "created_at": p.get("created_at", ""),
    }


DEFAULT_GLOSSARY: List[str] = [
    "九恒星", "浪潮", "SRM", "用友U8", "供电煤耗", "厂用电率",
    "标煤单价", "利用小时数", "财务共享", "吉利百矿", "银企直联",
    "预付账款", "应付账款",
]


def load_config() -> Dict[str, Any]:
    default_cfg: Dict[str, Any] = {
        "provider": "zhipu",
        "base_url": _HTTPS + "open.bigmodel.cn/api/paas/v4",
        "api_key": "",
        "model": "glm-4-flash",
        "whisper_model": "large-v3-turbo",
        "language": "zh",
        "custom_prompt": "",
        "fast_model": "",
        "analysis_depth": "standard",
        "glossary": list(DEFAULT_GLOSSARY),
        "asr_proofread": True,
        "network_mode": "auto",
        "proxy_url": "",
        "model_profiles": [],
        "active_profile_id": "",
    }
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                default_cfg.update(saved)
        except Exception:
            pass
    return _ensure_config_profiles(default_cfg)


def save_config(cfg: Dict[str, Any]) -> None:
    _ensure_config_profiles(cfg)
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def load_category_items() -> List[Dict[str, str]]:
    if CATEGORIES_PATH.exists():
        try:
            raw = json.loads(CATEGORIES_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, list) and raw:
                items: List[Dict[str, str]] = []
                seen = set()
                for entry in raw:
                    if isinstance(entry, dict) and entry.get("name"):
                        nm = str(entry["name"]).strip()
                        grp = entry.get("group") if entry.get("group") in VALID_CATEGORY_GROUPS else _infer_category_group(nm)
                    elif isinstance(entry, str) and entry.strip():
                        nm = entry.strip()
                        grp = _infer_category_group(nm)
                    else:
                        continue
                    if nm and nm not in seen:
                        seen.add(nm)
                        items.append({"name": nm, "group": grp})
                if items:
                    return items
        except Exception:
            pass
    save_category_items(list(DEFAULT_CATEGORY_ITEMS))
    return [dict(c) for c in DEFAULT_CATEGORY_ITEMS]


def save_category_items(items: List[Dict[str, str]]) -> None:
    CATEGORIES_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def load_categories() -> List[str]:
    return [c["name"] for c in load_category_items()]


def save_categories(cats: List[str]) -> None:
    existing = {c["name"]: c["group"] for c in load_category_items()}
    items = [{"name": nm, "group": existing.get(nm, _infer_category_group(nm))} for nm in cats if nm]
    save_category_items(items)


def load_voiceprints() -> List[Dict[str, Any]]:
    if VOICEPRINTS_PATH.exists():
        try:
            vps = json.loads(VOICEPRINTS_PATH.read_text(encoding="utf-8"))
            if isinstance(vps, list):
                return vps
        except Exception:
            pass
    return []


def save_voiceprints(vps: List[Dict[str, Any]]) -> None:
    VOICEPRINTS_PATH.write_text(json.dumps(vps, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Meeting Storage Helpers
# ---------------------------------------------------------------------------
def meeting_dir(meeting_id: str) -> Path:
    if not re.match(r"^[a-zA-Z0-9_-]+$", meeting_id):
        raise HTTPException(status_code=400, detail="无效的会议 ID")
    return MEETINGS_DIR / meeting_id


def load_meeting(meeting_id: str) -> Dict[str, Any]:
    m_dir = meeting_dir(meeting_id)
    meta_path = m_dir / "meeting.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail="未找到该会议记录")
    return json.loads(meta_path.read_text(encoding="utf-8"))


def save_meeting(meeting_id: str, data: Dict[str, Any]) -> None:
    m_dir = meeting_dir(meeting_id)
    m_dir.mkdir(parents=True, exist_ok=True)
    with _get_meeting_lock(meeting_id):
        data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        tmp_path = m_dir / f".meeting.{uuid.uuid4().hex[:8]}.tmp"
        tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, m_dir / "meeting.json")


def format_ts(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


# ---------------------------------------------------------------------------
# Audio Helpers & Offline Speaker Diarization (Acoustic Clustering)
# ---------------------------------------------------------------------------
def _win_no_window_kwargs() -> Dict[str, Any]:
    """Hide child console windows when invoking ffmpeg/ffprobe on Windows."""
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def get_audio_duration(audio_path: Path) -> float:
    try:
        cmd = [FFMPEG_BIN, "-i", str(audio_path)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, **_win_no_window_kwargs())
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return 0.0


def convert_to_wav16k(src_path: Path, dst_wav: Path) -> None:
    cmd = [
        FFMPEG_BIN,
        "-y",
        "-i",
        str(src_path),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "wav",
        str(dst_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, **_win_no_window_kwargs())
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg 转码失败: {proc.stderr[-300:]}")


def _load_wav16k_float32(wav_path: Path) -> np.ndarray:
    """Load a 16kHz mono 16-bit PCM WAV directly as float32 numpy array (bypasses PyAV)."""
    try:
        with wave.open(str(wav_path), "rb") as wf:
            if wf.getframerate() == 16000 and wf.getnchannels() == 1 and wf.getsampwidth() == 2:
                raw = wf.readframes(wf.getnframes())
                return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception:
        pass
    tmp_wav = wav_path.with_name(f".norm_{uuid.uuid4().hex[:8]}.wav")
    try:
        convert_to_wav16k(wav_path, tmp_wav)
        with wave.open(str(tmp_wav), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    finally:
        tmp_wav.unlink(missing_ok=True)


def _extract_segment_embedding(samples: np.ndarray, sr: int = 16000) -> Optional[np.ndarray]:
    """Extract lightweight offline spectral/voiceprint feature vector for a speech segment."""
    if len(samples) < int(sr * 0.25):
        return None
    # Pre-emphasis
    emphasized = np.append(samples[0], samples[1:] - 0.97 * samples[:-1])
    frame_len = 400  # 25ms
    hop = 160  # 10ms
    num_frames = 1 + (len(emphasized) - frame_len) // hop
    if num_frames < 3:
        return None
    # Cap frames to keep fast on very long segments
    step = max(1, num_frames // 200)
    idx = np.arange(0, num_frames, step)
    window = np.hamming(frame_len)
    nfft = 512
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    # 24 log-spaced filter bands between 80Hz and 7600Hz
    edges = np.geomspace(80.0, 7600.0, 26)
    fbank = np.zeros((24, len(freqs)), dtype=np.float32)
    for b in range(24):
        left, center, right = edges[b], edges[b + 1], edges[b + 2]
        up = (freqs - left) / max(center - left, 1e-6)
        down = (right - freqs) / max(right - center, 1e-6)
        fbank[b] = np.maximum(0.0, np.minimum(up, down))

    feats = []
    for i in idx:
        start = i * hop
        frame = emphasized[start : start + frame_len] * window
        spec = np.abs(np.fft.rfft(frame, n=nfft)) ** 2
        if spec.sum() < 1e-8:
            continue
        mel_e = np.log(np.dot(fbank, spec) + 1e-8)
        # Approximate pitch / spectral centroid
        centroid = float(np.sum(freqs * spec) / (np.sum(spec) + 1e-8)) / 4000.0
        feats.append(np.append(mel_e, centroid))
    if not feats:
        return None
    arr = np.vstack(feats)
    vec = np.concatenate([np.mean(arr, axis=0), np.std(arr, axis=0)])
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 1e-8 else None


def _match_single_embedding_to_voiceprint(vec: np.ndarray, enrolled_vps: List[Dict[str, Any]], threshold: float = 0.86) -> Optional[str]:
    best_name: Optional[str] = None
    best_sim = threshold
    for vp in enrolled_vps:
        vp_vec = np.asarray(vp.get("embedding", []), dtype=np.float32)
        if vp_vec.shape != vec.shape:
            continue
        sim = float(np.dot(vec, vp_vec))
        if sim >= best_sim:
            best_sim = sim
            best_name = vp.get("name")
    return best_name


def assign_speakers_offline(wav_path: Path, segments: List[Dict[str, Any]], max_speakers: int = 6) -> List[Dict[str, Any]]:
    """Offline acoustic clustering to assign 说话人1..N (and match enrolled voiceprints even for short clips)."""
    if not segments:
        return segments
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception:
        for s in segments:
            s["speaker"] = "说话人1"
        return segments

    embeddings = []
    valid_indices = []
    for i, seg in enumerate(segments):
        s_idx = max(0, int(seg["start"] * sr))
        e_idx = min(len(audio), int(seg["end"] * sr))
        emb = _extract_segment_embedding(audio[s_idx:e_idx], sr)
        if emb is not None:
            embeddings.append(emb)
            valid_indices.append(i)

    enrolled_vps = load_voiceprints()
    if len(embeddings) < 3:
        matched_name = "说话人1"
        if embeddings and enrolled_vps:
            c_vec = np.mean(np.vstack(embeddings), axis=0)
            c_norm = np.linalg.norm(c_vec)
            if c_norm > 1e-8:
                hit = _match_single_embedding_to_voiceprint(c_vec / c_norm, enrolled_vps)
                if hit:
                    matched_name = hit
        for s in segments:
            s["speaker"] = matched_name
        return segments

    if pdist is None or linkage is None or fcluster is None:
        for s in segments:
            s.setdefault("speaker", "说话人1")
        return segments

    X = np.vstack(embeddings)
    dists = pdist(X, metric="cosine")
    dists = np.nan_to_num(dists, nan=0.5)
    Z = linkage(dists, method="average")
    # Adaptive threshold: cluster when cosine distance > 0.22, capped at max_speakers
    labels = fcluster(Z, t=0.22, criterion="distance")
    unique_labels = np.unique(labels)
    if len(unique_labels) > max_speakers:
        labels = fcluster(Z, t=max_speakers, criterion="maxclust")

    # Match cluster centroids against enrolled local voiceprints
    enrolled_vps = load_voiceprints()
    cluster_centroids: Dict[int, np.ndarray] = {}
    for lbl_int in np.unique(labels):
        mask = labels == lbl_int
        c_vec = np.mean(X[mask], axis=0)
        c_norm = np.linalg.norm(c_vec)
        if c_norm > 1e-8:
            cluster_centroids[int(lbl_int)] = c_vec / c_norm

    matched_cluster_names: Dict[int, str] = {}
    used_vp_names = set()
    if enrolled_vps:
        candidates = []
        for lbl_int, c_vec in cluster_centroids.items():
            for vp in enrolled_vps:
                vp_vec = np.asarray(vp.get("embedding", []), dtype=np.float32)
                if vp_vec.shape != c_vec.shape:
                    continue
                sim = float(np.dot(c_vec, vp_vec))
                if sim >= 0.86:
                    candidates.append((sim, lbl_int, vp["name"]))
        candidates.sort(key=lambda x: x[0], reverse=True)
        for sim, lbl_int, vp_name in candidates:
            if lbl_int not in matched_cluster_names and vp_name not in used_vp_names:
                matched_cluster_names[lbl_int] = vp_name
                used_vp_names.add(vp_name)

    # Map cluster IDs to enrolled voiceprint name or appearance order: 说话人1, 说话人2, ...
    cluster_to_name: Dict[int, str] = {}
    fallback_idx = 1
    assigned: Dict[int, str] = {}
    for seg_i, lbl in zip(valid_indices, labels):
        lbl_int = int(lbl)
        if lbl_int not in cluster_to_name:
            if lbl_int in matched_cluster_names:
                cluster_to_name[lbl_int] = matched_cluster_names[lbl_int]
            else:
                cluster_to_name[lbl_int] = f"说话人{fallback_idx}"
                fallback_idx += 1
        assigned[seg_i] = cluster_to_name[lbl_int]

    last_speaker = "说话人1"
    for i, seg in enumerate(segments):
        if i in assigned:
            last_speaker = assigned[i]
        seg["speaker"] = last_speaker
    return segments


# ---------------------------------------------------------------------------
# Whisper Transcription Engine
# ---------------------------------------------------------------------------
DEFAULT_WHISPER_MODEL = "large-v3-turbo"
_WHISPER_PREFERENCE = ["large-v3-turbo"]
_whisper_dl_lock = threading.Lock()
_whisper_dl_state: Dict[str, Any] = {
    "status": "idle",
    "model": "",
    "progress": 0,
    "stage": "",
    "error": "",
}


def _resolve_local_whisper_dir(model_name: str) -> Optional[Path]:
    """Check project-local models/ directory for a complete offline faster-whisper model."""
    clean = (model_name or "").strip()
    if not clean:
        return None
    for cand in (MODELS_DIR / f"faster-whisper-{clean}", MODELS_DIR / clean):
        model_bin = cand / "model.bin"
        if model_bin.is_file() and model_bin.stat().st_size > 10 * 1024 * 1024:
            return cand
    return None


def _list_cached_whisper_models() -> List[str]:
    """Scan project models/ directory and HuggingFace cache for ready-to-use faster-whisper models."""
    found: List[str] = []
    seen = set()

    # 1. Project-local models/ directory (zero permission issues, 100% offline)
    if MODELS_DIR.exists():
        try:
            for d in MODELS_DIR.iterdir():
                if not d.is_dir():
                    continue
                model_bin = d / "model.bin"
                if not (model_bin.is_file() and model_bin.stat().st_size > 10 * 1024 * 1024):
                    continue
                low = d.name.lower()
                key = d.name[len("faster-whisper-") :] if low.startswith("faster-whisper-") else d.name
                if key and key not in seen:
                    seen.add(key)
                    found.append(key)
        except Exception:
            pass

    # 2. HuggingFace Hub cache directories
    roots: List[Path] = []
    env_cache = os.environ.get("HF_HUB_CACHE", "").strip()
    if env_cache:
        roots.append(Path(env_cache))
    roots.append(Path.home() / ".cache" / "huggingface" / "hub")

    for root in roots:
        if not root.exists():
            continue
        try:
            for d in root.iterdir():
                if not d.is_dir():
                    continue
                low = d.name.lower()
                if "faster-whisper-" not in low:
                    continue
                snaps = d / "snapshots"
                if not snaps.exists():
                    continue
                has_bin = any((s / "model.bin").is_file() for s in snaps.iterdir() if s.is_dir())
                if not has_bin:
                    continue
                key = d.name[low.index("faster-whisper-") + len("faster-whisper-") :]
                if key and key not in seen:
                    seen.add(key)
                    found.append(key)
        except Exception:
            continue

    def _sort_key(name: str) -> tuple:
        return (_WHISPER_PREFERENCE.index(name) if name in _WHISPER_PREFERENCE else 99, name)

    found.sort(key=_sort_key)
    return found


def _load_whisper_from_local_or_cache(model_name: str, threads: int):
    from faster_whisper import WhisperModel

    local_dir = _resolve_local_whisper_dir(model_name)
    if local_dir is not None:
        return WhisperModel(
            str(local_dir),
            device="cpu",
            compute_type="int8",
            cpu_threads=threads,
            local_files_only=True,
        )
    return WhisperModel(
        model_name,
        device="cpu",
        compute_type="int8",
        cpu_threads=threads,
        local_files_only=True,
    )


def get_whisper_model(model_name: str):
    global _whisper_model, _whisper_model_name
    with _whisper_lock:
        if _whisper_model is not None and _whisper_model_name == model_name:
            return _whisper_model
        from faster_whisper import WhisperModel

        threads = max(4, os.cpu_count() or 4)
        cached = _list_cached_whisper_models()
        if model_name in cached:
            _whisper_model = _load_whisper_from_local_or_cache(model_name, threads)
            _whisper_model_name = model_name
            return _whisper_model

        try:
            _whisper_model = WhisperModel(
                model_name,
                device="cpu",
                compute_type="int8",
                cpu_threads=threads,
            )
            _whisper_model_name = model_name
            return _whisper_model
        except Exception as load_err:
            print(f"[whisper] 无法加载模型 {model_name}: {load_err}", file=sys.stderr, flush=True)
            if cached:
                fallback = cached[0]
                print(f"[whisper] 自动回退到本地已缓存模型: {fallback}", file=sys.stderr, flush=True)
                _whisper_model = _load_whisper_from_local_or_cache(fallback, threads)
                _whisper_model_name = fallback
                return _whisper_model
            raise RuntimeError(
                f"本地尚未缓存 Whisper 模型（{model_name}），且当前无法连接模型下载源。"
                "请点击录音页「下载离线 Whisper 模型」或重启工作台后一键下载；当前录音文件已安全保存在本地。"
            )


def merge_adjacent_segments(raw_segments: List[Dict[str, Any]], max_gap: float = 1.8, max_chars: int = 220) -> List[Dict[str, Any]]:
    """Merge short consecutive utterances from the same speaker for clean readability."""
    if not raw_segments:
        return []
    merged = [dict(raw_segments[0])]
    for seg in raw_segments[1:]:
        prev = merged[-1]
        same_speaker = prev.get("speaker") == seg.get("speaker")
        gap = seg["start"] - prev["end"]
        if same_speaker and gap <= max_gap and len(prev["text"]) + len(seg["text"]) <= max_chars:
            prev["end"] = seg["end"]
            sep = "" if re.search(r"[\u4e00-\u9fff]$", prev["text"]) else " "
            prev["text"] = f"{prev['text']}{sep}{seg['text']}"
        else:
            merged.append(dict(seg))
    for i, seg in enumerate(merged):
        seg["id"] = f"seg-{i + 1}"
    return merged


# ---------------------------------------------------------------------------
# AI Analysis Client (OpenAI-Compatible REST API)
# ---------------------------------------------------------------------------
def _strip_think_tags(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def _usage_model_key(provider: str, model: str) -> str:
    return f"{(provider or 'custom').strip().lower()}/{(model or 'unknown').strip().lower()}"


def _empty_usage_doc() -> Dict[str, Any]:
    return {
        "total": {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "by_date": {},
        "by_model": {},
        "by_date_model": {},
    }


def _load_usage() -> Dict[str, Any]:
    if USAGE_PATH.exists():
        try:
            raw = json.loads(USAGE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                doc = _empty_usage_doc()
                doc.update(raw)
                doc.setdefault("by_date_model", {})
                return doc
        except Exception:
            pass
    return _empty_usage_doc()


def _save_usage(doc: Dict[str, Any]) -> None:
    USAGE_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")


def _record_llm_usage(
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    estimated: bool = False,
) -> None:
    pt = max(0, int(prompt_tokens or 0))
    ct = max(0, int(completion_tokens or 0))
    tt = max(0, int(total_tokens or (pt + ct)))
    today = datetime.now().strftime("%Y-%m-%d")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    disp_provider = (provider or "custom").strip()
    disp_model = (model or "unknown").strip()
    key = _usage_model_key(disp_provider, disp_model)
    try:
        with _usage_lock:
            doc = _load_usage()
            tot = doc.setdefault("total", {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
            tot["calls"] = int(tot.get("calls", 0)) + 1
            tot["prompt_tokens"] = int(tot.get("prompt_tokens", 0)) + pt
            tot["completion_tokens"] = int(tot.get("completion_tokens", 0)) + ct
            tot["total_tokens"] = int(tot.get("total_tokens", 0)) + tt

            by_date = doc.setdefault("by_date", {})
            d_rec = by_date.setdefault(today, {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
            d_rec["calls"] = int(d_rec.get("calls", 0)) + 1
            d_rec["prompt_tokens"] = int(d_rec.get("prompt_tokens", 0)) + pt
            d_rec["completion_tokens"] = int(d_rec.get("completion_tokens", 0)) + ct
            d_rec["total_tokens"] = int(d_rec.get("total_tokens", 0)) + tt
            if len(by_date) > 60:
                for old_k in sorted(by_date.keys())[:-60]:
                    by_date.pop(old_k, None)

            by_model = doc.setdefault("by_model", {})
            m_rec = by_model.setdefault(
                key,
                {
                    "provider": disp_provider,
                    "model": disp_model,
                    "calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                },
            )
            m_rec["provider"] = disp_provider
            m_rec["model"] = disp_model
            m_rec["calls"] = int(m_rec.get("calls", 0)) + 1
            m_rec["prompt_tokens"] = int(m_rec.get("prompt_tokens", 0)) + pt
            m_rec["completion_tokens"] = int(m_rec.get("completion_tokens", 0)) + ct
            m_rec["total_tokens"] = int(m_rec.get("total_tokens", 0)) + tt
            m_rec["last_used_at"] = now_str
            if estimated:
                m_rec["has_estimated"] = True

            by_dm = doc.setdefault("by_date_model", {})
            day_map = by_dm.setdefault(today, {})
            dm_rec = day_map.setdefault(
                key,
                {
                    "provider": disp_provider,
                    "model": disp_model,
                    "calls": 0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                },
            )
            dm_rec["provider"] = disp_provider
            dm_rec["model"] = disp_model
            dm_rec["calls"] = int(dm_rec.get("calls", 0)) + 1
            dm_rec["prompt_tokens"] = int(dm_rec.get("prompt_tokens", 0)) + pt
            dm_rec["completion_tokens"] = int(dm_rec.get("completion_tokens", 0)) + ct
            dm_rec["total_tokens"] = int(dm_rec.get("total_tokens", 0)) + tt
            if len(by_dm) > 30:
                for old_k in sorted(by_dm.keys())[:-30]:
                    by_dm.pop(old_k, None)

            _save_usage(doc)
    except Exception:
        pass


def _is_reasoning_model(m_name: str) -> bool:
    ml = (m_name or "").strip().lower()
    return any(k in ml for k in ("glm-5", "glm-4.7", "glm-4.6", "glm-4.5", "glm-z1", "deepseek-r1", "reasoner", "qwq", "o1", "o3"))


def _is_zhipu_endpoint(model: str, base_url: str) -> bool:
    ml = (model or "").strip().lower()
    bl = (base_url or "").strip().lower()
    return "bigmodel.cn" in bl or ml.startswith("glm-")


def _apply_thinking_controls(
    payload: Dict[str, Any],
    model: str,
    base_url: str,
    thinking_mode: Optional[str],
    reasoning_effort: Optional[str],
) -> None:
    """Apply provider-compatible thinking controls without blocking unsupported endpoints."""
    if not _is_reasoning_model(model):
        return
    tmode = (thinking_mode or "").strip().lower()
    reff = (reasoning_effort or "").strip().lower()
    if tmode == "disabled":
        if _is_zhipu_endpoint(model, base_url):
            payload["thinking"] = {"type": "disabled"}
        else:
            payload["reasoning_effort"] = "low"
        return
    if tmode == "low":
        payload["reasoning_effort"] = "low"
        return
    if reff and tmode != "enabled":
        payload["reasoning_effort"] = reff


def _resolve_task_cfg(cfg: Optional[Dict[str, Any]] = None, task_kind: str = "primary") -> Dict[str, Any]:
    """Resolve model config for a task kind ('primary' or 'fast'). Zero-config auto-pairing."""
    base = dict(cfg or load_config())
    if task_kind != "fast":
        return base
    explicit_fast = str(base.get("fast_model") or "").strip()
    if explicit_fast:
        base["model"] = explicit_fast
        return base
    prov = str(base.get("provider") or "zhipu").strip()
    preset_fast = str((PROVIDER_PRESETS.get(prov) or {}).get("fast_model") or "").strip()
    if preset_fast:
        base["model"] = preset_fast
    return base


_DEFAULT_HTTP_UA = f"RecordingAnalysisAssistant/{APP_VERSION} (OpenAI-Compatible-Client)"


def _get_network_settings(cfg: Optional[Dict[str, Any]] = None) -> tuple[str, str]:
    c = cfg if isinstance(cfg, dict) else load_config()
    mode = str(c.get("network_mode") or "auto").strip().lower()
    if mode not in ("auto", "direct", "proxy"):
        mode = "auto"
    proxy_url = str(c.get("proxy_url") or "").strip()
    return mode, proxy_url


def _has_system_proxy() -> bool:
    try:
        proxies = urllib.request.getproxies()
        return bool(proxies and any(str(v).strip() for v in proxies.values()))
    except Exception:
        return False


def _build_http_opener(mode: str, proxy_url: str = "", force_direct: bool = False) -> urllib.request.OpenerDirector:
    if force_direct or mode == "direct":
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if mode == "proxy" and proxy_url:
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    return urllib.request.build_opener()


def _decode_http_body(resp: Any, raw: bytes) -> str:
    if not raw:
        return ""
    enc = ""
    try:
        hdrs = getattr(resp, "headers", None)
        if hdrs is not None:
            enc = str(hdrs.get("Content-Encoding") or "").strip().lower()
    except Exception:
        enc = ""
    data = raw
    if enc == "gzip" or (not enc and len(raw) >= 2 and raw[0] == 0x1F and raw[1] == 0x8B):
        try:
            data = gzip.decompress(raw)
        except Exception:
            data = raw
    elif enc == "deflate":
        try:
            data = zlib.decompress(raw)
        except Exception:
            try:
                data = zlib.decompress(raw, -zlib.MAX_WBITS)
            except Exception:
                data = raw
    return data.decode("utf-8", errors="replace")


def _format_non_json_error(url: str, status: int, content_type: str, text: str, used_proxy: bool) -> str:
    host = urllib.parse.urlparse(url).netloc or url[:60]
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    preview = cleaned[:120] if cleaned else "（空响应体）"
    via = "经系统代理" if used_proxy else "直连"
    ct = content_type or "未知类型"
    return (
        f"接口 {host} 返回了非 JSON 内容（HTTP {status}，{ct}，{via}，内容预览：{preview}）。"
        "常见原因：公司内网/Windows 系统代理拦截，或 Base URL 填写有误；可在「设置 → 备份与系统」切换为「强制直连」后重试。"
    )


def _http_request_json(
    url: str,
    *,
    method: str = "POST",
    headers: Optional[Dict[str, str]] = None,
    data: Optional[bytes] = None,
    timeout: float = 30.0,
    cfg: Optional[Dict[str, Any]] = None,
) -> tuple[int, Any, bool]:
    """Unified JSON HTTP helper with gzip decompression, User-Agent, clear non-JSON diagnostics,
    and automatic proxy->direct fallback on Windows/corporate networks when network_mode == 'auto'."""
    req_headers: Dict[str, str] = {
        "User-Agent": _DEFAULT_HTTP_UA,
        "Accept": "application/json",
        "Accept-Encoding": "gzip, identity",
    }
    if headers:
        req_headers.update(headers)

    mode, proxy_url = _get_network_settings(cfg)
    is_local = ("127.0.0.1" in url or "localhost" in url)
    effective_mode = "direct" if is_local else mode
    sys_proxy_active = (not is_local) and (effective_mode == "auto") and _has_system_proxy()

    def _run_once(force_direct: bool) -> tuple[int, Any]:
        opener = _build_http_opener(effective_mode, proxy_url, force_direct=force_direct)
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        with opener.open(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            ct = str(resp.headers.get("Content-Type") or "").strip() if getattr(resp, "headers", None) else ""
            text = _decode_http_body(resp, resp.read())
        stripped = text.strip()
        if not stripped:
            raise ValueError(_format_non_json_error(url, status, ct, text, used_proxy=(not force_direct and sys_proxy_active)))
        try:
            return status, json.loads(stripped)
        except json.JSONDecodeError as je:
            raise ValueError(_format_non_json_error(url, status, ct, text, used_proxy=(not force_direct and sys_proxy_active))) from je

    try:
        st, parsed = _run_once(force_direct=False)
        return st, parsed, False
    except urllib.error.HTTPError as he:
        if sys_proxy_active and he.code in (407, 502, 503, 504):
            try:
                st, parsed = _run_once(force_direct=True)
                return st, parsed, True
            except Exception:
                pass
        raise
    except (ValueError, urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        if sys_proxy_active:
            try:
                st, parsed = _run_once(force_direct=True)
                return st, parsed, True
            except Exception:
                pass
        raise


def _http_open_stream(
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    data: Optional[bytes] = None,
    timeout: float = 120.0,
    cfg: Optional[Dict[str, Any]] = None,
) -> Any:
    """Unified streaming HTTP opener (SSE) with User-Agent, identity encoding,
    and automatic proxy->direct fallback when system proxy intercepts or fails."""
    req_headers: Dict[str, str] = {
        "User-Agent": _DEFAULT_HTTP_UA,
        "Accept-Encoding": "identity",
    }
    if headers:
        req_headers.update(headers)

    mode, proxy_url = _get_network_settings(cfg)
    is_local = ("127.0.0.1" in url or "localhost" in url)
    effective_mode = "direct" if is_local else mode
    sys_proxy_active = (not is_local) and (effective_mode == "auto") and _has_system_proxy()

    def _open_once(force_direct: bool) -> Any:
        opener = _build_http_opener(effective_mode, proxy_url, force_direct=force_direct)
        req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
        return opener.open(req, timeout=timeout)

    try:
        resp = _open_once(force_direct=False)
        ct = str(resp.headers.get("Content-Type") or "").lower() if getattr(resp, "headers", None) else ""
        if sys_proxy_active and "text/html" in ct:
            try:
                resp.close()
            except Exception:
                pass
            return _open_once(force_direct=True)
        return resp
    except urllib.error.HTTPError as he:
        if sys_proxy_active and he.code in (407, 502, 503, 504):
            try:
                return _open_once(force_direct=True)
            except Exception:
                pass
        raise
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        if sys_proxy_active:
            try:
                return _open_once(force_direct=True)
            except Exception:
                pass
        raise


def call_llm(
    messages: List[Dict[str, str]],
    cfg: Optional[Dict[str, Any]] = None,
    temperature: float = 0.25,
    max_tokens: Optional[int] = None,
    json_mode: bool = False,
    reasoning_effort: Optional[str] = None,
    thinking_mode: Optional[str] = None,
) -> str:
    cfg = cfg or load_config()
    api_key = (cfg.get("api_key") or "").strip()
    base_url = (cfg.get("base_url") or "").strip().rstrip("/")
    model = (cfg.get("model") or "").strip()

    if not base_url or not model:
        raise ValueError("尚未配置 API Base URL 或模型名称")
    if not api_key and "127.0.0.1" not in base_url and "localhost" not in base_url:
        raise ValueError("尚未配置 API Key，请先在右上角「API 模型配置」中填写")

    url = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    is_reason = _is_reasoning_model(model)
    tmode = (thinking_mode or "").strip().lower()
    eff_max_tokens = int(max_tokens) if max_tokens else None
    if is_reason:
        min_tok = 8192 if tmode == "disabled" else 16384
        eff_max_tokens = max(eff_max_tokens or 0, min_tok)
    req_timeout = 120 if (not is_reason or tmode == "disabled") else 240
    use_effort = (reasoning_effort or "").strip().lower() if (is_reason and reasoning_effort) else ""

    def _do_request(use_json_mode: bool, effort_val: str, use_thinking: Optional[str]) -> str:
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if eff_max_tokens:
            payload["max_tokens"] = eff_max_tokens
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}
        _apply_thinking_controls(payload, model, base_url, use_thinking, effort_val)

        _, body, _ = _http_request_json(
            url,
            method="POST",
            headers=headers,
            data=json.dumps(payload).encode("utf-8"),
            timeout=req_timeout,
            cfg=cfg,
        )
        usage = body.get("usage") if isinstance(body, dict) else None
        if isinstance(usage, dict):
            _record_llm_usage(
                provider=str(cfg.get("provider") or "custom"),
                model=model,
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                total_tokens=int(usage.get("total_tokens") or 0),
            )
        choices = body.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise RuntimeError("模型返回内容为空，请稍后重试")
        choice0 = choices[0]
        finish_reason = str(choice0.get("finish_reason") or "").strip()
        msg = choice0.get("message") or {}
        content = str(msg.get("content") or "").strip()
        reasoning = str(msg.get("reasoning_content") or "").strip()
        if not content:
            print(
                f"[call_llm] empty content (model={model}, json_mode={use_json_mode}, finish_reason={finish_reason}, reasoning_len={len(reasoning)})",
                file=sys.stderr,
                flush=True,
            )
            if finish_reason == "length":
                raise RuntimeError("模型思考过程耗尽输出长度，未输出正文（正在重试或请切换模型）")
            if use_json_mode:
                raise RuntimeError("模型仅返回思考过程，未输出正式 JSON 正文")
            raise RuntimeError("模型仅返回思考过程，未输出正式正文")
        cleaned = _strip_think_tags(content)
        if not cleaned:
            raise RuntimeError("模型未返回有效文本内容")
        return cleaned

    def _is_retryable_http(code: int, body_txt: str) -> bool:
        if code in (429, 502, 503, 504):
            return True
        return any(tag in body_txt for tag in ("\"1302\"", "\"1305\"", "1302", "1305", "rate_limit", "overloaded"))

    use_json = json_mode
    cur_effort = use_effort
    cur_thinking: Optional[str] = thinking_mode
    retry_delays = (2.0, 4.0, 8.0)
    for attempt in range(len(retry_delays) + 1):
        try:
            return _do_request(use_json, cur_effort, cur_thinking)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            if cur_thinking and e.code in (400, 422):
                print(f"[call_llm] dropping unsupported thinking={cur_thinking}: {err_body[:160]}", file=sys.stderr, flush=True)
                cur_thinking = None
                continue
            # Auto-drop reasoning_effort if provider/model rejects it (never block)
            if cur_effort and e.code in (400, 422):
                print(f"[call_llm] dropping unsupported reasoning_effort={cur_effort}: {err_body[:160]}", file=sys.stderr, flush=True)
                cur_effort = ""
                continue
            # Some OpenAI-compatible providers/models reject response_format; retry without it
            if use_json and e.code in (400, 422):
                use_json = False
                continue
            if attempt < len(retry_delays) and _is_retryable_http(e.code, err_body):
                time.sleep(retry_delays[attempt])
                continue
            if "1302" in err_body or e.code == 429:
                raise RuntimeError(f"触发模型速率/并发限制（已自动重试 {attempt} 次仍限流，请稍后再试）: {err_body[:220]}")
            if "1305" in err_body:
                raise RuntimeError(f"平台高峰期服务过载（已自动重试 {attempt} 次，请稍后再试）: {err_body[:220]}")
            raise RuntimeError(f"API 请求失败 ({e.code}): {err_body[:300]}")
        except Exception as e:
            if attempt < len(retry_delays) and isinstance(e, (urllib.error.URLError, TimeoutError)):
                time.sleep(retry_delays[attempt])
                continue
            raise RuntimeError(f"API 调用出错: {e}")


def call_llm_stream(
    messages: List[Dict[str, str]],
    cfg: Optional[Dict[str, Any]] = None,
    temperature: float = 0.25,
    max_tokens: Optional[int] = None,
    reasoning_effort: Optional[str] = None,
    thinking_mode: Optional[str] = None,
) -> Iterator[str]:
    """Stream text deltas from an OpenAI-compatible chat/completions endpoint."""
    cfg = cfg or load_config()
    api_key = (cfg.get("api_key") or "").strip()
    base_url = (cfg.get("base_url") or "").strip().rstrip("/")
    model = (cfg.get("model") or "").strip()

    if not base_url or not model:
        raise ValueError("尚未配置 API Base URL 或模型名称")
    if not api_key and "127.0.0.1" not in base_url and "localhost" not in base_url:
        raise ValueError("尚未配置 API Key，请先在右上角「API 模型配置」中填写")

    url = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    _is_reason = _is_reasoning_model(model)
    _tmode = (thinking_mode or "").strip().lower()
    if _is_reason:
        min_tok = 8192 if _tmode == "disabled" else 24576
        payload["max_tokens"] = max(int(max_tokens or 0), min_tok)
        _apply_thinking_controls(payload, model, base_url, thinking_mode, reasoning_effort)
    elif max_tokens:
        payload["max_tokens"] = int(max_tokens)

    def _is_retryable_http(code: int, body_txt: str) -> bool:
        if code in (429, 502, 503, 504):
            return True
        return any(tag in body_txt for tag in ("\"1302\"", "\"1305\"", "1302", "1305", "rate_limit", "overloaded"))

    retry_delays = (2.0, 4.0)
    resp = None
    attempt = 0
    downgraded_stream_opts = False
    downgraded_effort = False
    downgraded_thinking = False
    req_timeout = 120 if (not _is_reason or _tmode == "disabled") else 240
    while True:
        try:
            resp = _http_open_stream(
                url,
                headers=headers,
                data=json.dumps(payload).encode("utf-8"),
                timeout=req_timeout,
                cfg=cfg,
            )
            break
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            if not downgraded_thinking and "thinking" in payload and e.code in (400, 422):
                print(f"[call_llm_stream] dropping unsupported thinking: {err_body[:160]}", file=sys.stderr, flush=True)
                payload.pop("thinking", None)
                downgraded_thinking = True
                continue
            if not downgraded_effort and "reasoning_effort" in payload and e.code in (400, 422):
                print(f"[call_llm_stream] dropping unsupported reasoning_effort: {err_body[:160]}", file=sys.stderr, flush=True)
                payload.pop("reasoning_effort", None)
                downgraded_effort = True
                continue
            if not downgraded_stream_opts and "stream_options" in payload and e.code in (400, 422):
                payload.pop("stream_options", None)
                downgraded_stream_opts = True
                continue
            if attempt < len(retry_delays) and _is_retryable_http(e.code, err_body):
                time.sleep(retry_delays[attempt])
                attempt += 1
                continue
            if "1302" in err_body or e.code == 429:
                raise RuntimeError(f"触发模型速率/并发限制（已自动重试 {attempt} 次仍限流，请稍后再试）: {err_body[:220]}")
            if "1305" in err_body:
                raise RuntimeError(f"平台高峰期服务过载（已自动重试 {attempt} 次，请稍后再试）: {err_body[:220]}")
            raise RuntimeError(f"API 请求失败 ({e.code}): {err_body[:300]}")
        except Exception as e:
            if attempt < len(retry_delays) and isinstance(e, (urllib.error.URLError, TimeoutError)):
                time.sleep(retry_delays[attempt])
                attempt += 1
                continue
            raise RuntimeError(f"API 调用出错: {e}")

    assert resp is not None
    in_think = False
    pending = ""
    usage_recorded = False
    prompt_chars = sum(len(str(m.get("content") or "")) for m in messages)
    out_chars = 0
    reasoning_chars = 0
    last_finish_reason = ""
    try:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line or not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk_obj = json.loads(data_str)
            except Exception:
                continue
            usage = chunk_obj.get("usage") if isinstance(chunk_obj, dict) else None
            if isinstance(usage, dict) and (usage.get("total_tokens") or usage.get("prompt_tokens") or usage.get("completion_tokens")):
                _record_llm_usage(
                    provider=str(cfg.get("provider") or "custom"),
                    model=model,
                    prompt_tokens=int(usage.get("prompt_tokens") or 0),
                    completion_tokens=int(usage.get("completion_tokens") or 0),
                    total_tokens=int(usage.get("total_tokens") or 0),
                )
                usage_recorded = True
            choices = chunk_obj.get("choices") or []
            if not choices or not isinstance(choices[0], dict):
                continue
            fr = choices[0].get("finish_reason")
            if fr:
                last_finish_reason = str(fr)
            delta = choices[0].get("delta") or {}
            rc = delta.get("reasoning_content")
            if rc:
                reasoning_chars += len(str(rc))
            piece = delta.get("content")
            if piece is None:
                continue
            s_piece = str(piece)
            out_chars += len(s_piece)
            pending += s_piece
            out_buf = []
            while pending:
                if in_think:
                    end_idx = pending.find("</think>")
                    if end_idx == -1:
                        if len(pending) > 16:
                            pending = pending[-16:]
                        break
                    pending = pending[end_idx + 8 :]
                    in_think = False
                else:
                    start_idx = pending.find("<think>")
                    if start_idx == -1:
                        hold = 0
                        for k in range(min(6, len(pending)), 0, -1):
                            if "<think>".startswith(pending[-k:]):
                                hold = k
                                break
                        emit = pending[: len(pending) - hold] if hold else pending
                        if emit:
                            out_buf.append(emit)
                        pending = pending[len(pending) - hold :] if hold else ""
                        break
                    if start_idx > 0:
                        out_buf.append(pending[:start_idx])
                    pending = pending[start_idx + 7 :]
                    in_think = True
            if out_buf:
                yield "".join(out_buf)
        if not in_think and pending:
            yield pending
        if out_chars == 0:
            print(
                f"[call_llm_stream] empty content (model={model}, finish_reason={last_finish_reason}, reasoning_chars={reasoning_chars})",
                file=sys.stderr,
                flush=True,
            )
            if reasoning_chars > 0 or last_finish_reason == "length":
                raise RuntimeError("模型思考过程耗尽输出额度，未输出正文")
            raise RuntimeError("模型未返回有效正文内容")
    finally:
        if not usage_recorded and out_chars > 0:
            est_pt = max(1, int(prompt_chars * 0.7))
            est_ct = max(1, int(out_chars * 0.7))
            _record_llm_usage(
                provider=str(cfg.get("provider") or "custom"),
                model=model,
                prompt_tokens=est_pt,
                completion_tokens=est_ct,
                total_tokens=est_pt + est_ct,
                estimated=True,
            )
        try:
            resp.close()
        except Exception:
            pass


def _call_llm_with_fallback(
    messages: List[Dict[str, str]],
    cfg: Optional[Dict[str, Any]] = None,
    task_kind: str = "fast",
    temperature: float = 0.25,
    max_tokens: Optional[int] = None,
    json_mode: bool = False,
    thinking_mode: Optional[str] = "disabled",
    reasoning_effort: Optional[str] = None,
) -> tuple[str, str]:
    """Call LLM with task routing and automatic fallback to the alternate model on failure."""
    base_cfg = dict(cfg or load_config())
    target_cfg = _resolve_task_cfg(base_cfg, task_kind)
    alt_kind = "primary" if task_kind == "fast" else "fast"
    alt_cfg = _resolve_task_cfg(base_cfg, alt_kind)
    try:
        res = call_llm(
            messages,
            cfg=target_cfg,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            reasoning_effort=reasoning_effort,
            thinking_mode=thinking_mode,
        )
        return res, str(target_cfg.get("model") or "")
    except Exception as first_err:
        if alt_cfg.get("model") and alt_cfg.get("model") != target_cfg.get("model"):
            print(
                f"[llm-fallback] {target_cfg.get('model')} -> {alt_cfg.get('model')}: {first_err}",
                file=sys.stderr,
                flush=True,
            )
            res = call_llm(
                messages,
                cfg=alt_cfg,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
                reasoning_effort=reasoning_effort,
                thinking_mode=thinking_mode,
            )
            return res, str(alt_cfg.get("model") or "")
        raise


def _call_llm_stream_with_fallback(
    messages: List[Dict[str, str]],
    cfg: Optional[Dict[str, Any]] = None,
    task_kind: str = "fast",
    temperature: float = 0.25,
    max_tokens: Optional[int] = None,
    thinking_mode: Optional[str] = "disabled",
    reasoning_effort: Optional[str] = None,
) -> Iterator[str]:
    """Stream LLM with task routing and automatic fallback if the chosen model fails before yielding."""
    base_cfg = dict(cfg or load_config())
    target_cfg = _resolve_task_cfg(base_cfg, task_kind)
    alt_kind = "primary" if task_kind == "fast" else "fast"
    alt_cfg = _resolve_task_cfg(base_cfg, alt_kind)
    yielded = False
    try:
        for chunk in call_llm_stream(
            messages,
            cfg=target_cfg,
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
            thinking_mode=thinking_mode,
        ):
            if chunk:
                yielded = True
            yield chunk
        return
    except Exception as first_err:
        if not yielded and alt_cfg.get("model") and alt_cfg.get("model") != target_cfg.get("model"):
            print(
                f"[llm-stream-fallback] {target_cfg.get('model')} -> {alt_cfg.get('model')}: {first_err}",
                file=sys.stderr,
                flush=True,
            )
            for chunk in call_llm_stream(
                messages,
                cfg=alt_cfg,
                temperature=temperature,
                max_tokens=max_tokens,
                reasoning_effort=reasoning_effort,
                thinking_mode=thinking_mode,
            ):
                yield chunk
            return
        raise


def build_transcript_text(meeting: Dict[str, Any], max_chars: int = 90000, include_notes: bool = True) -> str:
    speaker_map = meeting.get("speaker_names", {})
    lines = []
    for seg in meeting.get("segments", []):
        spk = speaker_map.get(seg.get("speaker", "说话人1"), seg.get("speaker", "说话人1"))
        lines.append(f"[{format_ts(seg['start'])}] {spk}: {seg['text']}")
    full = "\n".join(lines).strip()
    if not full:
        full = (meeting.get("search_text") or "").strip() or "\n".join(
            str(v) for v in (meeting.get("summaries") or {}).values() if str(v).strip()
        ).strip()

    notes = (meeting.get("notes") or "").strip() if include_notes else ""
    notes_block = f"\n\n【个人补充笔记】\n{notes[:4000]}" if notes else ""
    if include_notes:
        imgs = [im for im in (meeting.get("images") or []) if isinstance(im, dict) and im.get("caption")]
        if imgs:
            img_lines = [f"- [{format_ts(float(im.get('timestamp') or 0))}] {im.get('caption')}" for im in imgs[:12]]
            notes_block += "\n\n【随手贴图与视觉要点】\n" + "\n".join(img_lines)

    body_budget = max(2000, max_chars - len(notes_block))
    if len(full) > body_budget:
        # Keep head + middle + tail for very long 2-hour transcripts
        part = body_budget // 3
        full = (
            full[:part]
            + "\n\n...（中间部分已按比例采样）...\n\n"
            + full[len(full) // 2 - part // 2 : len(full) // 2 + part // 2]
            + "\n\n...（后半部分）...\n\n"
            + full[-part:]
        )
    return (full + notes_block).strip()


def _repair_truncated_json(raw_obj: str) -> str:
    """Attempt to close a truncated JSON object by balancing quotes, brackets, and braces."""
    s = (raw_obj or "").strip()
    if not s.startswith("{"):
        i = s.find("{")
        if i == -1:
            return ""
        s = s[i:]
    # Trim trailing incomplete escape
    if s.endswith("\\"):
        s = s[:-1]
    in_str = False
    esc = False
    stack: List[str] = []
    last_good_idx = 0
    for idx, ch in enumerate(s):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
                last_good_idx = idx + 1
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()
                last_good_idx = idx + 1
    if in_str:
        s += '"'
    # Strip trailing comma or colon before closing
    s = re.sub(r"[,:\s]+$", "", s)
    # Remove dangling incomplete key like ,"foo" without value
    s = re.sub(r',\s*"[^"]*"\s*$', "", s)
    s = re.sub(r",\s*$", "", s)
    # Recompute stack after trimming
    in_str = False
    esc = False
    stack = []
    for ch in s:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()
    if in_str:
        s += '"'
    s = re.sub(r",\s*$", "", s)
    s += "".join(reversed(stack))
    return re.sub(r",\s*([}\]])", r"\1", s)


def _extract_json_block(text: str) -> Dict[str, Any]:
    cleaned = _strip_think_tags(text)
    # Handle unclosed <think> tag if model forgot </think> before JSON
    if "<think>" in cleaned and "</think>" not in cleaned:
        brace_pos = cleaned.find("{")
        if brace_pos != -1:
            cleaned = cleaned[brace_pos:]
    candidates: List[str] = []

    # Prefer fenced ```json ... ``` blocks (check last fence first in case of earlier examples)
    fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.I)
    for blk in reversed(fenced):
        b = blk.strip()
        if b:
            candidates.append(b)

    if cleaned:
        candidates.append(cleaned)

    fence_start = re.search(r"```(?:json)?\s*", cleaned, flags=re.I)
    if fence_start:
        rest = cleaned[fence_start.end() :]
        last_fence = rest.rfind("```")
        if last_fence != -1:
            candidates.append(rest[:last_fence].strip())
        else:
            candidates.append(rest.strip())

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(cleaned[start : end + 1])
    elif start != -1:
        candidates.append(cleaned[start:])

    for cand in candidates:
        if not cand:
            continue
        for attempt in (cand, re.sub(r",\s*([}\]])", r"\1", cand)):
            try:
                parsed = json.loads(attempt, strict=False)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue

    # Final attempt: repair truncated JSON object (e.g., hit max_tokens near end)
    if start != -1:
        repaired = _repair_truncated_json(cleaned[start:])
        if repaired:
            try:
                parsed = json.loads(repaired, strict=False)
                if isinstance(parsed, dict):
                    print(f"[json-repair] recovered truncated JSON ({len(cleaned)} chars -> valid dict)")
                    return parsed
            except Exception:
                pass

    print(f"[json-parse-error] len={len(cleaned)} head={cleaned[:240]!r} tail={cleaned[-240:]!r}")
    raise ValueError("模型返回的 JSON 格式解析失败，请点击「重新生成」重试或切换模型")


def _parse_ts_seconds(val: Any) -> float:
    if isinstance(val, (int, float)):
        return max(0.0, float(val))
    s = str(val or "").strip().strip("[]() ")
    if not s:
        return 0.0
    try:
        return max(0.0, float(s))
    except ValueError:
        pass
    m = re.match(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$", s)
    if m:
        h = int(m.group(1) or 0)
        mm = int(m.group(2))
        ss = float(m.group(3))
        return max(0.0, h * 3600 + mm * 60 + ss)
    return 0.0


def _normalize_mindmap(raw: Any, fallback_title: str) -> Dict[str, Any]:
    def _norm_node(node: Any) -> Optional[Dict[str, Any]]:
        if isinstance(node, str):
            t = node.strip()
            return {"title": t, "children": []} if t else None
        if not isinstance(node, dict):
            return None
        t = str(node.get("title") or node.get("name") or node.get("text") or "").strip()
        raw_kids = node.get("children")
        kids: List[Dict[str, Any]] = []
        if isinstance(raw_kids, list):
            for ch in raw_kids:
                norm_ch = _norm_node(ch)
                if norm_ch:
                    kids.append(norm_ch)
        if not t and not kids:
            return None
        return {"title": t or "未命名节点", "children": kids}

    norm = _norm_node(raw)
    if norm and norm.get("title"):
        return norm
    return {"title": fallback_title or "会议导图", "children": []}


def _normalize_analysis(parsed: Dict[str, Any], meeting: Dict[str, Any]) -> Dict[str, Any]:
    title = meeting.get("title") or "未命名会议"
    segs = meeting.get("segments") or []

    # Normalize chapters & repair all-zero timestamps if multiple chapters exist on a multi-segment recording
    chapters: List[Dict[str, Any]] = []
    raw_chapters = parsed.get("chapters")
    if isinstance(raw_chapters, list):
        for ch in raw_chapters:
            if isinstance(ch, dict):
                ct = str(ch.get("title") or "").strip()
                if ct:
                    chapters.append({"title": ct, "start": round(_parse_ts_seconds(ch.get("start", 0)), 1)})
            elif isinstance(ch, str) and ch.strip():
                chapters.append({"title": ch.strip(), "start": 0.0})

    if len(chapters) > 1 and len(segs) >= len(chapters) and all(c["start"] == 0.0 for c in chapters):
        step = len(segs) / len(chapters)
        for idx, ch in enumerate(chapters):
            seg_idx = min(len(segs) - 1, int(round(idx * step)))
            ch["start"] = round(float(segs[seg_idx].get("start", 0) or 0), 1)
    chapters.sort(key=lambda x: x["start"])

    # Normalize action items
    action_items: List[Dict[str, Any]] = []
    raw_actions = parsed.get("action_items")
    if isinstance(raw_actions, list):
        for it in raw_actions:
            if isinstance(it, str) and it.strip():
                action_items.append({"task": it.strip(), "owner": "待定", "deadline": "待定", "priority": "中", "done": False})
            elif isinstance(it, dict):
                task = str(it.get("task") or it.get("action") or it.get("title") or "").strip()
                if not task:
                    continue
                prio = str(it.get("priority") or "中").strip()
                if prio not in ("高", "中", "低"):
                    prio = "中"
                action_items.append(
                    {
                        "task": task,
                        "owner": str(it.get("owner") or "待定").strip() or "待定",
                        "deadline": str(it.get("deadline") or "待定").strip() or "待定",
                        "priority": prio,
                        "done": bool(it.get("done", False)),
                    }
                )

    raw_tags = parsed.get("tags")
    tags = [str(t).strip() for t in raw_tags if str(t).strip()][:6] if isinstance(raw_tags, list) else []

    return {
        "suggested_title": str(parsed.get("suggested_title") or "").strip(),
        "category": str(parsed.get("category") or "").strip(),
        "tags": tags,
        "abstract": str(parsed.get("abstract") or "").strip(),
        "chapters": chapters,
        "summary_markdown": str(parsed.get("summary_markdown") or "").strip(),
        "action_items": action_items,
        "mindmap": _normalize_mindmap(parsed.get("mindmap"), title),
    }


def generate_offline_fallback_analysis(
    meeting: Dict[str, Any],
    template_key: str = "efficient",
    reason: str = "",
) -> Dict[str, Any]:
    """Generate basic offline structure when no API key is configured or AI analysis fails."""
    segs = meeting.get("segments", [])
    title = meeting.get("title", "未命名会议")
    snippet = " ".join(s["text"] for s in segs[:4])[:140] if segs else "暂无转写内容"
    chapters = []
    if segs:
        step = max(1, len(segs) // 4)
        for i in range(0, len(segs), step):
            chapters.append(
                {
                    "title": f"片段 {len(chapters) + 1}：{segs[i]['text'][:18]}...",
                    "start": segs[i]["start"],
                }
            )
    clean_reason = (reason or "").strip()
    empty_node_title = "AI 分析未完成，可点击「重新生成」重试" if clean_reason else "待配置 API Key 生成深度思维导图"
    mindmap = {
        "title": title,
        "children": [
            {
                "title": ch["title"],
                "children": [{"title": f"时间点 {format_ts(ch['start'])}"}],
            }
            for ch in chapters[:6]
        ]
        or [{"title": empty_node_title, "children": []}],
    }
    if clean_reason:
        md = (
            f"## 会议概览\n\n{snippet}\n\n"
            f"> ⚠️ AI 自动分析未能完成：{clean_reason}\n"
            f"> 已保留完整逐字稿与基础分段，请点击上方 **「重新生成」** 重试，或在左下角切换其他模型。\n"
        )
    else:
        md = (
            f"## 会议概览\n\n{snippet}\n\n"
            f"> 当前尚未配置 API Key，已先为你完成转写与时间戳分段。\n"
            f"> 点击右上角 **「API 模型配置」** 填写 Key 后，点击 **「重新生成」** 即可一键生成深度结构化纪要与完整思维导图。\n"
        )
    return {
        "abstract": snippet,
        "chapters": chapters,
        "mindmap": mindmap,
        "summary_markdown": md,
        "action_items": [],
    }


_REPORT_DATA_SCHEMA_HINTS: Dict[str, str] = {
    "meeting": (
        '"report_data": {'
        '"decisions":[{"title":"决议标题","detail":"具体内容","owner":"拍板/负责方","anchor":"锚点"}],'
        '"blockers":[{"title":"阻塞/风险","impact":"影响","owner":"协调人","severity":"高/中/低","anchor":"锚点"}],'
        '"checkpoints":[{"milestone":"检查点","date":"时间或待定","criteria":"验收标准"}],'
        '"open_questions":[{"topic":"待确认事项","detail":"说明"}]}'
    ),
    "training": (
        '"report_data": {'
        '"prerequisites":[{"item":"前置条件/权限","detail":"具体说明"}],'
        '"sop_steps":[{"step_no":1,"title":"步骤标题","action":"具体操作说明","system":"系统/模块","check":"核对要点","anchor":"锚点"}],'
        '"pitfalls":[{"title":"易错点","cause":"常见错误","fix":"避坑做法","anchor":"锚点"}],'
        '"qa":[{"q":"现场提问","a":"解答要点","anchor":"锚点"}],'
        '"open_questions":[{"topic":"待确认事项","detail":"说明"}]}'
    ),
    "review": (
        '"report_data": {'
        '"verdict":{"status":"通过|有条件通过|退回修改|待定","summary":"一句结论摘要","anchor":"锚点"},'
        '"options":[{"name":"方案名称","pros":"优势","cons":"劣势/风险","cost_time":"成本/周期","recommended":true}],'
        '"disputes":[{"topic":"分歧点","views":"各方观点","resolution":"裁决或待定","anchor":"锚点"}],'
        '"conditions":[{"item":"放行前置条件","owner":"责任人或待定","deadline":"时间或待定"}],'
        '"open_questions":[{"topic":"待确认事项","detail":"说明"}]}'
    ),
    "comm": (
        '"report_data": {'
        '"consensus":[{"point":"共识要点","detail":"展开说明","anchor":"锚点"}],'
        '"calibrations":[{"topic":"校准主题","before":"原有现状/认知","after":"调整后目标/做法","anchor":"锚点"}],'
        '"roadmap":[{"phase":"阶段名","goal":"阶段目标","actions":["关键动作1","关键动作2"]}],'
        '"open_questions":[{"topic":"待确认事项","detail":"说明"}]}'
    ),
    "workpaper": (
        '"report_data": {'
        '"scope":"适用范围与核心原则简述",'
        '"rules":[{"category":"分类/科目","rule":"口径/规则名","condition":"适用条件","handling":"处理方式/映射值","anchor":"锚点"}],'
        '"exceptions":[{"scene":"例外场景","handling":"特殊处理方式","anchor":"锚点"}],'
        '"checklist":[{"item":"待核对事项","owner":"核对人或待定","status":"待核对"}],'
        '"open_questions":[{"topic":"待确认事项","detail":"说明"}]}'
    ),
    "survey": (
        '"report_data": {'
        '"open_questions":[{"topic":"待确认事项","detail":"说明"}]}'
    ),
}


def _resolve_minutes_template(meeting: Dict[str, Any], requested_key: str = "") -> tuple[Dict[str, Any], str, Dict[str, str]]:
    """Resolve archetype + minutes template key. Empty/'auto' routes by title to 6 archetypes."""
    current_title = (meeting.get("title") or "").strip()
    arch = detect_meeting_archetype(current_title, meeting.get("category", ""), meeting.get("segments"))
    req = (requested_key or "").strip().lower()
    if not req or req == "auto":
        tpl_key = arch["key"]
    elif req in ARCHETYPE_BY_KEY:
        arch = dict(ARCHETYPE_BY_KEY[req])
        arch["route_reason"] = f"用户手动指定「{arch['name']}」原型"
        tpl_key = req
    elif req in TEMPLATES:
        tpl_key = req
    else:
        tpl_key = arch["key"]
    tpl = TEMPLATES.get(tpl_key, TEMPLATES[arch["key"]])
    return arch, tpl_key, tpl


def _mindmap_from_markdown(summary_md: str, fallback_title: str) -> Dict[str, Any]:
    """Mechanical fallback mindmap builder from Markdown headings and bullets (guarantees 3-5 L1 branches when possible)."""
    root_title = (fallback_title or "会议纪要").strip()
    sections: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    for raw_line in (summary_md or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_h2 = re.match(r"^#{1,2}\s+(.+)$", line)
        if m_h2:
            t = re.sub(r"[*_`#]+", "", m_h2.group(1)).strip()[:48]
            if t:
                cur = {"title": t, "children": []}
                sections.append(cur)
            continue
        m_h3 = re.match(r"^#{3,4}\s+(.+)$", line)
        if m_h3:
            t = re.sub(r"[*_`#]+", "", m_h3.group(1)).strip()[:48]
            if t:
                if cur is None:
                    cur = {"title": "核心要点", "children": []}
                    sections.append(cur)
                cur["children"].append({"title": t, "children": []})
            continue
        m_li = re.match(r"^(?:[-*+]|\d+[.)、])\s+(.+)$", line)
        if m_li:
            t = re.sub(r"[*_`]+", "", m_li.group(1)).strip()
            t = re.split(r"[。；\n]", t)[0].strip()[:44]
            if t:
                if cur is None:
                    cur = {"title": "核心要点", "children": []}
                    sections.append(cur)
                if cur["children"] and len(cur["children"][-1]["children"]) < 5:
                    cur["children"][-1]["children"].append({"title": t, "children": []})
                elif len(cur["children"]) < 8:
                    cur["children"].append({"title": t, "children": []})
    if not sections:
        sections = [{"title": "核心纪要（可点击重新生成完善导图）", "children": []}]
    return _trim_mindmap_v2({"title": root_title, "children": sections[:5]})


def _build_minutes_messages(
    meeting: Dict[str, Any],
    arch: Dict[str, Any],
    tpl: Dict[str, str],
    src_type: str,
    effective_custom: str,
    transcript_text: str,
) -> List[Dict[str, str]]:
    policy = _anchor_policy(src_type)
    has_time_axis = src_type != "plain_text"
    anchor_rule = (
        f"锚点等级：{policy['tier']}（来源 {src_type}）。关键结论、痛点与拍板决议必须在句尾标注 {policy['format']} 以便溯源。"
        if has_time_axis
        else "锚点等级：无轴（plain_text）。严禁在纪要中出现任何 [MM:SS] 或 ≈[MM:SS] 时间戳，统一用「段 N」引用原文。"
    )
    sys_content = (
        "你是一位资深的中文企业会议纪要与管理咨询分析专家。请直接输出结构清晰、信息高密度的 Markdown 纪要（无需 JSON，直接输出 Markdown 正文）。\n"
        + anchor_rule
        + _skill_cards("minutes", arch["key"])
    )
    if effective_custom:
        sys_content += "\n\n【用户自定义优先说明】在遵守不编造实体与诚实时间轴底线的前提下，优先按用户自定义要求调整章节结构、侧重点与语气。"
    custom_block = (
        f"\n【用户自定义设计要求】\n{effective_custom}\n"
        if effective_custom
        else ""
    )
    return [
        {"role": "system", "content": sys_content},
        {
            "role": "user",
            "content": (
                f"【标题】{meeting.get('title', '')}\n"
                f"【v2.0 原型路由】{arch['key']}（{arch['name']}；依据：{arch.get('route_reason', '')}）\n"
                f"【纪要重点】{arch['minutes_focus']}\n"
                f"【模板要求：{tpl['name']}】\n{tpl['prompt']}{custom_block}\n\n"
                f"【资料与补充笔记】\n{transcript_text}"
            ),
        },
    ]


def _extract_structured_data(
    meeting: Dict[str, Any],
    summary_md: str,
    arch: Dict[str, Any],
    src_type: str,
    cfg: Dict[str, Any],
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> tuple[Dict[str, Any], str, str]:
    """Step 2 of unified pipeline: extract abstract, tags, chapters, action_items, mindmap, and archetype report_data using fast model + slimmed context."""
    cats = load_categories()
    current_title = (meeting.get("title") or "").strip()
    title_is_filename = bool(meeting.get("title_is_filename"))
    policy = _anchor_policy(src_type)
    has_time_axis = src_type != "plain_text"
    summary_clean = (summary_md or "")[:16000]
    # Slim input: Step 1 already condensed the transcript into structured minutes;
    # only attach a compact timestamp/notes index unless minutes are unusually short.
    excerpt_limit = 12000 if len(summary_clean) < 800 else 3500
    transcript_excerpt = build_transcript_text(meeting, max_chars=excerpt_limit, include_notes=True)
    chapter_rule = (
        "按讨论演进划分 3–6 个章节；start 填该章节在逐字稿中对应的真实起始秒数（数字）"
        if has_time_axis
        else "无时间轴模式，划分 2–4 个章节，所有 start 严格填 0"
    )
    title_rule = (
        f"当前标题由用户命名（{current_title}），suggested_title 逐字保留"
        if (current_title and not title_is_filename)
        else "简洁精准的会议标题（12–24字，体现会议类型关键词）"
    )
    report_hint = _REPORT_DATA_SCHEMA_HINTS.get(arch["key"], _REPORT_DATA_SCHEMA_HINTS["meeting"])
    sys_content = (
        "你是中文企业会议结构化信息提取专家。请综合【会议纪要】与【补充锚点】，只输出一个严格合法的 JSON 对象（不要输出解释文字或多余文本）。\n"
        "字符串值内部如需引号统一用中文直角引号「」，严禁未转义英文双引号。\n"
        + _skill_cards("struct", arch["key"])
    )
    user_content = (
        f"【标题】{current_title or '未命名'}（{title_rule}）\n"
        f"【会议原型】{arch['key']}（{arch['name']}）\n"
        f"【锚点格式】{policy['tier']}：{policy['format']}\n"
        f"【可选会议种类】{', '.join(cats)}\n"
        f"【章节要求】{chapter_rule}\n"
        f"【思维导图推荐一级骨架（3–5 个一级分支）】{arch['mindmap_skeleton']}\n\n"
        "【严格按以下 JSON 结构返回】\n"
        "{\n"
        '  "suggested_title": "会议标题",\n'
        '  "category": "从可选会议种类中选一个",\n'
        '  "tags": ["标签1", "标签2", "标签3"],\n'
        '  "abstract": "80-140字精华摘要",\n'
        '  "chapters": [{"title": "章节名", "start": 0}],\n'
        '  "action_items": [{"task": "具体行动项", "owner": "负责人或待定", "deadline": "截止时间或待定", "priority": "高/中/低", "done": false}],\n'
        '  "mindmap": {"title": "中心主题", "children": [{"title": "一级分支1", "children": [{"title": "二级要点", "children": [{"title": "细节"}]}]}]},\n'
        f"  {report_hint}\n"
        "}\n\n"
        f"【会议纪要】\n{summary_clean}\n\n"
        f"【逐字稿与补充笔记（节选）】\n{transcript_excerpt}"
    )

    fast_cfg = _resolve_task_cfg(cfg, "fast")
    primary_cfg = _resolve_task_cfg(cfg, "primary")
    attempt_cfgs = [fast_cfg]
    if primary_cfg.get("model") and primary_cfg.get("model") != fast_cfg.get("model"):
        attempt_cfgs.append(primary_cfg)
    else:
        attempt_cfgs.append(fast_cfg)

    parsed: Optional[Dict[str, Any]] = None
    last_err = ""
    for attempt, use_cfg in enumerate(attempt_cfgs):
        mdl_name = str(use_cfg.get("model") or "")
        try:
            if progress_cb:
                try:
                    progress_cb(0, mdl_name)
                except Exception:
                    pass
            if progress_cb:
                buf: List[str] = []
                acc_len = 0
                last_report = time.time()
                for chunk in call_llm_stream(
                    [
                        {"role": "system", "content": sys_content},
                        {"role": "user", "content": user_content if attempt == 0 else user_content[:18000]},
                    ],
                    cfg=use_cfg,
                    temperature=0.15 if attempt == 0 else 0.08,
                    max_tokens=8192,
                    thinking_mode="disabled",
                ):
                    if chunk:
                        buf.append(chunk)
                        acc_len += len(chunk)
                        now_t = time.time()
                        if now_t - last_report >= 1.5:
                            last_report = now_t
                            try:
                                progress_cb(acc_len, mdl_name)
                            except Exception:
                                pass
                raw = "".join(buf)
                if acc_len > 0:
                    try:
                        progress_cb(acc_len, mdl_name)
                    except Exception:
                        pass
            else:
                raw = call_llm(
                    [
                        {"role": "system", "content": sys_content},
                        {"role": "user", "content": user_content if attempt == 0 else user_content[:18000]},
                    ],
                    cfg=use_cfg,
                    temperature=0.15 if attempt == 0 else 0.08,
                    max_tokens=8192,
                    json_mode=(attempt == 0),
                    thinking_mode="disabled",
                )
            parsed = _extract_json_block(raw)
            if isinstance(parsed, dict):
                break
        except Exception as exc:
            last_err = str(exc)
            print(f"[_extract_structured_data] attempt {attempt + 1} ({mdl_name}) failed: {exc}", file=sys.stderr, flush=True)

    if isinstance(parsed, dict):
        norm = _normalize_analysis(parsed, meeting)
        mm = norm.get("mindmap") or {}
        if len(mm.get("children") or []) < 2 and summary_md:
            norm["mindmap"] = _mindmap_from_markdown(summary_md, current_title)
            mindmap_mode = "simplified"
            struct_err = "模型返回导图分支不足，已按纪要标题生成简化版导图"
        else:
            mindmap_mode = "ai"
            struct_err = ""
        if isinstance(parsed.get("report_data"), dict):
            norm["report_data"] = parsed["report_data"]
        else:
            norm["report_data"] = {}
        return norm, mindmap_mode, struct_err

    # Mechanical fallback: never silently drop error
    plain_abs = re.sub(r"[#*`>\-]+", "", summary_md or "")
    plain_abs = re.sub(r"\s+", " ", plain_abs).strip()[:140]
    fallback_norm = {
        "suggested_title": current_title if (current_title and not title_is_filename) else "",
        "category": meeting.get("category") or arch["category_hint"],
        "tags": [],
        "abstract": plain_abs,
        "chapters": [],
        "summary_markdown": summary_md,
        "action_items": [],
        "mindmap": _mindmap_from_markdown(summary_md, current_title),
        "report_data": {},
    }
    return fallback_norm, "simplified", (last_err or "结构化提取失败")[:200]


def run_ai_analysis(
    meeting: Dict[str, Any],
    template_key: str = "auto",
    custom_prompt: str = "",
    depth: str = "",
) -> Dict[str, Any]:
    cfg = load_config()
    arch, effective_tpl_key, tpl = _resolve_minutes_template(meeting, template_key)
    effective_custom = (custom_prompt or "").strip() or (cfg.get("custom_prompt") or "").strip()
    src_type = _resolve_transcript_source(meeting)
    eff_depth = (depth or cfg.get("analysis_depth") or "standard").strip().lower()
    tmode = "enabled" if eff_depth == "deep" else "disabled"

    if not _has_llm_configured(cfg):
        res = generate_offline_fallback_analysis(meeting, effective_tpl_key)
        res["archetype"] = arch["key"]
        res["archetype_reason"] = arch.get("route_reason", "")
        res["transcript_source"] = src_type
        res["active_template"] = effective_tpl_key
        res["mindmap_mode"] = "simplified"
        res["report_data"] = {}
        return res

    transcript_text = build_transcript_text(meeting, max_chars=90000, include_notes=True)
    if not transcript_text:
        raise ValueError("当前记录暂无可供分析的转写、文档或笔记内容，请先完成转写或补充内容后再试")

    # Step 1: Generate high-density Markdown minutes (never stuff Markdown inside JSON)
    md_messages = _build_minutes_messages(meeting, arch, tpl, src_type, effective_custom, transcript_text)
    summary_md, _ = _call_llm_with_fallback(
        md_messages,
        cfg=cfg,
        task_kind="primary",
        temperature=0.25,
        max_tokens=8192,
        json_mode=False,
        thinking_mode=tmode,
    )
    summary_md = summary_md.strip()
    if not summary_md:
        raise ValueError("模型未返回有效纪要内容，请点击「重新生成」重试或切换模型")

    # Step 2: Extract structured JSON (abstract, tags, chapters, actions, mindmap, report_data)
    norm, mindmap_mode, struct_err = _extract_structured_data(meeting, summary_md, arch, src_type, cfg)
    norm["summary_markdown"] = summary_md
    norm["archetype"] = arch["key"]
    norm["archetype_reason"] = arch.get("route_reason", "")
    norm["transcript_source"] = src_type
    norm["active_template"] = effective_tpl_key
    norm["mindmap_mode"] = mindmap_mode
    norm["struct_error"] = struct_err
    return norm


# ---------------------------------------------------------------------------
# Background Processing Pipeline (Transcribe -> Diarize -> Full-Suite AI)
# ---------------------------------------------------------------------------
def _finalize_meeting_full_suite(
    meeting_id: str,
    duration: float,
    merged_segments: List[Dict[str, Any]],
    speakers: List[str],
    auto_analyze: bool,
) -> Dict[str, Any]:
    """Run full post-recording 4-part suite: v2.0 archetype routing -> AI minutes/mindmap -> offline HTML report -> quality gates."""
    latest_for_ai = load_meeting(meeting_id)
    latest_for_ai["duration"] = duration
    latest_for_ai["segments"] = merged_segments
    latest_for_ai["speaker_names"] = {sp: latest_for_ai.get("speaker_names", {}).get(sp, sp) for sp in speakers}
    arch = _resolve_meeting_archetype(latest_for_ai)
    tpl_key = arch["key"]

    if _is_job_cancelled(meeting_id):
        return load_meeting(meeting_id)
    active_mdl = str(load_config().get("model") or "")
    _update_meeting_job(
        meeting_id,
        progress=75,
        stage=f"正在调用 {active_mdl or '大模型'} 生成结构化纪要与思维导图..." if auto_analyze else "正在整理离线基础纪要与分段...",
        model=active_mdl,
        step_updates={"transcribe": "done", "diarize": "done", "minutes": "running", "html": "pending"},
    )
    try:
        analysis = run_ai_analysis(latest_for_ai, template_key=tpl_key) if auto_analyze else generate_offline_fallback_analysis(latest_for_ai, tpl_key)
    except Exception as ai_err:
        analysis = generate_offline_fallback_analysis(latest_for_ai, tpl_key, reason=str(ai_err))

    # Re-load latest meeting.json so edits made by user during transcription (notes/title/category/tags/starred/chat) are preserved
    latest = load_meeting(meeting_id)
    latest["duration"] = duration
    latest["segments"] = merged_segments
    existing_spk_map = latest.get("speaker_names", {})
    latest["speaker_names"] = {sp: existing_spk_map.get(sp, sp) for sp in speakers}
    if analysis.get("suggested_title") and latest.get("title_is_filename"):
        latest["title"] = analysis["suggested_title"]
        latest["title_is_filename"] = False
    if analysis.get("category") and latest.get("category") == "未分类":
        latest["category"] = analysis["category"]
    if analysis.get("tags") and not latest.get("tags"):
        latest["tags"] = analysis["tags"]
    latest["abstract"] = analysis.get("abstract", "")
    latest["chapters"] = analysis.get("chapters", [])
    latest["mindmap"] = analysis.get("mindmap", {"title": latest.get("title", ""), "children": []})
    latest["mindmap_mode"] = analysis.get("mindmap_mode", "ai")
    if analysis.get("struct_error"):
        latest["struct_error"] = analysis["struct_error"]
    else:
        latest.pop("struct_error", None)
    if isinstance(analysis.get("report_data"), dict):
        latest["report_data"] = analysis["report_data"]
    latest["action_items"] = analysis.get("action_items", [])
    latest.setdefault("summaries", {})[tpl_key] = analysis.get("summary_markdown", "")
    latest["active_template"] = tpl_key
    latest["archetype"] = arch["key"]
    latest["archetype_reason"] = arch.get("route_reason", "")
    src_type = _resolve_transcript_source(latest)
    latest["transcript_source"] = src_type

    if _is_job_cancelled(meeting_id):
        latest["status"] = "completed"
        save_meeting(meeting_id, latest)
        return latest

    # Step 3: Auto-generate standalone offline interactive HTML report
    _update_meeting_job(
        meeting_id,
        progress=90,
        stage=f"正在调用 {active_mdl or '大模型'} 生成交互式离线 HTML 报告..." if (auto_analyze and _has_llm_configured()) else "正在打包离线 HTML 报告...",
        model=active_mdl,
        step_updates={"minutes": "done", "html": "running"},
    )
    bundle_dir = meeting_dir(meeting_id) / "html_bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    safe_title = re.sub(r'[\\/:*?"<>|\s]+', "_", (latest.get("title") or "会议纪要").strip()).strip("_")[:48] or "会议纪要"
    report_html = ""
    report_name = "会议纪要报告.html"
    gen_mode = "offline-fallback"
    # Re-read preferred_html_archetype in case user picked a template during the post-recording reminder
    try:
        fresh_pref = str(load_meeting(meeting_id).get("preferred_html_archetype") or "").strip().lower()
        if fresh_pref:
            latest["preferred_html_archetype"] = fresh_pref
    except Exception:
        pass
    if auto_analyze and _has_llm_configured():
        try:
            report_html, arch, gen_mode = generate_ai_html_report(latest, tpl_key)
            report_name = f"{safe_title}-{arch['report_suffix']}.html"
            if gen_mode.startswith("template-fallback:"):
                gen_mode = "template"
        except Exception as html_err:
            print(f"[auto-html warn] {html_err}", file=sys.stderr, flush=True)
            report_html = _extract_html_document(_build_static_fallback_html(latest, tpl_key), transcript_source=src_type)
            report_name = "会议纪要报告.html"
            gen_mode = "offline-fallback"
    else:
        report_html = _extract_html_document(_build_static_fallback_html(latest, tpl_key), transcript_source=src_type)

    (bundle_dir / report_name).write_text(report_html, encoding="utf-8")
    html_files = sorted(
        str(p.relative_to(bundle_dir)).replace("\\", "/")
        for p in bundle_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in (".html", ".htm")
    )
    latest["html_files"] = html_files
    latest["html_entry"] = report_name
    latest["html_archetype"] = arch["key"]
    latest["html_generation_mode"] = gen_mode
    latest["archetype"] = arch["key"]
    latest["archetype_reason"] = arch.get("route_reason", "")

    # Step 4: Mechanical v2.0 quality gate check & auto-repair
    enforce_v2_quality_gates(latest, html_text=report_html)
    latest["status"] = "completed"
    latest.pop("error_message", None)
    save_meeting(meeting_id, latest)
    _finish_meeting_job(
        meeting_id,
        status="completed",
        progress=100,
        stage="全套总结完成（逐字稿 + 纪要 + 导图 + HTML 报告）",
        result_meeting=latest,
    )
    return latest


def _resolve_cloud_asr_config(cfg: Dict[str, Any]) -> Optional[Dict[str, str]]:
    api_key = (cfg.get("api_key") or "").strip()
    base_url = (cfg.get("base_url") or "").strip().rstrip("/")
    provider = (cfg.get("provider") or "zhipu").strip().lower()
    if not api_key or not base_url:
        return None
    if provider == "zhipu" or "bigmodel.cn" in base_url:
        return {"url": f"{base_url}/audio/transcriptions", "model": "glm-asr-2512", "api_key": api_key, "provider": "zhipu"}
    if provider == "siliconflow" or "siliconflow" in base_url:
        return {"url": f"{base_url}/audio/transcriptions", "model": "FunAudioLLM/SenseVoiceSmall", "api_key": api_key, "provider": "siliconflow"}
    if provider == "groq" or "groq.com" in base_url:
        return {"url": f"{base_url}/audio/transcriptions", "model": "whisper-large-v3-turbo", "api_key": api_key, "provider": "groq"}
    if provider == "openai" or "openai.com" in base_url:
        return {"url": f"{base_url}/audio/transcriptions", "model": "whisper-1", "api_key": api_key, "provider": "openai"}
    return None


def _transcribe_wav_chunk_cloud(asr_cfg: Dict[str, str], chunk_path: Path) -> str:
    wav_bytes = chunk_path.read_bytes()
    if len(wav_bytes) < 1200:
        return ""
    boundary = f"----WorkbenchAsr{uuid.uuid4().hex[:12]}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="model"\r\n\r\n{asr_cfg["model"]}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="stream"\r\n\r\nfalse\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{chunk_path.name}"\r\n'
        f"Content-Type: audio/wav\r\n\r\n"
    ).encode("utf-8") + wav_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    retry_delays = (1.5, 3.0, 5.0)
    for attempt in range(len(retry_delays) + 1):
        try:
            _, res, _ = _http_request_json(
                asr_cfg["url"],
                method="POST",
                headers={
                    "Content-Type": f"multipart/form-data; boundary={boundary}",
                    "Authorization": f"Bearer {asr_cfg['api_key']}",
                },
                data=body,
                timeout=60,
            )
            usage = res.get("usage") if isinstance(res, dict) else None
            if isinstance(usage, dict):
                _record_llm_usage(
                    provider=asr_cfg["provider"],
                    model=asr_cfg["model"],
                    prompt_tokens=int(usage.get("prompt_tokens") or 0),
                    completion_tokens=int(usage.get("completion_tokens") or 0),
                    total_tokens=int(usage.get("total_tokens") or 0),
                )
            return str(res.get("text") or "").strip()
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            if attempt < len(retry_delays) and e.code in (429, 500, 502, 503, 504):
                time.sleep(retry_delays[attempt])
                continue
            raise RuntimeError(f"云端 AI 转写请求失败 ({e.code}): {err_body[:200]}")
        except Exception as e:
            if attempt < len(retry_delays):
                time.sleep(retry_delays[attempt])
                continue
            raise RuntimeError(f"云端 AI 转写网络异常: {e}")
    return ""


def _plan_chunk_windows(
    duration: float,
    silence_points: List[float],
    min_sec: float = 20.0,
    target_sec: float = 25.0,
    max_sec: float = 30.0,
) -> List[tuple[float, float]]:
    """Plan silence-aligned audio windows (20-30s) so sentences are not cut mid-word."""
    dur = max(0.0, float(duration or 0.0))
    if dur <= 0.1:
        return []
    if dur <= max_sec + 4.0:
        return [(0.0, round(dur, 2))]
    pts = sorted(float(p) for p in (silence_points or []) if 0.0 < float(p) < dur)
    windows: List[tuple[float, float]] = []
    cur = 0.0
    while cur < dur - 0.2:
        rem = dur - cur
        if rem <= max_sec + 4.0:
            windows.append((round(cur, 2), round(dur, 2)))
            break
        lo = cur + min_sec
        hi = min(dur, cur + max_sec)
        cands = [p for p in pts if lo <= p <= hi]
        if cands:
            cut = min(cands, key=lambda p: abs(p - (cur + target_sec)))
        else:
            cut = hi
        if dur - cut < 6.0:
            windows.append((round(cur, 2), round(dur, 2)))
            break
        windows.append((round(cur, 2), round(cut, 2)))
        cur = cut
    return windows


def _detect_silence_midpoints(wav_path: Path) -> List[float]:
    """Run ffmpeg silencedetect and return midpoints of detected silences."""
    try:
        proc = subprocess.run(
            [
                FFMPEG_BIN, "-i", str(wav_path),
                "-af", "silencedetect=noise=-32dB:d=0.35",
                "-f", "null", "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
            **_win_no_window_kwargs(),
        )
        stderr = proc.stderr or ""
    except Exception:
        return []
    mids: List[float] = []
    cur_start: Optional[float] = None
    for line in stderr.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
            continue
        me = re.search(r"silence_end:\s*([0-9.]+)", line)
        if me:
            end_t = float(me.group(1))
            st_t = cur_start if cur_start is not None else end_t
            mids.append(round((st_t + end_t) / 2.0, 2))
            cur_start = None
    return mids


def _proofread_segments(
    segments: List[Dict[str, Any]],
    glossary: List[str],
    cfg: Dict[str, Any],
    meeting_id: str = "",
) -> List[Dict[str, Any]]:
    """Batch-proofread ASR segments via LLM (punctuation, typos, domain glossary) while preserving raw_text."""
    if not segments or not cfg.get("asr_proofread", True) or not _has_llm_configured(cfg):
        return segments
    clean_terms = [str(t).strip() for t in (glossary or []) if str(t).strip()][:80]
    glossary_line = "、".join(clean_terms) if clean_terms else "（无额外词库）"

    # Build batches of ~2800 chars, skipping failed chunks
    batches: List[List[int]] = []
    cur_batch: List[int] = []
    cur_chars = 0
    for idx, seg in enumerate(segments):
        if seg.get("asr_failed") or not str(seg.get("text") or "").strip():
            continue
        t_len = len(str(seg.get("text") or ""))
        if cur_batch and (cur_chars + t_len > 2800 or len(cur_batch) >= 24):
            batches.append(cur_batch)
            cur_batch = []
            cur_chars = 0
        cur_batch.append(idx)
        cur_chars += t_len
    if cur_batch:
        batches.append(cur_batch)

    for b_idx, idx_list in enumerate(batches):
        if meeting_id and _is_job_cancelled(meeting_id):
            break
        src_texts = [str(segments[i].get("text") or "").strip() for i in idx_list]
        sys_p = (
            "你是中文会议语音转写校对专家。请对输入的语音转写段落数组做轻量校对：\n"
            "1. 仅修正标点断句、明显同音错别字，并优先按【专业词库】统一专有名词写法；\n"
            "2. 严禁删减、合并、拆分或编造内容；\n"
            f"3. 输出严格 JSON 对象 {{\"texts\": [...]}}，数组长度必须与输入完全一致（共 {len(src_texts)} 条）。"
        )
        usr_p = (
            f"【专业词库】{glossary_line}\n\n"
            f"【待校对段落 JSON 数组（共 {len(src_texts)} 条）】\n"
            + json.dumps(src_texts, ensure_ascii=False)
        )
        try:
            raw, _ = _call_llm_with_fallback(
                [{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}],
                cfg=cfg,
                task_kind="fast",
                temperature=0.1,
                max_tokens=8192,
                json_mode=True,
                thinking_mode="disabled",
            )
            parsed = _extract_json_block(raw)
            fixed = parsed.get("texts") if isinstance(parsed, dict) else None
            if isinstance(fixed, list) and len(fixed) == len(idx_list):
                for seg_i, new_t in zip(idx_list, fixed):
                    nt = str(new_t or "").strip()
                    if nt:
                        orig = str(segments[seg_i].get("text") or "").strip()
                        if nt != orig:
                            segments[seg_i].setdefault("raw_text", orig)
                            segments[seg_i]["text"] = nt
            else:
                print(f"[asr-proofread] batch {b_idx + 1} length mismatch, keeping original", file=sys.stderr, flush=True)
        except Exception as e_pr:
            print(f"[asr-proofread] batch {b_idx + 1} skipped: {e_pr}", file=sys.stderr, flush=True)
    return segments


def transcribe_audio_cloud_asr(
    meeting_id: str,
    wav_path: Path,
    duration: float,
    cfg: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Split 16kHz WAV at silence points (20-30s, re-encoded) and transcribe concurrently with per-chunk fault tolerance."""
    asr_cfg = _resolve_cloud_asr_config(cfg)
    if not asr_cfg:
        raise RuntimeError("当前供应商暂未支持云端 AI 语音转写")

    eff_dur = float(duration or 0.0) or get_audio_duration(wav_path)
    silence_pts = _detect_silence_midpoints(wav_path)
    windows = _plan_chunk_windows(eff_dur, silence_pts, min_sec=20.0, target_sec=25.0, max_sec=30.0)
    if not windows:
        return []

    chunks_dir = wav_path.parent / f"_asr_chunks_{uuid.uuid4().hex[:6]}"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    try:
        chunk_specs: List[tuple[int, float, float, Path]] = []
        for idx, (st, ed) in enumerate(windows):
            cp = chunks_dir / f"chunk_{idx:04d}.wav"
            subprocess.run(
                [
                    FFMPEG_BIN, "-y",
                    "-ss", f"{st:.2f}", "-to", f"{ed:.2f}",
                    "-i", str(wav_path),
                    "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
                    str(cp),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=True,
                timeout=60,
                **_win_no_window_kwargs(),
            )
            chunk_specs.append((idx, st, ed, cp))

        total_chunks = len(chunk_specs)
        results: List[Optional[Dict[str, Any]]] = [None] * total_chunks
        done_cnt = 0
        failed_cnt = 0
        done_lock = threading.Lock()

        def _worker(spec):
            nonlocal done_cnt, failed_cnt
            if _is_job_cancelled(meeting_id):
                return
            idx, st, ed, cp = spec
            try:
                txt = _transcribe_wav_chunk_cloud(asr_cfg, cp)
                results[idx] = {"start": st, "end": max(st + 0.5, ed), "text": (txt or "").strip(), "asr_failed": False}
            except Exception as e_chunk:
                print(f"[cloud-asr] chunk {idx + 1}/{total_chunks} failed: {e_chunk}", file=sys.stderr, flush=True)
                results[idx] = {
                    "start": st,
                    "end": max(st + 0.5, ed),
                    "text": "[此段转写失败]",
                    "asr_failed": True,
                    "asr_error": str(e_chunk)[:140],
                }
                with done_lock:
                    failed_cnt += 1
            with done_lock:
                done_cnt += 1
                cur = done_cnt
                fc = failed_cnt
            pct = min(64, 18 + int((cur / total_chunks) * 46))
            fail_note = f"（{fc} 段失败已隔离）" if fc else ""
            _update_meeting_job(
                meeting_id,
                progress=pct,
                stage=f"云端 AI ({asr_cfg['model']}) 转写中：{cur}/{total_chunks} 段（{format_ts(ed)} / {format_ts(eff_dur)}）{fail_note}",
                model=asr_cfg["model"],
                step_updates={"transcribe": "running"},
            )

        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="cloud-asr") as pool:
            list(pool.map(_worker, chunk_specs))

        segments: List[Dict[str, Any]] = []
        for item in results:
            if not item:
                continue
            clean = str(item.get("text") or "").strip()
            if not clean:
                continue
            seg_obj: Dict[str, Any] = {
                "start": round(float(item["start"]), 2),
                "end": round(float(item["end"]), 2),
                "text": clean,
                "speaker": "说话人1",
            }
            if item.get("asr_failed"):
                seg_obj["asr_failed"] = True
                seg_obj["asr_error"] = item.get("asr_error", "")
            segments.append(seg_obj)

        if segments and cfg.get("asr_proofread", True) and _has_llm_configured(cfg):
            _update_meeting_job(
                meeting_id,
                progress=67,
                stage="正在按专业词库进行智能标点与术语校对...",
                step_updates={"transcribe": "running"},
            )
            segments = _proofread_segments(segments, cfg.get("glossary") or DEFAULT_GLOSSARY, cfg, meeting_id=meeting_id)

        return segments
    finally:
        shutil.rmtree(chunks_dir, ignore_errors=True)


def process_meeting_job(meeting_id: str, audio_path: Path, enable_diarization: bool, whisper_model: str, auto_analyze: bool):
    try:
        _update_meeting_job(
            meeting_id,
            progress=8,
            stage="正在解码音频与提取时长...",
            step_updates={"transcribe": "running"},
        )
        m_dir = meeting_dir(meeting_id)
        data = load_meeting(meeting_id)

        duration = get_audio_duration(audio_path)
        data["duration"] = duration
        data["status"] = "processing"
        save_meeting(meeting_id, data)

        wav_path = m_dir / "audio_16k.wav"
        _update_meeting_job(meeting_id, progress=14, stage="正在准备 16kHz 标准音频切片...")
        convert_to_wav16k(audio_path, wav_path)

        cfg = load_config()
        asr_cfg = _resolve_cloud_asr_config(cfg)
        raw_segments: List[Dict[str, Any]] = []

        if asr_cfg is not None:
            _update_meeting_job(
                meeting_id,
                progress=18,
                stage=f"正在调用云端 AI 语音转写（{asr_cfg['model']}，静音点切片）...",
                model=asr_cfg["model"],
                step_updates={"transcribe": "running"},
            )
            raw_segments = transcribe_audio_cloud_asr(meeting_id, wav_path, duration, cfg)
            # Chunked cloud ASR produces slice-estimated timestamps (~20-30s granularity)
            fresh_m = load_meeting(meeting_id)
            fresh_m["transcript_source"] = "chunk_estimated"
            save_meeting(meeting_id, fresh_m)
        else:
            _update_meeting_job(
                meeting_id,
                progress=22,
                stage=f"未检测到云端语音转写配置，回退本地模型（{whisper_model}）...",
                step_updates={"transcribe": "running"},
            )
            lang = cfg.get("language") or "zh"
            with _whisper_infer_lock:
                model = get_whisper_model(whisper_model)
                _update_meeting_job(meeting_id, progress=35, stage="正在本地加速转写中（已开启 VAD 静音过滤）...")
                audio_np = _load_wav16k_float32(wav_path)
                segments_iter, info = model.transcribe(
                    audio_np,
                    language=None if lang == "auto" else lang,
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 500},
                    beam_size=5,
                    condition_on_previous_text=True,
                )
                if not duration and getattr(info, "duration", 0):
                    duration = float(info.duration)

                for seg in segments_iter:
                    txt = seg.text.strip()
                    if not txt:
                        continue
                    raw_segments.append(
                        {
                            "start": round(float(seg.start), 2),
                            "end": round(float(seg.end), 2),
                            "text": txt,
                            "speaker": "说话人1",
                        }
                    )
                    if duration > 0:
                        pct = min(68, 35 + int((seg.end / duration) * 33))
                        _update_meeting_job(
                            meeting_id,
                            progress=pct,
                            stage=f"本地转写中：{format_ts(seg.end)} / {format_ts(duration)}",
                        )

        if enable_diarization and raw_segments:
            _update_meeting_job(
                meeting_id,
                progress=70,
                stage="转写完成，正在区分说话人...",
                step_updates={"transcribe": "done", "diarize": "running"},
            )
            raw_segments = assign_speakers_offline(wav_path, raw_segments)

        merged_segments = merge_adjacent_segments(raw_segments)
        speakers = sorted({s["speaker"] for s in merged_segments}) or ["说话人1"]

        # Clean up temporary 16k wav to save disk space (keep original audio for playback)
        try:
            wav_path.unlink(missing_ok=True)
        except Exception:
            pass

        _finalize_meeting_full_suite(meeting_id, duration, merged_segments, speakers, auto_analyze)
    except Exception as e:
        try:
            latest = load_meeting(meeting_id)
            latest["status"] = "error"
            latest["error_message"] = str(e)
            save_meeting(meeting_id, latest)
        except Exception:
            pass
        _finish_meeting_job(meeting_id, status="error", progress=100, stage=f"处理失败：{e}", error=str(e))


def _compress_wav_to_m4a_bg(meeting_id: str, wav_audio_path: Path) -> None:
    """Background compression of recorded audio.wav -> audio.m4a without blocking stop."""
    try:
        if not wav_audio_path.exists() or wav_audio_path.suffix.lower() != ".wav":
            return
        m4a_path = wav_audio_path.parent / "audio.m4a"
        conv = subprocess.run(
            [FFMPEG_BIN, "-y", "-i", str(wav_audio_path), "-c:a", "aac", "-b:a", "96k", str(m4a_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            **_win_no_window_kwargs(),
        )
        if conv.returncode == 0 and m4a_path.exists() and m4a_path.stat().st_size > 500:
            latest = load_meeting(meeting_id)
            latest["audio_file"] = "audio.m4a"
            save_meeting(meeting_id, latest)
            wav_audio_path.unlink(missing_ok=True)
    except Exception as comp_err:
        print(f"[bg-m4a warn] {comp_err}", file=sys.stderr, flush=True)


def process_meeting_from_segments_job(
    meeting_id: str,
    audio_path: Path,
    raw_segments: List[Dict[str, Any]],
    enable_diarization: bool,
    auto_analyze: bool,
):
    """Fast post-processing for system speech live recordings: diarize + full-suite AI without re-running CPU Whisper."""
    try:
        m_dir = meeting_dir(meeting_id)
        data = load_meeting(meeting_id)
        duration = float(data.get("duration") or get_audio_duration(audio_path))
        wav_path = m_dir / "audio_16k.wav"

        segs = [dict(s) for s in raw_segments if str(s.get("text", "")).strip()]
        if enable_diarization and segs and audio_path.exists():
            _update_meeting_job(
                meeting_id,
                progress=45,
                stage="正在离线聚类区分说话人 & 匹配声纹...",
                step_updates={"transcribe": "done", "diarize": "running"},
            )
            try:
                if audio_path.suffix.lower() == ".wav":
                    segs = assign_speakers_offline(audio_path, segs)
                else:
                    convert_to_wav16k(audio_path, wav_path)
                    segs = assign_speakers_offline(wav_path, segs)
            except Exception as dia_err:
                print(f"[apple-diarize warn] {dia_err}", file=sys.stderr, flush=True)
            finally:
                wav_path.unlink(missing_ok=True)
        else:
            _update_meeting_job(
                meeting_id,
                progress=55,
                stage="已跳过说话人聚类，准备生成 AI 纪要...",
                step_updates={"transcribe": "done", "diarize": "done"},
            )

        merged_segments = merge_adjacent_segments(segs)
        speakers = sorted({s.get("speaker", "说话人1") for s in merged_segments}) or ["说话人1"]

        _finalize_meeting_full_suite(meeting_id, duration, merged_segments, speakers, auto_analyze)

        # Compress raw 16kHz WAV to compact M4A in background after diarization & AI finish
        if audio_path.suffix.lower() == ".wav" and audio_path.exists():
            _compress_wav_to_m4a_bg(meeting_id, audio_path)
    except Exception as e:
        try:
            latest = load_meeting(meeting_id)
            latest["status"] = "error"
            latest["error_message"] = str(e)
            save_meeting(meeting_id, latest)
        except Exception:
            pass
        _finish_meeting_job(meeting_id, status="error", progress=100, stage=f"处理失败：{e}", error=str(e))


# ---------------------------------------------------------------------------
# Exporters: Word (.docx), Markdown (.md), XMind / FreeMind (.mm)
# ---------------------------------------------------------------------------
def _set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cn_font(run, font_name: str = "PingFang SC", size_pt: Optional[float] = None, bold: Optional[bool] = None, color_rgb: Optional[tuple] = None):
    run.font.name = font_name
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), font_name)
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if bold is not None:
        run.bold = bold
    if color_rgb is not None:
        run.font.color.rgb = RGBColor(*color_rgb)


def export_meeting_docx(meeting: Dict[str, Any], template_key: Optional[str] = None, include_transcript: bool = True) -> bytes:
    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.2)
        section.left_margin = Cm(2.4)
        section.right_margin = Cm(2.4)

    # Title
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_after = Pt(6)
    r_title = p_title.add_run(meeting.get("title", "会议纪要"))
    _set_cn_font(r_title, size_pt=20, bold=True, color_rgb=(24, 24, 27))

    tpl_key = template_key or meeting.get("active_template", "efficient")
    tpl_name = TEMPLATES.get(tpl_key, {}).get("name", "高效会议纪要")

    # Meta table
    meta_table = doc.add_table(rows=2, cols=4)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_rows = [
        ("会议时间", meeting.get("created_at", ""), "会议时长", format_ts(meeting.get("duration", 0))),
        ("会议分类", meeting.get("category", "未分类"), "纪要模板", tpl_name),
    ]
    for r_idx, row_vals in enumerate(meta_rows):
        for c_idx, val in enumerate(row_vals):
            cell = meta_table.cell(r_idx, c_idx)
            if c_idx in (0, 2):
                _set_cell_bg(cell, "F4F4F5")
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            run = p.add_run(str(val))
            _set_cn_font(run, size_pt=9.5, bold=(c_idx in (0, 2)), color_rgb=(63, 63, 70))

    doc.add_paragraph()

    # Abstract
    if meeting.get("abstract"):
        h = doc.add_paragraph()
        r = h.add_run("核心摘要")
        _set_cn_font(r, size_pt=13, bold=True, color_rgb=(37, 99, 235))
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.4
        r2 = p.add_run(meeting["abstract"])
        _set_cn_font(r2, size_pt=10.5, color_rgb=(39, 39, 42))

    # Structured Summary (Markdown -> docx)
    summary_md = meeting.get("summaries", {}).get(tpl_key, "")
    if summary_md:
        for line in summary_md.splitlines():
            s = line.strip()
            if not s:
                continue
            if s.startswith("### "):
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.space_after = Pt(3)
                _set_cn_font(p.add_run(s[4:]), size_pt=11.5, bold=True, color_rgb=(24, 24, 27))
            elif s.startswith("## "):
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(11)
                p.paragraph_format.space_after = Pt(4)
                _set_cn_font(p.add_run(s[3:]), size_pt=13, bold=True, color_rgb=(37, 99, 235))
            elif s.startswith("# "):
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(12)
                p.paragraph_format.space_after = Pt(4)
                _set_cn_font(p.add_run(s[2:]), size_pt=14, bold=True, color_rgb=(24, 24, 27))
            elif s.startswith(("- ", "* ")):
                p = doc.add_paragraph(style="List Bullet")
                p.paragraph_format.line_spacing = 1.35
                _add_formatted_runs(p, s[2:], size_pt=10.5)
            elif re.match(r"^\d+\.\s+", s):
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.2)
                p.paragraph_format.line_spacing = 1.35
                _add_formatted_runs(p, s, size_pt=10.5)
            elif s.startswith("> "):
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.25)
                _set_cn_font(p.add_run(s[2:]), size_pt=10, color_rgb=(113, 113, 122))
            else:
                p = doc.add_paragraph()
                p.paragraph_format.line_spacing = 1.4
                _add_formatted_runs(p, s, size_pt=10.5)

    # Action items table
    action_items = meeting.get("action_items", [])
    if action_items:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        _set_cn_font(p.add_run("待办与行动清单（Action Items）"), size_pt=13, bold=True, color_rgb=(37, 99, 235))

        tbl = doc.add_table(rows=1 + len(action_items), cols=5)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        headers = ["状态", "行动事项", "负责人", "截止时间", "优先级"]
        for c, h_text in enumerate(headers):
            cell = tbl.cell(0, c)
            _set_cell_bg(cell, "EFF6FF")
            _set_cn_font(cell.paragraphs[0].add_run(h_text), size_pt=9.5, bold=True, color_rgb=(30, 64, 175))
        for r_i, item in enumerate(action_items, start=1):
            status_txt = "已完成" if item.get("done") else "待办"
            vals = [status_txt, item.get("task", ""), item.get("owner", "待定"), item.get("deadline", "待定"), item.get("priority", "中")]
            for c, val in enumerate(vals):
                _set_cn_font(tbl.cell(r_i, c).paragraphs[0].add_run(str(val)), size_pt=9.5, color_rgb=(113, 113, 122) if item.get("done") else (39, 39, 42))

    # Personal Notes
    if meeting.get("notes", "").strip():
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        _set_cn_font(p.add_run("个人补充笔记"), size_pt=13, bold=True, color_rgb=(37, 99, 235))
        for line in meeting["notes"].splitlines():
            if line.strip():
                p2 = doc.add_paragraph()
                _set_cn_font(p2.add_run(line), size_pt=10.5, color_rgb=(39, 39, 42))

    # Transcript Appendix
    if include_transcript and meeting.get("segments"):
        doc.add_page_break()
        p = doc.add_paragraph()
        _set_cn_font(p.add_run("附：会议完整逐字稿"), size_pt=14, bold=True, color_rgb=(24, 24, 27))
        speaker_map = meeting.get("speaker_names", {})
        for seg in meeting["segments"]:
            spk = speaker_map.get(seg.get("speaker", "说话人1"), seg.get("speaker", "说话人1"))
            p_seg = doc.add_paragraph()
            p_seg.paragraph_format.space_after = Pt(4)
            p_seg.paragraph_format.line_spacing = 1.35
            _set_cn_font(p_seg.add_run(f"{spk}  {format_ts(seg['start'])}\n"), size_pt=9.5, bold=True, color_rgb=(37, 99, 235))
            _set_cn_font(p_seg.add_run(seg["text"]), size_pt=10, color_rgb=(39, 39, 42))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _add_formatted_runs(p, text: str, size_pt: float = 10.5):
    parts = re.split(r"(\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            _set_cn_font(p.add_run(part[2:-2]), size_pt=size_pt, bold=True, color_rgb=(24, 24, 27))
        else:
            _set_cn_font(p.add_run(part), size_pt=size_pt, color_rgb=(39, 39, 42))


def export_meeting_markdown(meeting: Dict[str, Any], template_key: Optional[str] = None) -> str:
    tpl_key = template_key or meeting.get("active_template", "efficient")
    tpl_name = TEMPLATES.get(tpl_key, {}).get("name", "高效会议纪要")
    lines = [
        f"# {meeting.get('title', '会议纪要')}",
        "",
        f"- **会议时间**：{meeting.get('created_at', '')}",
        f"- **会议时长**：{format_ts(meeting.get('duration', 0))}",
        f"- **会议分类**：{meeting.get('category', '未分类')}",
        f"- **标签**：{', '.join(meeting.get('tags', [])) or '无'}",
        f"- **纪要模板**：{tpl_name}",
        "",
    ]
    if meeting.get("abstract"):
        lines += ["## 核心摘要", "", meeting["abstract"], ""]
    summary_md = meeting.get("summaries", {}).get(tpl_key, "")
    if summary_md:
        lines += [summary_md, ""]
    if meeting.get("action_items"):
        lines += ["## 待办事项（Action Items）", "", "| 状态 | 行动事项 | 负责人 | 截止时间 | 优先级 |", "| :--- | :--- | :--- | :--- | :--- |"]
        for it in meeting["action_items"]:
            st = "✅ 已完成" if it.get("done") else "⬜ 待办"
            lines.append(f"| {st} | {it.get('task', '')} | {it.get('owner', '待定')} | {it.get('deadline', '待定')} | {it.get('priority', '中')} |")
        lines.append("")
    if meeting.get("notes", "").strip():
        lines += ["## 个人笔记", "", meeting["notes"], ""]
    if meeting.get("segments"):
        lines += ["## 完整逐字稿", ""]
        speaker_map = meeting.get("speaker_names", {})
        for seg in meeting["segments"]:
            spk = speaker_map.get(seg.get("speaker", "说话人1"), seg.get("speaker", "说话人1"))
            lines.append(f"**{spk}** `{format_ts(seg['start'])}`：{seg['text']}\n")
    return "\n".join(lines)


def export_mindmap_mm(meeting: Dict[str, Any]) -> bytes:
    """Export standard FreeMind / XMind-importable .mm XML."""
    root_el = ET.Element("map", version="1.0.1")
    mm_data = meeting.get("mindmap") or {"title": meeting.get("title", "会议导图"), "children": []}

    def add_node(parent: ET.Element, node: Dict[str, Any]):
        el = ET.SubElement(parent, "node", TEXT=str(node.get("title", "")))
        for ch in node.get("children", []) or []:
            add_node(el, ch)

    add_node(root_el, mm_data)
    return ET.tostring(root_el, encoding="utf-8", xml_declaration=True)


# ---------------------------------------------------------------------------
# Seed Demo Meeting on First Launch
# ---------------------------------------------------------------------------
def ensure_demo_meeting() -> None:
    if any(MEETINGS_DIR.iterdir()):
        return
    demo_id = "demo-fund-meeting"
    m_dir = meeting_dir(demo_id)
    m_dir.mkdir(parents=True, exist_ok=True)

    # Create a tiny silent wav so audio player works smoothly in demo
    demo_wav = m_dir / "audio.wav"
    sr = 16000
    duration_sec = 45
    with wave.open(str(demo_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * (sr * duration_sec))

    demo_data = {
        "id": demo_id,
        "title": "资金管理与共享项目组沟通会议（示例）",
        "title_is_filename": False,
        "category": "调研访谈",
        "tags": ["资金管理", "财务共享", "业财一体化"],
        "starred": True,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "duration": duration_sec,
        "audio_file": "audio.wav",
        "status": "completed",
        "abstract": "共享项目组围绕资金与财务一体化建设调研资金管理部现状。资金部介绍其分为投资管理（含融资、结算、账户维护）与市场资金管理两大板块，团队规模约7人，双方就后续系统对接与痛点梳理达成共识。",
        "speaker_names": {
            "说话人1": "说话人1",
            "说话人2": "说话人2",
            "说话人3": "说话人3",
            "说话人4": "资金部-负责人",
        },
        "chapters": [
            {"title": "开场与调研背景说明", "start": 0},
            {"title": "共享项目组与资金管理的工作探讨", "start": 18},
            {"title": "资金部组织架构与后续计划", "start": 32},
        ],
        "segments": [
            {"id": "seg-1", "start": 0.0, "end": 5.5, "speaker": "说话人1", "text": "感谢各位老师抽出时间，今天主要围绕财务共享建设和资金管理一体化做一个前期摸底。"},
            {"id": "seg-2", "start": 6.0, "end": 12.0, "speaker": "说话人2", "text": "对，我们希望先把资金部日常的结算、账户维护和资金计划流程完整串一遍，找出手工环节最多的地方。"},
            {"id": "seg-3", "start": 18.0, "end": 28.5, "speaker": "说话人3", "text": "共享项目组后面会围绕一体化做整体蓝图设计，所以先请资金部老师介绍一下目前团队分工和主要系统现状。"},
            {"id": "seg-4", "start": 32.0, "end": 44.0, "speaker": "说话人4", "text": "我们资金部目前总共7个人，主要分投资管理（含融资、日常结算、银行账户维护）和市场资金管理两大板块，目前跨系统对账和资金计划汇总还是偏手工，期待通过共享项目打通。"},
        ],
        "active_template": "efficient",
        "summaries": {
            "efficient": (
                "## 一、核心结论\n\n"
                "- **调研目标明确**：财务共享项目组启动资金管理模块前期调研，重点识别高人工干预环节。\n"
                "- **组织架构清晰**：资金管理部现有 **7人**，划分为**投资管理**（融资、结算、账户维护）与**市场资金管理**两大板块。\n"
                "- **核心改造方向**：优先打通跨系统对账与集团资金计划汇总流程，减少手工台账。\n\n"
                "## 二、议题拆解\n\n"
                "### 1. 共享建设与资金一体化背景\n"
                "- 共享项目组拟在整体蓝图阶段纳入资金信息流，实现核算与资金结算的闭环衔接。\n\n"
                "### 2. 资金部现状与痛点\n"
                "- 日常支付结算、银行账户维护及融资台账分散在多个系统与表格中，月底资金计划汇总耗时较长。\n"
            ),
            "interview": (
                "## 调研访谈纪要\n\n"
                "- **受访部门**：集团资金管理部（团队规模 7 人）\n"
                "- **职责划分**：投资管理（融资、结算、账户维护）+ 市场资金管理\n"
                "- **主要痛点**：跨系统对账与资金计划汇总高度依赖手工整理\n"
                "- **改进期待**：通过财务共享平台实现资金数据自动归集与银企直联闭环\n"
            ),
        },
        "action_items": [
            {"task": "整理资金部现有系统清单与手工台账样本", "owner": "资金部-负责人", "deadline": "本周五", "priority": "高"},
            {"task": "输出资金与财务共享一体化蓝图初稿", "owner": "共享项目组", "deadline": "下周三", "priority": "中"},
        ],
        "mindmap": {
            "title": "资金管理与共享项目组沟通",
            "children": [
                {
                    "title": "调研背景",
                    "children": [
                        {"title": "推进资金与财务一体化"},
                        {"title": "识别高手工干预环节"},
                    ],
                },
                {
                    "title": "资金部现状（7人）",
                    "children": [
                        {"title": "投资管理板块", "children": [{"title": "融资管理"}, {"title": "日常结算"}, {"title": "银行账户维护"}]},
                        {"title": "市场资金管理板块", "children": [{"title": "资金计划汇总"}, {"title": "流动性统筹"}]},
                    ],
                },
                {
                    "title": "核心痛点与下一步",
                    "children": [
                        {"title": "跨系统对账偏手工"},
                        {"title": "本周五提交现有台账清单"},
                        {"title": "下周三输出一体化蓝图初稿"},
                    ],
                },
            ],
        },
        "notes": "提示：这是一条预置示例会议，你可以体验点击左侧「说话人」批量改名、切换顶部纪要模板、查看交互思维导图以及一键导出 Word。\n点击首页「导入文件」即可处理你的真实会议录音或文档！",
    }
    try:
        bundle_dir = m_dir / "html_bundle"
        bundle_dir.mkdir(parents=True, exist_ok=True)
        demo_html = _build_static_fallback_html(demo_data, "efficient")
        (bundle_dir / "会议纪要报告.html").write_text(demo_html, encoding="utf-8")
        demo_data["html_files"] = ["会议纪要报告.html"]
        demo_data["html_entry"] = "会议纪要报告.html"
        demo_data["html_generation_mode"] = "offline-fallback"
    except Exception:
        pass
    save_meeting(demo_id, demo_data)


# ---------------------------------------------------------------------------
# FastAPI App & Routes
# ---------------------------------------------------------------------------
app = FastAPI(title="录音助手")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
try:
    from web_updater import register_web_update_routes
    register_web_update_routes(app, BASE_DIR, APP_VERSION)
except Exception as _wu_err:
    print(f"[web_updater] skip registration: {_wu_err}", file=sys.stderr, flush=True)


def _recover_stale_processing_meetings() -> int:
    """Recover meetings stuck in 'processing' status after an unexpected server restart."""
    recovered = 0
    if not MEETINGS_DIR.exists():
        return 0
    for d in MEETINGS_DIR.iterdir():
        if not d.is_dir():
            continue
        meta = d / "meeting.json"
        if not meta.exists():
            continue
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            continue
        mid = data.get("id") or d.name
        if data.get("status") == "processing":
            live_job = _job_status.get(mid)
            if not live_job or live_job.get("status") != "processing":
                data["status"] = "error"
                data["error"] = "工作台上次意外重启，转写任务已中断，请点击「重新转写」恢复"
                save_meeting(mid, data)
                recovered += 1
    if recovered:
        print(f"[startup] Recovered {recovered} stale processing meeting(s) to error/retryable state.")
    return recovered


def _warmup_whisper_model() -> None:
    """后台预热默认本地 Whisper 模型，避免首次实时转写触发冷加载超时。"""
    try:
        get_whisper_model(DEFAULT_WHISPER_MODEL)
        print("[whisper] 本地转写模型预热完成", file=sys.stderr, flush=True)
    except Exception as e:  # 桌面端轻量 sidecar 无 faster-whisper 时静默降级
        print(f"[whisper] 模型预热跳过（转写时按需加载）: {e}", file=sys.stderr, flush=True)


@app.on_event("startup")
def _startup():
    ensure_demo_meeting()
    _recover_stale_processing_meetings()
    try:
        threading.Thread(target=_warmup_whisper_model, daemon=True).start()
    except Exception:
        pass


@app.get("/api/health")
def api_health():
    has_job = any(v.get("status") == "processing" for v in _job_status.values())
    with _mac_rec_lock:
        proc = _mac_rec_state.get("process")
        has_mac_rec = bool(_mac_rec_state.get("recording") and proc is not None and proc.poll() is None)
    return {
        "ok": True,
        "pid": SERVER_PID,
        "server_mtime": SERVER_MTIME,
        "busy": bool(has_job or has_mac_rec),
    }


def _get_running_app_version() -> str:
    vf = BASE_DIR / "version.json"
    if vf.is_file():
        try:
            data = json.loads(vf.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("version"):
                return str(data["version"]).strip()
        except Exception:
            pass
    return APP_VERSION


def _trigger_server_restart(bind_host: str, bind_port: int) -> str:
    """安全触发服务重启：
    - 若由 portable/start_web.py 拉起（WORKBENCH_AUTO_RESTART=1），以退出码 42 退出，由启动器 1 秒内拉起新版；
    - 若独立运行（python server.py / uvicorn），先拉起脱离终端的子进程等待当前进程释放端口后再重启 uvicorn。
    """
    if os.environ.get("WORKBENCH_AUTO_RESTART") == "1":
        def _exit_for_supervisor():
            time.sleep(0.5)
            os._exit(42)

        threading.Thread(target=_exit_for_supervisor, daemon=True).start()
        return "supervisor"

    helper_code = (
        "import os, subprocess, sys, time; "
        f"time.sleep(1.2); "
        f"cmd = [sys.executable, '-m', 'uvicorn', 'server:app', '--host', {bind_host!r}, '--port', {str(bind_port)!r}]; "
        "kw = {'cwd': os.getcwd(), 'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}; "
        "kw.update({'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS} if sys.platform == 'win32' else {'start_new_session': True}); "
        "subprocess.Popen(cmd, **kw)"
    )
    popen_kw: Dict[str, Any] = {
        "cwd": str(BASE_DIR),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        popen_kw["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x8)
        )
    else:
        popen_kw["start_new_session"] = True
    subprocess.Popen([sys.executable, "-c", helper_code], **popen_kw)

    def _exit_standalone():
        time.sleep(0.5)
        os._exit(0)

    threading.Thread(target=_exit_standalone, daemon=True).start()
    return "standalone"


@app.get("/api/app/info")
def api_app_info():
    return {
        "name": APP_NAME,
        "version": _get_running_app_version(),
        "data_dir": str(DATA_DIR),
        "frozen": bool(getattr(sys, "frozen", False)),
        "auto_restart": os.environ.get("WORKBENCH_AUTO_RESTART") == "1",
    }


@app.post("/api/app/restart")
def api_app_restart(request: Request):
    if getattr(sys, "frozen", False):
        raise HTTPException(status_code=400, detail="当前为独立客户端模式，请直接关闭并重新打开应用。")
    req_host = (request.url.hostname or "127.0.0.1").strip()
    bind_host = req_host if req_host in ("127.0.0.1", "localhost", "0.0.0.0") else "127.0.0.1"
    bind_port = request.url.port or int(os.environ.get("WORKBENCH_PORT", "8765"))
    mode = _trigger_server_restart(bind_host, bind_port)
    return {
        "ok": True,
        "mode": mode,
        "restarting": True,
        "message": "正在安全重启本地服务，页面将在几秒内自动刷新...",
    }


@app.post("/api/app/shutdown")
def api_app_shutdown(force: bool = False):
    has_job = any(v.get("status") == "processing" for v in _job_status.values())
    with _mac_rec_lock:
        proc = _mac_rec_state.get("process")
        has_mac_rec = bool(_mac_rec_state.get("recording") and proc is not None and proc.poll() is None)
    if (has_job or has_mac_rec) and not force:
        raise HTTPException(status_code=409, detail="当前有录音或后台转写任务正在进行，如确需退出请勾选强制退出。")

    is_supervisor = os.environ.get("WORKBENCH_AUTO_RESTART") == "1"
    exit_code = 43 if is_supervisor else 0

    def _delayed_shutdown():
        time.sleep(0.5)
        os._exit(exit_code)

    threading.Thread(target=_delayed_shutdown, daemon=True).start()
    return {
        "ok": True,
        "mode": "supervisor" if is_supervisor else "standalone",
        "message": "本地后台服务已安全关闭，现在可以放心关闭工作台窗口。",
    }


@app.get("/api/system/capabilities")
def api_system_capabilities():
    cfg = load_config()
    asr_cfg = _resolve_cloud_asr_config(cfg)
    ffmpeg_ok = bool(FFMPEG_BIN and (Path(FFMPEG_BIN).is_file() or shutil.which(FFMPEG_BIN)))
    return {
        "system_speech_available": bool(sys.platform == "darwin" and APPLE_SPEECH_HELPER.is_file()),
        "cloud_asr_configured": bool(asr_cfg),
        "cloud_asr_model": asr_cfg["model"] if asr_cfg else "",
        "cloud_asr_provider": asr_cfg["provider"] if asr_cfg else "",
        "local_whisper_models": _list_cached_whisper_models(),
        "ffmpeg_ready": ffmpeg_ok,
    }


@app.get("/api/system/diagnostics")
def api_system_diagnostics():
    """Aggregate runtime health, AI/ASR/ffmpeg readiness, update source reachability & storage stats."""
    cfg = load_config()
    asr_cfg = _resolve_cloud_asr_config(cfg)
    ffmpeg_ok = bool(FFMPEG_BIN and (Path(FFMPEG_BIN).is_file() or shutil.which(FFMPEG_BIN)))
    sys_speech = bool(sys.platform == "darwin" and APPLE_SPEECH_HELPER.is_file())
    llm_ok = _has_llm_configured(cfg)

    update_reachable = False
    update_source = ""
    remote_ver = ""
    update_err = ""
    try:
        import web_updater

        manifest, kind = web_updater._fetch_remote_manifest(timeout=3.0)
        update_reachable = True
        update_source = kind
        remote_ver = str(manifest.get("version") or "").strip()
    except Exception as exc:
        update_err = str(exc)[:120]

    meeting_cnt = 0
    pending_todos = 0
    if MEETINGS_DIR.exists():
        for d in MEETINGS_DIR.iterdir():
            mf = d / "meeting.json"
            if not mf.is_file():
                continue
            meeting_cnt += 1
            try:
                m_obj = json.loads(mf.read_text(encoding="utf-8"))
                for it in (m_obj.get("action_items") or []):
                    if isinstance(it, dict) and not it.get("done"):
                        pending_todos += 1
            except Exception:
                pass

    startup_log = DATA_DIR / "startup.log"
    return {
        "version": _get_running_app_version(),
        "supervisor_managed": os.environ.get("WORKBENCH_AUTO_RESTART") == "1",
        "data_dir": str(DATA_DIR),
        "startup_log": str(startup_log) if startup_log.is_file() else "",
        "meeting_count": meeting_cnt,
        "pending_todos": pending_todos,
        "checks": {
            "ffmpeg": {
                "ok": ffmpeg_ok,
                "label": "音频处理引擎",
                "detail": "就绪" if ffmpeg_ok else "缺失 ffmpeg，部分格式音频转换不可用",
            },
            "system_speech": {
                "ok": sys_speech,
                "label": "系统端侧转写",
                "detail": "已就绪（毫秒级流式）" if sys_speech else "当前环境未启用，将自动使用云端语音识别",
            },
            "cloud_llm": {
                "ok": llm_ok,
                "label": "AI 纪要与对话模型",
                "detail": f"{cfg.get('provider') or 'custom'} / {cfg.get('model') or '-'}" if llm_ok else "尚未配置 API Key",
            },
            "cloud_asr": {
                "ok": bool(asr_cfg),
                "label": "云端语音转写",
                "detail": f"{asr_cfg['provider']} / {asr_cfg['model']}" if asr_cfg else "尚未配置可用云端语音 Key",
            },
            "updater": {
                "ok": update_reachable,
                "label": "在线更新通道",
                "detail": f"可达 ({update_source or 'github'} · 最新 v{remote_ver})" if update_reachable else (f"暂不可达（{update_err}）" if update_err else "离线"),
            },
        },
    }


@app.get("/", response_class=HTMLResponse)
def serve_index():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>index.html 未找到</h1>", status_code=404)
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


# ---- System, Built-in Recorder & Config APIs ----
_live_transcribe_lock = _whisper_infer_lock

INSTALLED_RECORDER_CANDIDATES = [
    ("VoiceMemos", "语音备忘录", "macOS 系统自带录音工具，轻量稳定", "🎙️"),
    ("Voice Memos", "语音备忘录", "macOS 系统自带录音工具，轻量稳定", "🎙️"),
    ("QuickTime Player", "QuickTime Player", "系统自带音频与屏幕录制", "⏺️"),
    ("Audacity", "Audacity", "专业开源多轨录音与剪辑软件", "🎛️"),
    ("GarageBand", "库乐队 (GarageBand)", "Apple 专业音频录制软件", "🎵"),
    ("OBS", "OBS Studio", "支持同时录制系统内录与麦克风", "🎬"),
    ("TencentMeeting", "腾讯会议", "支持会议本地/云端录制", "📹"),
    ("Lark", "飞书 (Lark)", "支持妙记与会议录制", "🪶"),
    ("Feishu", "飞书 (Feishu)", "支持妙记与会议录制", "🪶"),
    ("DingTalk", "钉钉", "支持闪记与会议录制", "💬"),
    ("zoom.us", "Zoom", "支持会议本地音频录制", "🎥"),
]


def _find_installed_recorders() -> List[Dict[str, str]]:
    search_roots = [
        Path("/System/Applications"),
        Path("/Applications"),
        Path.home() / "Applications",
    ]
    found: List[Dict[str, str]] = []
    seen_display = set()
    for app_id, display_name, desc, icon in INSTALLED_RECORDER_CANDIDATES:
        if display_name in seen_display:
            continue
        for root in search_roots:
            app_path = root / f"{app_id}.app"
            if app_path.exists():
                seen_display.add(display_name)
                found.append(
                    {
                        "app_name": app_id,
                        "display_name": display_name,
                        "desc": desc,
                        "icon": icon,
                        "path": str(app_path),
                    }
                )
                break
    return found


@app.get("/api/installed-recorders")
def api_installed_recorders():
    return {"apps": _find_installed_recorders()}


class OpenRecorderRequest(BaseModel):
    app_name: str = "Voice Memos"


@app.post("/api/open-recorder")
def open_system_recorder(body: Optional[OpenRecorderRequest] = None):
    """Launch a locally installed macOS recording app."""
    app_name = (body.app_name if body else "Voice Memos").strip() or "Voice Memos"
    if not re.match(r"^[A-Za-z0-9 ._()-]+$", app_name):
        raise HTTPException(status_code=400, detail="无效的应用名称")
    try:
        subprocess.Popen(["open", "-a", app_name])
        return {"ok": True, "message": f"已启动「{app_name}」，录完后可直接拖入或导入录音文件。"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"无法启动 {app_name}: {e}")


@app.get("/api/whisper-status")
def api_whisper_status():
    return {
        "cached_models": _list_cached_whisper_models(),
        "loaded_model": _whisper_model_name,
        "models_dir": str(MODELS_DIR),
        "download": dict(_whisper_dl_state),
    }


class WhisperDownloadRequest(BaseModel):
    model_name: str = DEFAULT_WHISPER_MODEL


def _dir_size_mb(p: Path) -> float:
    total = 0
    try:
        for f in p.rglob("*"):
            if f.is_file():
                total += f.stat().st_size
    except Exception:
        pass
    return round(total / (1024 * 1024), 1)


def _run_whisper_download_worker(model_name: str):
    target_dir = MODELS_DIR / f"faster-whisper-{model_name}"
    target_dir.mkdir(parents=True, exist_ok=True)
    stop_monitor = threading.Event()

    def _monitor():
        while not stop_monitor.is_set():
            mb = _dir_size_mb(target_dir)
            if mb > 0:
                with _whisper_dl_lock:
                    if _whisper_dl_state.get("status") == "downloading":
                        _whisper_dl_state["stage"] = f"正在下载 {model_name}（已下载 {mb} MB / 约 1550 MB）..."
                        _whisper_dl_state["progress"] = min(95, max(10, int(mb / 16)))
            stop_monitor.wait(2.0)

    mon_thread = threading.Thread(target=_monitor, daemon=True)
    mon_thread.start()
    try:
        if not os.environ.get("HF_ENDPOINT"):
            os.environ["HF_ENDPOINT"] = "https" + "://" + "hf-mirror.com"
        from faster_whisper.utils import download_model

        with _whisper_dl_lock:
            _whisper_dl_state.update({
                "status": "downloading",
                "model": model_name,
                "progress": 10,
                "stage": f"正在通过国内镜像下载 {model_name} 到本地 models 目录...",
                "error": "",
            })
        download_model(model_name, output_dir=str(target_dir))
        with _whisper_dl_lock:
            _whisper_dl_state.update({
                "status": "completed",
                "model": model_name,
                "progress": 100,
                "stage": f"离线模型 {model_name} 已下载完成，可随时完全离线转写！",
                "error": "",
            })
    except Exception as e:
        with _whisper_dl_lock:
            _whisper_dl_state.update({
                "status": "error",
                "model": model_name,
                "progress": 0,
                "stage": f"下载失败：{e}",
                "error": str(e),
            })
    finally:
        stop_monitor.set()


@app.post("/api/whisper/download")
def api_whisper_download(body: Optional[WhisperDownloadRequest] = None):
    model_name = DEFAULT_WHISPER_MODEL
    if model_name in _list_cached_whisper_models():
        return {"ok": True, "already_cached": True, "model": model_name}
    with _whisper_dl_lock:
        if _whisper_dl_state.get("status") == "downloading":
            return {"ok": True, "downloading": True, "state": dict(_whisper_dl_state)}
        _whisper_dl_state.update({
            "status": "downloading",
            "model": model_name,
            "progress": 5,
            "stage": f"准备下载 {model_name}...",
            "error": "",
        })
    threading.Thread(target=_run_whisper_download_worker, args=(model_name,), daemon=True).start()
    return {"ok": True, "started": True, "model": model_name}


# ---- Mac Native AVFoundation Recorder & Voice Memos One-Click Sync ----
_mac_rec_lock = threading.Lock()
_mac_rec_state: Dict[str, Any] = {
    "recording": False,
    "process": None,
    "audio_path": None,
    "started_at": 0.0,
    "device_index": "0",
    "device_name": "",
    "title": "",
    "category": "调研访谈",
    "whisper_model": DEFAULT_WHISPER_MODEL,
    "enable_diarization": True,
    "auto_analyze": True,
    "live_engine": "apple",
    "live_segments": [],
    "live_partial": "",
    "live_error": "",
    "live_status": "系统端侧识别 · 待开始",
    "live_level": 0.0,
    "stop_event": None,
    "reader_thread": None,
}


def _find_wav_data_offset(wav_path: Path) -> int:
    try:
        with wav_path.open("rb") as f:
            head = f.read(4096)
        idx = head.find(b"data")
        if idx != -1 and idx + 8 <= len(head):
            return idx + 8
    except Exception:
        pass
    return 44


def _mac_live_transcribe_loop(wav_path: Path, stop_event: threading.Event, whisper_model: str):
    """Continuously read newly flushed 16kHz PCM audio from the growing WAV and transcribe offline."""
    sr = 16000
    bytes_per_sec = sr * 2
    min_chunk_bytes = bytes_per_sec * 3
    data_offset: Optional[int] = None
    read_pos = 0
    tmp_dir = DATA_DIR / "_live_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    lang = cfg.get("language") or "zh"

    stop_event.wait(2.0)
    while not stop_event.is_set():
        try:
            if not wav_path.exists():
                stop_event.wait(1.0)
                continue
            fsize = wav_path.stat().st_size
            if data_offset is None:
                if fsize < 64:
                    stop_event.wait(1.0)
                    continue
                data_offset = _find_wav_data_offset(wav_path)
                read_pos = data_offset

            avail = fsize - read_pos
            if avail < min_chunk_bytes:
                stop_event.wait(1.5)
                continue

            take = avail - (avail % 2)
            chunk_start_pos = read_pos
            with wav_path.open("rb") as f:
                f.seek(chunk_start_pos)
                pcm_bytes = f.read(take)
            read_pos = chunk_start_pos + len(pcm_bytes)

            if len(pcm_bytes) < bytes_per_sec:
                stop_event.wait(1.5)
                continue

            samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(samples * samples))) if len(samples) else 0.0
            if rms < 0.004:
                with _mac_rec_lock:
                    if _mac_rec_state.get("recording"):
                        _mac_rec_state["live_status"] = f"本地 Whisper ({_whisper_model_name or whisper_model}) · 聆听中"
                stop_event.wait(2.5)
                continue

            start_sec = round(max(0.0, (chunk_start_pos - data_offset) / bytes_per_sec), 1)
            end_sec = round(max(start_sec, (read_pos - data_offset) / bytes_per_sec), 1)
            with _mac_rec_lock:
                if _mac_rec_state.get("recording"):
                    _mac_rec_state["live_status"] = "本地 Whisper · 正在实时识别..."

            chunk_wav = tmp_dir / f"mac_live_{uuid.uuid4().hex[:8]}.wav"
            try:
                with wave.open(str(chunk_wav), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sr)
                    wf.writeframes(pcm_bytes)

                with _live_transcribe_lock:
                    model = get_whisper_model(whisper_model)
                    segs_iter, _ = model.transcribe(
                        samples,
                        language=None if lang == "auto" else lang,
                        vad_filter=True,
                        vad_parameters={"min_silence_duration_ms": 250},
                        beam_size=1,
                        condition_on_previous_text=False,
                        initial_prompt="以下是普通话会议记录，请使用简体中文并添加正确标点符号。",
                    )
                    text = " ".join(s.text.strip() for s in segs_iter if s.text.strip()).strip()

                with _mac_rec_lock:
                    if _mac_rec_state.get("recording"):
                        if text:
                            _mac_rec_state["live_segments"].append({
                                "start": start_sec,
                                "end": end_sec,
                                "text": text,
                            })
                        _mac_rec_state["live_status"] = f"本地 Whisper · {_whisper_model_name or whisper_model}"
            finally:
                chunk_wav.unlink(missing_ok=True)
        except Exception as e:
            print(f"[mac-live-transcribe] {e}", file=sys.stderr, flush=True)
            with _mac_rec_lock:
                if _mac_rec_state.get("recording"):
                    _mac_rec_state["live_status"] = f"实时转写提示：{str(e)[:60]}"
            stop_event.wait(4.0)
            continue

        stop_event.wait(3.5)


def _list_mac_audio_devices() -> List[Dict[str, str]]:
    devices: List[Dict[str, str]] = []
    try:
        proc = subprocess.run(
            [FFMPEG_BIN, "-f", "avfoundation", "-list_devices", "true", "-i", ""],
            capture_output=True,
            text=True,
            timeout=8,
        )
        in_audio = False
        for line in (proc.stderr or "").splitlines():
            if "AVFoundation audio devices:" in line:
                in_audio = True
                continue
            if "AVFoundation video devices:" in line:
                in_audio = False
                continue
            if in_audio:
                m = re.search(r"\[(\d+)\]\s+(.+)$", line)
                if m:
                    devices.append({"index": m.group(1), "name": m.group(2).strip()})
    except Exception as e:
        print(f"[mac-audio-devices] {e}", file=sys.stderr, flush=True)
    return devices


@app.get("/api/mac-audio-devices")
def api_mac_audio_devices():
    devs = _list_mac_audio_devices()
    return {
        "devices": devs,
        "ffmpeg_ready": bool(FFMPEG_BIN and Path(FFMPEG_BIN).exists()),
    }


def _mac_apple_speech_reader(proc: subprocess.Popen, stop_event: threading.Event):
    """Read streaming JSON lines emitted by mac_speech_helper."""
    try:
        if proc.stdout is None:
            return
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                evt = json.loads(line)
            except Exception:
                continue
            etype = evt.get("type")
            with _mac_rec_lock:
                if etype == "ready":
                    on_dev = evt.get("on_device", True)
                    _mac_rec_state["live_status"] = "系统端侧识别 · 实时流式中" if on_dev else "系统语音识别 · 实时流式中"
                    _mac_rec_state["live_error"] = ""
                elif etype == "level":
                    try:
                        _mac_rec_state["live_level"] = max(0.0, min(1.0, float(evt.get("value", 0.0) or 0.0)))
                    except Exception:
                        pass
                elif etype == "partial":
                    _mac_rec_state["live_partial"] = str(evt.get("text", "")).strip()
                elif etype == "final":
                    txt = str(evt.get("text", "")).strip()
                    _mac_rec_state["live_partial"] = ""
                    if txt:
                        _mac_rec_state["live_segments"].append({
                            "start": float(evt.get("start", 0.0) or 0.0),
                            "end": float(evt.get("end", 0.0) or 0.0),
                            "text": txt,
                        })
                elif etype == "error":
                    msg = str(evt.get("message", "系统语音识别异常")).strip()
                    _mac_rec_state["live_error"] = msg
                    _mac_rec_state["live_status"] = "⚠️ 系统语音识别未就绪"
                elif etype == "stopped":
                    _mac_rec_state["live_partial"] = ""
                    break
            if stop_event.is_set() and etype == "stopped":
                break
    except Exception as e:
        print(f"[apple-speech-reader] {e}", file=sys.stderr, flush=True)


class MacRecordStartRequest(BaseModel):
    device_index: str = "0"
    device_name: str = ""
    title: str = ""
    category: str = "调研访谈"
    whisper_model: str = DEFAULT_WHISPER_MODEL
    enable_diarization: bool = True
    auto_analyze: bool = True
    live_transcribe: bool = True
    live_engine: str = "apple"
    hotwords: str = ""


@app.post("/api/mac-record/start")
def api_mac_record_start(body: Optional[MacRecordStartRequest] = None):
    req = body or MacRecordStartRequest()
    dev_idx = (req.device_index or "0").strip()
    if not re.match(r"^\d+$", dev_idx):
        raise HTTPException(status_code=400, detail="无效的音频设备编号")
    chosen_model = req.whisper_model.strip() or DEFAULT_WHISPER_MODEL
    use_apple = bool(req.live_transcribe and (req.live_engine or "apple") == "apple" and APPLE_SPEECH_HELPER.is_file())
    actual_engine = "apple" if use_apple else "whisper"

    with _mac_rec_lock:
        if _mac_rec_state["recording"] and _mac_rec_state["process"] is not None:
            if _mac_rec_state["process"].poll() is None:
                raise HTTPException(status_code=400, detail="系统麦克风录音已在运行中")
        tmp_dir = DATA_DIR / "_mac_rec_tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        out_path = tmp_dir / f"mac_rec_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.wav"

        stop_ev = threading.Event()
        reader_thread: Optional[threading.Thread] = None

        if use_apple:
            cmd = [
                str(APPLE_SPEECH_HELPER),
                "--output", str(out_path),
                "--locale", "zh-CN",
                "--on-device", "1",
            ]
            hw_str = (req.hotwords or "").strip()
            if hw_str:
                cmd.extend(["--hints", hw_str])
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"启动系统端侧语音识别失败: {e}")

            _mac_rec_state.update({
                "recording": True,
                "process": proc,
                "audio_path": str(out_path),
                "started_at": time.time(),
                "device_index": dev_idx,
                "device_name": req.device_name or "系统默认麦克风",
                "title": req.title.strip(),
                "category": req.category or "调研访谈",
                "whisper_model": chosen_model,
                "enable_diarization": req.enable_diarization,
                "auto_analyze": req.auto_analyze,
                "live_engine": "apple",
                "live_segments": [],
                "live_partial": "",
                "live_error": "",
                "live_status": "正在启动系统端侧识别...",
                "live_level": 0.0,
                "stop_event": stop_ev,
            })
            reader_thread = threading.Thread(
                target=_mac_apple_speech_reader,
                args=(proc, stop_ev),
                daemon=True,
            )
            _mac_rec_state["reader_thread"] = reader_thread
            reader_thread.start()

            # Wait briefly to catch immediate authorization / startup errors
            for _ in range(12):
                if proc.poll() is not None:
                    break
                if _mac_rec_state.get("live_error") or "实时流式中" in _mac_rec_state.get("live_status", ""):
                    break
                time.sleep(0.15)

            if proc.poll() is not None:
                err_msg = _mac_rec_state.get("live_error") or (proc.stderr.read() if proc.stderr else "").strip()[-240:] or "系统端侧语音识别启动失败"
                _mac_rec_state["recording"] = False
                _mac_rec_state["process"] = None
                _mac_rec_state["audio_path"] = None
                _mac_rec_state["reader_thread"] = None
                out_path.unlink(missing_ok=True)
                raise HTTPException(status_code=500, detail=err_msg)
        else:
            cmd = [
                FFMPEG_BIN,
                "-y",
                "-loglevel", "error",
                "-f", "avfoundation",
                "-i", f":{dev_idx}",
                "-ac", "1",
                "-ar", "16000",
                "-c:a", "pcm_s16le",
                "-flush_packets", "1",
                str(out_path),
            ]
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"启动系统麦克风录音失败: {e}")

            time.sleep(0.45)
            if proc.poll() is not None:
                err_txt = (proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else "")[-300:]
                out_path.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=500,
                    detail="系统麦克风采集启动失败，请确认已在「系统设置 → 隐私与安全性 → 麦克风」中允许录音助手访问麦克风。" + (f" ({err_txt.strip()})" if err_txt.strip() else ""),
                )

            _mac_rec_state.update({
                "recording": True,
                "process": proc,
                "audio_path": str(out_path),
                "started_at": time.time(),
                "device_index": dev_idx,
                "device_name": req.device_name or f"音频设备 #{dev_idx}",
                "title": req.title.strip(),
                "category": req.category or "调研访谈",
                "whisper_model": chosen_model,
                "enable_diarization": req.enable_diarization,
                "auto_analyze": req.auto_analyze,
                "live_engine": "whisper",
                "live_segments": [],
                "live_partial": "",
                "live_error": "",
                "live_status": f"本地 Whisper ({chosen_model}) · 准备实时转写..." if req.live_transcribe else "已关闭实时转写（录完后离线转写）",
                "stop_event": stop_ev,
                "reader_thread": None,
            })
            if req.live_transcribe:
                threading.Thread(
                    target=_mac_live_transcribe_loop,
                    args=(out_path, stop_ev, chosen_model),
                    daemon=True,
                ).start()

        return {
            "ok": True,
            "recording": True,
            "engine": actual_engine,
            "device_index": dev_idx,
            "device_name": _mac_rec_state["device_name"],
        }


@app.get("/api/mac-record/status")
def api_mac_record_status():
    with _mac_rec_lock:
        proc = _mac_rec_state.get("process")
        active = bool(_mac_rec_state.get("recording") and proc is not None and proc.poll() is None)
        if _mac_rec_state.get("recording") and not active:
            _mac_rec_state["recording"] = False
            ev = _mac_rec_state.get("stop_event")
            if ev:
                ev.set()
        ap = Path(_mac_rec_state["audio_path"]) if _mac_rec_state.get("audio_path") else None
        fsize = ap.stat().st_size if (ap and ap.exists()) else 0
        elapsed = int(max(0, time.time() - _mac_rec_state["started_at"])) if active else 0
        return {
            "recording": active,
            "elapsed": elapsed,
            "device_name": _mac_rec_state.get("device_name", ""),
            "title": _mac_rec_state.get("title", ""),
            "file_size": fsize,
            "live_engine": _mac_rec_state.get("live_engine", "apple"),
            "live_segments": list(_mac_rec_state.get("live_segments", [])),
            "live_partial": _mac_rec_state.get("live_partial", ""),
            "live_error": _mac_rec_state.get("live_error", ""),
            "live_status": _mac_rec_state.get("live_status", ""),
            "live_level": float(_mac_rec_state.get("live_level", 0.0) or 0.0),
        }


class MacRecordStopRequest(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    notes: str = ""
    discard: bool = False


@app.post("/api/mac-record/stop")
def api_mac_record_stop(background_tasks: BackgroundTasks, body: Optional[MacRecordStopRequest] = None):
    req = body or MacRecordStopRequest()
    with _mac_rec_lock:
        proc = _mac_rec_state.get("process")
        stop_ev = _mac_rec_state.get("stop_event")
        reader_thread = _mac_rec_state.get("reader_thread")
        live_engine = _mac_rec_state.get("live_engine", "apple")
        audio_path_str = _mac_rec_state.get("audio_path")
        saved_title = (req.title if req.title is not None else _mac_rec_state.get("title", "")).strip()
        saved_cat = (req.category if req.category is not None else _mac_rec_state.get("category", "调研访谈")) or "调研访谈"
        whisper_model = _mac_rec_state.get("whisper_model") or DEFAULT_WHISPER_MODEL
        enable_diarize = bool(_mac_rec_state.get("enable_diarization", True))
        auto_analyze = bool(_mac_rec_state.get("auto_analyze", True))
        _mac_rec_state["recording"] = False
        _mac_rec_state["process"] = None
        _mac_rec_state["audio_path"] = None
        _mac_rec_state["stop_event"] = None
        _mac_rec_state["reader_thread"] = None

    if stop_ev is not None:
        stop_ev.set()

    if proc is not None and proc.poll() is None:
        try:
            if proc.stdin:
                cmd_bytes = "stop\n" if live_engine == "apple" else b"q\n"
                proc.stdin.write(cmd_bytes)
                proc.stdin.flush()
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                proc.kill()

    if reader_thread is not None and reader_thread.is_alive():
        reader_thread.join(timeout=1.5)

    with _mac_rec_lock:
        saved_live_segs = list(_mac_rec_state.get("live_segments", []))
        leftover_partial = str(_mac_rec_state.get("live_partial", "")).strip()
        if leftover_partial:
            last_end = float(saved_live_segs[-1].get("end", 0.0)) if saved_live_segs else 0.0
            saved_live_segs.append({"start": last_end, "end": last_end + 1.0, "text": leftover_partial})
        _mac_rec_state["live_segments"] = []
        _mac_rec_state["live_partial"] = ""
        _mac_rec_state["live_error"] = ""
        _mac_rec_state["live_status"] = "系统端侧识别 · 待开始"
        _mac_rec_state["live_level"] = 0.0

    src_path = Path(audio_path_str) if audio_path_str else None
    if req.discard:
        if src_path and src_path.exists():
            src_path.unlink(missing_ok=True)
        return {"ok": True, "discarded": True}

    if not src_path or not src_path.exists() or src_path.stat().st_size < 1000:
        if src_path and src_path.exists():
            src_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="录音时间过短或未采集到有效音频")

    m_id = f"m-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    m_dir = meeting_dir(m_id)
    m_dir.mkdir(parents=True, exist_ok=True)

    # Instant stop: move raw 16kHz WAV directly without blocking on ffmpeg transcode
    if src_path.suffix.lower() == ".wav":
        audio_filename = "audio.wav"
        dest_audio = m_dir / audio_filename
        shutil.move(str(src_path), str(dest_audio))
        fast_duration = round(max(0.0, (dest_audio.stat().st_size - 44) / 32000.0), 2)
    else:
        audio_filename = f"audio{src_path.suffix.lower() or '.m4a'}"
        dest_audio = m_dir / audio_filename
        shutil.move(str(src_path), str(dest_audio))
        fast_duration = get_audio_duration(dest_audio)

    draft_segments = [
        {
            "id": f"draft-{idx + 1}",
            "start": float(seg.get("start", 0) or 0),
            "end": float(seg.get("end", 0) or 0),
            "speaker": "说话人1",
            "text": str(seg.get("text", "")).strip(),
        }
        for idx, seg in enumerate(saved_live_segs)
        if str(seg.get("text", "")).strip()
    ]
    draft_abstract = (
        " ".join(s["text"] for s in draft_segments[:3])[:140]
        if draft_segments
        else "正在本地离线转写与分析中，请稍候..."
    )

    clean_title = saved_title or f"现场录音_{datetime.now().strftime('%m-%d %H:%M')}"
    data = {
        "id": m_id,
        "title": clean_title,
        "title_is_filename": not bool(saved_title),
        "category": saved_cat,
        "tags": ["现场录音"],
        "starred": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "duration": fast_duration,
        "audio_file": audio_filename,
        "status": "processing",
        "abstract": draft_abstract,
        "speaker_names": {"说话人1": "说话人1"} if draft_segments else {},
        "chapters": [],
        "segments": draft_segments,
        "active_template": "efficient",
        "summaries": {},
        "action_items": [],
        "mindmap": {"title": clean_title, "children": []},
        "notes": (req.notes or "").strip(),
    }
    save_meeting(m_id, data)
    if live_engine == "apple" and draft_segments:
        _start_meeting_job(
            m_id,
            "post_record",
            "实时转写已完成，正在区分说话人与生成纪要...",
            progress=30,
            steps=[
                {"key": "transcribe", "label": "端侧实时转写", "status": "done"},
                {"key": "diarize", "label": "说话人区分", "status": "running" if enable_diarize else "done"},
                {"key": "minutes", "label": "AI 纪要与导图", "status": "pending"},
                {"key": "html", "label": "交互式 HTML 报告", "status": "pending"},
            ],
        )
        _bg_executor.submit(process_meeting_from_segments_job, m_id, dest_audio, draft_segments, enable_diarize, auto_analyze)
    else:
        _start_meeting_job(m_id, "post_record", "系统麦克风录音已保存，准备转写与说话人区分...", progress=5)
        _bg_executor.submit(process_meeting_job, m_id, dest_audio, enable_diarize, whisper_model, auto_analyze)
    return {"ok": True, "id": m_id, "status": "processing"}


def _voice_memos_dirs() -> List[Path]:
    return [
        Path.home() / "Library" / "Group Containers" / "group.com.apple.VoiceMemos.shared" / "Recordings",
        Path.home() / "Library" / "Application Support" / "com.apple.voicememos" / "Recordings",
    ]


@app.get("/api/mac-voice-memos")
def api_list_mac_voice_memos():
    memos: List[Dict[str, Any]] = []
    permission_hint = ""
    seen_paths = set()
    for d in _voice_memos_dirs():
        if not d.exists():
            continue
        try:
            for f in d.iterdir():
                if not f.is_file() or f.suffix.lower() not in (".m4a", ".mp3", ".wav"):
                    continue
                rp = str(f.resolve())
                if rp in seen_paths:
                    continue
                seen_paths.add(rp)
                st = f.stat()
                memos.append({
                    "filename": f.name,
                    "title": f.stem,
                    "path": rp,
                    "size_mb": round(st.st_size / (1024 * 1024), 2),
                    "modified_at": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                    "mtime": st.st_mtime,
                })
        except PermissionError:
            permission_hint = "macOS 隐私保护限制了直接读取语音备忘录目录。可在「系统设置 → 隐私与安全性 → 完全磁盘访问权限」中勾选终端/工作台，或直接从语音备忘录把录音拖到「导入文件」弹窗。"
        except Exception:
            continue
    memos.sort(key=lambda x: x["mtime"], reverse=True)
    for m in memos:
        m.pop("mtime", None)
    return {"memos": memos[:30], "permission_hint": permission_hint}


class VoiceMemoImportRequest(BaseModel):
    path: str
    title: str = ""
    category: str = "调研访谈"
    whisper_model: str = ""
    enable_diarization: bool = True
    auto_analyze: bool = True


@app.post("/api/mac-voice-memos/import")
def api_import_mac_voice_memo(background_tasks: BackgroundTasks, body: VoiceMemoImportRequest):
    target = Path(body.path).resolve()
    allowed_roots = [d.resolve() for d in _voice_memos_dirs() if d.exists()]
    if not any(str(target).startswith(str(r)) for r in allowed_roots):
        raise HTTPException(status_code=403, detail="仅允许导入 macOS 语音备忘录目录中的录音文件")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="未找到该语音备忘录文件")

    cfg = load_config()
    cached = _list_cached_whisper_models()
    chosen_model = body.whisper_model.strip() or (cached[0] if cached else cfg.get("whisper_model", "small"))
    m_id = f"m-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    m_dir = meeting_dir(m_id)
    m_dir.mkdir(parents=True, exist_ok=True)
    audio_filename = f"audio{target.suffix.lower() or '.m4a'}"
    dest_audio = m_dir / audio_filename
    shutil.copy2(target, dest_audio)

    clean_title = body.title.strip() or target.stem
    data = {
        "id": m_id,
        "title": clean_title,
        "title_is_filename": not bool(body.title.strip()),
        "category": body.category or "调研访谈",
        "tags": ["语音备忘录"],
        "starred": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "duration": get_audio_duration(dest_audio),
        "audio_file": audio_filename,
        "status": "processing",
        "abstract": "已从语音备忘录同步导入，正在本地离线转写...",
        "speaker_names": {},
        "chapters": [],
        "segments": [],
        "active_template": "efficient",
        "summaries": {},
        "action_items": [],
        "mindmap": {"title": clean_title, "children": []},
        "notes": "",
    }
    save_meeting(m_id, data)
    _start_meeting_job(m_id, "post_record", "已导入语音备忘录，准备转写与分析...", progress=5)
    _bg_executor.submit(process_meeting_job, m_id, dest_audio, body.enable_diarization, chosen_model, body.auto_analyze)
    return {"ok": True, "id": m_id, "status": "processing"}


@app.post("/api/transcribe-chunk")
def api_transcribe_chunk(
    file: UploadFile = File(...),
    whisper_model: str = Form(DEFAULT_WHISPER_MODEL),
):
    """Real-time chunk transcription for the built-in in-app recorder.

    路线 B 混合分层策略：
    1. 优先使用已配置的云端语音转写（如智谱 glm-asr-2512），跨平台零依赖且识别精度高；
    2. 若未配置云端语音转写，仅在本地已缓存 Whisper 模型时回退本地推理；
    3. 两者均不可用时直接返回 400 明确提示，不再静默失败或阻塞下载模型。
    """
    raw = file.file.read()
    if len(raw) < 1000:
        return {"text": "", "engine": "", "model_used": ""}

    cfg = load_config()
    asr_cfg = _resolve_cloud_asr_config(cfg)
    chosen_model = whisper_model.strip() or cfg.get("whisper_model", "small")
    lang = cfg.get("language") or "zh"

    tmp_dir = DATA_DIR / "_live_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_id = uuid.uuid4().hex[:10]
    src_ext = Path(file.filename or "chunk.wav").suffix.lower() or ".wav"
    src_path = tmp_dir / f"chunk_{tmp_id}{src_ext}"
    wav_path = tmp_dir / f"chunk_{tmp_id}_16k.wav"

    try:
        src_path.write_bytes(raw)
        if src_ext == ".wav":
            target_wav = src_path
        else:
            convert_to_wav16k(src_path, wav_path)
            target_wav = wav_path

        if asr_cfg:
            text = _transcribe_wav_chunk_cloud(asr_cfg, target_wav)
            return {
                "text": text,
                "engine": "cloud",
                "model_used": asr_cfg["model"],
            }

        cached_models = _list_cached_whisper_models()
        if cached_models:
            fallback_model = chosen_model if chosen_model in cached_models else cached_models[0]
            with _live_transcribe_lock:
                model = get_whisper_model(fallback_model)
                audio_np = _load_wav16k_float32(target_wav)
                segs_iter, _ = model.transcribe(
                    audio_np,
                    language=None if lang == "auto" else lang,
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 250},
                    beam_size=1,
                    condition_on_previous_text=False,
                )
                text = " ".join(s.text.strip() for s in segs_iter if s.text.strip()).strip()
            return {
                "text": text,
                "engine": "whisper",
                "model_used": _whisper_model_name or fallback_model,
            }

        return JSONResponse(
            status_code=400,
            content={
                "text": "",
                "code": "no_asr_engine",
                "error": "尚未配置支持云端语音转写的 API Key，已继续保存完整录音；配置智谱等 API Key 后即可开启实时云端转写。",
            },
        )
    except Exception as e:
        print(f"[transcribe-chunk error] {e}", file=sys.stderr, flush=True)
        return JSONResponse(status_code=500, content={"text": "", "error": str(e)})
    finally:
        src_path.unlink(missing_ok=True)
        wav_path.unlink(missing_ok=True)


PROVIDER_PRESETS: Dict[str, Dict[str, Any]] = {
    "zhipu": {
        "label": "智谱开放平台",
        "base_url": _HTTPS + "open.bigmodel.cn/api/paas/v4",
        "model": "GLM-5.3-flash",
        "fast_model": "glm-4-flash",
        "models": [
            "GLM-5.4",
            "GLM-5.3",
            "GLM-5.3-flash",
            "GLM-5.3-flashx",
            "GLM-5.3-flashx-legal",
            "GLM-5.2",
            "GLM-5.1",
            "GLM-5-turbo",
            "GLM-5",
            "GLM-4.7",
            "GLM-4.6",
            "GLM-4.5",
            "GLM-4.5-air",
            "GLM-4-flash",
            "GLM-4-plus",
            "GLM-4-long",
        ],
    },
    "deepseek": {
        "label": "深度求索",
        "base_url": _HTTPS + "api.deepseek.com/v1",
        "model": "deepseek-chat",
        "fast_model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
    },
    "kimi": {
        "label": "Kimi 中国版",
        "base_url": _HTTPS + "api.moonshot.cn/v1",
        "model": "moonshot-v1-32k",
        "fast_model": "moonshot-v1-32k",
        "models": ["moonshot-v1-32k", "moonshot-v1-128k", "kimi-k2-0711-preview"],
    },
    "minimax": {
        "label": "MiniMax 中国版",
        "base_url": _HTTPS + "api.minimax.chat/v1",
        "model": "MiniMax-Text-01",
        "fast_model": "abab6.5s-chat",
        "models": ["MiniMax-Text-01", "abab6.5s-chat"],
    },
    "qwen": {
        "label": "通义千问 DashScope",
        "base_url": _HTTPS + "dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "fast_model": "qwen-turbo",
        "models": ["qwen-plus", "qwen-turbo", "qwen-max"],
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": _HTTPS + "generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.5-flash",
        "fast_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro"],
    },
    "openai": {
        "label": "OpenAI",
        "base_url": _HTTPS + "api.openai.com/v1",
        "model": "gpt-4o-mini",
        "fast_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4.1-mini", "gpt-4o"],
    },
    "ollama": {
        "label": "本地 Ollama",
        "local_port": 11434,
        "model": "qwen2.5:7b",
        "models": ["qwen2.5:7b", "deepseek-r1:8b", "llama3.1:8b"],
    },
    "custom": {
        "label": "自定义",
        "models": [],
    },
}


@app.get("/api/config")
def api_get_config():
    cfg = load_config()
    masked = dict(cfg)
    key = cfg.get("api_key", "")
    masked["has_api_key"] = bool(key.strip())
    masked["api_key_masked"] = _mask_api_key(key)
    masked.pop("api_key", None)
    profiles_masked = [_mask_profile(p) for p in cfg.get("model_profiles", [])]
    masked.pop("model_profiles", None)
    raw_pkeys = cfg.get("provider_keys") or {}
    provider_keys_masked: Dict[str, Dict[str, Any]] = {}
    for pk, pv in raw_pkeys.items():
        if isinstance(pv, dict):
            ak = str(pv.get("api_key") or "").strip()
            provider_keys_masked[pk] = {
                "has_api_key": bool(ak),
                "api_key_masked": _mask_api_key(ak),
                "base_url": str(pv.get("base_url") or "").strip(),
            }
    masked.pop("provider_keys", None)
    cat_items = load_category_items()
    return {
        "config": masked,
        "resolved_fast_model": _resolve_task_cfg(cfg, "fast").get("model", ""),
        "profiles": profiles_masked,
        "provider_keys_masked": provider_keys_masked,
        "auto_models": cfg.get("auto_models") if isinstance(cfg.get("auto_models"), dict) else {},
        "active_profile_id": cfg.get("active_profile_id", ""),
        "presets": PROVIDER_PRESETS,
        "templates": TEMPLATES,
        "categories": [c["name"] for c in cat_items],
        "category_items": cat_items,
        "skill": get_skill_metadata(),
    }


@app.get("/api/skill")
def api_get_skill():
    meta = get_skill_metadata()
    return {**meta, "content": load_analysis_skill()}


class ConfigUpdate(BaseModel):
    provider: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None
    whisper_model: Optional[str] = None
    language: Optional[str] = None
    custom_prompt: Optional[str] = None
    fast_model: Optional[str] = None
    analysis_depth: Optional[str] = None
    glossary: Optional[List[str]] = None
    asr_proofread: Optional[bool] = None
    network_mode: Optional[str] = None
    proxy_url: Optional[str] = None


class ModelProfileUpsert(BaseModel):
    id: Optional[str] = None
    name: Optional[str] = None
    provider: str = "zhipu"
    base_url: str = ""
    api_key: Optional[str] = None
    model: str = ""
    activate: bool = True


@app.get("/api/config/profiles")
def api_list_profiles():
    cfg = load_config()
    return {
        "profiles": [_mask_profile(p) for p in cfg.get("model_profiles", [])],
        "active_profile_id": cfg.get("active_profile_id", ""),
    }


@app.post("/api/config/profiles")
def api_upsert_profile(body: ModelProfileUpsert):
    cfg = load_config()
    profiles = list(cfg.get("model_profiles", []))
    prov = (body.provider or "zhipu").strip()
    mdl = (body.model or "").strip()
    burl = (body.base_url or "").strip()
    if not burl and prov in PROVIDER_PRESETS:
        burl = PROVIDER_PRESETS[prov].get("base_url", "")
    if not mdl:
        raise HTTPException(status_code=400, detail="请填写模型名称")
    disp_name = (body.name or "").strip() or f"{PROVIDER_PRESETS.get(prov, {}).get('name', prov)} · {mdl}"

    target = None
    if body.id:
        target = next((p for p in profiles if p.get("id") == body.id), None)

    provider_keys = dict(cfg.get("provider_keys") or {})
    new_key = (body.api_key or "").strip()
    existing_target_key = str(target.get("api_key") or "").strip() if target else ""
    shared_prov_key = str((provider_keys.get(prov) or {}).get("api_key") or "").strip() if prov != "custom" else ""
    resolved_key = new_key or existing_target_key or shared_prov_key

    is_local_url = ("127.0.0.1" in burl or "localhost" in burl or prov == "ollama")
    if not resolved_key and not is_local_url:
        raise HTTPException(status_code=400, detail="请填写 API Key（同一供应商保存一次后，后续新增模型会自动复用）")

    # If user supplied a new key for a standard provider, update shared provider_keys & propagate to same-provider profiles
    if new_key and prov != "custom":
        provider_keys[prov] = {"api_key": new_key, "base_url": burl}
        for p in profiles:
            if p.get("provider") == prov:
                p["api_key"] = new_key
    elif resolved_key and prov != "custom" and not shared_prov_key:
        provider_keys[prov] = {"api_key": resolved_key, "base_url": burl}
    cfg["provider_keys"] = provider_keys

    if target is not None:
        target["name"] = disp_name
        target["provider"] = prov
        target["base_url"] = burl
        target["model"] = mdl
        target["api_key"] = resolved_key
        pid = target["id"]
    else:
        pid = f"prof-{uuid.uuid4().hex[:8]}"
        profiles.append({
            "id": pid,
            "name": disp_name,
            "provider": prov,
            "base_url": burl,
            "api_key": resolved_key,
            "model": mdl,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    cfg["model_profiles"] = profiles
    if body.activate or not cfg.get("active_profile_id"):
        cfg["active_profile_id"] = pid
    save_config(cfg)
    return {
        "ok": True,
        "id": pid,
        "active_profile_id": cfg["active_profile_id"],
        "profiles": [_mask_profile(p) for p in cfg.get("model_profiles", [])],
    }


@app.post("/api/config/profiles/{profile_id}/activate")
def api_activate_profile(profile_id: str):
    cfg = load_config()
    profiles = cfg.get("model_profiles", [])
    target = next((p for p in profiles if p.get("id") == profile_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="未找到该模型配置")
    cfg["active_profile_id"] = profile_id
    save_config(cfg)
    return {
        "ok": True,
        "active_profile_id": cfg["active_profile_id"],
        "active_profile": _mask_profile(target),
        "profiles": [_mask_profile(p) for p in cfg.get("model_profiles", [])],
    }


@app.delete("/api/config/profiles/{profile_id}")
def api_delete_profile(profile_id: str):
    cfg = load_config()
    profiles = list(cfg.get("model_profiles", []))
    if len(profiles) <= 1:
        raise HTTPException(status_code=400, detail="至少保留一个模型配置")
    new_profiles = [p for p in profiles if p.get("id") != profile_id]
    if len(new_profiles) == len(profiles):
        raise HTTPException(status_code=404, detail="未找到该模型配置")
    cfg["model_profiles"] = new_profiles
    if cfg.get("active_profile_id") == profile_id:
        cfg["active_profile_id"] = new_profiles[0]["id"]
    save_config(cfg)
    return {
        "ok": True,
        "active_profile_id": cfg["active_profile_id"],
        "profiles": [_mask_profile(p) for p in cfg.get("model_profiles", [])],
    }


@app.post("/api/config")
def api_save_config(body: ConfigUpdate):
    cfg = load_config()
    active_id = cfg.get("active_profile_id")
    active_prof = next((p for p in cfg.get("model_profiles", []) if p.get("id") == active_id), None)
    if body.provider is not None:
        cfg["provider"] = body.provider
        if active_prof is not None:
            active_prof["provider"] = body.provider
    if body.base_url is not None:
        cfg["base_url"] = body.base_url.strip()
        if active_prof is not None:
            active_prof["base_url"] = body.base_url.strip()
    if body.api_key is not None and body.api_key.strip() != "":
        cfg["api_key"] = body.api_key.strip()
        if active_prof is not None:
            active_prof["api_key"] = body.api_key.strip()
    if body.model is not None:
        cfg["model"] = body.model.strip()
        if active_prof is not None:
            active_prof["model"] = body.model.strip()
    if body.whisper_model is not None:
        cfg["whisper_model"] = body.whisper_model.strip()
    if body.language is not None:
        cfg["language"] = body.language.strip()
    if body.custom_prompt is not None:
        cfg["custom_prompt"] = body.custom_prompt.strip()
    if body.fast_model is not None:
        cfg["fast_model"] = body.fast_model.strip()
    if body.analysis_depth is not None:
        d_val = body.analysis_depth.strip().lower()
        cfg["analysis_depth"] = "deep" if d_val == "deep" else "standard"
    if body.glossary is not None:
        cfg["glossary"] = [str(t).strip() for t in body.glossary if str(t).strip()][:120]
    if body.asr_proofread is not None:
        cfg["asr_proofread"] = bool(body.asr_proofread)
    if body.network_mode is not None:
        nm = body.network_mode.strip().lower()
        cfg["network_mode"] = nm if nm in ("auto", "direct", "proxy") else "auto"
    if body.proxy_url is not None:
        cfg["proxy_url"] = body.proxy_url.strip()
    save_config(cfg)
    return {
        "ok": True,
        "has_api_key": bool(cfg.get("api_key", "").strip()),
        "resolved_fast_model": _resolve_task_cfg(cfg, "fast").get("model", ""),
        "active_profile_id": cfg.get("active_profile_id", ""),
        "profiles": [_mask_profile(p) for p in cfg.get("model_profiles", [])],
    }


@app.post("/api/config/test")
def api_test_config(body: ConfigUpdate):
    cfg = load_config()
    if body.network_mode is not None:
        cfg["network_mode"] = body.network_mode.strip().lower()
    if body.proxy_url is not None:
        cfg["proxy_url"] = body.proxy_url.strip()
    prov = (body.provider or cfg.get("provider") or "zhipu").strip()
    burl = (body.base_url or "").strip()
    if not burl and prov in PROVIDER_PRESETS:
        burl = PROVIDER_PRESETS[prov].get("base_url", "")
    if not burl:
        burl = str(cfg.get("base_url") or "").strip()
    burl = burl.rstrip("/")
    mdl = (body.model or cfg.get("model") or "").strip()
    input_key = (body.api_key or "").strip()
    shared_key = str(((cfg.get("provider_keys") or {}).get(prov) or {}).get("api_key") or "").strip()
    active_key = str(cfg.get("api_key") or "").strip() if prov == cfg.get("provider") else ""
    ak = input_key or shared_key or active_key

    if not burl or not mdl:
        return JSONResponse(status_code=400, content={"ok": False, "http_status": 400, "error": "请填写完整的 Base URL 和模型名称"})
    is_local = ("127.0.0.1" in burl or "localhost" in burl or prov == "ollama")
    if not ak and not is_local:
        return JSONResponse(status_code=400, content={"ok": False, "http_status": 400, "error": "请先输入 API Key"})

    url = f"{burl}/chat/completions" if not burl.endswith("/chat/completions") else burl
    headers = {"Content-Type": "application/json"}
    if ak:
        headers["Authorization"] = f"Bearer {ak}"

    ml = mdl.lower()
    is_reasoning = any(k in ml for k in ("glm-5", "glm-4.7", "glm-4.6", "glm-4.5", "glm-z1", "deepseek-r1", "reasoner", "qwq", "o1", "o3"))
    payload: Dict[str, Any] = {
        "model": mdl,
        "messages": [{"role": "user", "content": "hi"}],
        "temperature": 0.0,
        "max_tokens": 64 if is_reasoning else 16,
    }
    if is_reasoning and ("bigmodel.cn" in burl.lower() or ml.startswith("glm-")):
        payload["thinking"] = {"type": "disabled"}
    t0 = time.time()
    try:
        try:
            http_status, data, retried_direct = _http_request_json(
                url,
                method="POST",
                headers=headers,
                data=json.dumps(payload).encode("utf-8"),
                timeout=30,
                cfg=cfg,
            )
        except urllib.error.HTTPError as e1:
            if "thinking" in payload and e1.code in (400, 422):
                payload.pop("thinking", None)
                payload["max_tokens"] = 256
                http_status, data, retried_direct = _http_request_json(
                    url,
                    method="POST",
                    headers=headers,
                    data=json.dumps(payload).encode("utf-8"),
                    timeout=30,
                    cfg=cfg,
                )
            else:
                raise
        latency_ms = int((time.time() - t0) * 1000)
        msg = ((data.get("choices") or [{}])[0].get("message") or {}) if isinstance(data, dict) else {}
        reply_txt = (msg.get("content") or msg.get("reasoning_content") or "OK").strip()[:80]
        return {
            "ok": True,
            "http_status": http_status,
            "latency_ms": latency_ms,
            "model": mdl,
            "reply": reply_txt,
            "retried_direct": retried_direct,
        }
    except urllib.error.HTTPError as e:
        latency_ms = int((time.time() - t0) * 1000)
        err_body = ""
        try:
            err_body = _decode_http_body(e, e.read())[:260]
        except Exception:
            pass
        return JSONResponse(
            status_code=400,
            content={
                "ok": False,
                "http_status": int(e.code),
                "latency_ms": latency_ms,
                "error": f"HTTP {e.code}：{err_body or e.reason}",
            },
        )
    except Exception as e:
        latency_ms = int((time.time() - t0) * 1000)
        return JSONResponse(
            status_code=400,
            content={"ok": False, "http_status": 0, "latency_ms": latency_ms, "error": f"连接异常：{e}"},
        )






class AutoModelUpdate(BaseModel):
    provider: str = "zhipu"
    model: str = ""


@app.post("/api/config/auto-model")
def api_set_auto_model(body: AutoModelUpdate):
    cfg = load_config()
    prov = (body.provider or "zhipu").strip()
    mdl = (body.model or "").strip()
    if not mdl:
        raise HTTPException(status_code=400, detail="请先选择一个有效模型")
    if re.match(r"^glm-", mdl, flags=re.I):
        mdl = "GLM-" + mdl[4:]
    am = dict(cfg.get("auto_models") or {}) if isinstance(cfg.get("auto_models"), dict) else {}
    am[prov] = mdl
    cfg["auto_models"] = am
    save_config(cfg)
    return {"ok": True, "provider": prov, "model": mdl, "auto_models": am}


@app.post("/api/config/models")
def api_fetch_provider_models(body: ConfigUpdate):
    """Fetch available model IDs from any OpenAI-compatible provider via GET {base_url}/models."""
    cfg = load_config()
    if body.network_mode is not None:
        cfg["network_mode"] = body.network_mode.strip().lower()
    if body.proxy_url is not None:
        cfg["proxy_url"] = body.proxy_url.strip()
    prov = (body.provider or cfg.get("provider") or "zhipu").strip()
    burl = (body.base_url or "").strip()
    if not burl and prov in PROVIDER_PRESETS:
        burl = PROVIDER_PRESETS[prov].get("base_url", "")
    if not burl:
        burl = str(cfg.get("base_url") or "").strip()
    burl = burl.rstrip("/")
    input_key = (body.api_key or "").strip()
    shared_key = str(((cfg.get("provider_keys") or {}).get(prov) or {}).get("api_key") or "").strip()
    active_key = str(cfg.get("api_key") or "").strip() if prov == cfg.get("provider") else ""
    ak = input_key or shared_key or active_key

    preset_models = list((PROVIDER_PRESETS.get(prov) or {}).get("models") or [])
    if not burl:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "http_status": 400, "models": preset_models, "error": "请先填写 Base URL"},
        )
    is_local = ("127.0.0.1" in burl or "localhost" in burl or prov == "ollama")
    if not ak and not is_local:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "http_status": 400, "models": preset_models, "error": "请先填写 API Key 再获取可用模型"},
        )

    base_clean = re.sub(r"/chat/completions$", "", burl)
    url = f"{base_clean}/models" if not base_clean.endswith("/models") else base_clean
    headers = {"Accept": "application/json"}
    if ak:
        headers["Authorization"] = f"Bearer {ak}"

    try:
        _, data, _ = _http_request_json(url, method="GET", headers=headers, timeout=15, cfg=cfg)
        raw_items = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        if not raw_items and isinstance(data, dict) and isinstance(data.get("models"), list):
            raw_items = data.get("models")

        fetched: List[str] = []
        seen = set()
        for item in (raw_items or []):
            mid = ""
            if isinstance(item, dict):
                mid = str(item.get("id") or item.get("name") or "").strip()
            elif isinstance(item, str):
                mid = item.strip()
            if not mid:
                continue
            if re.match(r"^glm-", mid, flags=re.I):
                mid = "GLM-" + mid[4:]
            key_low = mid.lower()
            if key_low not in seen:
                seen.add(key_low)
                fetched.append(mid)

        if not fetched:
            return {
                "ok": False,
                "http_status": 200,
                "models": preset_models,
                "count": len(preset_models),
                "source": "preset",
                "error": "该接口未返回模型列表，已保留常用预设（也可手动输入模型名）",
            }

        # Put preset models first (if present), then remaining fetched models sorted alphabetically
        preset_order = {m: idx for idx, m in enumerate(preset_models)}
        fetched.sort(key=lambda m: (0 if m in preset_order else 1, preset_order.get(m, 9999), m.lower()))
        return {
            "ok": True,
            "http_status": 200,
            "models": fetched,
            "count": len(fetched),
            "source": "remote",
        }
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            pass
        return JSONResponse(
            status_code=200,
            content={
                "ok": False,
                "http_status": int(e.code),
                "models": preset_models,
                "count": len(preset_models),
                "source": "preset",
                "error": f"拉取模型列表失败（HTTP {e.code}）：{err_body or e.reason}",
            },
        )
    except Exception as e:
        return JSONResponse(
            status_code=200,
            content={
                "ok": False,
                "http_status": 0,
                "models": preset_models,
                "count": len(preset_models),
                "source": "preset",
                "error": f"该供应商暂不支持自动拉取模型列表（{e}），请使用预设或手动输入",
            },
        )


_BILLING_PAGES: Dict[str, tuple[str, str]] = {
    "zhipu": ("bigmodel.cn", "/finance-center/finance/overview"),
    "deepseek": ("platform.deepseek.com", "/usage"),
    "kimi": ("platform.moonshot.cn", "/console/account"),
    "minimax": ("platform.minimaxi.com", "/user-center/payment/balance"),
    "qwen": ("bailian.console.aliyun.com", "/"),
    "gemini": ("aistudio.google.com", "/usage"),
    "openai": ("platform.openai.com", "/settings/organization/billing/overview"),
}


def _get_billing_url(provider: str) -> str:
    pair = _BILLING_PAGES.get((provider or "").strip().lower())
    if not pair:
        return ""
    return _HTTPS + pair[0] + pair[1]


def _query_live_provider_balance(provider: str, base_url: str, api_key: str, model: str) -> Dict[str, Any]:
    prov = (provider or "").strip().lower()
    base_low = (base_url or "").strip().lower()
    mdl = (model or "").strip()

    if prov == "ollama" or "127.0.0.1" in base_low or "localhost" in base_low:
        return {
            "mode": "free",
            "balance_text": "本地免费 · 无限额度",
            "detail": "当前使用本地部署模型，不消耗云端 API 额度",
        }

    if not api_key:
        return {
            "mode": "console",
            "balance_text": "未配置 API Key",
            "detail": "填写 API Key 后即可查看实时余额或本地 Token 消耗统计",
        }

    if prov == "deepseek" or "deepseek" in base_low:
        try:
            _, data, _ = _http_request_json(
                _HTTPS + "api.deepseek.com/user/balance",
                method="GET",
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                timeout=10,
                cfg=cfg,
            )
            infos = data.get("balance_infos") or []
            if infos:
                parts = []
                details = []
                for it in infos:
                    cur = str(it.get("currency") or "CNY")
                    sym = "¥" if cur == "CNY" else ("$" if cur == "USD" else f"{cur} ")
                    tot = str(it.get("total_balance") or "0")
                    granted = str(it.get("granted_balance") or "0")
                    topped = str(it.get("topped_up_balance") or "0")
                    parts.append(f"{sym}{tot}")
                    details.append(f"赠送 {sym}{granted} + 充值 {sym}{topped}")
                return {
                    "mode": "live",
                    "balance_text": "余额 " + " / ".join(parts),
                    "detail": "DeepSeek 实时余额：" + "；".join(details),
                }
            return {"mode": "live", "balance_text": "账户可用" if data.get("is_available") else "余额不足", "detail": "已从 DeepSeek 接口获取账户状态"}
        except Exception as e:
            return {"mode": "error", "balance_text": "查询失败", "detail": f"DeepSeek 余额接口请求失败：{str(e)[:120]}"}

    if prov == "kimi" or "moonshot" in base_low:
        try:
            _, data, _ = _http_request_json(
                _HTTPS + "api.moonshot.cn/v1/users/me/balance",
                method="GET",
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                timeout=10,
                cfg=cfg,
            )
            d = data.get("data") or {}
            avail = float(d.get("available_balance") or 0)
            cash = float(d.get("cash_balance") or 0)
            voucher = float(d.get("voucher_balance") or 0)
            return {
                "mode": "live",
                "balance_text": f"余额 ¥{avail:.2f}",
                "detail": f"Kimi 实时余额：现金 ¥{cash:.2f} + 代金券 ¥{voucher:.2f}",
            }
        except Exception as e:
            return {"mode": "error", "balance_text": "查询失败", "detail": f"Kimi 余额接口请求失败：{str(e)[:120]}"}

    if prov == "zhipu" or "bigmodel" in base_low:
        if "flash" in mdl.lower():
            return {
                "mode": "free",
                "balance_text": "免费 · 无总量上限",
                "detail": f"{mdl} 为智谱免费模型，无 Token 总量上限，仅受并发与高峰期动态限流约束（V0 级最高 200 并发；工作台已开启 1302/1305/429 自动重试）",
            }
        return {
            "mode": "console",
            "balance_text": "官方账单查看",
            "detail": "智谱开放平台暂未提供 API Key 余额查询接口，请点击右上角「官方账单 ↗」查看资源包与现金余额；下方已自动统计本工作台 Token 消耗",
        }

    return {
        "mode": "console",
        "balance_text": "官方账单查看",
        "detail": "该供应商暂未提供公开的 API Key 余额查询接口，请点击右上角「官方账单 ↗」查看账户余额；下方已自动统计本工作台 Token 消耗",
    }


@app.post("/api/config/quota")
def api_config_quota(body: Optional[ConfigUpdate] = None):
    cfg = load_config()
    provider = (body.provider if body and body.provider else cfg.get("provider", "zhipu")).strip()
    base_url = (body.base_url if body and body.base_url else cfg.get("base_url", "")).strip()
    api_key = (body.api_key if body and body.api_key and body.api_key.strip() else cfg.get("api_key", "")).strip()
    model = (body.model if body and body.model else cfg.get("model", "")).strip()

    quota = _query_live_provider_balance(provider, base_url, api_key, model)
    usage_doc = _load_usage()
    today_key = datetime.now().strftime("%Y-%m-%d")
    zero_rec = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    today_rec = (usage_doc.get("by_date") or {}).get(today_key) or zero_rec
    total_rec = usage_doc.get("total") or zero_rec

    # Normalize & merge legacy mixed-case keys in by_model / by_date_model
    merged_models: Dict[str, Dict[str, Any]] = {}
    for raw_k, rec in (usage_doc.get("by_model") or {}).items():
        if not isinstance(rec, dict):
            continue
        nk = str(raw_k).strip().lower()
        parts = str(raw_k).split("/", 1)
        prov_disp = rec.get("provider") or (parts[0] if len(parts) > 1 else "custom")
        mdl_disp = rec.get("model") or (parts[1] if len(parts) > 1 else str(raw_k))
        entry = merged_models.setdefault(nk, {
            "key": nk,
            "provider": prov_disp,
            "model": mdl_disp,
            "today_calls": 0,
            "today_tokens": 0,
            "total_calls": 0,
            "total_tokens": 0,
            "last_used_at": "",
        })
        entry["total_calls"] += int(rec.get("calls", 0) or 0)
        entry["total_tokens"] += int(rec.get("total_tokens", 0) or 0)
        lu = str(rec.get("last_used_at") or "")
        if lu > entry["last_used_at"]:
            entry["last_used_at"] = lu

    day_models = (usage_doc.get("by_date_model") or {}).get(today_key) or {}
    for raw_k, rec in day_models.items():
        if not isinstance(rec, dict):
            continue
        nk = str(raw_k).strip().lower()
        parts = str(raw_k).split("/", 1)
        prov_disp = rec.get("provider") or (parts[0] if len(parts) > 1 else "custom")
        mdl_disp = rec.get("model") or (parts[1] if len(parts) > 1 else str(raw_k))
        entry = merged_models.setdefault(nk, {
            "key": nk,
            "provider": prov_disp,
            "model": mdl_disp,
            "today_calls": 0,
            "today_tokens": 0,
            "total_calls": 0,
            "total_tokens": 0,
            "last_used_at": "",
        })
        entry["today_calls"] += int(rec.get("calls", 0) or 0)
        entry["today_tokens"] += int(rec.get("total_tokens", 0) or 0)

    cur_key = _usage_model_key(provider, model)
    cur_entry = merged_models.get(cur_key) or {
        "key": cur_key,
        "provider": provider or "custom",
        "model": model or "unknown",
        "today_calls": 0,
        "today_tokens": 0,
        "total_calls": 0,
        "total_tokens": 0,
        "last_used_at": "",
    }
    models_list = sorted(
        merged_models.values(),
        key=lambda x: (x["total_tokens"], x["total_calls"]),
        reverse=True,
    )

    return {
        "ok": True,
        "provider": provider,
        "model": model,
        "refreshed_at": datetime.now().strftime("%H:%M:%S"),
        "billing_url": _get_billing_url(provider),
        "quota": quota,
        "usage": {
            "today": today_rec,
            "total": total_rec,
            "current_model": {
                "calls": cur_entry["total_calls"],
                "total_tokens": cur_entry["total_tokens"],
                "today_calls": cur_entry["today_calls"],
                "today_tokens": cur_entry["today_tokens"],
                "key": cur_key,
            },
            "models": models_list,
        },
    }


@app.delete("/api/config/usage")
def api_reset_usage(model_key: str = ""):
    mk = (model_key or "").strip().lower()
    with _usage_lock:
        if not mk:
            _save_usage(_empty_usage_doc())
        else:
            doc = _load_usage()
            by_model = doc.get("by_model") or {}
            for k in list(by_model.keys()):
                if k.strip().lower() == mk:
                    by_model.pop(k, None)
            by_dm = doc.get("by_date_model") or {}
            for d_map in by_dm.values():
                if isinstance(d_map, dict):
                    for k in list(d_map.keys()):
                        if k.strip().lower() == mk:
                            d_map.pop(k, None)
            _save_usage(doc)
    return {"ok": True}


class CategoryCreate(BaseModel):
    name: str
    group: str = "meetings"


class CategoryRename(BaseModel):
    old_name: str
    new_name: str


class CategoryMove(BaseModel):
    name: str
    direction: Optional[str] = None
    group: Optional[str] = None


class CategoryDelete(BaseModel):
    name: str
    fallback: Optional[str] = None


@app.post("/api/categories")
def api_add_category(body: CategoryCreate):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="分类名称不能为空")
    grp = body.group if body.group in VALID_CATEGORY_GROUPS else _infer_category_group(name)
    items = load_category_items()
    if not any(c["name"] == name for c in items):
        items.append({"name": name, "group": grp})
        save_category_items(items)
    return {"categories": [c["name"] for c in items], "category_items": items}


@app.patch("/api/categories/rename")
def api_rename_category(body: CategoryRename):
    old_name = body.old_name.strip()
    new_name = body.new_name.strip()
    if not old_name or not new_name:
        raise HTTPException(status_code=400, detail="分类名称不能为空")
    items = load_category_items()
    if old_name != new_name and any(c["name"] == new_name for c in items):
        raise HTTPException(status_code=400, detail=f"已存在同名分类「{new_name}」")
    found = False
    for c in items:
        if c["name"] == old_name:
            c["name"] = new_name
            found = True
            break
    if not found:
        raise HTTPException(status_code=404, detail="未找到该分类")
    save_category_items(items)
    migrated = 0
    for p in MEETINGS_DIR.iterdir():
        mp = p / "meeting.json"
        if not mp.exists():
            continue
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
            if m.get("category") == old_name:
                m["category"] = new_name
                save_meeting(m["id"], m)
                migrated += 1
        except Exception:
            continue
    return {"ok": True, "migrated": migrated, "categories": [c["name"] for c in items], "category_items": items}


@app.patch("/api/categories/move")
def api_move_category(body: CategoryMove):
    name = body.name.strip()
    items = load_category_items()
    idx = next((i for i, c in enumerate(items) if c["name"] == name), -1)
    if idx < 0:
        raise HTTPException(status_code=404, detail="未找到该分类")
    if body.group in VALID_CATEGORY_GROUPS:
        items[idx]["group"] = body.group
    elif body.direction in ("up", "down"):
        grp = items[idx]["group"]
        same_indices = [i for i, c in enumerate(items) if c["group"] == grp]
        pos = same_indices.index(idx)
        if body.direction == "up" and pos > 0:
            swap_i = same_indices[pos - 1]
            items[idx], items[swap_i] = items[swap_i], items[idx]
        elif body.direction == "down" and pos < len(same_indices) - 1:
            swap_i = same_indices[pos + 1]
            items[idx], items[swap_i] = items[swap_i], items[idx]
    save_category_items(items)
    return {"ok": True, "categories": [c["name"] for c in items], "category_items": items}


@app.delete("/api/categories")
def api_delete_category(body: CategoryDelete):
    name = body.name.strip()
    items = load_category_items()
    target = next((c for c in items if c["name"] == name), None)
    if not target:
        raise HTTPException(status_code=404, detail="未找到该分类")
    remaining = [c for c in items if c["name"] != name]
    fallback = (body.fallback or "").strip()
    if not fallback:
        same_grp = [c["name"] for c in remaining if c["group"] == target["group"]]
        fallback = same_grp[0] if same_grp else (remaining[0]["name"] if remaining else "未分类")
    if not any(c["name"] == fallback for c in remaining):
        remaining.append({"name": fallback, "group": target["group"]})
    save_category_items(remaining)
    moved = 0
    for p in MEETINGS_DIR.iterdir():
        mp = p / "meeting.json"
        if not mp.exists():
            continue
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
            if m.get("category") == name:
                m["category"] = fallback
                save_meeting(m["id"], m)
                moved += 1
        except Exception:
            continue
    return {"ok": True, "moved": moved, "migrated": moved, "fallback": fallback, "categories": [c["name"] for c in remaining], "category_items": remaining}


# ---- Local Voiceprint Library APIs ----
@app.get("/api/voiceprints")
def api_list_voiceprints():
    vps = load_voiceprints()
    return {
        "voiceprints": [
            {
                "id": vp["id"],
                "name": vp["name"],
                "created_at": vp.get("created_at", ""),
                "sample_duration": vp.get("sample_duration", 0),
            }
            for vp in vps
        ]
    }


@app.post("/api/voiceprints")
async def api_enroll_voiceprint(
    file: UploadFile = File(...),
    name: str = Form(...),
):
    clean_name = name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="请输入声纹对应的姓名")
    raw = await file.read()
    if len(raw) < 2000:
        raise HTTPException(status_code=400, detail="录音样本过短，请至少录制 3 秒以上语音")

    tmp_dir = DATA_DIR / "_vp_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tid = uuid.uuid4().hex[:10]
    ext = Path(file.filename or "sample.wav").suffix.lower() or ".wav"
    src_path = tmp_dir / f"vp_{tid}{ext}"
    wav_path = tmp_dir / f"vp_{tid}_16k.wav"
    try:
        src_path.write_bytes(raw)
        if ext == ".wav":
            try:
                with wave.open(str(src_path), "rb") as wf:
                    if wf.getframerate() == 16000 and wf.getnchannels() == 1 and wf.getsampwidth() == 2:
                        target_wav = src_path
                    else:
                        convert_to_wav16k(src_path, wav_path)
                        target_wav = wav_path
            except Exception:
                convert_to_wav16k(src_path, wav_path)
                target_wav = wav_path
        else:
            convert_to_wav16k(src_path, wav_path)
            target_wav = wav_path

        with wave.open(str(target_wav), "rb") as wf:
            sr = wf.getframerate()
            raw_frames = wf.readframes(wf.getnframes())
            samples = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
        dur = round(len(samples) / max(sr, 1), 1)
        emb = _extract_segment_embedding(samples, sr)
        if emb is None:
            raise HTTPException(status_code=400, detail="未能提取有效声纹特征，请靠近麦克风清晰朗读 5-8 秒")

        vps = load_voiceprints()
        vp_id = f"vp-{uuid.uuid4().hex[:8]}"
        vps = [v for v in vps if v.get("name") != clean_name]
        vps.append(
            {
                "id": vp_id,
                "name": clean_name,
                "embedding": [round(float(x), 6) for x in emb.tolist()],
                "sample_duration": dur,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
        save_voiceprints(vps)
        return {"ok": True, "id": vp_id, "name": clean_name, "sample_duration": dur}
    finally:
        src_path.unlink(missing_ok=True)
        wav_path.unlink(missing_ok=True)


@app.delete("/api/voiceprints/{vp_id}")
def api_delete_voiceprint(vp_id: str):
    vps = load_voiceprints()
    new_vps = [v for v in vps if v.get("id") != vp_id]
    save_voiceprints(new_vps)
    return {"ok": True}


# ---- Meetings CRUD & Search ----
@app.get("/api/meetings")
def api_list_meetings(q: str = "", category: str = "", tag: str = ""):
    items = []
    q_low = q.strip().lower()
    for p in MEETINGS_DIR.iterdir():
        meta_path = p / "meeting.json"
        if not meta_path.exists():
            continue
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if category and category != "全部" and m.get("category") != category:
            continue
        if tag and tag not in (m.get("tags") or []):
            continue
        matched_snippet = ""
        if q_low:
            hay_title = m.get("title", "").lower()
            hay_abs = m.get("abstract", "").lower()
            hay_notes = m.get("notes", "").lower()
            hay_sum = " ".join((m.get("summaries") or {}).values()).lower()
            hay_search = m.get("search_text", "").lower()
            hit = q_low in hay_title or q_low in hay_abs or q_low in hay_notes or q_low in hay_sum
            if not hit and q_low in hay_search:
                hit = True
                idx = hay_search.find(q_low)
                st = max(0, idx - 30)
                matched_snippet = "..." + m.get("search_text", "")[st : st + 130].replace("\n", " ") + "..."
            if not hit:
                for seg in m.get("segments", []):
                    if q_low in seg.get("text", "").lower():
                        hit = True
                        matched_snippet = f"[{format_ts(seg['start'])}] {seg['text']}"
                        break
            if not hit:
                continue
        job = _job_status.get(m["id"], {})
        m_date = (m.get("meeting_date") or (m.get("created_at") or "")[:10]).strip()
        acts = [a for a in (m.get("action_items") or []) if isinstance(a, dict)]
        pending_acts = sum(1 for a in acts if not a.get("done"))
        items.append(
            {
                "id": m["id"],
                "title": m.get("title", "未命名会议"),
                "category": m.get("category", "未分类"),
                "tags": m.get("tags", []),
                "starred": m.get("starred", False),
                "created_at": m.get("created_at", ""),
                "meeting_date": m_date,
                "duration": m.get("duration", 0),
                "status": job.get("status", m.get("status", "completed")),
                "progress": job.get("progress", 100 if m.get("status") == "completed" else 0),
                "stage": job.get("stage", ""),
                "abstract": matched_snippet or m.get("abstract", ""),
                "speaker_count": len(m.get("speaker_names", {})),
                "source_type": m.get("source_type", "audio"),
                "doc_file": m.get("doc_file", ""),
                "doc_ext": m.get("doc_ext", ""),
                "html_file_count": len(m.get("html_files", [])),
                "has_audio": bool(m.get("audio_file")),
                "has_html": bool(m.get("html_files")),
                "pending_actions": pending_acts,
                "total_actions": len(acts),
                "attachments_count": len(m.get("attachments") or []),
                "active_job": _public_job_view(m["id"]),
            }
        )
    items.sort(key=lambda x: (x.get("meeting_date") or "", x.get("created_at") or ""), reverse=True)
    cat_items = load_category_items()
    return {"meetings": items, "categories": [c["name"] for c in cat_items], "category_items": cat_items}


@app.get("/api/todos")
def api_list_all_todos():
    """Aggregate action items across all meetings for the global Todo Center."""
    todos: List[Dict[str, Any]] = []
    if MEETINGS_DIR.exists():
        for p in MEETINGS_DIR.iterdir():
            meta_path = p / "meeting.json"
            if not meta_path.exists():
                continue
            try:
                m = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            acts = m.get("action_items") or []
            if not isinstance(acts, list) or not acts:
                continue
            mid = m.get("id") or p.name
            m_date = (m.get("meeting_date") or (m.get("created_at") or "")[:10]).strip()
            for idx, item in enumerate(acts):
                if not isinstance(item, dict):
                    continue
                todos.append({
                    "meeting_id": mid,
                    "meeting_title": m.get("title", "未命名会议"),
                    "meeting_category": m.get("category", "未分类"),
                    "meeting_date": m_date,
                    "index": idx,
                    "task": item.get("task", ""),
                    "owner": item.get("owner", ""),
                    "deadline": item.get("deadline", ""),
                    "priority": item.get("priority", "中"),
                    "done": bool(item.get("done", False)),
                })
    todos.sort(key=lambda x: (1 if x["done"] else 0, x["meeting_date"]), reverse=False)
    # Sort undone first, then newest meeting_date first
    todos.sort(key=lambda x: (x["done"], -(int(x["meeting_date"].replace("-", "") or 0) if x["meeting_date"].replace("-", "").isdigit() else 0)))
    pending_count = sum(1 for t in todos if not t["done"])
    return {"todos": todos, "pending_count": pending_count, "total_count": len(todos)}


@app.post("/api/meetings/upload")
async def api_upload_meeting(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(""),
    category: str = Form("未分类"),
    tags: str = Form(""),
    meeting_date: str = Form(""),
    enable_diarization: bool = Form(True),
    whisper_model: str = Form(""),
    auto_analyze: bool = Form(True),
    initial_segments: str = Form("[]"),
    initial_notes: str = Form(""),
):
    cfg = load_config()
    chosen_model = whisper_model.strip() or cfg.get("whisper_model", "large-v3-turbo")
    m_id = f"m-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    m_dir = meeting_dir(m_id)
    m_dir.mkdir(parents=True, exist_ok=True)

    orig_name = file.filename or "recording.m4a"
    ext = Path(orig_name).suffix.lower() or ".m4a"
    audio_filename = f"audio{ext}"
    audio_path = m_dir / audio_filename

    with audio_path.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)

    clean_title = title.strip() or Path(orig_name).stem
    tag_list = [t.strip() for t in re.split(r"[,，\s]+", tags) if t.strip()]

    draft_segments: List[Dict[str, Any]] = []
    try:
        parsed_segs = json.loads(initial_segments) if initial_segments else []
        if isinstance(parsed_segs, list):
            for idx, item in enumerate(parsed_segs):
                txt = str(item.get("text", "")).strip()
                if not txt:
                    continue
                draft_segments.append(
                    {
                        "id": f"draft-{idx + 1}",
                        "start": float(item.get("start", 0) or 0),
                        "end": float(item.get("end", 0) or 0),
                        "speaker": "说话人1",
                        "text": txt,
                    }
                )
    except Exception:
        draft_segments = []

    draft_abstract = (
        " ".join(s["text"] for s in draft_segments[:3])[:140]
        if draft_segments
        else "正在本地转写与分析中，请稍候..."
    )

    clean_mdate = meeting_date.strip()[:10] if re.match(r"^\d{4}-\d{2}-\d{2}$", (meeting_date or "").strip()) else datetime.now().strftime("%Y-%m-%d")
    data = {
        "id": m_id,
        "title": clean_title,
        "title_is_filename": not bool(title.strip()),
        "category": category or "未分类",
        "tags": tag_list,
        "starred": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "meeting_date": clean_mdate,
        "duration": 0,
        "audio_file": audio_filename,
        "status": "processing",
        "abstract": draft_abstract,
        "speaker_names": {"说话人1": "说话人1"} if draft_segments else {},
        "chapters": [],
        "segments": draft_segments,
        "active_template": "efficient",
        "summaries": {},
        "action_items": [],
        "mindmap": {"title": clean_title, "children": []},
        "notes": (initial_notes or "").strip(),
    }
    save_meeting(m_id, data)
    _start_meeting_job(m_id, "post_record", "文件已上传，准备开始转写与分析...", progress=5)
    _bg_executor.submit(process_meeting_job, m_id, audio_path, enable_diarization, chosen_model, auto_analyze)
    return {"id": m_id, "status": "processing"}


def _sanitize_rel_path(rel_path: str) -> Path:
    norm = rel_path.replace("\\", "/").lstrip("/")
    parts = [p for p in norm.split("/") if p and p not in (".", "..")]
    if not parts:
        raise HTTPException(status_code=400, detail="无效的文件路径")
    return Path(*parts)


def _strip_html_to_text(raw_html: str) -> tuple[str, str]:
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, flags=re.I | re.S)
    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", raw_html, flags=re.I | re.S)
    raw_title = (title_m.group(1) if title_m else (h1_m.group(1) if h1_m else "")).strip()
    clean_title = html_lib.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()

    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.I | re.S)
    body = re.sub(r"<(br|p|div|li|tr|h[1-6])[^>]*>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    body = html_lib.unescape(body)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in body.splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    return clean_title, text


def _extract_docx_to_markdown(
    raw_bytes: bytes,
    media_dir: Optional[Path] = None,
    media_url_prefix: str = "",
) -> str:
    """Extract .docx in exact reading order (paragraphs + inline images + Markdown tables)."""
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    doc = Document(io.BytesIO(raw_bytes))
    rels = doc.part.rels
    saved_rels: Dict[str, str] = {}
    img_counter = 0

    def _save_rel_image(rid: str) -> str:
        nonlocal img_counter
        if not media_dir or not media_url_prefix or not rid or rid not in rels:
            return ""
        if rid in saved_rels:
            return saved_rels[rid]
        try:
            rel = rels[rid]
            part = getattr(rel, "target_part", None)
            if part is None:
                return ""
            blob = getattr(part, "blob", None)
            if not blob:
                return ""
            ext = Path(str(getattr(part, "partname", "") or "")).suffix.lower() or ".png"
            if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"):
                ext = ".png"
            media_dir.mkdir(parents=True, exist_ok=True)
            img_counter += 1
            img_name = f"img_{img_counter:03d}{ext}"
            (media_dir / img_name).write_bytes(blob)
            url = f"{media_url_prefix}/{img_name}"
            saved_rels[rid] = url
            return url
        except Exception:
            return ""

    def _extract_elem_images(el) -> List[str]:
        urls: List[str] = []
        seen_rids = set()
        for node in el.iter():
            tag = str(getattr(node, "tag", ""))
            if tag.endswith("}blip") or tag.endswith("}imagedata"):
                for ak, av in node.attrib.items():
                    if (ak.endswith("}embed") or ak.endswith("}id")) and av and av not in seen_rids:
                        seen_rids.add(av)
                        u = _save_rel_image(av)
                        if u:
                            urls.append(u)
        return urls

    out: List[str] = []
    for child in doc.element.body.iterchildren():
        tag = str(child.tag)
        if tag.endswith("}p"):
            p = Paragraph(child, doc)
            t = p.text.strip()
            imgs = _extract_elem_images(child)
            if t:
                st = (p.style.name or "").lower() if p.style else ""
                if "heading 1" in st or "标题 1" in st:
                    out.append(f"# {t}")
                elif "heading 2" in st or "标题 2" in st:
                    out.append(f"## {t}")
                elif "heading 3" in st or "标题 3" in st:
                    out.append(f"### {t}")
                else:
                    out.append(t)
            for u in imgs:
                out.append(f"![文档截图]({u})")
        elif tag.endswith("}tbl"):
            tbl = Table(child, doc)
            rows_data: List[List[str]] = []
            tbl_imgs: List[str] = _extract_elem_images(child)
            for r in tbl.rows:
                cells = [c.text.strip().replace("|", "｜").replace("\n", " ") for c in r.cells]
                if any(cells):
                    rows_data.append(cells)
            if rows_data:
                col_n = min(max(len(r) for r in rows_data), 20)
                norm = [(r + [""] * col_n)[:col_n] for r in rows_data]
                md_tbl = [
                    "| " + " | ".join(norm[0]) + " |",
                    "| " + " | ".join(["---"] * col_n) + " |",
                ]
                for r in norm[1:]:
                    md_tbl.append("| " + " | ".join(r) + " |")
                out.append("\n".join(md_tbl))
            for u in tbl_imgs:
                out.append(f"![表格截图]({u})")
    return "\n\n".join(out)


def _pick_entry_html(html_rel_paths: List[str], preferred: str = "") -> str:
    if preferred and preferred in html_rel_paths:
        return preferred

    def score(p: str) -> tuple:
        low = p.lower()
        name = Path(p).name.lower()
        depth = len(Path(p).parts)
        is_index = 0 if name in ("index.html", "index.htm") else 1
        is_overview = 0 if any(k in p for k in ("总览", "目录", "汇总", "overview", "summary")) else 1
        return (is_index, is_overview, depth, low)

    return sorted(html_rel_paths, key=score)[0]


@app.post("/api/meetings/import-existing")
async def api_import_existing(
    files: List[UploadFile] = File(...),
    relative_paths: str = Form("[]"),
    audio_file: Optional[UploadFile] = File(None),
    title: str = Form(""),
    category: str = Form("未分类"),
    tags: str = Form(""),
    meeting_date: str = Form(""),
    entry_html: str = Form(""),
):
    if not files:
        raise HTTPException(status_code=400, detail="请至少选择一个文件")
    try:
        rel_list = json.loads(relative_paths) if relative_paths else []
    except Exception:
        rel_list = []

    m_id = f"imp-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    m_dir = meeting_dir(m_id)
    m_dir.mkdir(parents=True, exist_ok=True)
    tag_list = [t.strip() for t in re.split(r"[,，\s]+", tags) if t.strip()]

    # Optional paired original audio
    saved_audio_name = ""
    duration = 0.0
    if audio_file and audio_file.filename:
        a_ext = Path(audio_file.filename).suffix.lower() or ".m4a"
        saved_audio_name = f"audio{a_ext}"
        a_path = m_dir / saved_audio_name
        with a_path.open("wb") as out:
            while True:
                chunk = await audio_file.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
        duration = get_audio_duration(a_path)

    exts = [Path(f.filename or "").suffix.lower() for f in files]
    is_html_import = any(e in (".html", ".htm", ".zip") for e in exts) or len(files) > 1

    if is_html_import:
        bundle_dir = m_dir / "html_bundle"
        bundle_dir.mkdir(parents=True, exist_ok=True)

        raw_rels = []
        for idx, f in enumerate(files):
            rp = rel_list[idx] if idx < len(rel_list) and rel_list[idx] else (f.filename or f"file_{idx}.html")
            raw_rels.append(rp.replace("\\", "/").lstrip("/"))
        first_parts = {r.split("/")[0] for r in raw_rels if "/" in r}
        strip_prefix = (list(first_parts)[0] + "/") if len(first_parts) == 1 and all("/" in r for r in raw_rels) else ""

        for idx, f in enumerate(files):
            raw_bytes = await f.read()
            fname = f.filename or f"file_{idx}"
            if Path(fname).suffix.lower() == ".zip":
                with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                    for info in zf.infolist():
                        if info.is_dir() or "__MACOSX" in info.filename:
                            continue
                        safe_p = _sanitize_rel_path(info.filename)
                        dest = bundle_dir / safe_p
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(zf.read(info))
            else:
                rp = raw_rels[idx]
                if strip_prefix and rp.startswith(strip_prefix):
                    rp = rp[len(strip_prefix):]
                safe_p = _sanitize_rel_path(rp)
                dest = bundle_dir / safe_p
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw_bytes)

        html_files = sorted(
            str(p.relative_to(bundle_dir)).replace("\\", "/")
            for p in bundle_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in (".html", ".htm")
        )
        if not html_files:
            shutil.rmtree(m_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail="未在导入的文件中找到 .html 页面")

        chosen_entry = _pick_entry_html(html_files, preferred=entry_html.strip())
        entry_raw = (bundle_dir / chosen_entry).read_text(encoding="utf-8", errors="ignore")
        parsed_title, entry_text = _strip_html_to_text(entry_raw)

        all_texts = [entry_text]
        for hf in html_files:
            if hf == chosen_entry:
                continue
            try:
                _, sub_t = _strip_html_to_text((bundle_dir / hf).read_text(encoding="utf-8", errors="ignore"))
                all_texts.append(f"[{Path(hf).stem}]\n{sub_t}")
            except Exception:
                pass
        full_search_text = "\n\n".join(all_texts)[:200000]
        final_title = title.strip() or parsed_title or Path(chosen_entry).stem
        abstract = re.sub(r"\s+", " ", entry_text)[:140] or f"已导入 {len(html_files)} 个 HTML 会议页面"

        data = {
            "id": m_id,
            "title": final_title,
            "title_is_filename": False,
            "source_type": "html",
            "html_entry": chosen_entry,
            "html_files": html_files,
            "category": category or "未分类",
            "tags": tag_list,
            "starred": False,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "meeting_date": meeting_date.strip()[:10] if re.match(r"^\d{4}-\d{2}-\d{2}$", (meeting_date or "").strip()) else datetime.now().strftime("%Y-%m-%d"),
            "duration": duration,
            "audio_file": saved_audio_name,
            "status": "completed",
            "abstract": abstract,
            "search_text": full_search_text,
            "speaker_names": {},
            "chapters": [],
            "segments": [],
            "active_template": "efficient",
            "summaries": {"efficient": entry_text[:12000]},
            "action_items": [],
            "mindmap": {"title": final_title, "children": [{"title": Path(hf).stem} for hf in html_files[:12]]},
            "notes": "",
        }
        save_meeting(m_id, data)
        return {"id": m_id, "source_type": "html", "html_count": len(html_files), "entry": chosen_entry}

    # Document import (.docx / .pdf / .md / .txt / other reference files)
    f0 = files[0]
    raw_bytes = await f0.read()
    fname = f0.filename or "document.txt"
    ext = Path(fname).suffix.lower()
    safe_doc_name = re.sub(r'[\\/:*?"<>|]+', "_", Path(fname).name).strip() or f"document{ext or '.txt'}"
    src_doc_dir = m_dir / "source_doc"
    src_doc_dir.mkdir(parents=True, exist_ok=True)
    saved_doc_path = src_doc_dir / safe_doc_name
    saved_doc_path.write_bytes(raw_bytes)
    doc_media_dir = src_doc_dir / "media"
    content_md = _extract_document_to_markdown(
        raw_bytes,
        ext,
        media_dir=doc_media_dir,
        media_url_prefix=f"/api/meetings/{m_id}/doc-media",
        saved_path=saved_doc_path,
    )

    final_title = title.strip() or Path(fname).stem
    plain = re.sub(r"[#*`>]+", "", content_md)
    abstract = re.sub(r"\s+", " ", plain).strip()[:140] or f"已导入文件：{safe_doc_name}"

    data = {
        "id": m_id,
        "title": final_title,
        "title_is_filename": False,
        "source_type": "document",
        "doc_file": safe_doc_name,
        "doc_ext": ext,
        "category": category or "未分类",
        "tags": tag_list,
        "starred": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "meeting_date": meeting_date.strip()[:10] if re.match(r"^\d{4}-\d{2}-\d{2}$", (meeting_date or "").strip()) else datetime.now().strftime("%Y-%m-%d"),
        "duration": duration,
        "audio_file": saved_audio_name,
        "status": "completed",
        "abstract": abstract,
        "search_text": content_md[:200000],
        "speaker_names": {},
        "chapters": [],
        "segments": [],
        "active_template": "efficient",
        "summaries": {"efficient": content_md},
        "action_items": [],
        "mindmap": {"title": final_title, "children": []},
        "notes": "",
    }
    save_meeting(m_id, data)
    return {"id": m_id, "source_type": "document", "doc_file": safe_doc_name}



def _extract_xlsx_to_markdown(raw_bytes: bytes, max_rows_per_sheet: int = 120) -> str:
    """Zero-dependency .xlsx extractor using zipfile + XML into clean Markdown tables."""
    import io, zipfile
    import xml.etree.ElementTree as ET
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except Exception:
        return ""
    ns = {"m": "http" + "://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    shared: List[str] = []
    if "xl/sharedStrings.xml" in zf.namelist():
        try:
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss.findall(".//m:si", ns):
                txt = "".join(t.text or "" for t in si.findall(".//m:t", ns))
                shared.append(txt.strip())
        except Exception:
            pass
    sheet_names: List[str] = []
    if "xl/workbook.xml" in zf.namelist():
        try:
            wb = ET.fromstring(zf.read("xl/workbook.xml"))
            for sh in wb.findall(".//m:sheet", ns):
                sheet_names.append(sh.attrib.get("name") or f"Sheet{len(sheet_names)+1}")
        except Exception:
            pass
    sheet_files = sorted(
        [n for n in zf.namelist() if re.match(r"^xl/worksheets/sheet\d+\.xml$", n)],
        key=lambda s: int(re.search(r"(\d+)", s).group(1)),
    )
    parts: List[str] = []
    for idx, sf in enumerate(sheet_files[:12]):
        sname = sheet_names[idx] if idx < len(sheet_names) else f"工作表 {idx + 1}"
        try:
            sroot = ET.fromstring(zf.read(sf))
        except Exception:
            continue
        rows_out: List[List[str]] = []
        for row in sroot.findall(".//m:sheetData/m:row", ns):
            vals: List[str] = []
            for c in row.findall("m:c", ns):
                ctype = c.attrib.get("t", "")
                v_el = c.find("m:v", ns)
                is_el = c.find("m:is", ns)
                val = ""
                if ctype == "s" and v_el is not None and v_el.text is not None:
                    try:
                        val = shared[int(v_el.text)]
                    except Exception:
                        val = v_el.text
                elif ctype == "inlineStr" and is_el is not None:
                    val = "".join(t.text or "" for t in is_el.findall(".//m:t", ns))
                elif v_el is not None and v_el.text is not None:
                    val = v_el.text
                vals.append(val.replace("|", "｜").replace("\n", " ").strip())
            if any(vals):
                rows_out.append(vals)
            if len(rows_out) >= max_rows_per_sheet:
                break
        if not rows_out:
            continue
        col_n = max(len(r) for r in rows_out)
        col_n = min(col_n, 20)
        norm_rows = [(r + [""] * col_n)[:col_n] for r in rows_out]
        header = norm_rows[0]
        md_lines = [
            f"### {sname}",
            "",
            "| " + " | ".join(header) + " |",
            "| " + " | ".join(["---"] * col_n) + " |",
        ]
        for r in norm_rows[1:]:
            md_lines.append("| " + " | ".join(r) + " |")
        parts.append("\n".join(md_lines))
    return "\n\n".join(parts)


def _extract_pptx_to_markdown(raw_bytes: bytes) -> str:
    """Zero-dependency .pptx slide text extractor using zipfile + XML."""
    import io, zipfile
    import xml.etree.ElementTree as ET
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except Exception:
        return ""
    slides = sorted(
        [n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)],
        key=lambda s: int(re.search(r"(\d+)", s).group(1)),
    )
    parts: List[str] = []
    for idx, sf in enumerate(slides[:80], 1):
        try:
            sroot = ET.fromstring(zf.read(sf))
        except Exception:
            continue
        lines: List[str] = []
        for p_el in sroot.iter():
            if p_el.tag.endswith("}p"):
                txt = "".join(t.text or "" for t in p_el.iter() if t.tag.endswith("}t")).strip()
                if txt:
                    lines.append(txt)
        if lines:
            parts.append(f"### 第 {idx} 页\n\n" + "\n".join(f"- {ln}" for ln in lines))
    return "\n\n".join(parts)


def _extract_pdf_text_macos(pdf_path: Optional[Path]) -> str:
    if not pdf_path or not pdf_path.is_file():
        return ""
    swift_code = (
        "import Foundation; import PDFKit; "
        "let u = URL(fileURLWithPath: CommandLine.arguments[1]); "
        "if let d = PDFDocument(url: u) { "
        "  for i in 0..<min(d.pageCount, 120) { "
        "    if let s = d.page(at: i)?.string, !s.isEmpty { print(s) } "
        "  } "
        "}"
    )
    try:
        res = subprocess.run(
            ["/usr/bin/swift", "-e", swift_code, str(pdf_path)],
            capture_output=True, text=True, timeout=15,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def _extract_document_to_markdown(
    raw_bytes: bytes,
    ext: str,
    media_dir: Optional[Path] = None,
    media_url_prefix: str = "",
    saved_path: Optional[Path] = None,
) -> str:
    ext = (ext or "").lower()
    if ext == ".docx":
        return _extract_docx_to_markdown(raw_bytes, media_dir=media_dir, media_url_prefix=media_url_prefix)
    if ext == ".xlsx":
        return _extract_xlsx_to_markdown(raw_bytes)
    if ext == ".pptx":
        return _extract_pptx_to_markdown(raw_bytes)
    if ext == ".csv":
        import csv, io
        text = raw_bytes.decode("utf-8-sig", errors="ignore")
        rows = list(csv.reader(io.StringIO(text)))[:150]
        if not rows:
            return text
        col_n = min(max(len(r) for r in rows), 20)
        norm = [([c.replace("|", "｜").strip() for c in r] + [""] * col_n)[:col_n] for r in rows if any(r)]
        if not norm:
            return text
        lines = ["| " + " | ".join(norm[0]) + " |", "| " + " | ".join(["---"] * col_n) + " |"]
        for r in norm[1:]:
            lines.append("| " + " | ".join(r) + " |")
        return "\n".join(lines)
    if ext == ".pdf":
        try:
            import io
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [pg.extract_text() or "" for pg in reader.pages[:120]]
            txt = "\n\n".join(p.strip() for p in pages if p.strip())
            if txt:
                return txt
        except Exception:
            pass
        return _extract_pdf_text_macos(saved_path)
    if ext in (".md", ".txt", ".json", ".log"):
        return raw_bytes.decode("utf-8", errors="ignore")
    return ""


@app.get("/api/meetings/{meeting_id}/doc-file")
def api_serve_meeting_doc_file(meeting_id: str, download: int = 0):
    m = load_meeting(meeting_id)
    doc_name = str(m.get("doc_file") or "").strip()
    if not doc_name:
        raise HTTPException(status_code=404, detail="该记录未保留原始文件")
    target = (meeting_dir(meeting_id) / "source_doc" / Path(doc_name).name).resolve()
    base = (meeting_dir(meeting_id) / "source_doc").resolve()
    if not str(target).startswith(str(base)) or not target.is_file():
        raise HTTPException(status_code=404, detail="原始文件不存在")
    media_type, _ = mimetypes.guess_type(str(target))
    if download:
        return FileResponse(str(target), media_type=media_type or "application/octet-stream", filename=target.name)
    return FileResponse(str(target), media_type=media_type or "application/octet-stream")


@app.get("/api/meetings/{meeting_id}/doc-media/{filename}")
def api_serve_meeting_doc_media(meeting_id: str, filename: str):
    base = (meeting_dir(meeting_id) / "source_doc" / "media").resolve()
    target = (base / Path(filename).name).resolve()
    if not str(target).startswith(str(base)) or not target.is_file():
        raise HTTPException(status_code=404, detail="图片不存在")
    media_type, _ = mimetypes.guess_type(str(target))
    return FileResponse(str(target), media_type=media_type or "image/png")


@app.post("/api/meetings/{meeting_id}/open-doc-file")
def api_open_meeting_doc_file(meeting_id: str, reveal: int = 0):
    m = load_meeting(meeting_id)
    doc_name = str(m.get("doc_file") or "").strip()
    if not doc_name:
        raise HTTPException(status_code=404, detail="该记录未保留原始文件")
    target = (meeting_dir(meeting_id) / "source_doc" / Path(doc_name).name).resolve()
    base = (meeting_dir(meeting_id) / "source_doc").resolve()
    if not str(target).startswith(str(base)) or not target.is_file():
        raise HTTPException(status_code=404, detail="原始文件不存在")
    try:
        cmd = ["open", "-R", str(target)] if reveal else ["open", str(target)]
        subprocess.Popen(cmd)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"本机打开失败：{e}")


@app.post("/api/meetings/{meeting_id}/replace-doc")
async def api_replace_meeting_doc(meeting_id: str, file: UploadFile = File(...)):
    """Replace the underlying document file in place while preserving notes, tags, starred, category and chat_history."""
    m = load_meeting(meeting_id)
    raw_bytes = await file.read()
    fname = file.filename or "document.txt"
    ext = Path(fname).suffix.lower()
    safe_doc_name = re.sub(r'[\\/:*?"<>|]+', "_", Path(fname).name).strip() or f"document{ext or '.txt'}"
    src_doc_dir = meeting_dir(meeting_id) / "source_doc"
    src_doc_dir.mkdir(parents=True, exist_ok=True)
    # Clean old source_doc files before writing updated version
    for old_f in src_doc_dir.iterdir():
        if old_f.is_file():
            try:
                old_f.unlink()
            except Exception:
                pass
    saved_doc_path = src_doc_dir / safe_doc_name
    saved_doc_path.write_bytes(raw_bytes)
    doc_media_dir = src_doc_dir / "media"
    if doc_media_dir.exists():
        shutil.rmtree(doc_media_dir, ignore_errors=True)
    content_md = _extract_document_to_markdown(
        raw_bytes,
        ext,
        media_dir=doc_media_dir,
        media_url_prefix=f"/api/meetings/{meeting_id}/doc-media",
        saved_path=saved_doc_path,
    )
    plain = re.sub(r"[#*`>]+", "", content_md)
    m["doc_file"] = safe_doc_name
    m["doc_ext"] = ext
    m["source_type"] = "document"
    m["abstract"] = re.sub(r"\s+", " ", plain).strip()[:140] or f"已更新文件：{safe_doc_name}"
    m["search_text"] = content_md[:200000]
    m.setdefault("summaries", {})["efficient"] = content_md
    m["active_template"] = "efficient"
    m["created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    save_meeting(meeting_id, m)
    return m


@app.get("/api/meetings/{meeting_id}/html/{subpath:path}")
def api_serve_meeting_html(meeting_id: str, subpath: str):
    bundle_dir = (meeting_dir(meeting_id) / "html_bundle").resolve()
    safe_rel = _sanitize_rel_path(subpath)
    target = (bundle_dir / safe_rel).resolve()
    if not str(target).startswith(str(bundle_dir)) or not target.is_file():
        raise HTTPException(status_code=404, detail="未找到对应的 HTML 资源")
    return FileResponse(target)


@app.get("/api/meetings/{meeting_id}")
def api_get_meeting(meeting_id: str):
    m = load_meeting(meeting_id)
    job = _job_status.get(meeting_id)
    if job:
        m["progress"] = job.get("progress", 100)
        m["stage"] = job.get("stage", "")
    m["active_job"] = _public_job_view(meeting_id)
    return m


@app.get("/api/meetings/{meeting_id}/status")
def api_meeting_status(meeting_id: str):
    active = _public_job_view(meeting_id)
    job = _job_status.get(meeting_id)
    if active:
        return {
            "status": "processing" if active["status"] == "running" else active["status"],
            "progress": active["progress"],
            "stage": active["stage"],
            "active_job": active,
        }
    if job:
        return {**job, "active_job": None}
    m = load_meeting(meeting_id)
    return {"status": m.get("status", "completed"), "progress": 100, "stage": "", "active_job": None}


@app.get("/api/meetings/{meeting_id}/jobs")
def api_meeting_jobs(meeting_id: str):
    active = _public_job_view(meeting_id)
    return {"ok": True, "meeting_id": meeting_id, "active_job": active}


@app.post("/api/meetings/{meeting_id}/jobs/cancel")
def api_cancel_meeting_job(meeting_id: str):
    stopped = _cancel_meeting_job(meeting_id)
    return {"ok": True, "meeting_id": meeting_id, "stopped": stopped}


@app.get("/api/meetings/{meeting_id}/audio")
def api_get_audio(meeting_id: str):
    m = load_meeting(meeting_id)
    audio_file = m.get("audio_file")
    if not audio_file:
        raise HTTPException(status_code=404, detail="该会议无音频文件")
    path = meeting_dir(meeting_id) / audio_file
    if not path.exists():
        raise HTTPException(status_code=404, detail="音频文件不存在")
    return FileResponse(path)


class MeetingUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    meeting_date: Optional[str] = None
    starred: Optional[bool] = None
    notes: Optional[str] = None
    speaker_names: Optional[Dict[str, str]] = None
    active_template: Optional[str] = None
    action_items: Optional[List[Dict[str, Any]]] = None
    chat_history: Optional[List[Dict[str, str]]] = None
    preferred_html_archetype: Optional[str] = None


@app.patch("/api/meetings/{meeting_id}")
def api_update_meeting(meeting_id: str, body: MeetingUpdate):
    m = load_meeting(meeting_id)
    if body.title is not None:
        m["title"] = body.title.strip() or m["title"]
        m["title_is_filename"] = False
    if body.category is not None:
        m["category"] = body.category
    if body.tags is not None:
        m["tags"] = body.tags
    if body.meeting_date is not None:
        md = body.meeting_date.strip()[:10]
        if re.match(r"^\d{4}-\d{2}-\d{2}$", md):
            m["meeting_date"] = md
    if body.starred is not None:
        m["starred"] = body.starred
    if body.notes is not None:
        m["notes"] = body.notes
    if body.speaker_names is not None:
        m["speaker_names"] = body.speaker_names
    if body.active_template is not None:
        m["active_template"] = body.active_template
    if body.action_items is not None:
        m["action_items"] = body.action_items
    if body.chat_history is not None:
        m["chat_history"] = body.chat_history
    if body.preferred_html_archetype is not None:
        pref_arch = body.preferred_html_archetype.strip().lower()
        if pref_arch in ("", "auto"):
            m["preferred_html_archetype"] = ""
        elif pref_arch in ARCHETYPE_BY_KEY:
            m["preferred_html_archetype"] = pref_arch[-40:]
    save_meeting(meeting_id, m)
    return m


class SegmentSpeakerUpdate(BaseModel):
    segment_id: str
    speaker: str


@app.patch("/api/meetings/{meeting_id}/segment-speaker")
def api_update_segment_speaker(meeting_id: str, body: SegmentSpeakerUpdate):
    m = load_meeting(meeting_id)
    found = False
    for seg in m.get("segments", []):
        if seg.get("id") == body.segment_id:
            seg["speaker"] = body.speaker
            found = True
            break
    if not found:
        raise HTTPException(status_code=404, detail="未找到对应的逐字稿段落")
    if body.speaker not in m.get("speaker_names", {}):
        m.setdefault("speaker_names", {})[body.speaker] = body.speaker
    save_meeting(meeting_id, m)
    return m


class SegmentTextUpdate(BaseModel):
    segment_id: str
    text: str


@app.patch("/api/meetings/{meeting_id}/segment-text")
def api_update_segment_text(meeting_id: str, body: SegmentTextUpdate):
    m = load_meeting(meeting_id)
    found = False
    for seg in m.get("segments", []):
        if seg.get("id") == body.segment_id:
            seg["text"] = body.text.strip()
            found = True
            break
    if not found:
        raise HTTPException(status_code=404, detail="未找到对应的逐字稿段落")
    save_meeting(meeting_id, m)
    return m


@app.delete("/api/meetings/{meeting_id}")
def api_delete_meeting(meeting_id: str):
    m_dir = meeting_dir(meeting_id)
    if m_dir.exists():
        shutil.rmtree(m_dir)
    _job_status.pop(meeting_id, None)
    return {"ok": True}


def _md_inline_to_html(text: str) -> str:
    esc = html_lib.escape(text)
    esc = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


def _md_to_basic_html(md: str) -> str:
    if not md:
        return "<p style='color:#6b7280;'>暂无纪要内容</p>"
    out: List[str] = []
    in_ul = False
    lines = md.splitlines()
    i = 0
    sep_re = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$")

    def close_ul():
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    while i < len(lines):
        s = lines[i].strip()
        if not s:
            close_ul()
            i += 1
            continue

        # Markdown table detection
        if "|" in s and i + 1 < len(lines) and sep_re.match(lines[i + 1].strip()):
            close_ul()
            def split_row(row_str: str) -> List[str]:
                row_str = row_str.strip().strip("|")
                return [c.strip() for c in row_str.split("|")]
            headers = split_row(s)
            i += 2
            body_rows = []
            while i < len(lines) and "|" in lines[i].strip() and lines[i].strip():
                body_rows.append(split_row(lines[i]))
                i += 1
            th_html = "".join(f"<th>{_md_inline_to_html(h)}</th>" for h in headers)
            tb_html = ""
            for r in body_rows:
                cells = [r[idx] if idx < len(r) else "" for idx in range(len(headers))]
                tb_html += "<tr>" + "".join(f"<td>{_md_inline_to_html(c)}</td>" for c in cells) + "</tr>"
            out.append(f"<table><thead><tr>{th_html}</tr></thead><tbody>{tb_html}</tbody></table>")
            continue

        if s.startswith("### "):
            close_ul()
            out.append(f"<h3>{_md_inline_to_html(s[4:])}</h3>")
        elif s.startswith("## "):
            close_ul()
            out.append(f"<h2>{_md_inline_to_html(s[3:])}</h2>")
        elif s.startswith("# "):
            close_ul()
            out.append(f"<h1>{_md_inline_to_html(s[2:])}</h1>")
        elif s.startswith(("- ", "* ")):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_md_inline_to_html(s[2:])}</li>")
        elif s.startswith("> "):
            close_ul()
            out.append(f"<blockquote>{_md_inline_to_html(s[2:])}</blockquote>")
        else:
            close_ul()
            out.append(f"<p>{_md_inline_to_html(s)}</p>")
        i += 1
    close_ul()
    return "\n".join(out)


class GenerateHtmlRequest(BaseModel):
    template_key: Optional[str] = None
    use_ai: bool = True
    custom_prompt: Optional[str] = None
    archetype: Optional[str] = None
    ai_freeform: bool = False
    background: bool = False


def _extract_html_document(raw: str, transcript_source: str = "cloud_asr") -> str:
    """Extract a clean standalone HTML document and enforce v2.0 G1 (zero external links, no embedded mindmap) & C6."""
    text = (raw or "").strip()
    fence = re.search(r"```(?:html)?\s*(<!doctype\s+html[\s\S]*?</html>|<html[\s\S]*?</html>)\s*```", text, re.IGNORECASE)
    if fence:
        html_doc = fence.group(1).strip()
    else:
        m = re.search(r"(<!doctype\s+html[\s\S]*?</html>|<html[\s\S]*?</html>)", text, re.IGNORECASE)
        if not m:
            raise ValueError("模型未返回完整的 HTML 文档")
        html_doc = m.group(1).strip()
    proto_pat = "https?" + "://"
    # G1: strip external script/link tags and strip protocol prefixes from any remaining URLs
    html_doc = re.sub(r'<script\b[^>]*\bsrc=["\']' + proto_pat + r'[^"\']+["\'][^>]*>\s*</script>', "", html_doc, flags=re.IGNORECASE)
    html_doc = re.sub(r'<link\b[^>]*\bhref=["\']' + proto_pat + r'[^"\']+["\'][^>]*/?>', "", html_doc, flags=re.IGNORECASE)
    html_doc = re.sub(proto_pat, "", html_doc, flags=re.IGNORECASE)
    if re.search(r"全景思维导图|mindmap-canvas|jsmind|markmap", html_doc, re.IGNORECASE):
        raise ValueError("生成的 HTML 违反 v2.0 G1 门禁（包含内嵌思维导图组件），已拦截")
    vis_txt = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html_doc, flags=re.I | re.S)
    vis_txt = re.sub(r"<[^>]+>", " ", vis_txt)
    vis_txt = re.sub(r"\s+", "", html_lib.unescape(vis_txt))
    if len(vis_txt) < 80:
        raise ValueError("模型返回的 HTML 报告正文为空或过短，已自动拦截")
    if transcript_source == "plain_text":
        html_doc = _strip_timestamps_for_plain_text(html_doc)
    policy = _anchor_policy(transcript_source)
    footer_txt = policy["footer"]
    if footer_txt not in html_doc:
        footer_block = f'<footer style="max-width:960px;margin:20px auto 0;padding:12px 16px;text-align:center;font-size:12px;color:#71717a;">{html_lib.escape(footer_txt)}</footer>'
        html_doc = re.sub(r"</body>", footer_block + "\n</body>", html_doc, count=1, flags=re.IGNORECASE)
    return html_doc


def _build_static_fallback_html(m: Dict[str, Any], tpl_key: str) -> str:
    title = html_lib.escape(m.get("title", "会议纪要"))
    cat = html_lib.escape(m.get("category", "未分类"))
    created = html_lib.escape(m.get("created_at", ""))
    dur = format_ts(m.get("duration", 0))
    summary_md = (m.get("summaries") or {}).get(tpl_key) or next(iter((m.get("summaries") or {}).values()), "")
    summary_html = _md_to_basic_html(summary_md)

    actions_html = ""
    if m.get("action_items"):
        rows = "".join(
            f"<tr><td>{'✅ 已完成' if it.get('done') else '⬜ 待办'}</td><td>{html_lib.escape(str(it.get('task','')))}</td><td>{html_lib.escape(str(it.get('owner','待定')))}</td>"
            f"<td>{html_lib.escape(str(it.get('deadline','待定')))}</td><td>{html_lib.escape(str(it.get('priority','中')))}</td></tr>"
            for it in m["action_items"]
        )
        actions_html = (
            "<section class='card'><h2>待办与行动清单</h2>"
            "<table><thead><tr><th>状态</th><th>行动事项</th><th>负责人</th><th>截止时间</th><th>优先级</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></section>"
        )

    notes_html = ""
    if (m.get("notes") or "").strip():
        notes_html = (
            "<section class='card notes'><h2>随手笔记</h2>"
            f"<pre>{html_lib.escape(m['notes'])}</pre></section>"
        )

    transcript_html = ""
    if m.get("segments"):
        spk_map = m.get("speaker_names") or {}
        seg_rows = "".join(
            f"<div class='seg'><div class='seg-meta'><strong>{html_lib.escape(spk_map.get(s.get('speaker','说话人1'), s.get('speaker','说话人1')))}</strong>"
            f"<span>{format_ts(s.get('start', 0))}</span></div><p>{html_lib.escape(s.get('text',''))}</p></div>"
            for s in m["segments"]
        )
        transcript_html = f"<section class='card'><h2>完整逐字稿</h2>{seg_rows}</section>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title}</title>
<style>
body{{margin:0;padding:28px 24px 56px;background:#f5f6f8;color:#18181b;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;line-height:1.75;}}
.wrap{{max-width:900px;margin:0 auto;}}
.hero{{background:#fff;border-radius:16px;padding:26px 30px;border:1px solid #e5e7eb;margin-bottom:18px;}}
.hero h1{{margin:0 0 10px;font-size:24px;}}
.meta{{display:flex;gap:14px;flex-wrap:wrap;font-size:13px;color:#52525b;}}
.badge{{background:#eff6ff;color:#1d4ed8;padding:2px 9px;border-radius:99px;font-weight:600;}}
.card{{background:#fff;border-radius:16px;padding:22px 28px;border:1px solid #e5e7eb;margin-bottom:16px;}}
.card.notes{{background:#faf8f2;border-color:#e7e2d5;}}
.card h2{{margin:0 0 12px;font-size:17px;color:#1d4ed8;border-bottom:1px solid #f1f5f9;padding-bottom:6px;}}
.card h3{{margin:14px 0 6px;font-size:15px;}}
ul{{padding-left:20px;}} li{{margin-bottom:5px;}}
blockquote{{border-left:3px solid #93c5fd;margin:10px 0;padding:6px 12px;background:#f8fafc;color:#52525b;}}
table{{width:100%;border-collapse:collapse;font-size:13.5px;}}
th,td{{border:1px solid #e5e7eb;padding:8px 10px;text-align:left;}}
th{{background:#f8fafc;}}
pre{{white-space:pre-wrap;font-family:inherit;margin:0;font-size:14px;}}
.seg{{padding:8px 0;border-bottom:1px solid #f4f4f5;}} .seg:last-child{{border-bottom:none;}}
.seg-meta{{display:flex;gap:10px;font-size:12.5px;color:#2563eb;margin-bottom:3px;}} .seg-meta span{{color:#9ca3af;}}
.seg p{{margin:0;font-size:14px;}}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <h1>{title}</h1>
    <div class="meta">
      <span class="badge">{cat}</span>
      <span>📅 {created}</span>
      <span>⏱ {dur}</span>
    </div>
  </header>
  <section class="card"><h2>结构化纪要</h2>{summary_html}</section>
  {actions_html}
  {notes_html}
  {transcript_html}
</div>
</body>
</html>"""



SURVEY_TEMPLATE_PATH = SKILLS_DIR / "meeting-recording-analysis" / "assets" / "survey_template.html"


def _safe_json_for_script(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _render_survey_template_html(m: Dict[str, Any], payload: Dict[str, Any], policy: Dict[str, Any]) -> str:
    """Inject structured JSON payload into the gold-standard L1->L2->L3 interactive survey template."""
    import html as _html
    tpl = SURVEY_TEMPLATE_PATH.read_text(encoding="utf-8")
    title = (m.get("title") or "业务调研报告").strip()
    dur_str = format_ts(m.get("duration", 0)) if float(m.get("duration") or 0) > 0 else "文字稿"
    flow_data = payload.get("flow_data") if isinstance(payload.get("flow_data"), list) else []
    org_roles = payload.get("org_roles") if isinstance(payload.get("org_roles"), list) else []
    systems_list = payload.get("systems_list") if isinstance(payload.get("systems_list"), list) else []
    pain_points = payload.get("pain_points") if isinstance(payload.get("pain_points"), list) else []
    open_questions = payload.get("open_questions") if isinstance(payload.get("open_questions"), list) else []
    timestamps = payload.get("timestamps") if isinstance(payload.get("timestamps"), list) else []

    if not flow_data:
        raise RuntimeError("AI 未返回有效的 L1/L2/L3 流程数据（flow_data 为空）")

    # Normalize flow_data IDs & counts
    l2_total = 0
    for idx, d in enumerate(flow_data, 1):
        d.setdefault("id", f"L1-{idx}")
        d.setdefault("code", f"{idx:02d}")
        d.setdefault("title", f"业务阶段 {idx}")
        d.setdefault("time", "")
        d.setdefault("systems", [])
        d.setdefault("summary", "")
        lanes = d.get("lanes") if isinstance(d.get("lanes"), list) else []
        d["lanes"] = lanes
        p_cnt = 0
        for l_idx, lane in enumerate(lanes, 1):
            lane.setdefault("role", f"相关岗位 {l_idx}")
            steps = lane.get("steps") if isinstance(lane.get("steps"), list) else []
            lane["steps"] = steps
            for s_idx, st in enumerate(steps, 1):
                l2_total += 1
                st.setdefault("id", f"L2-{idx}-{l_idx}-{s_idx}")
                st.setdefault("title", f"步骤 {s_idx}")
                st.setdefault("sys", "线下/手工")
                st.setdefault("mode", "线上")
                st.setdefault("pain", "P2")
                if str(st.get("pain", "")).upper() in ("P0", "P1"):
                    p_cnt += 1
                st.setdefault("time", "")
                st.setdefault("desc", "")
                st.setdefault("risk", "")
                st.setdefault("target", "")
                st["l3"] = st.get("l3") if isinstance(st.get("l3"), list) else []
        if not d.get("painCount"):
            d["painCount"] = p_cnt

    p0_count = sum(1 for p in pain_points if str(p.get("level", "")).upper() == "P0")
    subtitle = str(payload.get("subtitle") or f"基于调研实录整理，点击任意 1 级业务域下钻 2 级跨岗位泳道与 3 级操作控制点。").strip()
    dur_chip = f"录音全长 {dur_str}" if float(m.get("duration") or 0) > 0 else "基于会议文字稿整理"

    repls = {
        "{{TITLE}}": _html.escape(title),
        "{{SUBTITLE}}": _html.escape(subtitle),
        "{{DURATION_CHIP}}": _html.escape(dur_chip),
        "{{STAT_L1}}": f"{len(flow_data)}大域",
        "{{STAT_L2}}": f"{l2_total}节点",
        "{{STAT_SYS}}": f"{len(systems_list)}套系统",
        "{{STAT_P0}}": f"{p0_count}项P0",
        "{{SYS_TAB_COUNT}}": f"{len(systems_list)}套",
        "{{FOOTER_NOTE}}": _html.escape(policy.get("footer") or "时间戳基于转写结果定位。"),
        "{{FLOW_DATA_JSON}}": _safe_json_for_script(flow_data),
        "{{ORG_ROLES_JSON}}": _safe_json_for_script(org_roles),
        "{{SYSTEMS_LIST_JSON}}": _safe_json_for_script(systems_list),
        "{{PAIN_POINTS_JSON}}": _safe_json_for_script(pain_points),
        "{{OPEN_QUESTIONS_JSON}}": _safe_json_for_script(open_questions),
        "{{TIMESTAMPS_JSON}}": _safe_json_for_script(timestamps),
    }
    out = tpl
    for k, v in repls.items():
        out = out.replace(k, v)
    return out


def _generate_survey_html_via_json(
    m: Dict[str, Any],
    tpl_key: str,
    arch: Dict[str, Any],
    src_type: str,
    policy: Dict[str, Any],
    cfg: Dict[str, Any],
) -> str:
    """Use LLM to extract structured L1->L2->L3 survey JSON and render into the gold-standard HTML template."""
    title = (m.get("title") or "业务调研报告").strip()
    summary_md = (m.get("summaries") or {}).get(tpl_key) or next(iter((m.get("summaries") or {}).values()), "")
    mindmap_json = json.dumps(m.get("mindmap") or {}, ensure_ascii=False)[:6000]
    actions_json = json.dumps(m.get("action_items") or [], ensure_ascii=False)[:4000]
    # 已有结构化纪要时精简原始逐字稿，避免推理模型把大量 token 耗费在重读噪声逐字稿上导致 JSON 截断
    tr_cap = 6000 if len(summary_md) >= 1200 else 18000
    transcript_excerpt = build_transcript_text(m, max_chars=tr_cap, include_notes=True)

    anchor_rule = (
        f"所有 time / ts 字段必须使用真实时间戳格式（如 00:12:30 或 12:30），严禁编造。"
        if src_type != "plain_text"
        else "本次为无时间轴模式，time / ts 字段统一填写「段 N」，严禁出现任何时间格式。"
    )

    sys_prompt = (
        "你是资深企业管理咨询顾问，负责把业务调研纪要与逐字稿提炼为标准的「三级业务流程图（L1→L2→L3）」JSON 数据。"
        "你只需要输出一个合法的 JSON 对象（不要输出 HTML/CSS/JS，也不要输出 markdown 解释文字）。\n"
        "【硬性规则】\n"
        "1. 严禁编造原文未出现的人名、系统名、金额、日期或流程步骤；不确定项放入 open_questions。\n"
        "2. 严禁出现任何带协议头的 URL。\n"
        "3. " + anchor_rule + "\n"
        "4. flow_data 必须包含 3–6 个 1 级业务域（L1），每个 L1 包含 1–4 条岗位泳道（lanes），每条泳道包含 1–4 个 2 级步骤（steps），每个 L2 步骤包含 2–4 个 3 级控制点（l3）。\n"
        "5. JSON 必须严格符合以下字段名：\n"
        "{\n"
        "  \"subtitle\": \"1-2句全景摘要，概括端到端业务链路\",\n"
        "  \"flow_data\": [\n"
        "    {\n"
        "      \"id\": \"L1-1\", \"code\": \"01\", \"title\": \"1级业务域名称\", \"time\": \"起止时间\", \"systems\": [\"系统A\"], \"painCount\": 2, \"summary\": \"1-2句阶段概述\",\n"
        "      \"lanes\": [\n"
        "        {\n"
        "          \"role\": \"责任岗位/部门\",\n"
        "          \"steps\": [\n"
        "            {\n"
        "              \"id\": \"L2-1-1\", \"title\": \"2级步骤名\", \"sys\": \"涉及系统\", \"mode\": \"线上|半线上|线下\", \"pain\": \"P0|P1|P2\", \"time\": \"MM:SS\",\n"
        "              \"desc\": \"现状做法与触发输入/交付输出\", \"risk\": \"核心痛点与风险\", \"target\": \"优化方向/目标方案\",\n"
        "              \"l3\": [{\"step\": \"1. 控制点动作\", \"detail\": \"具体规则或口径\", \"mode\": \"系统录入|人工核对|审批\", \"control\": \"控制/风险点\", \"ts\": \"MM:SS\"}]\n"
        "            }\n"
        "          ]\n"
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ],\n"
        "  \"org_roles\": [{\"role\": \"岗位/部门\", \"stage\": \"负责阶段\", \"duty\": \"核心职责\", \"gap\": \"现状痛点/断点\"}],\n"
        "  \"systems_list\": [{\"name\": \"系统名\", \"role\": \"定位与作用\", \"upstream\": \"上下游数据流\", \"gap\": \"系统断点/问题\"}],\n"
        "  \"pain_points\": [{\"level\": \"P0|P1|P2\", \"cat\": \"分类\", \"title\": \"痛点标题\", \"ts\": \"MM:SS\", \"detail\": \"现状问题\", \"req\": \"优化建议\"}],\n"
        "  \"open_questions\": [{\"id\": \"Q1\", \"topic\": \"待澄清议题\", \"detail\": \"需要进一步确认的口径/决策点\"}],\n"
        "  \"timestamps\": [{\"ts\": \"MM:SS\", \"domain\": \"所属业务域\", \"note\": \"关键原声要点\"}]\n"
        "}"
    )

    user_prompt = f"""请将以下调研资料提炼为三级业务流程图标准 JSON：

【会议标题】{title}
【会议时长】{format_ts(m.get('duration', 0))}

【结构化纪要】
{summary_md or '（暂无）'}

【思维导图骨架】
{mindmap_json}

【行动项】
{actions_json}

【逐字稿与补充笔记（节选）】
{transcript_excerpt or '（暂无）'}
"""
    sys_prompt += "\n6. 字符串值内部如需引号请统一使用中文直角引号「」，严禁出现未转义的英文双引号；整体 JSON 保持精炼高密度（每个 L2 含 2-3 个 L3 控制点，timestamps 不超过 15 条），确保完整闭合。"
    sys_prompt += _skill_cards("html_data", "survey")
    payload = None
    last_err: Optional[Exception] = None
    for attempt_idx in range(2):
        cur_user_prompt = user_prompt
        if attempt_idx == 1:
            # 第二次重试：去掉冗长原始逐字稿，聚焦已提炼的纪要与导图，确保一次性输出完整合法 JSON
            cur_user_prompt = (
                f"请将以下已提炼的调研纪要与导图转为严格合法的三级业务流程图 JSON（务必输出完整闭合的 JSON 对象）：\n\n"
                f"【会议标题】{title}\n【结构化纪要】\n{summary_md[:14000]}\n\n【思维导图】\n{mindmap_json}\n\n【行动项】\n{actions_json}"
            )
        try:
            raw = "".join(
                _call_llm_stream_with_fallback(
                    [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": cur_user_prompt},
                    ],
                    cfg=cfg,
                    task_kind="fast",
                    temperature=0.1 if attempt_idx == 0 else 0.05,
                    max_tokens=8192,
                    thinking_mode="disabled",
                )
            )
            parsed = _extract_json_block(raw)
            if isinstance(parsed, dict) and parsed.get("flow_data"):
                payload = parsed
                break
            last_err = RuntimeError("大模型返回的三级流程图 JSON 缺少 flow_data 字段")
        except Exception as e:
            last_err = e
            print(f"[survey-html-json] attempt {attempt_idx + 1} failed: {e}")
    if not payload:
        raise last_err or RuntimeError("大模型未能返回有效的三级流程图 JSON")
    return _render_survey_template_html(m, payload, policy)


_THEME_PRESETS: Dict[str, str] = {
    "teal": ":root { --accent: #0f766e; --accent-soft: #f0fdfa; --accent-border: #99f6e4; }",
    "slate": ":root { --accent: #334155; --accent-soft: #f1f5f9; --accent-border: #cbd5e1; }",
    "amber": ":root { --accent: #b45309; --accent-soft: #fffbeb; --accent-border: #fde68a; }",
    "indigo": ":root { --accent: #4338ca; --accent-soft: #eef2ff; --accent-border: #c7d2fe; }",
    "emerald": ":root { --accent: #047857; --accent-soft: #ecfdf5; --accent-border: #a7f3d0; }",
}


def _parse_custom_html_prefs(custom_prompt: str) -> Dict[str, Any]:
    """Parse lightweight layout/theme preferences from custom_prompt without forcing freeform HTML."""
    txt = (custom_prompt or "").strip()
    theme = "teal"
    if any(k in txt for k in ("极简", "黑白", "深灰", "商务灰", "灰")):
        theme = "slate"
    elif any(k in txt for k in ("暖色", "琥珀", "橙", "金", "暖")):
        theme = "amber"
    elif any(k in txt for k in ("紫", "靛", "科技")):
        theme = "indigo"
    elif any(k in txt for k in ("绿", "生态", "清爽")):
        theme = "emerald"
    actions_first = any(k in txt for k in ("待办优先", "行动项置顶", "先看行动", "先看待办"))
    return {"theme": theme, "actions_first": actions_first, "focus": txt[:160]}


def _fmt_anchor_badge(anchor: str, src_type: str) -> str:
    a = str(anchor or "").strip()
    if not a:
        return ""
    if src_type == "plain_text":
        a = _strip_timestamps_for_plain_text(a).strip()
        if not a:
            return ""
    elif src_type == "chunk_estimated" and re.match(r"^\[\d{1,2}:\d{2}", a):
        a = "≈" + a
    return f'<span class="anchor-pill">{html.escape(a)}</span>'


def _prio_badge(prio: str) -> str:
    p = str(prio or "中").strip()
    cls = "badge-high" if p in ("高", "P0") else ("badge-low" if p in ("低", "P2") else "badge-mid")
    return f'<span class="badge {cls}">{html.escape(p)}</span>'


def _render_actions_section(action_items: List[Dict[str, Any]], src_type: str) -> str:
    if not action_items:
        return ""
    owners = sorted({str(it.get("owner") or "待定").strip() or "待定" for it in action_items if isinstance(it, dict)})
    owner_btns = "".join(
        f'<button class="filter-btn" data-owner="{html.escape(ow)}">{html.escape(ow)}</button>'
        for ow in owners[:12]
    )
    rows: List[str] = []
    for idx, it in enumerate(action_items):
        if not isinstance(it, dict):
            continue
        task = html.escape(str(it.get("task") or "").strip())
        if not task:
            continue
        owner = str(it.get("owner") or "待定").strip() or "待定"
        ddl = str(it.get("deadline") or "待定").strip() or "待定"
        prio = str(it.get("priority") or "中").strip() or "中"
        done = bool(it.get("done", False))
        rows.append(
            f'<tr class="act-row" data-owner="{html.escape(owner)}" data-prio="{html.escape(prio)}" data-done="{"1" if done else "0"}">'
            f'<td>{idx + 1}</td><td>{task}</td><td>{html.escape(owner)}</td><td>{html.escape(ddl)}</td>'
            f'<td>{_prio_badge(prio)}</td><td>{"已完成" if done else "待跟进"}</td></tr>'
        )
    if not rows:
        return ""
    return (
        '<section class="section" id="sec-actions">'
        f'<div class="section-head"><div class="section-title"><span class="dot"></span>行动项与分工看板'
        f'<span class="count-badge">{len(rows)} 项</span></div></div>'
        '<div class="filter-bar" id="act-filter-bar">'
        '<button class="filter-btn active" data-filter="all">全部</button>'
        '<button class="filter-btn" data-filter="open">未完成</button>'
        '<button class="filter-btn" data-filter="high">高优先级</button>'
        f'{owner_btns}</div>'
        '<div class="table-wrap"><table><thead><tr><th>#</th><th>行动项</th><th>责任人</th><th>截止时间</th><th>优先级</th><th>状态</th></tr></thead>'
        f'<tbody id="act-tbody">{"".join(rows)}</tbody></table></div></section>'
    )


def _render_open_questions_section(open_questions: List[Dict[str, Any]]) -> str:
    items = [q for q in (open_questions or []) if isinstance(q, dict) and (q.get("topic") or q.get("detail"))]
    if not items:
        return ""
    cards = "".join(
        f'<div class="item-card"><div class="item-card-title">{html.escape(str(q.get("topic") or "待确认"))}</div>'
        f'<div class="item-card-body">{html.escape(str(q.get("detail") or ""))}</div></div>'
        for q in items
    )
    return (
        '<section class="section">'
        f'<div class="section-head"><div class="section-title"><span class="dot"></span>待确认清单'
        f'<span class="count-badge">{len(items)} 项</span></div></div>'
        f'<div class="grid-2">{cards}</div></section>'
    )


def _render_md_fallback_section(summary_md: str, src_type: str) -> str:
    txt = _strip_timestamps_for_plain_text(summary_md) if src_type == "plain_text" else (summary_md or "")
    if not txt.strip():
        return ""
    html_lines: List[str] = []
    in_ul = False
    for line in txt.splitlines():
        s = line.strip()
        if not s:
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False
            continue
        if s.startswith("### "):
            if in_ul:
                html_lines.append("</ul>"); in_ul = False
            html_lines.append(f"<h3>{html.escape(s[4:])}</h3>")
        elif s.startswith("## ") or s.startswith("# "):
            if in_ul:
                html_lines.append("</ul>"); in_ul = False
            html_lines.append(f"<h2>{html.escape(s.lstrip('# ').strip())}</h2>")
        elif re.match(r"^(?:[-*+]|\d+[.)、])\s+", s):
            if not in_ul:
                html_lines.append("<ul>"); in_ul = True
            item = re.sub(r"^(?:[-*+]|\d+[.)、])\s+", "", s)
            html_lines.append(f"<li>{html.escape(item)}</li>")
        else:
            if in_ul:
                html_lines.append("</ul>"); in_ul = False
            html_lines.append(f"<p>{html.escape(s)}</p>")
    if in_ul:
        html_lines.append("</ul>")
    return (
        '<section class="section">'
        '<div class="section-head"><div class="section-title"><span class="dot"></span>完整结构化纪要</div></div>'
        f'<div class="md-fallback">{"".join(html_lines)}</div></section>'
    )


def _render_archetype_html_report(
    m: Dict[str, Any],
    arch: Dict[str, Any],
    tpl_key: str,
    src_type: str,
    policy: Dict[str, str],
    custom_prompt: str = "",
) -> str:
    """Render unified offline report shell + archetype-specific interactive module from structured JSON."""
    shell = REPORT_SHELL_PATH.read_text(encoding="utf-8") if REPORT_SHELL_PATH.is_file() else ""
    if not shell:
        return _build_static_fallback_html(m, tpl_key)

    arch_key = arch.get("key") or "meeting"
    title = (m.get("title") or "会议纪要").strip()
    rd = m.get("report_data") if isinstance(m.get("report_data"), dict) else {}
    summary_md = (m.get("summaries") or {}).get(tpl_key) or next(iter((m.get("summaries") or {}).values()), "")
    abstract = (m.get("abstract") or "").strip() or (re.sub(r"[#*`>\-\s]+", " ", summary_md).strip()[:160] or "暂无摘要")
    if src_type == "plain_text":
        abstract = _strip_timestamps_for_plain_text(abstract)
    actions = m.get("action_items") or []
    prefs = _parse_custom_html_prefs(custom_prompt)
    theme_css = _THEME_PRESETS.get(prefs["theme"], _THEME_PRESETS["teal"])

    meta_pills = "".join([
        f'<span class="meta-pill">分类：{html.escape(str(m.get("category") or arch.get("category_hint") or "未分类"))}</span>',
        f'<span class="meta-pill">时长：{html.escape(format_ts(m.get("duration", 0)))}</span>',
        f'<span class="meta-pill">锚点：{html.escape(policy["tier"])}</span>',
    ])
    if prefs["focus"]:
        meta_pills += f'<span class="meta-pill">定制侧重：{html.escape(prefs["focus"][:28])}</span>'

    sections: List[str] = []
    extra_js_parts: List[str] = [
        """
(function(){
  var bar = document.getElementById('act-filter-bar');
  if(!bar) return;
  bar.addEventListener('click', function(e){
    var btn = e.target.closest('.filter-btn');
    if(!btn) return;
    bar.querySelectorAll('.filter-btn').forEach(function(b){ b.classList.remove('active'); });
    btn.classList.add('active');
    var f = btn.getAttribute('data-filter');
    var ow = btn.getAttribute('data-owner');
    document.querySelectorAll('#act-tbody .act-row').forEach(function(tr){
      var show = true;
      if(ow) show = tr.getAttribute('data-owner') === ow;
      else if(f === 'open') show = tr.getAttribute('data-done') !== '1';
      else if(f === 'high') show = tr.getAttribute('data-prio') === '高';
      tr.style.display = show ? '' : 'none';
    });
  });
})();
"""
    ]

    if arch_key == "meeting":
        decisions = [d for d in (rd.get("decisions") or []) if isinstance(d, dict)]
        if decisions:
            cards = "".join(
                f'<div class="item-card highlight"><div class="item-card-title">{html.escape(str(d.get("title") or "决议"))}{_fmt_anchor_badge(d.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body">{html.escape(str(d.get("detail") or ""))}</div>'
                f'<div class="item-card-meta"><span>负责/拍板：{html.escape(str(d.get("owner") or "待定"))}</span></div></div>'
                for d in decisions
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>核心拍板决议<span class="count-badge">{len(decisions)} 项</span></div></div><div class="grid-2">{cards}</div></section>')
        blockers = [b for b in (rd.get("blockers") or []) if isinstance(b, dict)]
        if blockers:
            cards = "".join(
                f'<div class="item-card"><div class="item-card-title">{_prio_badge(b.get("severity", "中"))} {html.escape(str(b.get("title") or "阻塞项"))}{_fmt_anchor_badge(b.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body">{html.escape(str(b.get("impact") or ""))}</div>'
                f'<div class="item-card-meta"><span>协调人：{html.escape(str(b.get("owner") or "待定"))}</span></div></div>'
                for b in blockers
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>当前阻塞与风险<span class="count-badge">{len(blockers)} 项</span></div></div><div class="grid-2">{cards}</div></section>')
        cps = [c for c in (rd.get("checkpoints") or []) if isinstance(c, dict)]
        if cps:
            cards = "".join(
                f'<div class="item-card"><div class="item-card-title">{html.escape(str(c.get("milestone") or "检查点"))}</div>'
                f'<div class="item-card-body">{html.escape(str(c.get("criteria") or ""))}</div>'
                f'<div class="item-card-meta"><span>时间：{html.escape(str(c.get("date") or "待定"))}</span></div></div>'
                for c in cps
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>下期检查点</div></div><div class="grid-3">{cards}</div></section>')

    elif arch_key == "training":
        prereqs = [p for p in (rd.get("prerequisites") or []) if isinstance(p, dict)]
        if prereqs:
            cards = "".join(
                f'<div class="item-card"><div class="item-card-title">{html.escape(str(p.get("item") or "前置条件"))}</div>'
                f'<div class="item-card-body">{html.escape(str(p.get("detail") or ""))}</div></div>'
                for p in prereqs
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>适用场景与前置条件</div></div><div class="grid-3">{cards}</div></section>')
        steps = [s for s in (rd.get("sop_steps") or []) if isinstance(s, dict)]
        if steps:
            storage_key = f"sop_{re.sub(r'[^a-zA-Z0-9_-]', '', str(m.get('id') or 'doc'))}"
            step_html = "".join(
                f'<label class="sop-step" data-sop-idx="{i}"><input type="checkbox" class="sop-check" data-sop-idx="{i}">'
                f'<span class="sop-num">{html.escape(str(s.get("step_no") or (i + 1)))}</span>'
                f'<div><div class="item-card-title">{html.escape(str(s.get("title") or f"步骤 {i + 1}"))}{_fmt_anchor_badge(s.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body">{html.escape(str(s.get("action") or ""))}</div>'
                f'<div class="item-card-meta"><span>系统：{html.escape(str(s.get("system") or "通用"))}</span><span>核对：{html.escape(str(s.get("check") or "无"))}</span></div></div></label>'
                for i, s in enumerate(steps)
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>可勾选标准操作步骤（SOP）<span class="count-badge" id="sop-progress">0 / {len(steps)} 已完成</span></div></div><div class="sop-list" data-storage-key="{storage_key}">{step_html}</div></section>')
            extra_js_parts.append(
                """
(function(){
  var list = document.querySelector('.sop-list');
  if(!list) return;
  var sk = list.getAttribute('data-storage-key') || 'sop_state';
  var saved = {};
  try { saved = JSON.parse(localStorage.getItem(sk) || '{}') || {}; } catch(e) {}
  var checks = list.querySelectorAll('.sop-check');
  function sync(){
    var done = 0;
    checks.forEach(function(cb){
      var idx = cb.getAttribute('data-sop-idx');
      var row = cb.closest('.sop-step');
      if(cb.checked){ done++; row && row.classList.add('done'); } else { row && row.classList.remove('done'); }
      saved[idx] = cb.checked;
    });
    var p = document.getElementById('sop-progress');
    if(p) p.textContent = done + ' / ' + checks.length + ' 已完成';
    try { localStorage.setItem(sk, JSON.stringify(saved)); } catch(e) {}
  }
  checks.forEach(function(cb){
    var idx = cb.getAttribute('data-sop-idx');
    if(saved[idx]) cb.checked = true;
    cb.addEventListener('change', sync);
  });
  sync();
})();
"""
            )
        pitfalls = [p for p in (rd.get("pitfalls") or []) if isinstance(p, dict)]
        if pitfalls:
            cards = "".join(
                f'<div class="item-card"><div class="item-card-title">{_prio_badge("高")} {html.escape(str(p.get("title") or "易错点"))}{_fmt_anchor_badge(p.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body"><strong>常见错误：</strong>{html.escape(str(p.get("cause") or ""))}<br><strong>避坑方式：</strong>{html.escape(str(p.get("fix") or ""))}</div></div>'
                for p in pitfalls
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>易错点与避坑提示</div></div><div class="grid-2">{cards}</div></section>')
        qas = [q for q in (rd.get("qa") or []) if isinstance(q, dict)]
        if qas:
            qa_html = "".join(
                f'<details class="qa-item" data-qa-text="{html.escape((str(q.get("q") or "") + " " + str(q.get("a") or "")).lower())}">'
                f'<summary><span>Q: {html.escape(str(q.get("q") or ""))}</span>{_fmt_anchor_badge(q.get("anchor", ""), src_type)}</summary>'
                f'<div class="qa-answer">{html.escape(str(q.get("a") or ""))}</div></details>'
                for q in qas
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>现场高频 Q&amp;A<span class="count-badge">{len(qas)} 题</span></div><input class="search-input" id="qa-search" placeholder="搜索问题或关键词..."></div><div class="sop-list" id="qa-list">{qa_html}</div></section>')
            extra_js_parts.append(
                """
(function(){
  var inp = document.getElementById('qa-search');
  if(!inp) return;
  inp.addEventListener('input', function(){
    var q = inp.value.trim().toLowerCase();
    document.querySelectorAll('#qa-list .qa-item').forEach(function(el){
      el.style.display = (!q || (el.getAttribute('data-qa-text') || '').indexOf(q) !== -1) ? '' : 'none';
    });
  });
})();
"""
            )

    elif arch_key == "review":
        verdict = rd.get("verdict") if isinstance(rd.get("verdict"), dict) else None
        if verdict:
            st = str(verdict.get("status") or "待定").strip()
            v_cls = "verdict-pass" if ("通过" in st and "条件" not in st) else ("verdict-reject" if ("退回" in st or "否" in st) else "verdict-cond")
            sections.append(
                f'<section class="section"><div class="verdict-banner {v_cls}">'
                f'<div><div class="verdict-status">评审结论：{html.escape(st)}{_fmt_anchor_badge(verdict.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body" style="margin-top:4px;">{html.escape(str(verdict.get("summary") or ""))}</div></div></div></section>'
            )
        opts = [o for o in (rd.get("options") or []) if isinstance(o, dict)]
        if opts:
            rows = "".join(
                f'<tr><td><strong>{html.escape(str(o.get("name") or ""))}</strong>{" " + _prio_badge("低").replace("低", "推荐") if o.get("recommended") else ""}</td>'
                f'<td>{html.escape(str(o.get("pros") or ""))}</td><td>{html.escape(str(o.get("cons") or ""))}</td><td>{html.escape(str(o.get("cost_time") or "待定"))}</td></tr>'
                for o in opts
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>备选方案多维度对比</div></div><div class="table-wrap"><table><thead><tr><th>方案</th><th>核心优势</th><th>劣势与风险</th><th>成本/周期</th></tr></thead><tbody>{rows}</tbody></table></div></section>')
        disputes = [d for d in (rd.get("disputes") or []) if isinstance(d, dict)]
        if disputes:
            cards = "".join(
                f'<div class="item-card"><div class="item-card-title">{html.escape(str(d.get("topic") or "分歧点"))}{_fmt_anchor_badge(d.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body"><strong>各方观点：</strong>{html.escape(str(d.get("views") or ""))}<br><strong>裁决/结论：</strong>{html.escape(str(d.get("resolution") or "待定"))}</div></div>'
                for d in disputes
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>关键分歧与裁决</div></div><div class="grid-2">{cards}</div></section>')
        conds = [c for c in (rd.get("conditions") or []) if isinstance(c, dict)]
        if conds:
            rows = "".join(
                f'<tr><td>{i + 1}</td><td>{html.escape(str(c.get("item") or ""))}</td><td>{html.escape(str(c.get("owner") or "待定"))}</td><td>{html.escape(str(c.get("deadline") or "待定"))}</td></tr>'
                for i, c in enumerate(conds)
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>放行前置条件清单</div></div><div class="table-wrap"><table><thead><tr><th>#</th><th>前置条件</th><th>责任人</th><th>截止时间</th></tr></thead><tbody>{rows}</tbody></table></div></section>')

    elif arch_key == "comm":
        cons = [c for c in (rd.get("consensus") or []) if isinstance(c, dict)]
        if cons:
            cards = "".join(
                f'<div class="item-card highlight"><div class="item-card-title">{html.escape(str(c.get("point") or "共识"))}{_fmt_anchor_badge(c.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body">{html.escape(str(c.get("detail") or ""))}</div></div>'
                for c in cons
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>核心共识与目标对齐</div></div><div class="grid-2">{cards}</div></section>')
        cals = [c for c in (rd.get("calibrations") or []) if isinstance(c, dict)]
        if cals:
            pairs = "".join(
                f'<div><div class="item-card-title" style="margin-bottom:6px;">{html.escape(str(c.get("topic") or "认知校准"))}{_fmt_anchor_badge(c.get("anchor", ""), src_type)}</div>'
                f'<div class="ba-pair"><div class="ba-col"><div class="ba-label">Before · 原有现状/认知</div><div class="item-card-body">{html.escape(str(c.get("before") or ""))}</div></div>'
                f'<div class="ba-col after"><div class="ba-label">After · 校准后目标/做法</div><div class="item-card-body">{html.escape(str(c.get("after") or ""))}</div></div></div></div>'
                for c in cals
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>Before → After 认知校准</div></div><div class="sop-list">{pairs}</div></section>')
        rmap = [r for r in (rd.get("roadmap") or []) if isinstance(r, dict)]
        if rmap:
            cards = "".join(
                f'<div class="item-card"><div class="item-card-title">{html.escape(str(r.get("phase") or "阶段"))}</div>'
                f'<div class="item-card-body"><strong>目标：</strong>{html.escape(str(r.get("goal") or ""))}</div>'
                f'<ul style="padding-left:18px;font-size:13px;color:var(--text-2);">{"".join(f"<li>{html.escape(str(a))}</li>" for a in (r.get("actions") or []))}</ul></div>'
                for r in rmap
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>分阶段推进路线图</div></div><div class="grid-3">{cards}</div></section>')

    elif arch_key == "workpaper":
        scope = str(rd.get("scope") or "").strip()
        if scope:
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>适用范围与核心原则</div></div><div class="item-card-body">{html.escape(scope)}</div></section>')
        rules = [r for r in (rd.get("rules") or []) if isinstance(r, dict)]
        if rules:
            rows = "".join(
                f'<tr class="wp-row" data-wp-text="{html.escape((str(r.get("category") or "") + " " + str(r.get("rule") or "") + " " + str(r.get("condition") or "") + " " + str(r.get("handling") or "")).lower())}">'
                f'<td><span class="badge">{html.escape(str(r.get("category") or "通用"))}</span></td>'
                f'<td><strong>{html.escape(str(r.get("rule") or ""))}</strong>{_fmt_anchor_badge(r.get("anchor", ""), src_type)}</td>'
                f'<td>{html.escape(str(r.get("condition") or ""))}</td><td>{html.escape(str(r.get("handling") or ""))}</td></tr>'
                for r in rules
            )
            sections.append(
                f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>结构化口径与规则速查表<span class="count-badge">{len(rules)} 条</span></div>'
                '<input class="search-input" id="wp-search" placeholder="搜索科目、规则、条件..."></div>'
                f'<div class="table-wrap"><table><thead><tr><th>分类/科目</th><th>口径/规则</th><th>适用条件</th><th>处理方式/映射值</th></tr></thead><tbody id="wp-tbody">{rows}</tbody></table></div></section>'
            )
            extra_js_parts.append(
                """
(function(){
  var inp = document.getElementById('wp-search');
  if(!inp) return;
  inp.addEventListener('input', function(){
    var q = inp.value.trim().toLowerCase();
    document.querySelectorAll('#wp-tbody .wp-row').forEach(function(tr){
      tr.style.display = (!q || (tr.getAttribute('data-wp-text') || '').indexOf(q) !== -1) ? '' : 'none';
    });
  });
})();
"""
            )
        excs = [e for e in (rd.get("exceptions") or []) if isinstance(e, dict)]
        if excs:
            cards = "".join(
                f'<div class="item-card"><div class="item-card-title">{html.escape(str(e.get("scene") or "例外场景"))}{_fmt_anchor_badge(e.get("anchor", ""), src_type)}</div>'
                f'<div class="item-card-body">{html.escape(str(e.get("handling") or ""))}</div></div>'
                for e in excs
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>例外与特殊处理情形</div></div><div class="grid-2">{cards}</div></section>')
        chk = [c for c in (rd.get("checklist") or []) if isinstance(c, dict)]
        if chk:
            chk_html = "".join(
                f'<label class="sop-step"><input type="checkbox" class="sop-check"><div><div class="item-card-title">{html.escape(str(c.get("item") or ""))}</div>'
                f'<div class="item-card-meta"><span>核对人：{html.escape(str(c.get("owner") or "待定"))}</span><span>状态：{html.escape(str(c.get("status") or "待核对"))}</span></div></div></label>'
                for c in chk
            )
            sections.append(f'<section class="section"><div class="section-head"><div class="section-title"><span class="dot"></span>待核对清单</div></div><div class="sop-list">{chk_html}</div></section>')

    actions_sec = _render_actions_section(actions, src_type)
    if actions_sec:
        if prefs["actions_first"]:
            sections.insert(0, actions_sec)
        else:
            sections.append(actions_sec)

    oq_sec = _render_open_questions_section(rd.get("open_questions") or [])
    if oq_sec:
        sections.append(oq_sec)

    # Always include full structured minutes as reference if archetype sections are sparse
    if len(sections) <= 1 or not rd:
        md_sec = _render_md_fallback_section(summary_md, src_type)
        if md_sec:
            sections.append(md_sec)

    rendered = (
        shell.replace("{{TITLE}}", html.escape(title))
        .replace("{{ARCHETYPE_NAME}}", html.escape(str(arch.get("name") or "会议报告")))
        .replace("{{THEME_CSS}}", theme_css)
        .replace("{{META_PILLS}}", meta_pills)
        .replace("{{ABSTRACT}}", html.escape(abstract))
        .replace("{{MAIN_SECTIONS}}", "\n".join(sections))
        .replace("{{FOOTER_STATEMENT}}", html.escape(policy["footer"]))
        .replace("{{EXTRA_SCRIPT}}", "\n".join(extra_js_parts))
    )
    return _extract_html_document(rendered, transcript_source=src_type)


def _generate_freeform_html_experimental(
    m: Dict[str, Any],
    tpl_key: str,
    arch: Dict[str, Any],
    src_type: str,
    policy: Dict[str, str],
    effective_custom: str,
    cfg: Dict[str, Any],
) -> str:
    """Experimental AI freeform HTML writer (only when user explicitly enables ai_freeform)."""
    title = (m.get("title") or "会议纪要").strip()
    cat = (m.get("category") or "").strip()
    summary_md = (m.get("summaries") or {}).get(tpl_key) or next(iter((m.get("summaries") or {}).values()), "")
    actions_json = json.dumps(m.get("action_items") or [], ensure_ascii=False, indent=2)
    transcript_text = build_transcript_text(m, max_chars=20000, include_notes=True)
    anchor_hint = (
        f"所有关键结论与节点必须使用 {policy['format']} 标注来源，页脚必须包含固定声明「{policy['footer']}」。"
        if src_type != "plain_text"
        else f"本次为无时间轴模式（plain_text），严禁出现任何 [MM:SS] 或 ≈[MM:SS]，统一用「段 N」引用原文，页脚必须包含固定声明「{policy['footer']}」。"
    )
    sys_prompt = (
        "你是中文企业管理咨询与前端交互报告设计专家，输出单个完整、纯离线可运行的 HTML5 文件。\n"
        "【硬约束】1. 零外链（禁止 http/https）；2. 严禁内嵌思维导图；3. 严禁编造实体；"
        + anchor_hint
        + " 4. 必须输出完整 <!DOCTYPE html>...</html>，禁止省略代码。"
        + _skill_cards("html_data", arch["key"])
    )
    custom_block = f"\n【用户自定义设计要求】\n{effective_custom}\n" if effective_custom else ""
    user_prompt = (
        f"请生成纯离线交互式 HTML 报告：\n- 标题：{title}\n- 分类：{cat or arch['category_hint']}\n"
        f"- 原型：{arch['key']}（{arch['name']}）\n- 页面结构：{arch['html_layout_spec']}{custom_block}\n\n"
        f"【结构化纪要】\n{summary_md or '（暂无）'}\n\n【行动项】\n{actions_json}\n\n【逐字稿节选】\n{transcript_text or '（暂无）'}"
    )
    raw = "".join(
        call_llm_stream(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            cfg=cfg,
            temperature=0.2,
            max_tokens=20480,
            reasoning_effort="low",
        )
    )
    return _extract_html_document(raw, transcript_source=src_type)


def generate_ai_html_report(
    m: Dict[str, Any],
    tpl_key: str,
    custom_prompt: str = "",
    archetype_override: str = "",
    ai_freeform: bool = False,
) -> tuple[str, Dict[str, Any], str]:
    """Generate a pure-offline interactive HTML report. Default: template-rendered from structured JSON (6 archetypes). Optional: experimental AI freeform with auto-fallback to template."""
    cfg = load_config()
    arch = _resolve_meeting_archetype(m, archetype_override)
    src_type = _resolve_transcript_source(m)
    policy = _anchor_policy(src_type)
    effective_custom = (custom_prompt or "").strip() or (cfg.get("custom_prompt") or "").strip()

    # Experimental AI freeform mode (only when explicitly toggled on)
    if ai_freeform and _has_llm_configured(cfg):
        try:
            html_doc = _generate_freeform_html_experimental(m, tpl_key, arch, src_type, policy, effective_custom, cfg)
            return html_doc, arch, "ai-freeform"
        except Exception as e_ff:
            print(f"[generate-html] experimental ai-freeform failed, falling back to template: {e_ff}", file=sys.stderr, flush=True)
            # Fall through to reliable template renderer below, keeping failure note
            fallback_html = _render_archetype_html_report(m, arch, tpl_key, src_type, policy, custom_prompt=effective_custom)
            return fallback_html, arch, f"template-fallback:{str(e_ff)[:120]}"

    # Default reliable path: Survey uses dedicated L1->L2->L3 JSON->template engine
    if arch.get("key") == "survey" and SURVEY_TEMPLATE_PATH.is_file() and _has_llm_configured(cfg):
        html_doc = _generate_survey_html_via_json(m, tpl_key, arch, src_type, policy, cfg)
        html_doc = _extract_html_document(html_doc, transcript_source=src_type)
        return html_doc, arch, "template"

    # Other 5 archetypes: ensure report_data exists (extract once if missing & LLM configured), then render via unified shell + archetype module
    rd = m.get("report_data") if isinstance(m.get("report_data"), dict) else {}
    has_arch_data = bool(rd and any(k != "open_questions" and rd.get(k) for k in rd))
    if not has_arch_data and _has_llm_configured(cfg):
        summary_md = (m.get("summaries") or {}).get(tpl_key) or next(iter((m.get("summaries") or {}).values()), "")
        if summary_md or m.get("segments"):
            norm, _, _ = _extract_structured_data(m, summary_md, arch, src_type, cfg)
            if isinstance(norm.get("report_data"), dict) and norm["report_data"]:
                m["report_data"] = norm["report_data"]
            if not m.get("action_items") and norm.get("action_items"):
                m["action_items"] = norm["action_items"]
            if not m.get("abstract") and norm.get("abstract"):
                m["abstract"] = norm["abstract"]
    html_doc = _render_archetype_html_report(m, arch, tpl_key, src_type, policy, custom_prompt=effective_custom)
    return html_doc, arch, "template"


def _run_generate_html_worker(
    meeting_id: str,
    tpl_key: str,
    want_ai: bool,
    req_custom: str,
    req_archetype: str = "",
    ai_freeform: bool = False,
) -> Dict[str, Any]:
    try:
        m = load_meeting(meeting_id)
        m_dir = meeting_dir(meeting_id)
        bundle_dir = m_dir / "html_bundle"
        bundle_dir.mkdir(parents=True, exist_ok=True)
        arch = _resolve_meeting_archetype(m, req_archetype)
        src_type = _resolve_transcript_source(m)

        report_html = ""
        report_name = "会议纪要报告.html"
        gen_mode = "offline-fallback"
        fallback_reason = ""

        if want_ai and _has_llm_configured():
            try:
                report_html, arch, raw_mode = generate_ai_html_report(
                    m, tpl_key, custom_prompt=req_custom, archetype_override=req_archetype, ai_freeform=ai_freeform
                )
                safe_title = re.sub(r'[\\/:*?"<>|\s]+', "_", (m.get("title") or "会议纪要").strip()).strip("_")[:48] or "会议纪要"
                report_name = f"{safe_title}-{arch['report_suffix']}.html"
                if raw_mode.startswith("template-fallback:"):
                    gen_mode = "template"
                    fallback_reason = f"AI 自由排版失败，已自动回退到「{arch['name']}」标准模板（{raw_mode.split(':', 1)[1]}）"
                else:
                    gen_mode = raw_mode
            except Exception as e:
                print(f"[generate-html] template/AI generation failed, falling back to static HTML: {e}")
                fallback_reason = str(e)[:220]
                report_html = _extract_html_document(_build_static_fallback_html(m, tpl_key), transcript_source=src_type)
                report_name = "会议纪要报告.html"
                gen_mode = "offline-fallback"
        else:
            if want_ai and not _has_llm_configured():
                fallback_reason = "尚未配置可用模型 API"
            report_html = _render_archetype_html_report(m, arch, tpl_key, src_type, _anchor_policy(src_type), custom_prompt=req_custom)
            gen_mode = "template" if REPORT_SHELL_PATH.is_file() else "offline-fallback"

        if _is_job_cancelled(meeting_id):
            return load_meeting(meeting_id)
        latest = load_meeting(meeting_id)
        if isinstance(m.get("report_data"), dict) and m["report_data"]:
            latest["report_data"] = m["report_data"]
        latest["archetype"] = arch["key"]
        latest["archetype_reason"] = arch.get("route_reason", "")
        enforce_v2_quality_gates(latest, html_text=report_html)

        (bundle_dir / report_name).write_text(report_html, encoding="utf-8")
        html_files = sorted(
            str(p.relative_to(bundle_dir)).replace("\\", "/")
            for p in bundle_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in (".html", ".htm")
        )
        latest["html_files"] = html_files
        latest["html_entry"] = report_name
        latest["html_archetype"] = arch["key"]
        latest["html_generation_mode"] = gen_mode
        save_meeting(meeting_id, latest)
        resp = dict(latest)
        if fallback_reason:
            resp["html_fallback_reason"] = fallback_reason
        stage_msg = (
            f"交互式 HTML 报告已生成（{arch['name']}模板）"
            if gen_mode == "template"
            else ("交互式 HTML 报告已生成（AI 自由排版）" if gen_mode == "ai-freeform" else f"已回退静态 HTML：{fallback_reason}")
        )
        if fallback_reason and gen_mode == "template":
            stage_msg = fallback_reason
        _finish_meeting_job(
            meeting_id,
            status="completed",
            progress=100,
            stage=stage_msg,
            result_meeting=resp,
        )
        return resp
    except Exception as e:
        _finish_meeting_job(meeting_id, status="error", progress=100, stage=f"HTML 报告生成失败：{e}", error=str(e))
        raise


@app.post("/api/meetings/{meeting_id}/generate-html")
def api_generate_meeting_html(meeting_id: str, body: Optional[GenerateHtmlRequest] = None):
    """Generate a standalone offline HTML report inside html_bundle/ in background-safe worker."""
    m = load_meeting(meeting_id)
    tpl_key = (body.template_key if body and body.template_key else None) or m.get("active_template") or "auto"
    want_ai = (body.use_ai if body is not None else True)
    req_custom = (body.custom_prompt or "") if body is not None else ""
    req_archetype = (body.archetype or "").strip().lower() if body is not None else ""
    req_freeform = bool(body.ai_freeform) if body is not None else False
    if body is not None and body.archetype is not None:
        m["preferred_html_archetype"] = "" if req_archetype in ("", "auto") else (req_archetype if req_archetype in ARCHETYPE_BY_KEY else m.get("preferred_html_archetype", ""))
        save_meeting(meeting_id, m)
    run_bg = bool(body.background) if body is not None else False
    active_mdl = str(load_config().get("model") or "")
    arch_preview = _resolve_meeting_archetype(m, req_archetype)
    _start_meeting_job(
        meeting_id,
        "generate_html",
        f"正在按「{arch_preview['name']}」生成离线交互 HTML 报告..." if want_ai else "正在打包离线 HTML 报告...",
        progress=20,
        model=active_mdl,
    )
    fut = _bg_executor.submit(_run_generate_html_worker, meeting_id, tpl_key, want_ai, req_custom, req_archetype, req_freeform)
    if run_bg:
        return {"ok": True, "started": True, "active_job": _public_job_view(meeting_id)}
    return fut.result()


@app.post("/api/meetings/{meeting_id}/attach")
async def api_attach_to_meeting(
    meeting_id: str,
    files: List[UploadFile] = File(...),
    relative_paths: str = Form("[]"),
):
    """Attach HTML pages/folders/ZIP or an audio file to an existing meeting record."""
    m = load_meeting(meeting_id)
    m_dir = meeting_dir(meeting_id)
    try:
        rel_list = json.loads(relative_paths) if relative_paths else []
    except Exception:
        rel_list = []

    audio_exts = {".m4a", ".mp3", ".wav", ".mp4", ".mov", ".aac", ".flac", ".ogg", ".webm", ".mkv", ".amr", ".wma"}
    office_exts = {".pdf", ".ppt", ".pptx", ".xls", ".xlsx", ".doc", ".docx", ".csv", ".txt", ".md"}
    bundle_dir = m_dir / "html_bundle"
    attach_dir = m_dir / "attachments"
    added_html = 0
    added_audio = False
    added_att = 0

    raw_rels = []
    for idx, f in enumerate(files):
        rp = rel_list[idx] if idx < len(rel_list) and rel_list[idx] else (f.filename or f"file_{idx}")
        raw_rels.append(rp.replace("\\", "/").lstrip("/"))
    first_parts = {r.split("/")[0] for r in raw_rels if "/" in r}
    strip_prefix = (list(first_parts)[0] + "/") if len(first_parts) == 1 and all("/" in r for r in raw_rels) else ""

    for idx, f in enumerate(files):
        fname = f.filename or f"file_{idx}"
        ext = Path(fname).suffix.lower()
        raw_bytes = await f.read()
        if ext in audio_exts and len(files) == 1:
            audio_name = f"audio{ext}"
            a_path = m_dir / audio_name
            a_path.write_bytes(raw_bytes)
            m["audio_file"] = audio_name
            m["duration"] = get_audio_duration(a_path)
            added_audio = True
        elif ext in office_exts:
            attach_dir.mkdir(parents=True, exist_ok=True)
            safe_name = Path(fname).name
            safe_name = re.sub(r'[\\/:*?"<>|]+', "_", safe_name).strip() or f"attachment_{idx}{ext}"
            dest = attach_dir / safe_name
            dest.write_bytes(raw_bytes)
            atts = [a for a in (m.get("attachments") or []) if isinstance(a, dict) and a.get("name") != safe_name]
            atts.append({
                "name": safe_name,
                "size": len(raw_bytes),
                "ext": ext.lstrip(".").upper(),
                "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
            m["attachments"] = atts
            added_att += 1
        elif ext == ".zip":
            bundle_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                for info in zf.infolist():
                    if info.is_dir() or "__MACOSX" in info.filename:
                        continue
                    safe_p = _sanitize_rel_path(info.filename)
                    dest = bundle_dir / safe_p
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(info))
                    if dest.suffix.lower() in (".html", ".htm"):
                        added_html += 1
        else:
            bundle_dir.mkdir(parents=True, exist_ok=True)
            rp = raw_rels[idx]
            if strip_prefix and rp.startswith(strip_prefix):
                rp = rp[len(strip_prefix) :]
            safe_p = _sanitize_rel_path(rp)
            dest = bundle_dir / safe_p
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw_bytes)
            if dest.suffix.lower() in (".html", ".htm"):
                added_html += 1

    if bundle_dir.exists():
        html_files = sorted(
            str(p.relative_to(bundle_dir)).replace("\\", "/")
            for p in bundle_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in (".html", ".htm")
        )
        m["html_files"] = html_files
        if html_files and (not m.get("html_entry") or m["html_entry"] not in html_files):
            m["html_entry"] = _pick_entry_html(html_files)
        extra_texts = [m.get("search_text", "")]
        for hf in html_files:
            try:
                _, sub_t = _strip_html_to_text((bundle_dir / hf).read_text(encoding="utf-8", errors="ignore"))
                extra_texts.append(sub_t)
            except Exception:
                pass
        m["search_text"] = "\n\n".join(t for t in extra_texts if t)[:200000]

    save_meeting(meeting_id, m)
    return {"ok": True, "added_html": added_html, "added_audio": added_audio, "added_attachments": added_att, "meeting": m}


@app.get("/api/meetings/{meeting_id}/attachments/{filename:path}")
def api_get_attachment(meeting_id: str, filename: str):
    m_dir = meeting_dir(meeting_id)
    attach_dir = (m_dir / "attachments").resolve()
    target = (attach_dir / filename).resolve()
    if not str(target).startswith(str(attach_dir)) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="附件不存在")
    ext = target.suffix.lower()
    if ext == ".pdf":
        return FileResponse(target, media_type="application/pdf")
    return FileResponse(target, filename=target.name)


@app.delete("/api/meetings/{meeting_id}/attachments/{filename:path}")
def api_delete_attachment(meeting_id: str, filename: str):
    m = load_meeting(meeting_id)
    m_dir = meeting_dir(meeting_id)
    attach_dir = (m_dir / "attachments").resolve()
    target = (attach_dir / filename).resolve()
    if str(target).startswith(str(attach_dir)) and target.exists() and target.is_file():
        target.unlink()
    m["attachments"] = [a for a in (m.get("attachments") or []) if isinstance(a, dict) and a.get("name") != filename]
    save_meeting(meeting_id, m)
    return {"ok": True, "meeting": m}


class MergeRequest(BaseModel):
    source_id: str


@app.post("/api/meetings/{target_id}/merge")
def api_merge_meetings(target_id: str, body: MergeRequest):
    """Merge source_id's HTML bundle, audio, transcript, summaries, and notes into target_id, then remove source_id."""
    source_id = body.source_id.strip()
    if not source_id or source_id == target_id:
        raise HTTPException(status_code=400, detail="请选择另一条不同的会议记录进行合并")
    target = load_meeting(target_id)
    source = load_meeting(source_id)
    t_dir = meeting_dir(target_id)
    s_dir = meeting_dir(source_id)

    # 1. Merge HTML bundles
    s_bundle = s_dir / "html_bundle"
    if s_bundle.exists():
        t_bundle = t_dir / "html_bundle"
        t_bundle.mkdir(parents=True, exist_ok=True)
        for fp in s_bundle.rglob("*"):
            if not fp.is_file():
                continue
            rel = fp.relative_to(s_bundle)
            dest = t_bundle / rel
            if dest.exists():
                dest = t_bundle / f"{rel.stem}_合并{rel.suffix}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fp, dest)
        html_files = sorted(
            str(p.relative_to(t_bundle)).replace("\\", "/")
            for p in t_bundle.rglob("*")
            if p.is_file() and p.suffix.lower() in (".html", ".htm")
        )
        target["html_files"] = html_files
        if html_files and (not target.get("html_entry") or target["html_entry"] not in html_files):
            target["html_entry"] = _pick_entry_html(html_files)

    # 2. Merge audio if target has none
    if not target.get("audio_file") and source.get("audio_file"):
        src_audio = s_dir / source["audio_file"]
        if src_audio.exists():
            shutil.copy2(src_audio, t_dir / source["audio_file"])
            target["audio_file"] = source["audio_file"]
            target["duration"] = source.get("duration", 0)

    # 3. Merge segments & speakers
    if not target.get("segments") and source.get("segments"):
        target["segments"] = source["segments"]
        target["speaker_names"] = source.get("speaker_names", {})
        target["chapters"] = target.get("chapters") or source.get("chapters", [])
    elif target.get("segments") and source.get("segments"):
        t_segs = target["segments"]
        offset = float(target.get("duration") or (t_segs[-1].get("end", 0) if t_segs else 0))
        appended = []
        for seg in source["segments"]:
            s_copy = dict(seg)
            s_copy["start"] = round(float(seg.get("start", 0)) + offset, 2)
            s_copy["end"] = round(float(seg.get("end", 0)) + offset, 2)
            appended.append(s_copy)
        combined = t_segs + appended
        for idx, seg in enumerate(combined):
            seg["id"] = f"seg-{idx + 1}"
        target["segments"] = combined
        t_spk = target.setdefault("speaker_names", {})
        for spk_k, spk_v in (source.get("speaker_names") or {}).items():
            if spk_k not in t_spk:
                t_spk[spk_k] = spk_v
        if source.get("chapters"):
            t_ch = target.setdefault("chapters", [])
            for ch in source["chapters"]:
                t_ch.append({"title": ch.get("title", ""), "start": round(float(ch.get("start", 0)) + offset, 2)})

    # 4. Merge summaries, action_items, tags, notes, mindmap, search_text
    t_sums = target.setdefault("summaries", {})
    for k, v in (source.get("summaries") or {}).items():
        if v and not t_sums.get(k):
            t_sums[k] = v
    if source.get("action_items"):
        target["action_items"] = (target.get("action_items") or []) + source["action_items"]
    merged_tags = list(dict.fromkeys((target.get("tags") or []) + (source.get("tags") or [])))
    target["tags"] = merged_tags
    if (source.get("notes") or "").strip():
        sep = "\n\n--- 合并自：" + source.get("title", "") + " ---\n" if (target.get("notes") or "").strip() else ""
        target["notes"] = ((target.get("notes") or "") + sep + source["notes"]).strip()
    if (not target.get("mindmap") or not target["mindmap"].get("children")) and source.get("mindmap"):
        target["mindmap"] = source["mindmap"]
    target["search_text"] = ((target.get("search_text") or "") + "\n\n" + (source.get("search_text") or "")).strip()[:200000]
    if target.get("audio_file"):
        target["source_type"] = "audio"

    save_meeting(target_id, target)
    if s_dir.exists():
        shutil.rmtree(s_dir)
    _job_status.pop(source_id, None)
    return {"ok": True, "meeting": target}


class RetranscribeRequest(BaseModel):
    whisper_model: str = ""
    enable_diarization: bool = True
    auto_analyze: bool = True


@app.post("/api/meetings/{meeting_id}/retranscribe")
def api_retranscribe_meeting(meeting_id: str, background_tasks: BackgroundTasks, body: Optional[RetranscribeRequest] = None):
    req = body or RetranscribeRequest()
    m = load_meeting(meeting_id)
    audio_file = m.get("audio_file")
    if not audio_file:
        raise HTTPException(status_code=400, detail="该记录没有原始录音文件，无法重新转写")
    audio_path = meeting_dir(meeting_id) / audio_file
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="原始录音文件不存在")

    cfg = load_config()
    cached = _list_cached_whisper_models()
    chosen_model = req.whisper_model.strip() or (cached[0] if cached else cfg.get("whisper_model", "small"))
    m["status"] = "processing"
    m.pop("error_message", None)
    save_meeting(meeting_id, m)
    _start_meeting_job(meeting_id, "retranscribe", f"准备使用 {chosen_model} 重新转写...", progress=5)
    _bg_executor.submit(process_meeting_job, meeting_id, audio_path, req.enable_diarization, chosen_model, req.auto_analyze)
    return {"ok": True, "id": meeting_id, "status": "processing", "whisper_model": chosen_model}


# ---- AI Analysis & Chat APIs ----
class AnalyzeRequest(BaseModel):
    template_key: str = "auto"
    custom_prompt: Optional[str] = None
    depth: Optional[str] = None
    minutes_only: bool = False


class RegenerateMindmapRequest(BaseModel):
    depth: Optional[str] = None


@app.post("/api/meetings/{meeting_id}/regenerate-mindmap")
def api_regenerate_mindmap(meeting_id: str, body: Optional[RegenerateMindmapRequest] = None):
    """Regenerate only the mindmap for a meeting without touching minutes or HTML."""
    m = load_meeting(meeting_id)
    cfg = load_config()
    if not _has_llm_configured(cfg):
        raise HTTPException(status_code=400, detail="请先配置大模型 API Key")
    t0 = time.time()
    eff_depth = ((body.depth if body else None) or cfg.get("analysis_depth") or "standard").strip().lower()
    use_deep = eff_depth == "deep"
    task_kind = "primary" if use_deep else "fast"
    tmode = "enabled" if use_deep else "disabled"

    tpl_key = m.get("active_template") or "auto"
    summary_md = str((m.get("summaries") or {}).get(tpl_key) or "").strip()
    if not summary_md and m.get("summaries"):
        summary_md = str(next((v for v in m["summaries"].values() if str(v).strip()), "")).strip()
    source_text = summary_md[:16000] if summary_md else build_transcript_text(m, max_chars=16000, include_notes=True)
    if not source_text:
        raise HTTPException(status_code=400, detail="当前记录暂无纪要或逐字稿内容，无法生成导图")

    arch = detect_meeting_archetype(m.get("title", ""), m.get("category", ""), m.get("segments"))
    title = (m.get("title") or "会议主题").strip()
    sys_msg = (
        "你是企业级思维导图架构师。请严格根据下方会议内容提炼 1 个 JSON 对象：{\"mindmap\": {\"title\": \"...\", \"children\": [...]}}。\n"
        "字符串值内部如需引号统一用中文直角引号「」，严禁未转义英文双引号。\n"
        + _skill_cards("mindmap", arch["key"])
    )
    usr_msg = (
        f"【会议标题】{title}\n"
        f"【推荐一级分支骨架（3–5 个一级分支）】{arch['mindmap_skeleton']}\n"
        "【要求】最多 3 层（中心主题 → 一级分支 → 二级/三级要点），叶节点精炼到 10–25 字，保留关键数字与 [MM:SS] 锚点。\n\n"
        f"【内容依据】\n{source_text}"
    )
    try:
        raw, used_model = _call_llm_with_fallback(
            [{"role": "system", "content": sys_msg}, {"role": "user", "content": usr_msg}],
            cfg=cfg,
            task_kind=task_kind,
            temperature=0.15,
            max_tokens=4096,
            json_mode=True,
            thinking_mode=tmode,
        )
        parsed = _extract_json_block(raw)
        mm = parsed.get("mindmap") if isinstance(parsed, dict) and isinstance(parsed.get("mindmap"), dict) else parsed
        if not isinstance(mm, dict) or len(mm.get("children") or []) < 2:
            raise ValueError("模型返回的导图分支不足，请重试")
        m["mindmap"] = mm
        m["mindmap_mode"] = "ai"
        m.pop("struct_error", None)
        enforce_v2_quality_gates(m)
        save_meeting(meeting_id, m)
        return {
            "ok": True,
            "meeting": m,
            "model": used_model,
            "elapsed_sec": round(time.time() - t0, 1),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"导图重新生成失败：{exc}")


@app.post("/api/meetings/{meeting_id}/analyze")
def api_analyze_meeting(meeting_id: str, body: AnalyzeRequest):
    m = load_meeting(meeting_id)
    try:
        analysis = run_ai_analysis(
            m,
            template_key=body.template_key,
            custom_prompt=body.custom_prompt or "",
            depth=body.depth or "",
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    if analysis.get("abstract"):
        m["abstract"] = analysis["abstract"]
    new_chapters = analysis.get("chapters") or []
    old_chapters = m.get("chapters") or []
    if new_chapters and (not old_chapters or len(new_chapters) >= len(old_chapters) or any(c.get("start", 0) > 0 for c in new_chapters)):
        m["chapters"] = new_chapters
    if analysis.get("mindmap") and analysis["mindmap"].get("children"):
        m["mindmap"] = analysis["mindmap"]
    elif not m.get("mindmap") and analysis.get("mindmap"):
        m["mindmap"] = analysis["mindmap"]

    new_actions = analysis.get("action_items") or []
    old_actions = m.get("action_items") or []
    if new_actions:
        if any(it.get("done") for it in old_actions):
            existing_keys = {re.sub(r"\s+", "", str(it.get("task", ""))) for it in old_actions}
            merged_actions = list(old_actions)
            for it in new_actions:
                k = re.sub(r"\s+", "", str(it.get("task", "")))
                if k and k not in existing_keys:
                    merged_actions.append(it)
                    existing_keys.add(k)
            m["action_items"] = merged_actions
        else:
            m["action_items"] = new_actions
    if analysis.get("tags") and not m.get("tags"):
        m["tags"] = analysis["tags"]
    arch_key = analysis.get("archetype") or detect_meeting_archetype(m.get("title", ""), m.get("category", ""), m.get("segments"))["key"]
    m["archetype"] = arch_key
    m["archetype_reason"] = analysis.get("archetype_reason", "")
    m["transcript_source"] = analysis.get("transcript_source") or _resolve_transcript_source(m)
    m.setdefault("summaries", {})[body.template_key] = analysis.get("summary_markdown", "")
    m["active_template"] = body.template_key
    enforce_v2_quality_gates(m)
    save_meeting(meeting_id, m)
    return m


@app.post("/api/meetings/{meeting_id}/analyze/stream")
def api_analyze_meeting_stream(meeting_id: str, body: AnalyzeRequest):
    """Stream Markdown minutes generation in real time using step-scoped skill cards, then extract structured metadata & mindmap."""
    m = load_meeting(meeting_id)
    arch, tpl_key, tpl = _resolve_minutes_template(m, body.template_key or "auto")
    src_type = _resolve_transcript_source(m)
    cfg = load_config()
    effective_custom = (body.custom_prompt or "").strip() or (cfg.get("custom_prompt") or "").strip()

    if not _has_llm_configured(cfg):
        analysis = generate_offline_fallback_analysis(m, tpl_key)
        m.setdefault("summaries", {})[tpl_key] = analysis.get("summary_markdown", "")
        m["active_template"] = tpl_key
        m["archetype"] = arch["key"]
        m["archetype_reason"] = arch.get("route_reason", "")
        m["transcript_source"] = src_type
        m["mindmap_mode"] = "simplified"
        if analysis.get("abstract"):
            m["abstract"] = analysis["abstract"]
        if analysis.get("chapters"):
            m["chapters"] = analysis["chapters"]
        if analysis.get("mindmap"):
            m["mindmap"] = analysis["mindmap"]
        if analysis.get("action_items"):
            m["action_items"] = analysis["action_items"]
        enforce_v2_quality_gates(m)
        save_meeting(meeting_id, m)

        def _fallback_stream() -> Iterator[str]:
            md = analysis.get("summary_markdown", "")
            yield f"data: {json.dumps({'type': 'delta', 'content': md}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'meeting': m}, ensure_ascii=False)}\n\n"

        return StreamingResponse(_fallback_stream(), media_type="text/event-stream")

    transcript_text = build_transcript_text(m, max_chars=90000, include_notes=True)
    if not transcript_text:
        raise HTTPException(status_code=400, detail="当前记录暂无可供分析的转写、文档或笔记内容")

    md_messages = _build_minutes_messages(m, arch, tpl, src_type, effective_custom, transcript_text)

    def _event_stream() -> Iterator[str]:
        parts: List[str] = []
        idx = 0
        cond = job["cond"]
        while True:
            with cond:
                while idx >= len(job["stream_chunks"]) and job["status"] == "running":
                    cond.wait(timeout=1.0)
                pending_chunks = job["stream_chunks"][idx:]
                idx = len(job["stream_chunks"])
                cur_status = job["status"]
                cur_err = job["error"]
                cur_res = job["result_meeting"]
            for ch in pending_chunks:
                yield f"data: {json.dumps({'type': 'delta', 'content': ch}, ensure_ascii=False)}\n\n"
            if cur_status != "running":
                if cur_status == "completed":
                    yield f"data: {json.dumps({'type': 'done', 'meeting': cur_res or load_meeting(meeting_id)}, ensure_ascii=False)}\n\n"
                else:
                    yield f"data: {json.dumps({'type': 'error', 'detail': cur_err or '分析失败'}, ensure_ascii=False)}\n\n"
                break

    active_mdl = str(cfg.get("model") or "")
    eff_depth = (body.depth or cfg.get("analysis_depth") or "standard").strip().lower()
    tmode = "enabled" if eff_depth == "deep" else "disabled"
    depth_label = "深度思考" if eff_depth == "deep" else "标准极速"
    job = _start_meeting_job(
        meeting_id,
        "analyze_minutes",
        f"正在调用 {active_mdl or '大模型'}（{depth_label}）提炼结构化纪要...",
        progress=20,
        model=active_mdl,
    )

    def _analyze_bg_worker():
        parts_local: List[str] = []
        cond = job["cond"]
        try:
            for chunk in _call_llm_stream_with_fallback(
                md_messages,
                cfg=cfg,
                task_kind="primary",
                max_tokens=8192,
                thinking_mode=tmode,
            ):
                if _is_job_cancelled(meeting_id):
                    return
                if chunk:
                    parts_local.append(chunk)
                    with cond:
                        job["stream_chunks"].append(chunk)
                        cond.notify_all()
            summary_md = "".join(parts_local).strip()
            if not summary_md:
                _finish_meeting_job(meeting_id, status="error", progress=100, stage="模型未返回有效纪要内容", error="模型未返回有效纪要内容")
                return

            latest = load_meeting(meeting_id)
            latest.setdefault("summaries", {})[tpl_key] = summary_md
            latest["active_template"] = tpl_key
            latest["archetype"] = arch["key"]
            latest["archetype_reason"] = arch.get("route_reason", "")
            latest["transcript_source"] = src_type
            save_meeting(meeting_id, latest)

            if body.minutes_only:
                enforce_v2_quality_gates(latest)
                save_meeting(meeting_id, latest)
                _finish_meeting_job(
                    meeting_id,
                    status="completed",
                    progress=100,
                    stage="纪要已重新生成",
                    result_meeting=latest,
                    step_updates={"minutes": "done"},
                )
                return

            if _is_job_cancelled(meeting_id):
                return
            fast_mdl = str(_resolve_task_cfg(cfg, "fast").get("model") or active_mdl)
            _update_meeting_job(
                meeting_id,
                progress=78,
                stage=f"正用 {fast_mdl} 提取摘要、待办与导图...",
                step_updates={"minutes": "done", "struct": "running"},
                model=fast_mdl,
            )

            def _struct_progress(chars_len: int, cur_mdl: str) -> None:
                if _is_job_cancelled(meeting_id):
                    return
                if chars_len > 0:
                    msg = f"正用 {cur_mdl} 提取待办与导图（已生成 {chars_len} 字）..."
                else:
                    msg = f"正用 {cur_mdl} 提取摘要、待办与导图..."
                _update_meeting_job(meeting_id, progress=78, stage=msg, model=cur_mdl)

            norm, mindmap_mode, struct_err = _extract_structured_data(
                latest, summary_md, arch, src_type, cfg, progress_cb=_struct_progress
            )
            latest = load_meeting(meeting_id)
            latest.setdefault("summaries", {})[tpl_key] = summary_md
            if norm.get("abstract"):
                latest["abstract"] = norm["abstract"]
            if norm.get("chapters"):
                latest["chapters"] = norm["chapters"]
            if norm.get("tags") and not latest.get("tags"):
                latest["tags"] = norm["tags"]
            if norm.get("mindmap"):
                latest["mindmap"] = norm["mindmap"]
            latest["mindmap_mode"] = mindmap_mode
            if struct_err:
                latest["struct_error"] = struct_err
            else:
                latest.pop("struct_error", None)
            if isinstance(norm.get("report_data"), dict):
                latest["report_data"] = norm["report_data"]
            new_acts = norm.get("action_items") or []
            if isinstance(new_acts, list) and new_acts:
                old_acts = latest.get("action_items") or []
                if any(isinstance(it, dict) and it.get("done") for it in old_acts):
                    existing_keys = {re.sub(r"\s+", "", str(it.get("task", ""))) for it in old_acts if isinstance(it, dict)}
                    merged = list(old_acts)
                    for it in new_acts:
                        if isinstance(it, dict):
                            k = re.sub(r"\s+", "", str(it.get("task", "")))
                            if k and k not in existing_keys:
                                merged.append(it)
                                existing_keys.add(k)
                    latest["action_items"] = merged
                else:
                    latest["action_items"] = new_acts

            enforce_v2_quality_gates(latest)
            save_meeting(meeting_id, latest)

            if _is_job_cancelled(meeting_id):
                return

            # Step 3: Automatically sync & regenerate interactive HTML report together with minutes & mindmap
            _update_meeting_job(
                meeting_id,
                progress=86,
                stage=f"正在调用 {active_mdl or '大模型'} 同步生成交互式 HTML 报告...",
                step_updates={"minutes": "done", "struct": "done", "html": "running"},
            )
            try:
                bundle_dir = meeting_dir(meeting_id) / "html_bundle"
                bundle_dir.mkdir(parents=True, exist_ok=True)
                safe_title = re.sub(r'[\\/:*?"<>|\s]+', "_", (latest.get("title") or "会议纪要").strip()).strip("_")[:48] or "会议纪要"
                try:
                    report_html, arch_h, gen_mode = generate_ai_html_report(latest, tpl_key, custom_prompt=effective_custom)
                    report_name = f"{safe_title}-{arch_h['report_suffix']}.html"
                    if gen_mode.startswith("template-fallback:"):
                        gen_mode = "template"
                except Exception as html_err:
                    print(f"[analyze-auto-html warn] {html_err}", file=sys.stderr, flush=True)
                    report_html = _extract_html_document(_build_static_fallback_html(latest, tpl_key), transcript_source=src_type)
                    report_name = "会议纪要报告.html"
                    gen_mode = "offline-fallback"
                if not _is_job_cancelled(meeting_id):
                    (bundle_dir / report_name).write_text(report_html, encoding="utf-8")
                    html_files = sorted(
                        str(p.relative_to(bundle_dir)).replace("\\", "/")
                        for p in bundle_dir.rglob("*")
                        if p.is_file() and p.suffix.lower() in (".html", ".htm")
                    )
                    latest = load_meeting(meeting_id)
                    latest["html_files"] = html_files
                    latest["html_entry"] = report_name
                    latest["html_archetype"] = arch["key"]
                    latest["html_generation_mode"] = gen_mode
                    enforce_v2_quality_gates(latest, html_text=report_html)
                    save_meeting(meeting_id, latest)
            except Exception as sync_err:
                print(f"[analyze-html-sync warn] {sync_err}", file=sys.stderr, flush=True)

            _finish_meeting_job(meeting_id, status="completed", progress=100, stage="AI 纪要、思维导图与 HTML 报告已同步更新", result_meeting=latest)
        except Exception as e:
            _finish_meeting_job(meeting_id, status="error", progress=100, stage=f"AI 分析失败：{e}", error=str(e))

    _bg_executor.submit(_analyze_bg_worker)

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class AnalyzeSectionRequest(BaseModel):
    section_title: str
    custom_prompt: str = ""


def _replace_summary_section(summary_md: str, section_title: str, new_content: str) -> Optional[str]:
    """用新内容替换纪要中指定小节（从该标题行到下一个标题行之间），找不到返回 None。"""
    lines = summary_md.splitlines()
    needle = section_title.strip().lstrip("#").strip()
    start = None
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("#") and needle and needle in s:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].strip().startswith("#"):
            end = j
            break
    new_lines = new_content.strip().splitlines()
    return "\n".join(lines[:start] + new_lines + lines[end:])


@app.post("/api/meetings/{meeting_id}/analyze/section")
def api_analyze_section(meeting_id: str, body: AnalyzeSectionRequest):
    """针对纪要中的某个小节单独重新生成（保留其他小节不变），SSE 流式返回。"""
    m = load_meeting(meeting_id)
    if not m:
        raise HTTPException(status_code=404, detail="会议不存在")
    cfg = load_config()
    if not _has_llm_configured(cfg):
        raise HTTPException(status_code=400, detail="请先在「API 模型配置」中填写 API Key")
    transcript_text = build_transcript_text(m, max_chars=90000, include_notes=True)
    if not transcript_text:
        raise HTTPException(status_code=400, detail="当前记录暂无可供分析的转写内容")
    section_title = (body.section_title or "").strip()
    if not section_title:
        raise HTTPException(status_code=400, detail="缺少要重新生成的小节标题")

    arch = detect_meeting_archetype((m.get("title") or "").strip(), m.get("category", ""), m.get("segments"))
    src_type = _resolve_transcript_source(m)
    policy = _anchor_policy(src_type)
    tpl_key = m.get("active_template") or arch["key"]
    current_summary = (m.get("summaries") or {}).get(tpl_key, "")

    has_time_axis = src_type != "plain_text"
    anchor_rule = (
        f"锚点等级：{policy['tier']}（来源 {src_type}）。关键结论、痛点与拍板决议必须在句尾标注 {policy['format']} 以便溯源。"
        if has_time_axis
        else "锚点等级：无轴（plain_text）。严禁出现任何 [MM:SS] 或 ≈[MM:SS] 时间戳，统一用「段 N」引用原文。"
    )
    sys_content = (
        "你是资深的中文企业会议纪要与管理咨询分析专家。请针对用户指定的小节，基于逐字稿重新生成该小节的 Markdown 内容。\n"
        "要求：1) 保留该小节的标题行（使用 ### 标题，标题文字与用户给的小节标题一致）；"
        "2) 只输出这一小节的内容，不要输出其他小节、不要输出整篇结构、不要输出开头结语；"
        "3) 信息高密度、结论先行；4) 严禁编造未出现的金额、日期、人名、科目编码或操作步骤，不确定项写入该小节内的「待确认」点。"
        + anchor_rule
        + _skill_cards("minutes", arch["key"])
    )
    custom_block = (
        f"\n【用户自定义要求（在安全底线前提下优先满足）】\n{body.custom_prompt.strip()}\n"
        if (body.custom_prompt or "").strip()
        else ""
    )
    messages = [
        {"role": "system", "content": sys_content},
        {
            "role": "user",
            "content": (
                f"【标题】{m.get('title', '')}\n"
                f"【要重新生成的小节标题】{section_title}\n"
                f"【当前纪要全文（仅供上下文参考，便于衔接风格与避免重复）】\n{current_summary[:6000]}\n"
                f"{custom_block}\n"
                f"【逐字稿/资料】\n{transcript_text}"
            ),
        },
    ]

    def _section_stream() -> Iterator[str]:
        parts: List[str] = []
        try:
            for chunk in call_llm_stream(messages, cfg=cfg, max_tokens=4096):
                if chunk:
                    parts.append(chunk)
                    yield f"data: {json.dumps({'type': 'delta', 'content': chunk}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(e)}, ensure_ascii=False)}\n\n"
            return
        new_section = "".join(parts).strip()
        latest = load_meeting(meeting_id)
        if new_section and latest:
            new_summary = _replace_summary_section(current_summary, section_title, new_section)
            if new_summary:
                latest.setdefault("summaries", {})[tpl_key] = new_summary
                enforce_v2_quality_gates(latest)
                save_meeting(meeting_id, latest)
        yield f"data: {json.dumps({'type': 'done', 'section_title': section_title, 'section_md': new_section, 'meeting': load_meeting(meeting_id)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _section_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class ChatRequest(BaseModel):
    question: str
    history: List[Dict[str, str]] = []
    scope: str = "current"


_DUAL_ROUTE_CHAT_GUIDE = (
    "【双路线回答策略】\n"
    "1. 资料问答与二次加工（涉及会议/文档中的具体事实、数据、流程、人物观点，或基于资料写汇报/邮件/待办）："
    "严格以提供的逐字稿、纪要与笔记为核心依据，引用关键原话尽量标注时间戳（如 [05:12]；多记录时注明《记录标题》）；"
    "资料中未出现的具体事实、数字或决策如实说明，绝不编造。\n"
    "2. 通用探讨、行业建议与工作台答疑（通用常识、概念解释、管理/业务方法论建议，或询问工作台功能、模型切换、HTML 报告生成耗时等）："
    "直接结合专业知识自然回答，不要生硬地回复「会议中未讨论过」；若在会议原文基础上做延伸建议，简明区分「会议原文」与「补充建议」即可。"
)


def _build_chat_system_prompt(base_meeting: Dict[str, Any], scope: str, question: str) -> str:
    norm_scope = scope if scope in ("current", "category", "all") else "current"
    if norm_scope == "current":
        transcript = build_transcript_text(base_meeting, max_chars=90000, include_notes=True)
        body_ctx = transcript or "（当前记录暂无转写、文档或笔记内容；如用户询问通用问题或工作台使用可直接回答。）"
        return (
            "你是「录音助手」工作台的智能协作助手。\n"
            f"{_DUAL_ROUTE_CHAT_GUIDE}\n\n"
            f"【当前记录标题】{base_meeting.get('title', '')}\n【资料与笔记内容】\n{body_ctx}"
        )

    target_cat = (base_meeting.get("category") or "").strip()
    candidates: List[Dict[str, Any]] = []
    if MEETINGS_DIR.exists():
        for d in MEETINGS_DIR.iterdir():
            if not d.is_dir():
                continue
            meta = d / "meeting.json"
            if not meta.exists():
                continue
            try:
                rec = json.loads(meta.read_text(encoding="utf-8"))
            except Exception:
                continue
            if norm_scope == "category" and (rec.get("category") or "").strip() != target_cat:
                continue
            candidates.append(rec)

    if not candidates:
        candidates = [base_meeting]

    # Keyword relevance + recency scoring, keeping current meeting first
    q_clean = re.sub(r"[^\w\u4e00-\u9fff]+", " ", question).strip().lower()
    tokens = [t for t in q_clean.split() if len(t) >= 2]
    if not tokens and len(q_clean) >= 2:
        tokens = [q_clean[i : i + 2] for i in range(0, min(len(q_clean) - 1, 16), 2)]

    base_id = base_meeting.get("id")
    scored: List[tuple[int, str, Dict[str, Any]]] = []
    for rec in candidates:
        is_base = 1 if rec.get("id") == base_id else 0
        blob = " ".join([
            str(rec.get("title") or ""),
            str(rec.get("category") or ""),
            " ".join(rec.get("tags") or []),
            str(rec.get("notes") or ""),
            " ".join(str(v) for v in (rec.get("summaries") or {}).values()),
            str(rec.get("search_text") or "")[:3000],
        ]).lower()
        hits = sum(blob.count(tok) for tok in tokens)
        score = (10000 if is_base else 0) + hits
        scored.append((score, str(rec.get("created_at") or ""), rec))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    picked = [item[2] for item in scored[:15]]

    total_budget = 90000
    per_budget = max(2500, total_budget // max(1, len(picked)))
    blocks: List[str] = []
    for rec in picked:
        title = rec.get("title") or "未命名记录"
        cat = rec.get("category") or "未分类"
        dt = (rec.get("meeting_date") or rec.get("created_at") or "")[:10]
        summaries = rec.get("summaries") or {}
        sum_txt = summaries.get(rec.get("active_template") or "efficient") or next(iter(summaries.values()), "")
        notes_txt = (rec.get("notes") or "").strip()
        actions = rec.get("action_items") or []
        act_lines = []
        for it in actions[:15]:
            if isinstance(it, dict):
                mark = "✓" if it.get("done") else "○"
                owner = f"({it.get('owner')})" if it.get("owner") else ""
                act_lines.append(f"  {mark} {it.get('task', '')}{owner}")
        raw_body = build_transcript_text(rec, max_chars=max(1200, per_budget - len(str(sum_txt)) - 400), include_notes=False)
        sec_parts = [f"=== 记录《{title}》 | 分组：{cat} | 日期：{dt} ==="]
        if sum_txt:
            sec_parts.append(f"【AI 纪要】\n{str(sum_txt)[:3000]}")
        if act_lines:
            sec_parts.append("【待办事项】\n" + "\n".join(act_lines))
        if notes_txt:
            sec_parts.append(f"【补充笔记】\n{notes_txt[:1500]}")
        if raw_body:
            sec_parts.append(f"【逐字稿/原文节选】\n{raw_body[:per_budget]}")
        block = "\n".join(sec_parts)
        blocks.append(block[:per_budget + 800])

    joined = "\n\n".join(blocks).strip()
    if not joined:
        raise HTTPException(status_code=400, detail="当前范围下暂无可供检索问答的会议或文档内容")

    scope_desc = f"分组「{target_cat}」下的 {len(picked)} 条记录" if norm_scope == "category" else f"全工作台最相关的 {len(picked)} 条记录"
    return (
        f"你是「录音助手」工作台的个人知识库与会议协作助手。当前检索范围为{scope_desc}。\n"
        f"{_DUAL_ROUTE_CHAT_GUIDE}\n\n"
        f"{joined}"
    )


@app.post("/api/meetings/{meeting_id}/chat")
def api_chat_meeting(meeting_id: str, body: ChatRequest):
    question = (body.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="请输入你想提问的内容")
    m = load_meeting(meeting_id)
    sys_prompt = _build_chat_system_prompt(m, body.scope, question)
    messages = [{"role": "system", "content": sys_prompt}]
    for turn in body.history[-6:]:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": question})
    try:
        answer, _ = _call_llm_with_fallback(messages, task_kind="fast", max_tokens=2048, thinking_mode="disabled")
        hist = list(m.get("chat_history") or [])
        hist.append({"role": "user", "content": question})
        hist.append({"role": "assistant", "content": answer})
        m["chat_history"] = hist[-40:]
        save_meeting(meeting_id, m)
        return {"answer": answer, "chat_history": m["chat_history"]}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/meetings/{meeting_id}/chat/stream")
def api_chat_meeting_stream(meeting_id: str, body: ChatRequest):
    question = (body.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="请输入你想提问的内容")
    m = load_meeting(meeting_id)
    sys_prompt = _build_chat_system_prompt(m, body.scope, question)
    messages = [{"role": "system", "content": sys_prompt}]
    for turn in body.history[-6:]:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": question})

    def _event_stream() -> Iterator[str]:
        parts: List[str] = []
        try:
            for chunk in _call_llm_stream_with_fallback(messages, task_kind="fast", max_tokens=2048, thinking_mode="disabled"):
                if chunk:
                    parts.append(chunk)
                    yield f"data: {json.dumps({'type': 'delta', 'content': chunk}, ensure_ascii=False)}\n\n"
            answer = "".join(parts).strip()
            if not answer:
                yield f"data: {json.dumps({'type': 'error', 'detail': '模型未返回有效文本内容'}, ensure_ascii=False)}\n\n"
                return
            latest = load_meeting(meeting_id)
            hist = list(latest.get("chat_history") or [])
            hist.append({"role": "user", "content": question})
            hist.append({"role": "assistant", "content": answer})
            latest["chat_history"] = hist[-40:]
            save_meeting(meeting_id, latest)
            yield f"data: {json.dumps({'type': 'done', 'answer': answer, 'chat_history': latest['chat_history']}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.delete("/api/meetings/{meeting_id}/chat")
def api_clear_chat_meeting(meeting_id: str):
    m = load_meeting(meeting_id)
    m["chat_history"] = []
    save_meeting(meeting_id, m)
    return {"ok": True}


# ---- Export APIs ----
@app.get("/api/meetings/{meeting_id}/export/docx")
def api_export_docx(meeting_id: str, template_key: Optional[str] = None, include_transcript: bool = True):
    m = load_meeting(meeting_id)
    raw = export_meeting_docx(m, template_key=template_key, include_transcript=include_transcript)
    safe_name = re.sub(r'[\\/:*?"<>|]', "_", m.get("title", "meeting"))
    from urllib.parse import quote

    return Response(
        content=raw,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe_name + '.docx')}"},
    )


@app.get("/api/meetings/{meeting_id}/export/md")
def api_export_md(meeting_id: str, template_key: Optional[str] = None):
    m = load_meeting(meeting_id)
    md_text = export_meeting_markdown(m, template_key=template_key)
    safe_name = re.sub(r'[\\/:*?"<>|]', "_", m.get("title", "meeting"))
    from urllib.parse import quote

    return Response(
        content=md_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe_name + '.md')}"},
    )


@app.get("/api/meetings/{meeting_id}/export/mm")
def api_export_mm(meeting_id: str):
    m = load_meeting(meeting_id)
    mm_bytes = export_mindmap_mm(m)
    safe_name = re.sub(r'[\\/:*?"<>|]', "_", m.get("title", "mindmap"))
    from urllib.parse import quote

    return Response(
        content=mm_bytes,
        media_type="application/xml; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe_name + '.mm')}"},
    )


# ---- Global Multi-Meeting AI Chat Center (data/chats.json) ----
def _load_chats() -> List[Dict[str, Any]]:
    with _chats_lock:
        if not CHATS_PATH.exists():
            return []
        try:
            data = json.loads(CHATS_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []


def _save_chats(chats: List[Dict[str, Any]]) -> None:
    with _chats_lock:
        tmp = CHATS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(chats, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CHATS_PATH)


class GlobalChatCreate(BaseModel):
    title: str = "新对话"
    mounted_ids: List[str] = []
    mounted_categories: List[str] = []


class GlobalChatPatch(BaseModel):
    title: Optional[str] = None
    mounted_ids: Optional[List[str]] = None
    mounted_categories: Optional[List[str]] = None


class GlobalChatStreamReq(BaseModel):
    question: str
    mounted_ids: Optional[List[str]] = None
    mounted_categories: Optional[List[str]] = None


@app.get("/api/chats")
def api_list_chats():
    chats = _load_chats()
    chats.sort(key=lambda c: c.get("updated_at", ""), reverse=True)
    return {
        "chats": [
            {
                "id": c.get("id"),
                "title": c.get("title", "新对话"),
                "mounted_ids": c.get("mounted_ids") or [],
                "mounted_categories": c.get("mounted_categories") or [],
                "message_count": len(c.get("messages") or []),
                "updated_at": c.get("updated_at", ""),
            }
            for c in chats
        ]
    }


@app.post("/api/chats")
def api_create_chat(body: GlobalChatCreate):
    chats = _load_chats()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    chat = {
        "id": "chat_" + uuid.uuid4().hex[:10],
        "title": (body.title or "新对话").strip()[:40] or "新对话",
        "mounted_ids": list(dict.fromkeys(body.mounted_ids or [])),
        "mounted_categories": list(dict.fromkeys(body.mounted_categories or [])),
        "messages": [],
        "updated_at": now_str,
    }
    chats.insert(0, chat)
    _save_chats(chats)
    return chat


@app.get("/api/chats/{chat_id}")
def api_get_chat(chat_id: str):
    for c in _load_chats():
        if c.get("id") == chat_id:
            return c
    raise HTTPException(status_code=404, detail="对话不存在")


@app.patch("/api/chats/{chat_id}")
def api_patch_chat(chat_id: str, body: GlobalChatPatch):
    chats = _load_chats()
    for c in chats:
        if c.get("id") == chat_id:
            if body.title is not None:
                c["title"] = body.title.strip()[:40] or c.get("title", "新对话")
            if body.mounted_ids is not None:
                c["mounted_ids"] = list(dict.fromkeys(body.mounted_ids))
            if body.mounted_categories is not None:
                c["mounted_categories"] = list(dict.fromkeys(body.mounted_categories))
            c["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _save_chats(chats)
            return c
    raise HTTPException(status_code=404, detail="对话不存在")


@app.delete("/api/chats/{chat_id}")
def api_delete_chat(chat_id: str):
    chats = _load_chats()
    next_chats = [c for c in chats if c.get("id") != chat_id]
    _save_chats(next_chats)
    return {"ok": True}


def _collect_mounted_meetings(mounted_ids: List[str], mounted_categories: List[str], question: str) -> List[Dict[str, Any]]:
    all_recs: List[Dict[str, Any]] = []
    if MEETINGS_DIR.exists():
        for d in MEETINGS_DIR.iterdir():
            meta = d / "meeting.json"
            if not meta.exists():
                continue
            try:
                all_recs.append(json.loads(meta.read_text(encoding="utf-8")))
            except Exception:
                continue

    id_set = set(mounted_ids or [])
    cat_set = set(mounted_categories or [])
    if id_set or cat_set:
        picked = [r for r in all_recs if r.get("id") in id_set or (r.get("category") or "") in cat_set]
        picked.sort(key=lambda r: (r.get("meeting_date") or r.get("created_at") or ""), reverse=True)
        return picked[:20]

    q_clean = re.sub(r"[^\w\u4e00-\u9fff]+", " ", question).strip().lower()
    tokens = [t for t in q_clean.split() if len(t) >= 2]
    if not tokens and len(q_clean) >= 2:
        tokens = [q_clean[i : i + 2] for i in range(0, min(len(q_clean) - 1, 16), 2)]
    scored = []
    for rec in all_recs:
        blob = " ".join([
            str(rec.get("title") or ""),
            str(rec.get("category") or ""),
            " ".join(rec.get("tags") or []),
            str(rec.get("notes") or ""),
            " ".join(str(v) for v in (rec.get("summaries") or {}).values()),
            str(rec.get("search_text") or "")[:3000],
        ]).lower()
        hits = sum(blob.count(tok) for tok in tokens)
        scored.append((hits, str(rec.get("meeting_date") or rec.get("created_at") or ""), rec))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [x[2] for x in scored[:12]]


@app.post("/api/chats/{chat_id}/stream")
def api_stream_global_chat(chat_id: str, body: GlobalChatStreamReq):
    question = (body.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="请输入你想提问的内容")

    chats = _load_chats()
    target_chat = next((c for c in chats if c.get("id") == chat_id), None)
    if not target_chat:
        raise HTTPException(status_code=404, detail="对话不存在")

    m_ids = body.mounted_ids if body.mounted_ids is not None else (target_chat.get("mounted_ids") or [])
    m_cats = body.mounted_categories if body.mounted_categories is not None else (target_chat.get("mounted_categories") or [])
    picked = _collect_mounted_meetings(m_ids, m_cats, question)
    if not picked:
        raise HTTPException(status_code=400, detail="当前工作台或所选挂载范围内暂无可用会议/文档资料")

    total_budget = 90000
    per_budget = max(2500, total_budget // max(1, len(picked)))
    blocks: List[str] = []
    for rec in picked:
        title = rec.get("title") or "未命名记录"
        cat = rec.get("category") or "未分类"
        dt = (rec.get("meeting_date") or rec.get("created_at") or "")[:10]
        sums = rec.get("summaries") or {}
        sum_txt = sums.get(rec.get("active_template") or "efficient") or next(iter(sums.values()), "")
        notes_txt = (rec.get("notes") or "").strip()
        acts = rec.get("action_items") or []
        act_lines = []
        for it in acts[:15]:
            if isinstance(it, dict):
                mark = "✓" if it.get("done") else "○"
                owner_str = f"({it.get('owner')})" if it.get("owner") else ""
                act_lines.append(f"  {mark} {it.get('task', '')}{owner_str}")
        raw_body = build_transcript_text(rec, max_chars=max(1200, per_budget - len(str(sum_txt)) - 400), include_notes=False)
        sec_parts = [f"=== 《{title}》 | 分组：{cat} | 日期：{dt} ==="]
        if sum_txt:
            sec_parts.append(f"【AI 纪要】\n{str(sum_txt)[:3500]}")
        if act_lines:
            sec_parts.append("【待办事项】\n" + "\n".join(act_lines))
        if notes_txt:
            sec_parts.append(f"【补充笔记】\n{notes_txt[:1500]}")
        if raw_body:
            sec_parts.append(f"【逐字稿/原文】\n{raw_body[:per_budget]}")
        blocks.append("\n".join(sec_parts)[: per_budget + 800])

    joined = "\n\n".join(blocks).strip()
    scope_note = (
        f"用户已指定挂载 {len(picked)} 条记录"
        if (m_ids or m_cats)
        else f"用户未指定挂载文件，已自动检索全库最相关的 {len(picked)} 条记录"
    )
    messages: List[Dict[str, str]] = [
        {
            "role": "system",
            "content": (
                f"你是「录音助手」工作台的 AI 对话与业务知识库助手。{scope_note}。\n"
                f"{_DUAL_ROUTE_CHAT_GUIDE}\n\n"
                f"{joined or '（当前未挂载或未检索到相关记录，可直接回答通用问题）'}"
            ),
        }
    ]
    for turn in (target_chat.get("messages") or [])[-8:]:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append({"role": "user", "content": question})

    def _event_stream() -> Iterator[str]:
        parts: List[str] = []
        try:
            for chunk in _call_llm_stream_with_fallback(messages, task_kind="fast", max_tokens=2048, thinking_mode="disabled"):
                if chunk:
                    parts.append(chunk)
                    yield f"data: {json.dumps({'type': 'delta', 'content': chunk}, ensure_ascii=False)}\n\n"
            answer = "".join(parts).strip()
            if not answer:
                yield f"data: {json.dumps({'type': 'error', 'detail': '模型未返回有效文本内容'}, ensure_ascii=False)}\n\n"
                return
            all_chats = _load_chats()
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            updated_chat = None
            for c in all_chats:
                if c.get("id") == chat_id:
                    c["mounted_ids"] = list(dict.fromkeys(m_ids))
                    c["mounted_categories"] = list(dict.fromkeys(m_cats))
                    msgs = list(c.get("messages") or [])
                    msgs.append({"role": "user", "content": question, "created_at": now_str})
                    msgs.append({"role": "assistant", "content": answer, "created_at": now_str})
                    c["messages"] = msgs[-40:]
                    if (not c.get("title") or c.get("title") == "新对话") and question:
                        c["title"] = question[:20] + ("…" if len(question) > 20 else "")
                    c["updated_at"] = now_str
                    updated_chat = c
                    break
            if updated_chat is not None:
                _save_chats(all_chats)
            yield f"data: {json.dumps({'type': 'done', 'chat': updated_chat}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---- Stage 2 (P1): Live Recording Assistant & Multimodal Note Images (glm-4v-flash) ----
class LiveAssistRequest(BaseModel):
    transcript: str
    notes: str = ""
    question: str = ""
    mode: str = "qa"  # "qa" | "insight"


@app.post("/api/live-assist/stream")
def api_live_assist_stream(body: LiveAssistRequest):
    transcript = (body.transcript or "").strip()
    notes = (body.notes or "").strip()
    if not transcript and not notes:
        raise HTTPException(status_code=400, detail="当前尚未采集到实时转写文本或现场笔记，请先开始说话")

    recent_txt = transcript[-16000:] if len(transcript) > 16000 else transcript
    if body.mode == "insight":
        messages = [
            {
                "role": "system",
                "content": (
                    "你是一位正在陪跑业务调研与高管会议的资深顾问。请基于下方正在进行的实时转写片段与现场笔记，"
                    "提炼 2-3 条高价值的【实时追问方向 / 隐藏痛点与风险提示】。"
                    "每条请附带对应的 [MM:SS] 时间戳，语言简练犀利、可直接照着提问。"
                ),
            },
            {
                "role": "user",
                "content": f"【实时转写流】\n{recent_txt}\n\n【现场笔记】\n{notes[:2000] or '无'}",
            },
        ]
    else:
        q = (body.question or "").strip()
        if not q:
            raise HTTPException(status_code=400, detail="请输入你想在现场核对或提问的内容")
        messages = [
            {
                "role": "system",
                "content": (
                    "你是现场会议实时助手，采用双路线快速响应：\n"
                    "1. 核对现场原话、数字或已讨论内容时，严格依据下方实时转写与现场笔记，尽量标注 [MM:SS] 时间戳，未提及的事实不编造；\n"
                    "2. 若用户询问背景术语、行业常识、追问建议或通用问题，直接简洁给出实用解答，帮用户临场应对。"
                ),
            },
            {
                "role": "user",
                "content": f"【实时转写流】\n{recent_txt}\n\n【现场笔记】\n{notes[:2000] or '无'}\n\n【现场提问】\n{q}",
            },
        ]

    def _event_stream() -> Iterator[str]:
        parts: List[str] = []
        try:
            for chunk in _call_llm_stream_with_fallback(messages, task_kind="fast", max_tokens=1536, thinking_mode="disabled"):
                if chunk:
                    parts.append(chunk)
                    yield f"data: {json.dumps({'type': 'delta', 'content': chunk}, ensure_ascii=False)}\n\n"
            ans = "".join(parts).strip()
            if not ans:
                yield f"data: {json.dumps({'type': 'error', 'detail': '模型未返回有效文本'}, ensure_ascii=False)}\n\n"
                return
            yield f"data: {json.dumps({'type': 'done', 'answer': ans}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'detail': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _extract_image_caption_vlm(image_bytes: bytes, mime_type: str, context_title: str = "") -> str:
    """Use glm-4v-flash (or configured multimodal model) to extract concise key points from pasted note images."""
    import base64

    cfg = load_config()
    api_key = (cfg.get("api_key") or "").strip()
    base_url = (cfg.get("base_url") or "").strip().rstrip("/")
    if not base_url or (not api_key and "127.0.0.1" not in base_url and "localhost" not in base_url):
        return ""

    vlm_model = "glm-4v-flash" if ("bigmodel.cn" in base_url or cfg.get("provider") == "zhipu") else (cfg.get("model") or "glm-4v-flash")
    b64 = base64.b64encode(image_bytes).decode("ascii")
    url = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": vlm_model,
        "temperature": 0.2,
        "max_tokens": 360,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"这是一张在「{context_title or '会议记录'}」中随手粘贴的截图（可能是 PPT、白板、系统界面或表格）。请用中文简明提炼图中的核心文字、数据指标或流程要点（150字以内，直接列要点）。",
                    },
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                ],
            }
        ],
    }
    try:
        _, body, _ = _http_request_json(
            url,
            method="POST",
            headers=headers,
            data=json.dumps(payload).encode("utf-8"),
            timeout=35,
            cfg=cfg,
        )
        usage = body.get("usage") if isinstance(body, dict) else None
        if isinstance(usage, dict):
            _record_llm_usage(
                provider=str(cfg.get("provider") or "zhipu"),
                model=vlm_model,
                prompt_tokens=int(usage.get("prompt_tokens") or 0),
                completion_tokens=int(usage.get("completion_tokens") or 0),
                total_tokens=int(usage.get("total_tokens") or 0),
            )
        choices = body.get("choices") or []
        if choices and isinstance(choices[0], dict):
            txt = (choices[0].get("message") or {}).get("content") or ""
            return _strip_think_tags(str(txt)).strip()[:400]
    except Exception as e:
        print(f"[vlm] glm-4v-flash caption skipped: {e}")
    return ""


def _vlm_caption_bg(meeting_id: str, fname: str, raw_bytes: bytes, mime: str, title: str) -> None:
    try:
        cap = _extract_image_caption_vlm(raw_bytes, mime, title)
        if not cap:
            return
        with _get_meeting_lock(meeting_id):
            latest = load_meeting(meeting_id)
            changed = False
            for im in latest.get("images") or []:
                if isinstance(im, dict) and im.get("name") == fname:
                    im["caption"] = cap
                    changed = True
                    break
            if changed:
                save_meeting(meeting_id, latest)
    except Exception as e:
        print(f"[vlm-bg warn] {e}", file=sys.stderr, flush=True)


@app.post("/api/meetings/{meeting_id}/images")
async def api_upload_meeting_image(
    meeting_id: str,
    file: UploadFile = File(...),
    timestamp: float = Form(0.0),
    analyze_vlm: bool = Form(True),
    async_vlm: bool = Form(False),
):
    m = load_meeting(meeting_id)
    m_dir = meeting_dir(meeting_id)
    img_dir = m_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="图片内容为空")

    ext = Path(file.filename or "paste.png").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        ext = ".png"
    mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
    fname = f"paste_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}{ext}"
    (img_dir / fname).write_bytes(raw_bytes)

    caption = "" if (not analyze_vlm or async_vlm) else _extract_image_caption_vlm(raw_bytes, mime_map[ext], m.get("title", ""))
    img_meta = {
        "name": fname,
        "timestamp": round(max(0.0, float(timestamp or 0.0)), 2),
        "caption": caption,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    imgs = list(m.get("images") or [])
    imgs.append(img_meta)
    m["images"] = imgs
    save_meeting(meeting_id, m)
    if analyze_vlm and async_vlm:
        _bg_executor.submit(_vlm_caption_bg, meeting_id, fname, raw_bytes, mime_map[ext], m.get("title", ""))
    return {"ok": True, "image": img_meta, "meeting": m}


@app.get("/api/meetings/{meeting_id}/images/{filename:path}")
def api_get_meeting_image(meeting_id: str, filename: str):
    img_dir = (meeting_dir(meeting_id) / "images").resolve()
    target = (img_dir / filename).resolve()
    if not str(target).startswith(str(img_dir)) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="图片不存在")
    return FileResponse(target)


@app.delete("/api/meetings/{meeting_id}/images/{filename:path}")
def api_delete_meeting_image(meeting_id: str, filename: str):
    m = load_meeting(meeting_id)
    img_dir = (meeting_dir(meeting_id) / "images").resolve()
    target = (img_dir / filename).resolve()
    if str(target).startswith(str(img_dir)) and target.exists() and target.is_file():
        target.unlink()
    m["images"] = [im for im in (m.get("images") or []) if isinstance(im, dict) and im.get("name") != filename]
    save_meeting(meeting_id, m)
    return {"ok": True, "meeting": m}


# ---- Stage 3 (P2): Home AI One-Click Organize ----
class AiOrganizeItem(BaseModel):
    id: str
    title: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None


class AiOrganizeApplyReq(BaseModel):
    items: List[AiOrganizeItem]


@app.post("/api/meetings/ai-organize/preview")
def api_ai_organize_preview():
    """Scan uncategorized, untagged, or filename-titled meetings and propose batch cleanup."""
    cats = load_categories()
    candidates: List[Dict[str, Any]] = []
    if MEETINGS_DIR.exists():
        for d in MEETINGS_DIR.iterdir():
            meta = d / "meeting.json"
            if not meta.exists():
                continue
            try:
                m = json.loads(meta.read_text(encoding="utf-8"))
            except Exception:
                continue
            title = (m.get("title") or "").strip()
            cat = (m.get("category") or "").strip()
            tags = m.get("tags") or []
            looks_raw = bool(
                m.get("title_is_filename")
                or title.startswith("现场录音_")
                or re.search(r"\.(m4a|mp3|wav|mp4|html|htm|docx|md|txt)$", title, re.IGNORECASE)
            )
            if looks_raw or not cat or cat == "未分类" or not tags:
                candidates.append(m)

    candidates.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    picked = candidates[:18]
    if not picked:
        return {"suggestions": [], "total_scanned": 0}

    suggestions: List[Dict[str, Any]] = []
    cfg = load_config()
    if _has_llm_configured(cfg):
        try:
            brief_list = []
            for m in picked:
                excerpt = (m.get("abstract") or m.get("search_text") or "")[:360]
                if not excerpt and m.get("segments"):
                    excerpt = " ".join(s.get("text", "") for s in m["segments"][:5])[:360]
                brief_list.append({
                    "id": m.get("id"),
                    "current_title": m.get("title", ""),
                    "current_category": m.get("category", "未分类"),
                    "current_tags": m.get("tags") or [],
                    "excerpt": excerpt,
                })
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "你是个人知识库整理助手。请根据每条会议/文档的当前信息与摘要片段，给出更规范的中文标题、"
                        f"最匹配的分组（必须从以下分组中选择：{', '.join(cats)}）以及 2-3 个简洁标签。"
                        "如果原标题已经很清晰且非文件名，可保留原标题。只输出合法 JSON："
                        '{"suggestions":[{"id":"...","suggested_title":"...","suggested_category":"...","suggested_tags":["标签1","标签2"],"reason":"简短说明"}]}'
                    ),
                },
                {"role": "user", "content": json.dumps(brief_list, ensure_ascii=False)},
            ]
            raw, _ = _call_llm_with_fallback(prompt, cfg=cfg, task_kind="fast", temperature=0.2, max_tokens=2048, json_mode=True, thinking_mode="disabled")
            parsed = _extract_json_block(raw)
            ai_map = {str(it.get("id")): it for it in (parsed.get("suggestions") or []) if isinstance(it, dict) and it.get("id")}
            for m in picked:
                mid = m.get("id")
                ai_it = ai_map.get(mid) or {}
                arch = detect_meeting_archetype(m.get("title", ""), m.get("category", ""))
                s_cat = ai_it.get("suggested_category") if ai_it.get("suggested_category") in cats else (m.get("category") if m.get("category") in cats else arch["category_hint"])
                if s_cat not in cats and cats:
                    s_cat = cats[0]
                s_tags = [str(t).strip() for t in (ai_it.get("suggested_tags") or []) if str(t).strip()][:4]
                if not s_tags:
                    s_tags = m.get("tags") or [arch["category_hint"]]
                suggestions.append({
                    "id": mid,
                    "current_title": m.get("title", ""),
                    "current_category": m.get("category", "未分类"),
                    "current_tags": m.get("tags") or [],
                    "suggested_title": str(ai_it.get("suggested_title") or m.get("title") or "").strip()[:48],
                    "suggested_category": s_cat,
                    "suggested_tags": s_tags,
                    "reason": str(ai_it.get("reason") or "AI 归类建议"),
                })
        except Exception:
            suggestions = []

    if not suggestions:
        for m in picked:
            arch = detect_meeting_archetype(m.get("title", ""), m.get("category", ""))
            s_cat = m.get("category") if (m.get("category") in cats and m.get("category") != "未分类") else (arch["category_hint"] if arch["category_hint"] in cats else (cats[0] if cats else "调研访谈"))
            s_tags = m.get("tags") or [s_cat]
            suggestions.append({
                "id": m.get("id"),
                "current_title": m.get("title", ""),
                "current_category": m.get("category", "未分类"),
                "current_tags": m.get("tags") or [],
                "suggested_title": m.get("title", ""),
                "suggested_category": s_cat,
                "suggested_tags": s_tags,
                "reason": f"按标题特征归入「{s_cat}」",
            })

    return {"suggestions": suggestions, "total_scanned": len(candidates)}


@app.post("/api/meetings/ai-organize/apply")
def api_ai_organize_apply(body: AiOrganizeApplyReq):
    updated = 0
    for item in body.items:
        try:
            m = load_meeting(item.id)
        except HTTPException:
            continue
        changed = False
        if item.title is not None and item.title.strip() and item.title.strip() != m.get("title"):
            m["title"] = item.title.strip()[:80]
            m["title_is_filename"] = False
            changed = True
        if item.category is not None and item.category.strip() and item.category.strip() != m.get("category"):
            m["category"] = item.category.strip()
            changed = True
        if item.tags is not None:
            clean_tags = [str(t).strip() for t in item.tags if str(t).strip()]
            if clean_tags != (m.get("tags") or []):
                m["tags"] = clean_tags
                changed = True
        if changed:
            save_meeting(item.id, m)
            updated += 1
    return {"ok": True, "updated_count": updated}


@app.get("/api/backup/export")
def api_export_full_backup(background_tasks: BackgroundTasks):
    """Export meetings/, categories.json, voiceprints.json, chats.json as a ZIP archive (strictly excluding config.json)."""
    import tempfile
    from urllib.parse import quote

    tmp_fd, tmp_path_str = tempfile.mkstemp(prefix="workbench_backup_", suffix=".zip")
    os.close(tmp_fd)
    tmp_path = Path(tmp_path_str)
    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for single_name in ("categories.json", "voiceprints.json", "chats.json"):
                fp = DATA_DIR / single_name
                if fp.exists() and fp.is_file():
                    zf.write(fp, arcname=single_name)
            if MEETINGS_DIR.exists():
                for fp in MEETINGS_DIR.rglob("*"):
                    if not fp.is_file():
                        continue
                    fname = fp.name
                    if fname == ".DS_Store" or fname == "config.json" or fname.endswith(".tmp") or fname.startswith("._"):
                        continue
                    rel = fp.relative_to(DATA_DIR).as_posix()
                    zf.write(fp, arcname=rel)
    except Exception as e:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"打包全库备份失败: {e}")

    def _cleanup_tmp(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass

    background_tasks.add_task(_cleanup_tmp, tmp_path)
    ts_str = datetime.now().strftime("%Y%m%d_%H%M")
    dl_name = f"录音助手全库备份_{ts_str}.zip"
    return FileResponse(
        path=str(tmp_path),
        media_type="application/zip",
        filename=dl_name,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(dl_name)}"},
    )


if __name__ == "__main__":
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser(description="录音分析助手本地服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args, _ = parser.parse_known_args()
    uvicorn.run(app, host=args.host, port=args.port, reload=False, log_level="warning")
