# PROGRESS.md — 录音分析助手接力进度

<!-- auto:start 脚本写入，勿手改 -->
- 序号：H008
- 时间：2026-12-13 21:41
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

12. **端到端热更新实测（本地模拟源，已通过）**：隔离应用副本 + 本地 HTTP 模拟更新源（版本 1.0.0 → 1.0.1），实测 `check`(has_update=true) → `apply`(updated=[server.py,web_updater.py,version.json,static/]) → 进程退出码 42 → 重启后 current_version=1.0.1 → `data/` 与 `config.json` 完好无损。H001 遗留的端到端验证已补齐。
13. **发现关键部署阻塞：GitHub 仓库当前为私有**：匿名 API / raw.githubusercontent.com 均返回 404（私有仓库对未认证请求返回 404），SSH 可访问（仓库存在）；远端仅有 `main` 分支（`feat/web-unified-update` 未推送），main 仍为 v1.0.0（桌面端时代）。意味着热更新匿名拉取与便携包匿名分发当前均不可用，需用户决策仓库公开性。
14. **双端 CI 构建 workflow（`.github/workflows/build-web.yml`）**：macos-14 + windows-latest 双 runner，astral-sh/setup-uv 装 Python 3.12，运行 `portable/build_portable.py` 产出便携包 zip 并上传 artifact；触发方式为 workflow_dispatch 或 v* 标签。
15. **build_portable.py 容错增强**：`_compile_speech_helper` 编译失败降级跳过（CI 或缺少 swiftc 环境不阻塞整包构建），仅失去系统端侧转写能力。
16. **Tauri 桥接死代码评估与最小清理**：保留 `checkDesktopUpdate`/`installDesktopUpdate` 等函数（web 分支仍承载更新逻辑，函数名含 Desktop 属历史命名，删除有连锁风险）；仅修正 1558-1559 过时注释。
17. **仓库迁移至公开新仓库 `recording-assistant-web`**：新建公开仓库承载网页版，`feat/web-unified-update` 全量推送为新仓库 `main`（36 个程序文件，零个人数据）；`web_updater.py` 的 `DEFAULT_REPO` 与 `AGENTS.md` 仓库地址已同步切换；热更新源连通性实测通过（`version.json`/`server.py`/源码 zip 匿名拉取均 HTTP 200，源码 zip 11.6MB）。
18. **双端 CI 便携包构建跑通（`build-web.yml`）**：打 `v1.0.0` 标签触发，macOS + Windows 双端产物均构建+自检成功（Mac 65MB / Win 60.6MB）。修复了 5 个 CI 问题：① `macos-14` 已退役改为 `macos-15`；② 依赖安装改用 `uv pip --break-system-packages`（standalone Python 无 pip）；③ Windows 构建改用 `uv run --no-project`（规避 `python` 指向 Store stub）；④ `_ensure_standalone_python` 改为从 `uv python dir` glob `cpython-3.12*` 定位真 standalone（规避 Windows 上 `uv python find` 返回 venv 的 `Scripts\python.exe`）；⑤ 构建脚本与 verify 步骤统一 UTF-8 输出（规避 Windows cp1252 打印中文 UnicodeEncodeError）。新增「Verify portable package」自检步骤（校验内置 Python + 依赖导入 + 关键文件）。

19. **v1.0.1 图标入包 + 双端 Release**：按用户截图复刻此前深蓝均衡器图标（`portable/assets/` 下 png/ico/icns + `portable/make_app_icon.py`）；Mac 包内置 `录音助手.app`（Finder 显示「录音分析助手」），Windows 包内置 `app_icon.ico/png` 与 `创建带图标快捷方式.ps1`。双端 CI 成功，`v1.0.1` Release 已发布。注意 GitHub 把中文资产名实际存成 `_Mac_.zip` / `_Windows_.zip`（页面标签仍显示中文名），下载直链需用 ASCII 名。
20. **v1.0.2 修复 Windows ffmpeg 缺失**：Windows 用户录音后报 `[WinError 2] 系统找不到指定的文件`，根因是便携包内没有 ffmpeg（网页版瘦身时移除了 `imageio-ffmpeg`）。`requirements-web.txt` 加回 `imageio-ffmpeg`，`server.py` 的 `_resolve_ffmpeg_bin()` 改为跨平台解析（Windows 找 `.exe`、PATH 用 `;` 分隔）；CI 自检新增 ffmpeg 存在性校验；双端 CI 成功，`v1.0.2` Release 已发布（Win 包约 104MB，多出的是 ffmpeg）。

## 当前真实状态（截至 v1.0.2 / 2026-12-13 21:40）

- 仓库已**公开**：`xianglong1506-cpu/recording-assistant-web`，`main` = `v1.0.2`；热更新匿名拉取（version.json / server.py / 源码 zip）均已实测 HTTP 200。早期"仓库私有匿名 404"的问题**已解决**。
- `.github/workflows/build-web.yml` 双端 CI 已多次真实运行成功，`v1.0.0`/`v1.0.1`/`v1.0.2` 三个 Release 均已发布双端资产。
- 本地 Mac 便携包已重建至 1.0.2：`dist_portable/recording-assistant-web-1.0.2-mac.zip`（含内置 ffmpeg、均衡器图标 App 入口）。
- 交接校验（`node scripts/handoff.mjs check`）通过：语法检查 0 出错，工作区干净，`allowPush=false`。

## 下一步（交接给 Gemini 的后续设计待办）

1. **Windows 便携包真机全流程实测**：CI 已构建+自检通过，但尚未在真实 Windows 机器验证双击启动 → 内置 Python 拉起服务 → 网页端打开 → 录音转写全流程。刚修的 ffmpeg 尤其要在真机确认云端 ASR 转写可用（原报错的录音可点「一键云端 AI 重试转写」复测）。
2. **Gitee 镜像端到端实测**：`web_updater.py` 的 `_build_sources()` 代码已就绪，待创建 Gitee 镜像仓库 + 配置 `WORKBENCH_GITEE_REPO` 后实测容灾连通性。
3. **网页版默认录音引擎**：`_isDesktopApp()` 在网页版恒为 false，Mac 网页版不会自动切到「系统麦克风」入口；需后端提供系统端侧转写可用性接口后重构默认引擎选择。
4. **核对 `ANTIGRAVITY_MODIFICATION_SPEC.md` 的 Task 1–5 完成情况**：该规格书较旧，部分前提已过时（其中 `?v=20261211-22` 现为 `20261213-6`、`build_app.py` 已随桌面端删除）。接手后先逐条核对实际代码，勿照旧文档直接改。

## 半成品与已知问题

- 端到端热更新实测已通过（本地模拟源 + 真实公开 GitHub 源）；Gitee 容灾分支代码就绪但未在真实镜像仓库验证。
- `app.js` 的 Tauri 桥接函数保留（web 分支仍承载更新逻辑），函数名含 Desktop 属历史命名；`handoff.config.json` 的 checks 未新增 `build_portable.py`（按红线不擅自改动 checks）。
- GitHub 中文资产名被存成 `_Mac_.zip`/`_Windows_.zip`，属已知平台行为，非缺陷。

## 被阻塞 / 待确认

1. Windows 真机双击启动 + 录音转写全流程实测（需 Windows 环境）。
2. Gitee 镜像仓库尚未创建，`WORKBENCH_GITEE_REPO` 待配置。
3. 旧仓库 `recording-analysis-assistant` 仍保留在 GitHub（含 v1.0.0 桌面端代码与 Release 资产），是否归档/删除待用户决定。
4. 用户表述的「后面的设计」具体范围待 Gemini 与用户确认：可能指视觉规范（`DESIGN.md`）落地，或 `ANTIGRAVITY_MODIFICATION_SPEC.md` 的功能待办，或上述后续工程项。接手时宜先问清优先级。

## 决定与原因

- **取消桌面端，统一使用 Mac & Windows 通用网页端**：桌面版在多台不同电脑上的适配（杀毒软件误报、系统签名、芯片/系统差异）和发版维护成本过高；统一网页端配合本地一键启动器，既保留数据存本机的隐私优势，又能实现几百 KB 级别的秒级热更新。
- **热更新采用「启动零阻塞 + 后台静默检查（3 秒超时）+ 白名单覆盖」**：避免网络波动卡死启动，同时从机制上保证个人数据与 API Key 绝对不被上传或覆盖。
- **分发采用「内置便携 Python」（python-build-standalone + uv）**：同事解压即用、免装 Python，绿色包 zip 约 96MB，兼顾体验与体积；Mac 已实测，Windows 需在目标平台构建。
- **热更新源采用「GitHub 优先 + Gitee 镜像容灾」**：缓解国内直连 GitHub 慢/不稳的问题，保持单源 3 秒超时静默降级、不阻塞启动。
- **双端 CI 自动构建（build-web.yml）**：macos + windows 双 runner 自动产出便携包，解决 Windows 便携包在 Mac 上无法交叉构建的问题；触发用 workflow_dispatch 或 v* 标签。
