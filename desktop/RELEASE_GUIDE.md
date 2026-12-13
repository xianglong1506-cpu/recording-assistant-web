# 「录音分析助手」桌面端发版与自动更新指南

## 一、核心设计（为什么更新不会丢数据）
- **程序本体**：安装后的桌面 App 只包含前端页面与轻量 Python Sidecar（以及 1 条脱敏演示记录）。
- **个人数据**：同事自己的录音、逐字稿、文档、声纹库与 API Key 永远存储在系统独立目录：
  - 系统用户应用数据目录（`com.recording.analysis.assistant`）
  - 可在 App 内「模型配置 → 高级设置 → 打开数据目录」一键直达。

---

## 二、首次配置推送通道（仅需 1 次）

1. **创建 GitHub 仓库**（建议公开仓库，免费高速且无需同事配置 Token），将本项目推送上去（注意 `.gitignore` 必须忽略 `data/`、`models/`、`desktop/src-tauri/target/`）。
2. **填入更新清单地址**：打开 `desktop/src-tauri/tauri.conf.json`，把 `plugins.updater.endpoints` 中的 `YOUR_GITHUB_OWNER/YOUR_REPO_NAME` 替换为你的真实仓库名，例如：
   ```json
   "https://github.com/zhangsan/recording-assistant/releases/latest/download/latest.json"
   ```
3. **配置签名私钥到 GitHub Secrets**：
   - 本机已生成 Ed25519 密钥对，私钥位于 `~/.tauri/recording-assistant.key`（公钥已自动写入 `tauri.conf.json`）。
   - 在 GitHub 仓库 `Settings → Secrets and variables → Actions` 新增：
     - `TAURI_SIGNING_PRIVATE_KEY`：粘贴 `~/.tauri/recording-assistant.key` 的完整内容。
     - `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`：留空（生成时未设密码）。

---

## 三、日常如何给同事推送新版本

推荐使用一键发版脚本（自动同步 4 处版本号、跑语法检查、并做发布前安全校验）：

```bash
./desktop/release.sh 1.0.1 "本次更新内容说明"
```

脚本依次执行：
1. 自动同步 4 处版本号（`server.py` / `desktop/package.json` / `tauri.conf.json` / `Cargo.toml`）。
2. 语法与编译检查（`node --check` + `py_compile`）。
3. **发布前安全校验**：打印完整待发布文件清单，检测敏感文件与根目录个人文件，命中即中止（撤销暂存，不提交、不推送）。
4. 人工确认（输入 `y` 才继续；可用 `--yes` 跳过确认）。

其它用法：

```bash
./desktop/release.sh --check 1.0.1   # 仅校验：打印清单+敏感检测，不修改文件、不提交、不推送
```

> 安全红线：`.gitignore` 已屏蔽 `data/`、`models/`、`config.json`、`*.key`、`*.pem`、`.env`、安装包产物，以及项目根目录下的个人文件（办公文档/音视频/图片/压缩包等）。请勿修改或绕过这些规则；个人文件请放入 `data/` 目录或项目根目录之外。

完成后，GitHub Actions 将在约 5–8 分钟内自动完成双端构建并更新 `latest.json`。同事打开「录音分析助手」即可收到更新弹窗，点一下 **「立即更新并重启」** 即可完成升级！
