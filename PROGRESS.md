# PROGRESS.md — 录音分析助手接力进度

<!-- auto:start 脚本写入，勿手改 -->
- 序号：H002
- 时间：2026-12-13 18:59
- 分支：feat/web-unified-update
- 交接方：WorkBuddy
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

将项目方向从「桌面端打包（Tauri + Sidecar）」切换为「Mac & Windows 通用本地网页端 + 启动不阻塞 + 网页端后台静默检查与一键热更新」，并确保任何时候绝不上传或覆盖用户的个人文件，完成阶段性代码落地后交接给 WorkBuddy 继续推进。

## 已完成

1. **后端非阻塞热更新模块（`web_updater.py` + `version.json` + `server.py` 接入）**：
   - 新增 `GET /api/web-update/check`：严格 3 秒超时兜底，网络不通时安静返回 `reachable: false`，不阻塞启动、不抛 500；支持通过环境变量 `WORKBENCH_UPDATE_URL` 切换国内源或内网源。
   - 新增 `POST /api/web-update/apply`：下载公开 GitHub 仓库更新包后，严格按白名单仅覆盖 `server.py`、`web_updater.py`、`version.json`、`static/`，覆盖前备份至 `.update_backup/` 支持异常自动回滚，绝不触碰 `data/`、`config.json`、`models/`、`*.key`。
   - 当由 `WORKBENCH_AUTO_RESTART=1` 启动时，应用更新后以退出码 `42` 退出触发启动器自动重启。
2. **前端静默检查与一键更新 UI（`static/index.html`、`static/app.js`）**：
   - 网页加载后延迟 2.5 秒后台静默调用 `/api/web-update/check`，有新版本时在右下角弹出轻提示卡片，支持点击「一键更新并重启」并在服务重启恢复后自动刷新页面。
   - 设置弹窗「高级设置」内已向网页版开放版本号展示与手动「检查更新」按钮；静态资源缓存版本号已同步递增至 `?v=20261213-4`。
3. **跨平台非阻塞启动器与纯净打包脚本（`portable/start_web.py`、`portable/pack_clean_portable.py`）**：
   - `portable/start_web.py`：自动打开浏览器、设置 `WORKBENCH_AUTO_RESTART=1`、监听退出码 `42` 实现 1 秒无缝重启。
   - `portable/pack_clean_portable.py`：严格白名单打包，已在本地实测产出 `dist_portable/recording-assistant-web-clean.zip`（22 个纯程序文件，零个人数据）。
4. **隐私与大文件防泄露加固（`.gitignore`）**：
   - 已追加 `.update_backup/`、`dist_portable/`；核对 `git status -sb` 确认 `data/`、`models/`、`config.json`、`*.key` 及根目录安装包均被严格忽略。
5. **本机语法校验已通过**：
   - `node --check static/app.js` → `JS_OK`
   - `py_compile server.py web_updater.py portable/start_web.py portable/pack_clean_portable.py desktop/build_sidecar.py` → `PY_OK`

6. **删除旧桌面端产物（已确认删除）**：移除 `desktop/`（Tauri/sidecar 全部源码）、`.github/workflows/release.yml`、旧打包脚本 `build_app.py`、旧安装包 `录音分析助手_1.0.0_x64安装包.exe` 与旧应用包 `会议纪要工作台.app`；保留 `mac_speech_helper.swift`（系统端侧转写仍依赖）。共 74 文件、12479 行删除。
7. **便携依赖清单 `requirements-web.txt`**：仅含网页版必需依赖（fastapi/uvicorn/pydantic/python-multipart/python-docx/numpy/pypdf/openpyxl/python-pptx），去掉 pyinstaller 与 faster-whisper 等桌面端重依赖。
8. **热更新多源容灾（`web_updater.py`）**：`_build_sources()` 支持 GitHub（优先）+ Gitee 镜像（`WORKBENCH_GITEE_REPO` 配置启用）+ custom 覆盖源；`_fetch_remote_manifest` 返回 (manifest, kind)，`_build_zip_url` 按命中源派生对应源码压缩包地址；保持单源 3 秒超时静默降级。
9. **内置便携 Python 组装脚本（`portable/build_portable.py`）**：基于 uv/python-build-standalone 组装当前平台便携 Python + 预装依赖 + 白名单拷贝程序代码 + Mac 编译 `mac_speech_helper` + 双击启动脚本，产出纯净绿色包（零个人数据）。
10. **双击启动器**：`portable/start_mac.command`（LF+可执行）与 `portable/start_windows.bat`（CRLF+UTF-8），自动定位包根目录、优先内置 Python、回退系统 Python。
11. **白名单与文案清理**：`pack_clean_portable.py` 白名单纳入新启动器与 `requirements-web.txt`；修复 `manual.html`/`app.js`/`mac_speech_helper.swift` 中旧应用名「会议纪要工作台」引用；旧文档重写为 `网页版使用说明.md`；`?v=` 递增至 `20261213-5`。

## 下一步

1. **Windows 便携包构建与实测（优先）**：`portable/build_portable.py` 需在 Windows 机器（或 CI 的 windows runner）上运行以产出 Windows 便携包；Mac 本机已实测通过，Windows 端尚未实测。
2. **Gitee 镜像端到端实测**：在 Gitee 创建镜像仓库并配置 `WORKBENCH_GITEE_REPO`，实测国内网络下热更新的连通性（version.json 拉取 + 源码包下载）。
3. **端到端热更新实测**：本地模拟 `version.json` 递增，实测「后台静默弹窗 → 一键更新 → 退出码 42 自动重启 → 页面自动刷新 → `data/` 与 `config.json` 完好」全链路。
4. **清理残留死代码（可选，低优先级）**：`app.js` 中 Tauri 桥接（`_initDesktopTauriBridge` / `checkDesktopUpdate` / `installDesktopUpdate`）及「桌面端 sidecar」注释在网页版下已失效，可择机清理；`DESIGN.md` 标题仍含「Apple Minimalist」字样。

## 半成品与已知问题

- `portable/build_portable.py` 已在 Mac 本机实测：成功组装便携包（解压 214MB / zip 96MB）、内置 Python 3.12.15 可导入全部依赖、编译系统端侧助手、`/api/health` 返回 ok、whisper 预热优雅跳过（无 faster_whisper）；**Windows 便携包尚未构建/实测**。
- Gitee 镜像代码已就绪（派生逻辑自测通过），但未在真实 Gitee 镜像仓库上做端到端连通性验证。
- `app.js` 保留的 Tauri 桥接死代码（web 模式下 no-op）未清理，属低优先级、不影响功能。
- `handoff.config.json` 的 checks 未新增 `portable/build_portable.py`（按红线不擅自改动 checks）；该文件已在本轮由人工 `py_compile` 验证。

## 被阻塞 / 待确认

1. ~~是否删除旧桌面端目录与工作流~~ → **已确认删除，已完成**。
2. ~~热更新源策略~~ → **已确认 GitHub + Gitee 镜像，代码已实现**；待用户提供/创建 Gitee 镜像仓库地址以完成端到端实测。
3. ~~Windows 首次分发形态~~ → **已确认「内置便携 Python」**，脚本就绪；待 Windows 机器（或 CI）构建实测。

## 决定与原因

- **取消桌面端，统一使用 Mac & Windows 通用网页端**：桌面版在多台不同电脑上的适配（杀毒软件误报、系统签名、芯片/系统差异）和发版维护成本过高；统一网页端配合本地一键启动器，既保留数据存本机的隐私优势，又能实现几百 KB 级别的秒级热更新。
- **热更新采用「启动零阻塞 + 后台静默检查（3 秒超时）+ 白名单覆盖」**：避免网络波动卡死启动，同时从机制上保证个人数据与 API Key 绝对不被上传或覆盖。
- **分发采用「内置便携 Python」（python-build-standalone + uv）**：同事解压即用、免装 Python，绿色包 zip 约 96MB，兼顾体验与体积；Mac 已实测，Windows 需在目标平台构建。
- **热更新源采用「GitHub 优先 + Gitee 镜像容灾」**：缓解国内直连 GitHub 慢/不稳的问题，保持单源 3 秒超时静默降级、不阻塞启动。
