#!/usr/bin/env bash
# 一键复跑（S4-GO-030）：建虚拟环境 -> pytest -> 清单核验 -> 自测跑脚本。
# 3 步全部通过才打印 SELFTEST: PASS；任一步失败即退出非 0。
set -euo pipefail
cd "$(dirname "$0")"

echo "=== 1/3 环境 ==="
# /tmp 是 512MB tmpfs，常被旧轮次占满；pip 的临时目录与缓存改放本仓内。
export TMPDIR="$PWD/.pip-tmp"
export PIP_CACHE_DIR="$PWD/.pip-cache"
mkdir -p "$TMPDIR" "$PIP_CACHE_DIR"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python --version

echo "=== 2/3 测试 ==="
# /tmp 是 512MB tmpfs，常被旧轮次占满；测试临时目录改放本仓内，避免“disk is full”。
.venv/bin/python -m pytest -q --basetemp=.pytest-tmp tests

echo "=== 3/3 清单与自测 ==="
sha256sum -c MANIFEST
mkdir -p reports
.venv/bin/python -c "import sys; sys.path.insert(0, 'tests'); from fixture_db import build_db; build_db(__import__('pathlib').Path('reports/sample.db'), 'all')"
.venv/bin/python scripts/check_consistency.py --db reports/sample.db \
  --rules config/rules.yaml --report-dir reports
.venv/bin/python scripts/mutation_check.py

echo "SELFTEST: PASS"
