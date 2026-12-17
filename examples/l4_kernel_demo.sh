#!/usr/bin/env bash
# L4 Kernel 入口演示。
# 运行：cd omostation-l4-kernel && uv run bash examples/l4_kernel_demo.sh
set -euo pipefail
uv run l4-kernel --help | head -30
