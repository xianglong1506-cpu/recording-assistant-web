# PROGRESS.md — 录音分析助手接力进度

<!-- auto:start 脚本写入，勿手改 -->
- 序号：H010
- 时间：2026-12-14 21:11
- 分支：feat/web-unified-update
- 交接方：Antigravity
- 结论：通过
- JS 语法检查：2 个文件，0 个出错
- node --check static/app.js：退出码 0
- /Users/longxiang/.gemini/users/user1/meeting-tools-venv/bin/python -m py_compile server.py web_updater.py portable/start_web.py portable/pack_clean_portable.py：退出码 0

```text
$ node --check static/app.js

$ /Users/longxiang/.gemini/users/user1/meeting-tools-venv/bin/python -m py_compile server.py web_updater.py portable/start_web.py portable/pack_clean_portable.py

```
<!-- auto:end -->

## 本轮目标

在 `feat/web-unified-update` 分支先完成 `v1.0.4` 全部本地修改与验证（Mac & Windows 双端同步修改、暂不推 GitHub），聚焦「像 App 一样的独立窗口快捷启动（Windows 零黑框）+ 本机状态一键自检 + 安全退出服务 + 热更新白名单补全 + 清理旧版 Whisper 文案与优化双端 CI」，待用户本机实测满意后再统一升至 `1.0.4` 合入 `main` 推送发布。

## 已完成

1–26.（`v1.0.0`–`v1.0.3` 历史基线，详见 `versions/1.0.3.md` 与 `git log`）：含去 Tauri 化通用网页版、3 秒超时白名单热更新、P0-2 大模型 JSON 容错重试、P0-1 混合分层转写、左下角常驻版本与安全重启、操作指南新标签页打开修复。

27. **双端沉浸式 App 独立窗口 + Windows 无黑框快捷启动（`portable/start_web.py` / `portable/start_windows.bat` / `portable/build_portable.py`）**：
    - `portable/start_web.py` 新增 `_open_app_window()`（Mac & Windows 均优先使用 Chrome/Edge `--app=` 独立窗口启动，无浏览器地址栏，未安装时回退默认浏览器），支持 `data/startup.log` 日志落盘、`SHUTDOWN_EXIT_CODE = 43` 安全退出守护以及 Windows `CREATE_NO_WINDOW` 隐藏子黑框；
    - `portable/build_portable.py` 与 `portable/start_windows.bat` 新增彻底无黑框 `启动录音分析助手.vbs`、一键双击 `生成桌面图标.bat`（生成带深蓝均衡器图标的桌面快捷方式）与排障 `start_debug.bat`。
28. **后端自检、安全退出与热更新白名单补全（`server.py` / `web_updater.py`）**：
    - 新增 `GET /api/system/diagnostics`（汇总版本、托管状态、`ffmpeg`、端侧转写、云端 LLM/ASR 与更新源 3 秒可达性）与 `POST /api/app/shutdown`（录音中 HTTP 409 防误触，支持 `43` 退出码彻底结束守护）；
    - `web_updater.py` 白名单扩展为 `ALLOWED_DIRS = ("static", "skills")` 与 `ALLOWED_SUBFILES = ("portable/start_web.py",)`，保留覆盖前 `.update_backup/` 备份回滚且严禁触碰 `data/` 与 `config.json`。
29. **前端一键自检面板、安全退出按钮与旧文案清零（`static/index.html` / `static/styles.css` / `static/app.js`）**：
    - 模型配置弹窗新增 `#sys-diag-card`（一键自检 6 项状态灯）与 `#btn-safe-shutdown` 安全退出按钮；清理 `static/app.js` 4 处残留「离线/本地 Whisper」旧文案；两处 `?v=` 递增至 `20261214-5`。
30. **双端 CI 构建优化 & 本机端侧助手编译（`.github/workflows/build-web.yml`）**：
    - `macos-15` 调为 `macos-latest` 减少排队超时；Release 资产改为标准英文 `RecordingAssistant-Mac.zip` 与 `RecordingAssistant-Windows.zip`；Windows 校验补充检查无黑框与桌面图标脚本；
    - 本机已重新编译签名 `会议纪要工作台.app/Contents/MacOS/mac_speech_helper`（未被 Git 追踪），恢复本机 `system_speech_available: true`；6 项本地自动化单元测试全部通过。
31. **v1.0.4 AI 质量与技能执行全链路重构（`server.py` / `skills/` / `static/` / `scripts/test_ai_pipeline.py`）**：
    - 拆分 9 张精简技能规则卡按步骤注入（取代整份 17KB `SKILL.md`），修复 `GLM-5.3-Flash` 思考额度耗尽（支持 `reasoning_effort="low"` 与 400 自动回退、流式空正文检测重试）；
    - 重构纪要流式与结构化提取为统一两步管线，默认 `template_key="auto"` 激活 6 原型路由，移除导图静默吞错（失败重试 1 次后机械降级并在前端显式提示）；
    - 新增统一离线报告外壳 `report_shell.html` + 6 原型交互模板渲染器（自定义排版默认调主题/顺序，另设「实验：AI 自由排版」开关失败回退模板）；
    - 升级云端转写为静音点 20–30 秒重编码切片 + 单片容错隔离 + 专业词库与大模型校对（保留 `raw_text` 悬停对照）+ 诚实 `chunk_estimated` 时间轴；离线单测 `scripts/test_ai_pipeline.py` 全部通过。

## 当前真实状态（截至 2026-12-14 本地 v1.0.4 开发版）

- 本地分支 `feat/web-unified-update` 已完成 `v1.0.4` 全部代码修改并已通过本地自动化单测；`main` 仍保持在 `v1.0.3` 未动。
- `v1.0.3` 云端重跑 `49285707597` 中 `build-win` 已成功，`build-mac` 正在排队（后续发 `v1.0.4` 时将使用优化后的 `macos-latest` 与标准英文资产名）。

## 下一步（含验收标准）

1. **用户在本地实测 `v1.0.4` 新功能**（本机已重编译端侧助手并重启服务）：
   - 验收标准：① 硬刷新网页，打开右上角「模型配置 → 高级设置」查看「本机运行状态自检」6 项绿灯（含系统端侧转写就绪）；② 体验独立应用窗口启动 `python portable/start_web.py` 与「安全退出」防误触提示。
2. **确认满意后正式发版 `v1.0.4`（经用户明确授权后执行）**：
   - 验收标准：`version.json` / `server.py` / `versions/1.0.4.md` 统一升为 `1.0.4`，并入 `main` 并推送 `main` 与 `v1.0.4` 标签触发 Mac & Windows 双端 CI 发布。

## 半成品与已知问题

- Windows 无黑框 `.vbs`、`生成桌面图标.bat` 与 `Edge --app=` 独立窗口已在代码层面与构建器单测中覆盖，最终端到端 Windows 实机启动体验将在打 `v1.0.4` 后由 CI 产出的 `RecordingAssistant-Windows.zip` 在 Windows 上验收。
- Gitee 国内更新镜像容灾（`WORKBENCH_GITEE_REPO`）暂按计划延后，待需要时配置。

## 被阻塞 / 待确认

1. 等待用户本机实测 `v1.0.4` 改动后确认是否调整细节，并授权合并 `main` 及推送 `v1.0.4`。

## 决定与原因

- **Mac & Windows 双端同步修改（用户硬性指令）**：以后每次功能开发、Bug 修复、启动脚本或打包改动必须同时兼顾并同步修改 Mac 与 Windows 双端，避免只修单端导致另一端退化或报错。
- **采用 `versions/1.0.x.md` 增量版本管理（用户明确约定）**：在 `versions/` 子目录为每个待发布版本建立独立文档，边改边验证并随代码入库；攒齐多个功能、经用户确认发版时再统一升版本号并合入 `main` 推送。
- **混合分层转写（路线 B）**：网页版不打包重型 `faster-whisper`，Mac 端自动走系统端侧实时转写，Windows/通用网页端实时分片优先走已配置的云端 AI 模型（9 秒一片），录完后统一用完整音频做 25 秒大片云端精转，兼顾双端零安装体验与最终逐字稿精度。
- **取消桌面端、统一网页版 + 内置便携 Python + 3 秒超时白名单热更新**：保持个人数据（`data/`、`config.json`）严格留在本机且永不随更新覆盖。
