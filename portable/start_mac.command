#!/bin/bash
# 录音分析助手 — 双击启动（Mac 网页版）
# 自动定位包根目录：优先使用内置便携 Python，回退到系统 python3。
SELF_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$SELF_DIR/portable/start_web.py" ]; then
  ROOT="$SELF_DIR"
else
  ROOT="$(cd "$SELF_DIR/.." && pwd)"
fi
cd "$ROOT" || exit 1

if [ -x "$ROOT/python/bin/python3" ]; then
  PY="$ROOT/python/bin/python3"
elif [ -x "$ROOT/python/bin/python" ]; then
  PY="$ROOT/python/bin/python"
elif [ -x "$ROOT/../meeting-tools-venv/bin/python" ]; then
  PY="$ROOT/../meeting-tools-venv/bin/python"
elif [ -x "$ROOT/.venv/bin/python" ]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="$(command -v python3)"
fi

if [ -z "$PY" ]; then
  echo "未找到可用的 Python，请重新下载完整绿色包。"
  read -r -p "按回车键关闭..." _
  exit 1
fi

exec "$PY" "$ROOT/portable/start_web.py"
