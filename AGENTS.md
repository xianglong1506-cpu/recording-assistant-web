# AGENTS.md — 录音分析助手（Recording Analysis Assistant）

## 一、项目定位与当前架构决策

- **本地路径**：`/Users/longxiang/.gemini/users/user1/meeting-workbench`
- **GitHub 仓库**：`xianglong1506-cpu/recording-analysis-assistant`（公开仓库，`main` 分支）
- **Python 虚拟环境**：`/Users/longxiang/.gemini/users/user1/meeting-tools-venv/bin/python`
- **最新架构方向（2026-12-13 拍板）**：
  - **取消桌面端（Tauri / Sidecar）打包路线**，统一改为 **Mac & Windows 通用本地网页端**。
  - **核心分发与更新模式**：首次分发纯净绿色网页版（绝不含个人文件），后续通过公开 GitHub 仓库实现 **免登录、启动不阻塞（3 秒超时兜底）、网页端后台静默检查 + 一键热更新**。
  - **技术栈**：Python FastAPI（`server.py` + `web_updater.py`，运行于 `127.0.0.1:8765`）+ 原生 HTML/CSS/JS（`static/index.html`、`static/styles.css`、`static/app.js`、`static/manual.html`），不引入 React/Vue 构建链。

## 二、通用接力红线

1. **不编造**：没有的数据写「待确认」。没在本机实际执行过的命令，不写输出、不写「已验证」；远程/沙箱结果不算本机验证。
2. **数据与隐私隔离**：绝不打开、打印、打包或提交生产数据、个人文件、未脱敏数据库、API Key 与签名密钥。`.gitignore` 已屏蔽 `/data/`、`/models/`、`config.json`、`*.key`、`*.pem`、`.env`、`*.exe`、`*.msi`、`*.dmg`、`.update_backup/`、`dist_portable/` 等，严禁修改或绕过。
3. **新增依赖先确认**：新增第三方 Python/前端依赖前先询问用户。
4. **Git 规范**：默认只做本地提交（`allowPush` 为 `false`）。禁止未经允许 `push`、`force push`、改写历史、`--no-verify`、`reset --hard`、`stash`、用 `checkout/restore/clean` 丢弃改动、手工改 `.git/`。
5. **分支规范**：新功能在 `feat/xxx` 分支开发，不直接动 `main`；接手时沿用当前分支；仅当用户明确说「合并」才并入 `main`。
6. **验证诚信**：不许为通过而改测试期望值、删用例，或改 `handoff.config.json` 的 `checks`、`allow`、`blockDataFiles`。
7. **删除文件前先问用户**：尤其是清理历史 `desktop/` 目录、`.github/workflows/release.yml` 或旧打包脚本前，必须先征得用户确认。

## 三、项目专有开发红线

1. **保留原有数据结构与三大分组**：不破坏 `meeting.json` 字段兼容性；严格保留左侧栏「会议与调研」「知识与底稿」「常用文件库」三大分组逻辑。
2. **界面文案与弹窗规范**：所有用户可见界面文案、按钮、Toast 中**不得**出现平台/系统品牌名称，统一使用「录音助手 / 系统麦克风 / 系统端侧转写 / 本机 / 网页版」；全站弹窗保持极简白底圆角卡片风格，严禁使用浏览器原生 `prompt()` / `confirm()` / `alert()`。
3. **静态资源缓存刷新**：每次改动 `static/app.js` 或 `static/styles.css`，必须同步递增 `static/index.html` 中两处的 `?v=` 查询版本号（当前为 `?v=20261213-4`）。
4. **智谱模型兼容性**：不要给智谱模型传 `thinking: {"type": "disabled"}`（会触发 HTTP 400 `1210`）。
5. **热更新白名单铁律**：`web_updater.py` 与纯净打包脚本 `portable/pack_clean_portable.py` 必须严格执行白名单，仅允许覆盖程序代码文件，严禁触碰或打包 `data/`、`config.json`、`models/`、`*.key` 等个人数据。

## 四、本机校验命令

```bash
cd /Users/longxiang/.gemini/users/user1/meeting-workbench
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
node --check static/app.js
/Users/longxiang/.gemini/users/user1/meeting-tools-venv/bin/python -m py_compile server.py web_updater.py portable/start_web.py portable/pack_clean_portable.py
```
