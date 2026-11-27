#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""挑一个能开透明无边框卡片的解释器。

launch.cmd 会调用它。输出一行：优先「装了 pywebview 的解释器」的 pythonw.exe；
一个都没有时，退而输出任意可用的 python（此时卡片会退回浏览器模式）。

为什么需要它：
    PATH 里可能有好几个 python.exe（商店版、独立版、venv）。
    `where pythonw` 只会拿到第一个，而第一个未必装了 pywebview ——
    拿到那个的话，卡片就变成带系统边框的浏览器窗口，不是无边框卡片。
"""
import os
import subprocess
import sys
from pathlib import Path


def on_path(name):
    """按 PATH 顺序列出所有同名可执行文件（不调 where.exe，跨平台也稳）。"""
    out, seen = [], set()
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if not d:
            continue
        f = Path(d) / name
        try:
            if f.is_file():
                k = str(f).lower()
                if k not in seen:
                    seen.add(k)
                    out.append(f)
        except OSError:
            pass
    return out


def has_webview(exe):
    try:
        r = subprocess.run(
            [str(exe), "-c", "import webview"],
            capture_output=True, timeout=30,
        )
        return r.returncode == 0
    except Exception:
        return False


def windowless(exe):
    """同目录下的 pythonw.exe（不弹黑框）；没有就退回 python.exe。"""
    w = exe.with_name("pythonw.exe")
    return w if w.is_file() else exe


def main():
    cands = [Path(sys.executable)]
    cands += on_path("python.exe") + on_path("pythonw.exe")

    uniq, seen = [], set()
    for c in cands:
        try:
            k = str(c.resolve()).lower()
        except OSError:
            k = str(c).lower()
        if k not in seen:
            seen.add(k)
            uniq.append(c)

    for c in uniq:
        if has_webview(c):
            print(windowless(c))
            return 0

    if uniq:
        print(windowless(uniq[0]))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
