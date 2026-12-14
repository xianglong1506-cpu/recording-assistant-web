# PROGRESS.md — 录音分析助手接力进度

<!-- auto:start 脚本写入，勿手改 -->
- 序号：H009
- 时间：2026-12-14 20:27
- 分支：feat/web-unified-update
- 交接方：Gemini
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

建立 `versions/1.0.x.md` 增量版本设计与验证流程（Mac & Windows 双端同步修改），完成 `v1.0.3` 核心修复与体验升级（P0-2 大模型 JSON 解析容错重试、P0-1 路线 B 混合分层转写与能力检测、左下角常驻版本号与新版本持续红点提醒、双端安全重启按钮、操作指南新标签页打开修复），并正式合入 `main`、推送 `v1.0.3` 标签触发双端发布后交接给 Antigravity。

## 已完成

1–20.（历史基线 `v1.0.0`–`v1.0.2`，详见 `git log`）：已完成去 Tauri 化并统一为 Mac & Windows 通用本地网页版、非阻塞 3 秒超时热更新（`web_updater.py` + `portable/start_web.py`）、公开仓库 `xianglong1506-cpu/recording-assistant-web`、双端 GitHub Actions 便携包构建（`build-web.yml`）、深蓝均衡器图标入包、以及 `v1.0.2` 内置 `imageio-ffmpeg` 跨平台修复。

21. **建立 `versions/1.0.x.md` 版本管理机制**：新建并维护 `versions/1.0.3.md`（纳入 Git 提交），作为每版设计、双端改动清单、验收记录与发版前检查的单一记录文档。
22. **P0-2 修复大模型纪要生成稳定性（`11e603e`，`server.py`）**：
    - `call_llm()` 在 `json_mode=True` 且 `content` 为空时，不再把 `reasoning_content` 思考过程当 JSON 返回；
    - `_extract_json_block()` 补齐未闭合 `<think>` 与多代码块倒序提取；
    - `run_ai_analysis()` 新增 2 轮自动容错重试 + 结构化 Markdown 兜底提取；
    - `generate_offline_fallback_analysis()` 区分「未配置 API Key」与「大模型调用/解析异常」，不再误报未配置 Key；通过本地 5 项单元测试。
23. **P0-1 路线 B 混合分层转写重构（`435982f`，`server.py` / `static/app.js` / `static/index.html`）**：
    - 后端新增 `GET /api/system/capabilities`（探测端侧语音转写、云端 ASR、本地 Whisper 缓存与 `ffmpeg`）；
    - `POST /api/transcribe-chunk` 改为优先走已配置的云端语音模型（如 `glm-asr-2512`），未配置云端时仅在本地有缓存 Whisper 才回退，否则返回 HTTP `400`（`no_asr_engine`）明确提示；
    - 前端首次打开录音页按真实能力自动路由（Mac 有端侧转写自动切「系统麦克风」，Windows 自动隐藏该入口直接落云端在线录音）；在线切片周期调为 9 秒、默认关闭易乱码的浏览器 Web Speech 绿条、动态刷新引擎徽标与状态文案；通过本地 4 项单元测试。
24. **左下角常驻版本号、新版本持续提醒与双端安全重启（`6357888`，`server.py` / `portable/start_web.py` / `static/index.html` / `static/styles.css` / `static/app.js`）**：
    - 左侧边栏底部常驻显示当前版本号，后台检测到新版本时持续亮起琥珀底 + 红点徽标「新版本 vX.Y.Z」，关掉横幅后点击版本号可随时重新唤出更新；
    - 新增 `POST /api/app/restart` 及左下角/设置弹窗双入口「安全重启」按钮，兼容 `portable/start_web.py` 退出码 `42` 守护拉起和独立运行模式（POSIX `start_new_session` / Windows `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`），录音中点击会有红色防误触提醒，重启后延迟轮询 `/api/health` 自动刷新页面；通过本地 3 项单元测试。
25. **修复点击「操作指南」误覆盖当前工作台页面（`6b27afd`，`static/app.js` / `static/index.html`）**：
    - `showUserGuide()` 去除 `window.open(..., 'noopener')` 返回 `null` 后误触发 `window.location.href = url` 的陷阱，改为临时 `<a target="_blank" rel="noopener noreferrer">` 触发新标签页打开。
26. **正式发布 `v1.0.3`（`dbe7e54`）**：
    - `version.json`、`server.py`（`APP_VERSION`）、`static/index.html`（`?v=20261214-4`）、`static/app.js`、`versions/1.0.3.md` 已统一升至 `1.0.3`，快进合入 `main` 并打标签 `v1.0.3`；用户已在终端执行 `git push origin main v1.0.3` 推送成功，触发 GitHub Actions 双端构建与网页端热更新。

## 当前真实状态（截至 v1.0.3 / 2026-12-14）

- 公开仓库 `xianglong1506-cpu/recording-assistant-web` 的 `main` 与本地 `feat/web-unified-update` 均已对齐 `v1.0.3`（`dbe7e54`），`v1.0.3` 标签已推上远端。
- `node scripts/handoff.mjs check` 全量通过（JS/Python 语法 0 出错，工作区干净，零个人数据文件）。

## 下一步（含验收标准）

1. **验收 `v1.0.3` 双端 CI 与真机全流程**：
   - 验收标准：① GitHub Actions `build-web.yml` 的 macOS 与 Windows 构建均成功，Releases 页面出现 `v1.0.3` 双端 zip 资产；② 本地旧版 `v1.0.2` 打开网页自动出现左下角「新版本 v1.0.3」提醒并可一键热更新；③ 真机实测实时录音转写 + GLM-5.3-Flash 纪要生成 + 安全重启按钮 + 点击「操作指南」新标签页打开不覆盖工作台。
2. **与用户确认 `v1.0.4` 需求并新建 `versions/1.0.4.md`（严格遵守 Mac & Windows 双端同步修改）**，待选增强项见 `versions/1.0.3.md` 未勾选项：
   - 本机状态一键自检面板（版本 / ffmpeg / 系统端侧转写 / 云端 AI / 更新源，Mac + Windows 双端一致）；
   - Windows 静默无黑框启动优化（`portable/start_windows.bat` 与打包脚本同步调整，避免后台命令行黑框常驻）；
   - Gitee 国内镜像容灾（`WORKBENCH_GITEE_REPO`）端到端实测；
   - 清理界面残留「离线 Whisper」文案及核对旧待办（如首页导入弹窗支持 PDF/Excel/PPT/图片）。

## 半成品与已知问题

- `v1.0.3` 的 4 项改动（P0-1、P0-2、常驻版本/安全重启、操作指南修复）均已通过本地模拟单元测试与语法检查，但仍待用户在真实 Mac/Windows 环境下走完整 UI 实测（`versions/1.0.3.md` 中对应真机实测项仍待最终勾选）。
- Windows 便携包真机双击启动与录音全流程、Gitee 国内镜像源尚未在真实环境实测。
- GitHub 中文 Release 资产名会被自动存为 `_Mac_.zip` / `_Windows_.zip`，属平台既定行为。

## 被阻塞 / 待确认

1. 需用户确认 `v1.0.4` 下一批要优先落地的增强项顺序。
2. Windows 真机实测需在 Windows 环境下完成。
3. 旧仓库 `recording-analysis-assistant` 是否归档/删除待用户决定。

## 决定与原因

- **Mac & Windows 双端同步修改（用户硬性指令）**：以后每次功能开发、Bug 修复、启动脚本或打包改动必须同时兼顾并同步修改 Mac 与 Windows 双端，避免只修单端导致另一端退化或报错。
- **采用 `versions/1.0.x.md` 增量版本管理（用户明确约定）**：在 `versions/` 子目录为每个待发布版本建立独立文档，边改边验证并随代码入库；攒齐多个功能、经用户确认发版时再统一升版本号并合入 `main` 推送。
- **混合分层转写（路线 B）**：网页版不打包重型 `faster-whisper`，Mac 端自动走系统端侧实时转写，Windows/通用网页端实时分片优先走已配置的云端 AI 模型（9 秒一片），录完后统一用完整音频做 25 秒大片云端精转，兼顾双端零安装体验与最终逐字稿精度。
- **取消桌面端、统一网页版 + 内置便携 Python + 3 秒超时白名单热更新**：保持个人数据（`data/`、`config.json`）严格留在本机且永不随更新覆盖。
