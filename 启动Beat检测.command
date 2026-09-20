#!/bin/zsh
set -e
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "未找到 uv。请先安装 uv 后重试。"
  read -k 1 "?按任意键关闭"
  exit 1
fi
uv run --locked python -m beatdemo
