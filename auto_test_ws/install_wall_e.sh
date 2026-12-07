#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  echo "用法: $0 [Python 3.11+ 解释器路径]"
  exit 0
fi
if (( $# > 1 )); then
  echo "用法: $0 [Python 3.11+ 解释器路径]" >&2
  exit 2
fi

umask 077
workspace=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
venv="${XDG_CONFIG_HOME:-$HOME/.config}/orbbec-auto-test/nanobot-venv"
packages=(nanobot-ai==0.4.2)
skill_requirements="$workspace/../.claude/skills/orbbec-camera-use/references/retrieval/requirements.txt"
if [[ -f $skill_requirements ]]; then
  packages+=(-r "$skill_requirements")
fi

if [[ -e $venv && ! -f $venv/pyvenv.cfg ]]; then
  echo "安装目录已存在且不是 Python 虚拟环境: $venv" >&2
  exit 1
fi
if [[ ! -f $venv/pyvenv.cfg ]]; then
  mkdir -p "$(dirname "$venv")"
  if command -v uv >/dev/null; then
    uv venv --python "${1:-3.12}" "$venv"
  else
    python=${1:-python3}
    "$python" -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "WALL-E 需要 Python 3.11+，请传入解释器路径或使用 uv。")'
    "$python" -I -m venv "$venv"
  fi
fi

if command -v uv >/dev/null; then
  uv pip install --python "$venv/bin/python" "${packages[@]}"
else
  if ! "$venv/bin/python" -I -m pip --version >/dev/null 2>&1; then
    "$venv/bin/python" -I -m ensurepip
  fi
  "$venv/bin/python" -I -m pip install "${packages[@]}"
fi
"$venv/bin/python" -I -c 'from nanobot.cli.gateway_runtime import _run_gateway; from websockets.sync.client import unix_connect; from mcp.server.fastmcp import FastMCP'

if command -v systemctl >/dev/null && command -v systemd-escape >/dev/null; then
  unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  mkdir -p "$unit_dir"
  install -m 0644 "$workspace/systemd/wall-e-nanobot@.service" "$unit_dir/"
  if systemctl --user show-environment >/dev/null 2>&1; then
    systemctl --user daemon-reload
  fi
fi
echo "WALL-E 的 nanobot 运行环境已就绪: $venv"
