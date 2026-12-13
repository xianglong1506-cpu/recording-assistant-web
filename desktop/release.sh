#!/usr/bin/env bash
set -euo pipefail

# ============================================================================
# 录音分析助手 — 发版脚本
# 流程：版本号同步 -> 语法检查 -> 发布前清单与安全校验 -> 人工确认 -> 提交打标签推送
# 安全校验：列出全部待发布文件，命中敏感/个人文件即中止，防止隐私数据误上传
# ============================================================================

# ---------- 参数解析 ----------
VER=""
NOTES=""
AUTO_YES=0
CHECK_ONLY=0
for _arg in "$@"; do
  case "$_arg" in
    --yes|-y) AUTO_YES=1 ;;
    --check) CHECK_ONLY=1 ;;
    *) if [ -z "$VER" ]; then VER="${_arg#v}"; else NOTES="$_arg"; fi ;;
  esac
done

if [ -z "$VER" ]; then
  echo "用法: ./desktop/release.sh <版本号, 如 1.0.1> [更新说明] [--yes] [--check]"
  echo "  --yes    跳过发布前人工确认"
  echo "  --check  仅校验（打印清单+敏感检测），不修改文件、不提交、不推送"
  exit 1
fi
[ -n "$NOTES" ] || NOTES="功能优化与问题修复"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

if ! echo "$VER" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+$'; then
  echo "❌ 版本号格式应为 x.y.z（例如 1.0.1）"
  exit 1
fi

# ---------- 语法与编译检查 ----------
node --check static/app.js
python3 -m py_compile server.py desktop/build_sidecar.py

# ---------- 发布前文件清单与安全校验 ----------
# 敏感模式：任何位置出现数据目录/密钥/安装包等一律中止
SENSITIVE_PATTERN='(^|/)(data|models)/|(^|/)config\.json$|\.(key|pem)$|(^|/)\.env($|\.)|\.(exe|dmg|msi|pkg|sig)$|\.app/'
# 个人文件扩展名：仅针对「项目根目录直列文件」检测（不影响 static/desktop/skills）
ROOT_PERSONAL_EXT='docx|xlsx|xls|csv|pdf|ppt|pptx|m4a|mp3|wav|flac|aac|mp4|mov|mkv|webm|jpg|jpeg|png|gif|webp|bmp|tif|tiff|heic|zip|7z|rar|bak'

if [ "$CHECK_ONLY" = "1" ]; then
  # 干跑：汇总 git add -A 会纳入的全部文件（未追踪未忽略 + 已修改 + 已暂存），不改动工作区
  STAGED_LIST="$( { git ls-files --others --exclude-standard; git diff --name-only; git diff --cached --name-only; } | sort -u )"
  MODE_LABEL="（校验模式，未做任何修改）"
else
  # 同步更新 4 处版本号
  python3 - "$VER" <<'PY'
import json, re, sys
from pathlib import Path

ver = sys.argv[1]

srv = Path("server.py")
txt = srv.read_text(encoding="utf-8")
txt_new = re.sub(r'APP_VERSION\s*=\s*"[^"]+"', f'APP_VERSION = "{ver}"', txt, count=1)
srv.write_text(txt_new, encoding="utf-8")

pkg = Path("desktop/package.json")
p_obj = json.loads(pkg.read_text(encoding="utf-8"))
p_obj["version"] = ver
pkg.write_text(json.dumps(p_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

tc = Path("desktop/src-tauri/tauri.conf.json")
t_obj = json.loads(tc.read_text(encoding="utf-8"))
t_obj["version"] = ver
tc.write_text(json.dumps(t_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

cg = Path("desktop/src-tauri/Cargo.toml")
c_txt = cg.read_text(encoding="utf-8")
c_new = re.sub(r'^version\s*=\s*"[^"]+"', f'version = "{ver}"', c_txt, count=1, flags=re.M)
cg.write_text(c_new, encoding="utf-8")
print(f"已同步更新 4 处版本号为 {ver}")
PY
  git add -A
  STAGED_LIST="$(git diff --cached --name-only)"
  MODE_LABEL=""
fi

# 打印待发布清单
if [ -z "$STAGED_LIST" ]; then
  echo "⚠️  没有待发布文件（工作区无改动）。"
  exit 0
fi

echo ""
echo "========================================================"
echo " 待发布文件清单（共 $(printf '%s\n' "$STAGED_LIST" | grep -c .) 个）${MODE_LABEL}"
echo "========================================================"
printf '%s\n' "$STAGED_LIST" | sed 's/^/  /'
echo "========================================================"
echo ""

# 敏感文件校验（任何位置）
if HIT=$(printf '%s\n' "$STAGED_LIST" | grep -E "$SENSITIVE_PATTERN"); then
  echo "❌ 检测到敏感文件或用户数据将被上传，已中止！命中文件："
  printf '%s\n' "$HIT" | sed 's/^/     - /'
  [ "$CHECK_ONLY" = "1" ] || git reset -q
  exit 1
fi

# 根目录个人文件校验
if HIT=$(printf '%s\n' "$STAGED_LIST" | grep -Ev '/' | grep -Ei "\.($ROOT_PERSONAL_EXT)$"); then
  echo "❌ 检测到项目根目录存在疑似个人文件，已中止！命中文件："
  printf '%s\n' "$HIT" | sed 's/^/     - /'
  [ "$CHECK_ONLY" = "1" ] || git reset -q
  exit 1
fi

echo "✅ 安全校验通过：未发现敏感文件或个人信息。"

if [ "$CHECK_ONLY" = "1" ]; then
  echo "（--check 模式到此结束，未提交、未推送。）"
  exit 0
fi

# 人工确认
if [ "$AUTO_YES" != "1" ]; then
  printf "是否继续提交并推送 v%s？(y/N): " "$VER"
  read -r CONFIRM
  case "$CONFIRM" in
    y|Y|yes|YES) ;;
    *) echo "已取消发布。"; git reset -q; exit 1;;
  esac
fi

git commit -m "release: v${VER} - ${NOTES}"
git tag -a "v${VER}" -m "${NOTES}"
git push origin main --tags

echo "✅ 已推送 v${VER} 至 GitHub！Actions 将在约 5-8 分钟内自动编出 Mac + Windows 安装包并推送给同事。"
