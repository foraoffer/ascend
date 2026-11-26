#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
登阶 · ASCEND —— 桌面启动器

做三件事：
1. 在 127.0.0.1 上起一个临时静态服务（这样浏览器才允许持久化 localStorage，
   file:// 直接打开在部分浏览器里会丢档）。
2. 优先用 pywebview 开一个无边框、可拖动、置顶的窗口（真正的桌面挂件感）。
3. 没有 pywebview 就退而求其次，用 Edge / Chrome 的 --app 模式开一个无地址栏窗口。

用法：
    python system.py              # 自动选择最佳方式
    python system.py --browser    # 强制用浏览器窗口（调试时方便按 F12）
    python system.py --normal     # 带边框的普通窗口，方便挪位置

依赖：Python 3.8+，无需第三方库；可选 pip install pywebview 获得置顶无边框窗口。
"""
import os
import socket
import sys
import threading
import time
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP_FILE = "index.html"
WIDTH, HEIGHT = 1180, 860


def pick_port(start=8712):
    """找一个空闲端口，避免和别的服务撞车。"""
    for port in range(start, start + 60):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("找不到可用端口")


class QuietHandler(SimpleHTTPRequestHandler):
    """默认的 handler 每次请求都刷一行日志，太吵。"""
    def log_message(self, fmt, *args):
        pass


def serve(port):
    handler = partial(QuietHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def find_chromium():
    """找 Edge / Chrome 的可执行文件。Windows 优先，mac/Linux 兜底。"""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/microsoft-edge",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def run_webview(url, on_top=True, frameless=True):
    """无边框 + 置顶 + 可拖动。这是最像「桌面挂件」的一种。"""
    import webview  # noqa: F401  (ImportError 会被上层捕获)

    webview.create_window(
        "登阶 · 系统",
        url,
        width=WIDTH,
        height=HEIGHT,
        frameless=frameless,
        easy_drag=frameless,
        on_top=on_top,
        background_color="#04070A",
        text_select=False,
    )
    webview.start()
    return True


def run_browser(url, profile_dir):
    """--app 模式：没有地址栏、没有标签页，看起来就是个独立程序。"""
    exe = find_chromium()
    if not exe:
        return False
    import subprocess
    profile_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        exe,
        "--app=" + url,
        "--window-size=%d,%d" % (WIDTH, HEIGHT),
        "--user-data-dir=" + str(profile_dir),
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-features=Translate,PrivacySandboxSettings4",
    ]
    print("  → 用 %s 的 --app 模式打开" % Path(exe).stem)
    proc = subprocess.Popen(cmd)
    proc.wait()
    return True


def main():
    force_browser = "--browser" in sys.argv
    normal = "--normal" in sys.argv
    if not (ROOT / APP_FILE).exists():
        sys.exit("找不到 %s，请确认文件和 system.py 在同一个目录。" % APP_FILE)

    port = pick_port()
    url = "http://127.0.0.1:%d/%s" % (port, APP_FILE)
    httpd = serve(port)

    print("=" * 52)
    print("  登阶 · ASCEND  v0.1")
    print("  http://127.0.0.1:%d" % port)
    print("=" * 52)

    launched = False
    if not force_browser:
        try:
            print("  → 使用 pywebview（%s）" % ("普通窗口" if normal else "无边框 · 可拖动 · 置顶"))
            run_webview(url, on_top=not normal, frameless=not normal)
            launched = True
        except ImportError:
            print("  → 未安装 pywebview，改用浏览器窗口")
            print("     （想要置顶悬浮效果：pip install pywebview）")
        except Exception as exc:  # 窗口创建失败时不要整个崩掉
            print("  → pywebview 启动失败：%s" % exc)

    if not launched:
        if not run_browser(url, ROOT / ".appprofile"):
            print("  → 没找到 Edge/Chrome，用默认浏览器打开")
            webbrowser.open(url)
            print("\n  关闭本窗口即退出（Ctrl+C）")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass

    httpd.shutdown()
    time.sleep(0.2)
    print("  已退出。进度已保存在本机。")


if __name__ == "__main__":
    main()
