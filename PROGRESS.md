# PROGRESS.md — 录音分析助手接力进度

<!-- auto:start 脚本写入，勿手改 -->
- 序号：H016
- 时间：2026-12-15 16:42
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

完成并正式发布 **`v1.0.5`（Mac & Windows 极简应用入口 + 大模型双路由提速 + UI 三页签精修 + 新版操作指南）**，同步更新本机 `/Applications/录音分析助手.app`，经 `main` 与 `v1.0.5` 标签推送 GitHub Actions 完成双端打包发布，并将完整现场与后续真机验收任务通过 `ai-relay` 交接给 Gemini。

## 已完成

1–31.（`v1.0.0`–`v1.0.4` 历史基线，详见 `versions/1.0.3.md`、`versions/1.0.4.md` 与 `git log`）：含去 Tauri 化通用网页版、混合分层转写、AI 质量 9 张规则卡与 6 原型模板重构、`v1.0.4` 双端发版（`macos-15-intel` 修复 Mac 排队超时）。

32. **Windows 极简入口与一键安装包（`portable/win_launcher/Launcher.cs` / `portable/installer/recording_assistant.iss` / `portable/build_portable.py`）**：
    - 新增无黑框原生启动器 `录音分析助手.exe`（由 Windows 自带 `csc.exe` 编译，嵌入 `app_icon.ico`）；未完整解压时弹中文提示，免安装版首次打开静默在桌面补建一次快捷方式；
    - 新增 Inno Setup 6 安装脚本，产出免管理员权限的 `RecordingAssistant-Setup.exe`，自动建桌面与开始菜单图标并立即启动，升级/卸载均保留 `app\data`；
    - 免安装 zip 根目录瘦身至仅 3 项（`录音分析助手.exe`、`使用说明.txt`、`app/`）。
    - **Windows 专项 Bug 修复**：修复 `portable/start_web.py` 在 `pythonw.exe` 无控制台模式下 `sys.stdout/stderr` 为 `None` 导致 `uvicorn` 日志崩溃的问题（改用同级 `python.exe` + `CREATE_NO_WINDOW` + 重定向日志到 `startup.log`）；`server.py` 全部 5 处 `ffmpeg` 调用补齐 `_win_no_window_kwargs()` 隐藏子进程黑框闪窗。
33. **Mac 自包含单 App 与本机同步（`portable/make_app_icon.py` / `portable/build_portable.py`）**：
    - `RecordingAssistant-Mac.zip` 解压后仅含唯一自包含 `录音助手.app`（`python/`、代码、`mac_speech_helper` 全部收进 `Contents/Resources/app/`，数据写入 `~/Library/Application Support/录音分析助手/data`）；
    - 已同步更新本机 `/Applications/录音分析助手.app`（`~/Library/Application Support/录音分析助手/data` 软链指向项目 `data/`）。
34. **大模型双路由提速与单项重生成（`server.py` / `static/` / `scripts/test_ai_pipeline.py`）**：
    - `PROVIDER_PRESETS` 新增 `fast_model` 自动配对（如智谱主用 `GLM-5.3-flash` 时，Step 2 提取、校对、整理、问答自动走 `glm-4-flash`，且任一模型限流/超时双向自动兜底）；
    - 兼容智谱 `thinking: {"type": "disabled"}` 与 OpenAI `reasoning_effort`，纪要工具栏新增「标准 / 深度」切换（默认标准极速）；
    - Step 2 上下文瘦身（基于纪要 + 3,500 字时间锚点流式接收，进度条实时展示模型与字数）；新增 `POST /api/meetings/{id}/regenerate-mindmap` 及独立「↻ 重生成纪要」「↻ 重生成导图」「⚡ 全套重跑」按钮；6 项离线单测全通过。
35. **UI 精修与操作指南同步（`static/index.html` / `static/app.js` / `static/styles.css` / `static/manual.html`）**：
    - 统一桌面 App 同款深蓝均衡器图标（`static/app_icon.png`）与 Favicon，版本号与更新提醒移至左上角「录音助手」旁，取消左下角重启行与左上角重复齿轮；
    - 设置弹窗右侧改 3 个直达页签（「模型与额度」「提速与词库」「备份与系统」），取消隐藏式「高级设置 ⌄」；
    - 修复 HTML 报告工具栏文件名与原型下拉框重叠 Bug，清除残留彩色 Emoji 统一线性 SVG，首页标签默认单行折叠；`static/manual.html` 已同步补充双端极简安装、双模型提速与单项重生成说明。
36. **正式发版 `v1.0.5`（GitHub Actions #16 `49499128914`）**：
    - `version.json` / `server.py` / `static/index.html` 统一升至 `1.0.5`，合入 `main` 并推送 `v1.0.5` 标签；
    - `build-win`、`build-mac`、`publish-release` 全部成功，Release `v1.0.5`（https://github.com/xianglong1506-cpu/recording-assistant-web/releases/tag/v1.0.5）已发布 `RecordingAssistant-Setup.exe`（91.6 MB）、`RecordingAssistant-Windows.zip`（99 MB）、`RecordingAssistant-Mac.zip`（89.3 MB）。

## 下一步（含验收标准）

1. **Windows 真机实测 `v1.0.5` 安装包与免安装版**（需在 Windows 电脑或虚拟机实操）：
   - 验收标准：① 运行 `RecordingAssistant-Setup.exe` 安装后，桌面与开始菜单有带图标快捷方式，安装完直接弹出独立应用窗口且无任何黑框闪现；② `data\startup.log` 正常记录启动日志、无 `isatty` 报错；③ 测试录音/导入音频、大模型双路由分析（30–60 秒出全套）与「重生成导图」功能正常。
2. **Mac 真机打开 `/Applications/录音分析助手.app` 复测**：
   - 验收标准：① 左上角显示深蓝均衡器图标与 `v1.0.5` 胶囊，设置弹窗 3 页签切换顺畅；② 之前 400+ 秒的会议重新用标准档跑一遍，确认耗时明显下降且能看到实时字数进度。
3. **如发现 Windows/Mac 新问题**：直接在 `feat/web-unified-update` 分支修复并记录至 `versions/1.0.6.md`，经用户确认后再升版推送 `v1.0.6`。

## 半成品与已知问题

- Windows 下 `Launcher.cs`、`pythonw.exe` → `python.exe` + `CREATE_NO_WINDOW` 重定向日志与 `ffmpeg` 隐藏窗口已在代码审计与 CI 构建（`RecordingAssistant-Setup.exe` / `RecordingAssistant-Windows.zip`）中通过，尚未在真实 Windows 桌面环境点开实跑一次。
- 未购买商业代码签名证书，Windows 首次运行会提示 SmartScreen「Windows 已保护你的电脑」（需点「更多信息 → 仍要运行」），Mac 首次需「右键 → 打开」，已在 `使用说明.txt`、`static/manual.html` 与 Release 说明中标注。

## 被阻塞 / 待确认

- 无阻塞；等待用户在 Windows 实机验证 `v1.0.5` 体验后决定是否进入 `v1.0.6` 迭代。

## 决定与原因

- **Mac & Windows 双端同步修改（用户硬性指令）**：每次功能开发、Bug 修复、启动脚本或打包改动必须同步兼顾 Mac 与 Windows 双端。
- **采用 `versions/1.0.x.md` 增量版本管理**：在 `versions/` 下记录每个版本变更与验收清单，确认发版时统一升版本号并合入 `main`。
- **双模型零门槛配对 + 双向兜底**：同事只填 1 把 API Key 即可开箱享受「主模型 + 极速辅助模型」提速，不额外增加必填配置项。
- **CI Mac 节点选用 `macos-15-intel`**：当前 GitHub `macos-latest` / `macos-15`（arm64）队列频繁 15 分钟超时取消，改用 `macos-15-intel` 可稳定 2 分钟内完成构建。
