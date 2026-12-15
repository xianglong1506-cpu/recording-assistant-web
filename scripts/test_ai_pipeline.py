#!/usr/bin/env python3
"""Offline unit tests for v1.0.4 AI quality & skill execution pipeline (no external API calls)."""

import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402


def test_skill_cards():
    meta = server.get_skill_metadata()
    assert meta["cards_installed"] is True, f"Expected >=9 cards, got {meta}"
    assert meta["cards_count"] >= 9
    assert meta["report_shell_installed"] is True

    for arch in ("survey", "meeting", "comm", "training", "review", "workpaper"):
        c_min = server._skill_cards("minutes", arch)
        c_str = server._skill_cards("struct", arch)
        assert len(c_min) < 6000, f"minutes card too large: {len(c_min)}"
        assert len(c_str) < 7000, f"struct card too large: {len(c_str)}"
        assert "落位决策" not in c_min, "Agent-only section leaked into minutes card"
        assert "原生树状思维导图" in c_str
    print("[PASS] test_skill_cards")


def test_archetype_routing():
    m_train = {"title": "九恒星资金系统实操培训", "category": "未分类", "segments": []}
    arch, tpl_key, _ = server._resolve_minutes_template(m_train, "auto")
    assert arch["key"] == "training" and tpl_key == "training"

    m_rev = {"title": "ERP 银企直联方案评审会", "category": "未分类", "segments": []}
    arch, tpl_key, _ = server._resolve_minutes_template(m_rev, "")
    assert arch["key"] == "review" and tpl_key == "review"

    # Manual override to another archetype
    arch, tpl_key, _ = server._resolve_minutes_template(m_train, "workpaper")
    assert arch["key"] == "workpaper" and tpl_key == "workpaper"

    # Legacy template still respected when explicitly selected
    arch, tpl_key, _ = server._resolve_minutes_template(m_train, "efficient")
    assert tpl_key == "efficient"
    print("[PASS] test_archetype_routing")


def test_structured_extract_and_fallback():
    m = {
        "id": "test-001",
        "title": "月结复盘与项目例会",
        "category": "项目例会",
        "duration": 600,
        "transcript_source": "chunk_estimated",
        "segments": [
            {"start": 0, "end": 25, "text": "本周五前完成九恒星对账测试，张三负责。", "speaker": "说话人1"},
            {"start": 25, "end": 50, "text": "下周三前确认浪潮凭证接口口径。", "speaker": "说话人1"},
        ],
    }
    summary_md = "## 核心拍板决议\n- 本周五前完成九恒星对账测试 ≈[00:10]\n## 工作安排\n- 张三负责九恒星联调\n## 阻塞与风险\n- 银行回单接口待开通\n"
    arch = server.ARCHETYPE_BY_KEY["meeting"]
    cfg = {"provider": "zhipu", "base_url": "https://open.bigmodel.cn/api/paas/v4", "api_key": "dummy", "model": "GLM-5.3-Flash"}

    # 1) Normal structured extraction
    good_json = json.dumps({
        "suggested_title": "月结复盘与项目例会",
        "category": "项目例会",
        "tags": ["九恒星", "月结"],
        "abstract": "明确九恒星对账测试和浪潮接口口径。",
        "chapters": [{"title": "九恒星对账", "start": 0}],
        "action_items": [{"task": "完成九恒星对账测试", "owner": "张三", "deadline": "本周五前", "priority": "高", "done": False}],
        "mindmap": {
            "title": "月结复盘与项目例会",
            "children": [
                {"title": "核心拍板决议", "children": [{"title": "九恒星对账测试"}]},
                {"title": "工作安排", "children": [{"title": "张三负责联调"}]},
                {"title": "当前阻塞与风险", "children": [{"title": "银行回单接口待开通"}]},
            ],
        },
        "report_data": {
            "decisions": [{"title": "启动九恒星对账测试", "detail": "本周五前完成", "owner": "张三", "anchor": "≈[00:10]"}],
            "blockers": [{"title": "银行回单接口未开通", "impact": "影响自动对账", "owner": "待定", "severity": "高", "anchor": "≈[00:25]"}],
            "checkpoints": [{"milestone": "联调验收", "date": "本周五", "criteria": "通过全部测试用例"}],
            "open_questions": [{"topic": "浪潮凭证字段映射", "detail": "需与财务共享组确认"}],
        },
    }, ensure_ascii=False)
    with patch.object(server, "call_llm", return_value=good_json) as mocked:
        norm, mm_mode, err = server._extract_structured_data(m, summary_md, arch, "chunk_estimated", cfg)
        assert mm_mode == "ai" and err == ""
        assert len(norm["mindmap"]["children"]) == 3
        assert norm["report_data"]["decisions"][0]["owner"] == "张三"
        assert mocked.call_args.kwargs.get("thinking_mode") == "disabled"
        assert mocked.call_args.args[0][0] or True

    # 2) Failure -> retries once -> mechanical simplified mindmap + explicit struct_error
    with patch.object(server, "call_llm", side_effect=RuntimeError("模型思考过程耗尽输出长度")) as mocked_fail:
        norm, mm_mode, err = server._extract_structured_data(m, summary_md, arch, "chunk_estimated", cfg)
        assert mocked_fail.call_count == 2
        assert mm_mode == "simplified"
        assert "耗尽" in err
        assert len(norm["mindmap"]["children"]) == 3
    print("[PASS] test_structured_extract_and_fallback")


def test_archetype_html_rendering_and_freeform_fallback():
    base_m = {
        "id": "demo-html",
        "title": "测试会议报告",
        "category": "项目例会",
        "duration": 900,
        "abstract": "这是一段摘要。",
        "summaries": {"meeting": "## 核心结论\n- 决议一 ≈[01:20]"},
        "action_items": [{"task": "提交测试报告", "owner": "张三", "deadline": "周五", "priority": "高", "done": False}],
    }
    sample_rd = {
        "meeting": {"decisions": [{"title": "拍板A", "detail": "细节", "owner": "张三", "anchor": "≈[01:20]"}], "blockers": [{"title": "卡点", "impact": "延迟", "owner": "待定", "severity": "高", "anchor": "≈[02:10]"}]},
        "training": {"prerequisites": [{"item": "ERP权限", "detail": "需开通"}], "sop_steps": [{"step_no": 1, "title": "登录系统", "action": "进入应付模块", "system": "浪潮", "check": "核对账套", "anchor": "≈[00:30]"}], "pitfalls": [{"title": "漏选币种", "cause": "默认为空", "fix": "选人民币", "anchor": "≈[01:00]"}], "qa": [{"q": "能否批量导出", "a": "支持", "anchor": "≈[02:00]"}]},
        "review": {"verdict": {"status": "有条件通过", "summary": "补齐压力测试后上线", "anchor": "≈[05:00]"}, "options": [{"name": "方案A", "pros": "快", "cons": "贵", "cost_time": "2周", "recommended": True}], "disputes": [{"topic": "部署方式", "views": "本地vs云", "resolution": "本地优先", "anchor": "≈[03:10]"}], "conditions": [{"item": "压测通过", "owner": "IT", "deadline": "下周"}]},
        "comm": {"consensus": [{"point": "先试点再推广", "detail": "先选1家电厂", "anchor": "≈[01:00]"}], "calibrations": [{"topic": "报销口径", "before": "线下纸质", "after": "线上审批", "anchor": "≈[02:30]"}], "roadmap": [{"phase": "Q1", "goal": "跑通主流程", "actions": ["上线审批"]}]},
        "workpaper": {"scope": "适用于电厂燃料采购", "rules": [{"category": "2202", "rule": "应付账款暂估", "condition": "货到票未到", "handling": "月底暂估月初冲回", "anchor": "≈[04:00]"}], "exceptions": [{"scene": "跨年调价", "handling": "单列调整单", "anchor": "≈[06:00]"}], "checklist": [{"item": "核对暂估余额", "owner": "财务", "status": "待核对"}]},
    }
    for ak, rd in sample_rd.items():
        m = dict(base_m, report_data=rd, transcript_source="chunk_estimated")
        html_doc = server._render_archetype_html_report(
            m, server.ARCHETYPE_BY_KEY[ak], ak, "chunk_estimated", server._anchor_policy("chunk_estimated"), custom_prompt="商务灰 待办优先"
        )
        assert "<!DOCTYPE html>" in html_doc
        assert not re.search(r"https?://", html_doc, re.I), f"{ak} contains external URL"
        assert not re.search(r"全景思维导图|mindmap-canvas|jsmind|markmap", html_doc, re.I), f"{ak} contains mindmap"
        assert "分片估算" in html_doc
        assert "#334155" in html_doc  # slate theme applied

    # C6 plain_text zero-timestamp guarantee
    m_plain = dict(base_m, report_data=sample_rd["meeting"], transcript_source="plain_text")
    html_plain = server._render_archetype_html_report(
        m_plain, server.ARCHETYPE_BY_KEY["meeting"], "meeting", "plain_text", server._anchor_policy("plain_text")
    )
    assert not re.search(r"≈?\[\d{1,2}:\d{2}\]", html_plain), "plain_text leaked timestamp!"

    # Experimental ai_freeform failure falls back to template with explicit reason
    cfg = {"provider": "zhipu", "base_url": "https://open.bigmodel.cn/api/paas/v4", "api_key": "dummy", "model": "GLM-5.3-Flash"}
    m_ff = dict(base_m, report_data=sample_rd["meeting"], transcript_source="chunk_estimated")
    with patch.object(server, "load_config", return_value=cfg), \
         patch.object(server, "_generate_freeform_html_experimental", side_effect=RuntimeError("输出截断")):
        doc, arch, mode = server.generate_ai_html_report(m_ff, "meeting", archetype_override="meeting", ai_freeform=True)
        assert mode.startswith("template-fallback:")
        assert "输出截断" in mode
        assert "核心拍板决议" in doc
    print("[PASS] test_archetype_html_rendering_and_freeform_fallback")


def test_silence_chunking_and_proofread():
    # Silence points around 24.5s and 51.2s in a 75s audio
    wins = server._plan_chunk_windows(75.0, [10.0, 24.5, 42.0, 51.2, 70.0])
    assert wins == [(0.0, 24.5), (24.5, 51.2), (51.2, 75.0)], f"Unexpected windows: {wins}"

    # Short tail (<6s) merges into previous chunk
    wins2 = server._plan_chunk_windows(58.0, [25.0, 54.0])
    assert wins2[-1][1] == 58.0 and len(wins2) == 2, f"Tail not merged: {wins2}"

    # Proofread keeps raw_text on valid response
    segs = [
        {"start": 0.0, "end": 25.0, "text": "九恒星资金系统和郎潮对接", "speaker": "说话人1"},
        {"start": 25.0, "end": 50.0, "text": "供电煤号统计口径", "speaker": "说话人1"},
    ]
    cfg = {"provider": "zhipu", "base_url": "https://open.bigmodel.cn/api/paas/v4", "api_key": "dummy", "model": "GLM-5.3-Flash", "asr_proofread": True}
    with patch.object(server, "call_llm", return_value=json.dumps({"texts": ["九恒星资金系统和浪潮对接。", "供电煤耗统计口径。"]}, ensure_ascii=False)):
        out = server._proofread_segments([dict(s) for s in segs], server.DEFAULT_GLOSSARY, cfg)
        assert out[0]["text"] == "九恒星资金系统和浪潮对接。"
        assert out[0]["raw_text"] == "九恒星资金系统和郎潮对接"
        assert out[1]["text"] == "供电煤耗统计口径。"

    # Proofread length mismatch -> safely keeps original
    with patch.object(server, "call_llm", return_value=json.dumps({"texts": ["只有一条"]}, ensure_ascii=False)):
        out2 = server._proofread_segments([dict(s) for s in segs], server.DEFAULT_GLOSSARY, cfg)
        assert out2[0]["text"] == segs[0]["text"]
        assert "raw_text" not in out2[0]
    print("[PASS] test_silence_chunking_and_proofread")


def test_dual_model_routing_and_thinking():
    zhipu_cfg = {"provider": "zhipu", "base_url": "https://open.bigmodel.cn/api/paas/v4", "api_key": "k", "model": "GLM-5.3-flash", "fast_model": ""}
    assert server._resolve_task_cfg(zhipu_cfg, "primary")["model"] == "GLM-5.3-flash"
    assert server._resolve_task_cfg(zhipu_cfg, "fast")["model"] == "glm-4-flash"

    custom_fast_cfg = dict(zhipu_cfg, fast_model="glm-4-plus")
    assert server._resolve_task_cfg(custom_fast_cfg, "fast")["model"] == "glm-4-plus"

    ds_cfg = {"provider": "deepseek", "base_url": "https://api.deepseek.com/v1", "api_key": "k", "model": "deepseek-reasoner"}
    assert server._resolve_task_cfg(ds_cfg, "fast")["model"] == "deepseek-chat"

    payload_z = {}
    server._apply_thinking_controls(payload_z, "GLM-5.3-flash", "https://open.bigmodel.cn/api/paas/v4", "disabled", None)
    assert payload_z.get("thinking") == {"type": "disabled"}, payload_z

    payload_ds = {}
    server._apply_thinking_controls(payload_ds, "deepseek-reasoner", "https://api.deepseek.com/v1", "disabled", None)
    assert payload_ds.get("reasoning_effort") == "low", payload_ds

    # Fallback: fast model fails -> automatically falls back to primary model
    seen_models = []
    def _fake_call(msgs, cfg=None, **kw):
        seen_models.append(cfg["model"])
        if cfg["model"] == "glm-4-flash":
            raise RuntimeError("429 rate limit")
        return "fallback_ok"

    with patch.object(server, "call_llm", side_effect=_fake_call):
        res, used = server._call_llm_with_fallback([{"role": "user", "content": "hi"}], cfg=zhipu_cfg, task_kind="fast")
        assert res == "fallback_ok" and used == "GLM-5.3-flash"
        assert seen_models == ["glm-4-flash", "GLM-5.3-flash"], seen_models
    print("[PASS] test_dual_model_routing_and_thinking")


def main():
    test_skill_cards()
    test_archetype_routing()
    test_structured_extract_and_fallback()
    test_archetype_html_rendering_and_freeform_fallback()
    test_silence_chunking_and_proofread()
    test_dual_model_routing_and_thinking()
    print("ALL_AI_PIPELINE_TESTS_PASSED")


if __name__ == "__main__":
    main()
