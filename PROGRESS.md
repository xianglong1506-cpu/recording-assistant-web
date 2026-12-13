# PROGRESS.md — 录音分析助手接力进度

<!-- auto:start 脚本写入，勿手改 -->
- 序号：H001
- 时间：2026-12-13 18:41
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

## 下一步

1. **完善 Mac & Windows 双端「双击一键启动」封装（优先）**
   - 为 Windows 用户补充双击启动脚本（调用内置便携 Python 或系统 Python 运行 `portable/start_web.py`）以及首次一键安装依赖脚本（自动配置国内 pip 镜像源安装 `requirements`）；为 Mac 用户补充双击启动脚本。
   - **验收标准**：在 Mac 本机实测运行启动脚本可正常打开本地 `127.0.0.1:8765` 页面，且不依赖手动敲命令；Windows 启动脚本使用 CRLF 换行与 UTF-8 编码，并同步纳入 `portable/pack_clean_portable.py` 白名单。
2. **清理或降级桌面端残留文案与入口（删除文件前需先征得用户同意）**
   - 检查 `static/index.html`、`static/app.js`、`static/manual.html`、`Windows安装使用说明.md` 中仍指向桌面端安装包的描述，统一改为「Mac / Windows 通用网页版 + 一键热更新」指引。
   - 询问用户是否保留 `desktop/` 目录和 `.github/workflows/release.yml` 作为归档，或确认后移除。
   - **验收标准**：界面和文档不再误导用户下载桌面安装包；修改 `static/` 后同步递增 `static/index.html` 两处 `?v=` 版本号并通过 `node --check static/app.js`。
3. **完善国内网络热更新加速与端到端自测**
   - 验证从公开 GitHub 仓库拉取 `version.json` 与源码压缩包的连通性；如国内直连较慢，在 `web_updater.py` 中增加可配置的多源容灾（如公司内网或 Gitee 镜像地址列表），并保持单源 3 秒超时不阻塞。
   - 在本地模拟 `version.json` 版本号递增（如 `1.0.0` → `1.0.1`），实测端到端「后台静默弹出提示 → 一键更新 → 退出码 42 自动重启 → 页面自动刷新 → `data/` 与 `config.json` 完好无损」。
   - **验收标准**：实测日志证明更新前后 `data/` 与 `config.json` 内容完全不变，且服务自动重启后页面显示新版本号。

## 半成品与已知问题

- `web_updater.py` 与前端一键更新逻辑已通过语法校验，但尚未在真实本机运行 `uvicorn` + 远端 GitHub 仓库做端到端热更新重启实测（受限于上一棒环境无法联网）。
- `portable/` 目前仅包含跨平台 `start_web.py` 与 `pack_clean_portable.py`，尚未补充 Windows 与 Mac 双击启动脚本（上一棒环境策略限制直接创建批处理脚本）。
- `scripts/handoff.mjs` 尚未复制到仓库根目录（上一棒环境无权限读取全局技能目录）。
- 工作区中还包含切换方向前的若干桌面端改动（`desktop/RELEASE_GUIDE.md`、`desktop/build_sidecar.py`、`desktop/release.sh`、`desktop/src-tauri/Info.plist`、`desktop/src-tauri/tauri.macos.conf.json`、`Windows安装使用说明.md`），需由 WorkBuddy 与用户确认保留还是清理。

## 被阻塞 / 待确认

1. **是否删除旧桌面端目录与工作流**：`desktop/` 目录、`.github/workflows/release.yml`、根目录旧安装包与旧应用包是否需要清理？（按红线，删除前必须先经用户确认。）
2. **热更新源策略**：同事电脑是否可稳定访问公开 GitHub 仓库，还是需要同步配置 Gitee / 公司内网共享盘作为备用更新源？
3. **Windows 首次分发形态**：发给同事的 Windows 绿色包是否需要内置 Python 嵌入式运行时（约 60–100 MB，解压即用免装 Python），还是要求同事先装 Python？

## 决定与原因

- **取消桌面端，统一使用 Mac & Windows 通用网页端**：桌面版在多台不同电脑上的适配（杀毒软件误报、系统签名、芯片/系统差异）和发版维护成本过高；统一网页端配合本地一键启动器，既保留数据存本机的隐私优势，又能实现几百 KB 级别的秒级热更新。
- **热更新采用「启动零阻塞 + 后台静默检查（3 秒超时）+ 白名单覆盖」**：避免网络波动卡死启动，同时从机制上保证个人数据与 API Key 绝对不被上传或覆盖。
