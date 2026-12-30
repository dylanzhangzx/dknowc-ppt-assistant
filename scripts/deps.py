#!/usr/bin/env python3
"""依赖检查与友好提示（反馈 0460，2026-12-24）。

背景：1.7.7 及以前，缺 `python-pptx` 时 `svg_to_pptx.py --help` 直接抛
`ModuleNotFoundError: No module named 'pptx'` 原始 traceback，用户看不懂也没有
可操作的安装指引。本模块在缺少硬依赖时打印中文提示并以 exit 2 退出。

当前唯一「硬依赖」：`python-pptx`（仅 SVG→PPTX 编译导出需要；素材检索、SVG 创作
不受影响）。`XlsxWriter` 为可选增强（缺失有回退），不在此强制。
"""

from __future__ import annotations

import sys

_INSTALL_HINT = (
    "缺少依赖：python-pptx（仅「SVG→PPTX 编译导出」需要，素材检索与 SVG 创作不受影响）。\n"
    "  安装方式（任选其一）：\n"
    "    1) python3 -m pip install python-pptx XlsxWriter\n"
    "    2) uv run --with python-pptx --with XlsxWriter python3 scripts/svg_to_pptx.py ..."
    "（需已安装 uv 且能联网下载依赖）\n"
    "    3) 系统 Python 受 PEP 668 保护、pip 报 externally-managed-environment 时："
    "改用 2) 的 uv 隔离方式（推荐），或 python3 -m venv ~/.venvs/dknowc 建虚拟环境后在其中 pip 安装；"
    "确认风险并获用户同意后才用 python3 -m pip install --break-system-packages python-pptx XlsxWriter\n"
    "  装好后重跑本条命令；初始化自检（scripts/initialize.py）可查看 python_pptx 状态。"
)


def require_pptx() -> None:
    """确认 python-pptx 可导入；缺失时打印中文指引并退出（exit 2）。"""
    try:
        import pptx  # noqa: F401
    except ImportError:
        print("Error: " + _INSTALL_HINT, file=sys.stderr)
        raise SystemExit(2) from None
