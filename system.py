#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
登阶 · ASCEND —— 桌面启动器

两种界面：
  小卡片 widget.html   286×226，透明、无边框、置顶、可拖动，贴在桌面上当任务框
  控制台 index.html    完整面板：主线/支线/每日、属性、契约、结算

两者共用同一份 localStorage 存档，改哪边都能看到。

用法：
    python system.py              桌面卡片（默认）
    python system.py --setup      只打开那张任务纸
    python system.py --console    控制台（管理任务、签契约）
    python system.py --both       两个一起开

依赖：Python 3.8+；建议 pip install pywebview（透明无边框置顶窗口）。
没有 pywebview 时退回 Edge/Chrome --app 窗口。
"""
import json
import os
import socket
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WIDGET = (302, 263)          # 请求尺寸；pywebview 会扣掉 15×37 的边框，实际客户区约 286×226
SETUP = (595, 797)           # 同上补偿，客户区约 580×760
CONSOLE = (1200, 880)
STATE_FILE = ROOT / ".window.json"


# ---------------------------------------------------------------- 本地服务
def pick_port(start=8712):
    for port in range(start, start + 60):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("找不到可用端口")


def probe_running(port=8712):
    """8712 上是不是已经跑着本程序——双击两次不该冒出两张卡片。"""
    try:
        import urllib.request

        with urllib.request.urlopen("http://127.0.0.1:%d/widget.html" % port, timeout=0.8) as r:
            return "任务日志" in r.read(4096).decode("utf-8", "ignore")
    except Exception:
        return False


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def serve(port):
    handler = partial(QuietHandler, directory=str(ROOT))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


# ---------------------------------------------------------------- 位置记忆
def load_pos():
    try:
        d = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return int(d.get("x")), int(d.get("y"))
    except Exception:
        return None


def save_pos(x, y):
    try:
        STATE_FILE.write_text(json.dumps({"x": x, "y": y}), encoding="utf-8")
    except Exception:
        pass


# ---------------------------------------------------------------- 开机自启
# 不写注册表：往「启动」文件夹放一个 .cmd，与 tools/autostart.py 同一套做法。
# 卡片右键菜单和控制台里的「开机自启」开关都走这两个函数。
STARTUP_NAME = "ascend-widget.cmd"


def _startup_file():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return (Path(appdata) / "Microsoft" / "Windows" / "Start Menu"
            / "Programs" / "Startup" / STARTUP_NAME)


def autostart_on():
    f = _startup_file()
    try:
        return bool(f and f.exists())
    except OSError:
        return False


def apply_autostart(flag):
    """开/关开机自启，返回操作后的真实状态。"""
    f = _startup_file()
    if f is None:
        return False
    try:
        if flag:
            launch = ROOT / "launch.cmd"
            if not launch.exists():
                return False
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(
                "@echo off\r\n"
                "rem 登阶 · 任务日志 开机自启，由 system.py 写入\r\n"
                'call "%s"\r\n' % launch,
                encoding="gbk", errors="replace",
            )
        elif f.exists():
            f.unlink()
    except OSError:
        pass
    return autostart_on()


# ---------------------------------------------------------------- JS <-> Python
class Api:
    """暴露给页面的原生能力：开控制台、拖动、调整大小。"""

    def __init__(self, base_url):
        self._base_url = base_url
        self._widget = None
        self._console = None
        self._setup = None
        self._last_save = 0.0

    # ---- 设置纸：第一次打开就先填这张 ----
    def open_setup(self):
        import webview
        if self._setup is not None:
            try:
                self._setup.restore()
                self._setup.show()
                return "focused"
            except Exception:
                self._setup = None
        self._setup = webview.create_window(
            "任务日志 · 设置", self._base_url + "setup.html",
            width=SETUP[0], height=SETUP[1], min_size=(500, 620),
            frameless=True, transparent=True, on_top=True,
            background_color="#f3ecde", js_api=self,
        )
        try:
            self._setup.events.shown += lambda *a: hide_from_taskbar("任务日志 · 设置")
        except Exception:
            pass
        return "opened"

    def finish_setup(self, saved=1):
        """设置完成：关掉纸，让卡片立刻重画。"""
        try:
            if self._widget is not None:
                self._widget.evaluate_js("try{reload();settle();writeS();}catch(e){}")
        except Exception:
            pass
        try:
            if self._console is not None:
                self._console.evaluate_js("try{location.reload();}catch(e){}")
        except Exception:
            pass
        try:
            if self._setup is not None:
                self._setup.destroy()
                self._setup = None
        except Exception:
            pass
        return "ok"

    def move_setup(self, dx, dy):
        w = self._setup
        if w is None:
            return None
        try:
            w.move(int(w.x) + int(dx), int(w.y) + int(dy))
        except Exception:
            pass
        return None

    def open_console(self):
        import webview
        if self._console is not None:
            try:
                self._console.restore()
                self._console.show()
                return "focused"
            except Exception:
                self._console = None
        self._console = webview.create_window(
            "登阶 · 控制台",
            self._base_url + "index.html",
            width=CONSOLE[0],
            height=CONSOLE[1],
            min_size=(900, 620),
            background_color="#04070A",
            js_api=self,
        )
        return "opened"

    def open_widget(self):
        if self._widget is not None:
            try:
                self._widget.show()
                return "focused"
            except Exception:
                self._widget = None
        self._widget = self._make_widget()
        return "opened"

    def close_console(self):
        try:
            if self._console is not None:
                self._console.destroy()
                self._console = None
        except Exception:
            pass
        return "ok"

    def move_by(self, dx, dy):
        w = self._widget
        if w is None:
            return None
        try:
            nx, ny = int(w.x) + int(dx), int(w.y) + int(dy)
            w.move(nx, ny)
            now = time.time()
            if now - self._last_save > 1.0:
                self._last_save = now
                save_pos(nx, ny)
        except Exception:
            pass
        return None

    def resize_widget(self, width, height):
        try:
            if self._widget is not None:
                self._widget.resize(max(240, int(width)), max(180, int(height)))
        except Exception:
            pass
        return None

    def quit(self):
        import webview
        for w in list(webview.windows):
            try:
                w.destroy()
            except Exception:
                pass
        return "bye"

    # ---- 开机自启开关（卡片右键菜单 / 控制台「数据」面板都调它） ----
    def autostart_state(self):
        return "on" if autostart_on() else "off"

    def set_autostart(self, flag=1):
        try:
            want = bool(int(flag))
        except (TypeError, ValueError):
            want = bool(flag)
        apply_autostart(want)
        now = autostart_on()
        return {"ok": now == want, "state": "on" if now else "off"}

    def _make_widget(self):
        import webview
        w, h = WIDGET
        pos = load_pos()
        kw = dict(
            frameless=True,
            transparent=True,
            on_top=True,
            easy_drag=False,      # 用页面里的自定义拖动，避免吞掉点击
            resizable=True,
            min_size=(240, 180),
        )
        if pos:
            kw["x"], kw["y"] = pos
        win = webview.create_window(
            "任务日志", self._base_url + "widget.html",
            width=w, height=h, background_color="#f3ecde", js_api=self, **kw
        )
        win.events.shown += lambda *a: hide_from_taskbar("任务日志")
        return win


def hide_from_taskbar(title):
    """让卡片不出现在任务栏和 Alt+Tab 里，更像桌面挂件。失败静默。"""
    if os.name != "nt":
        return
    try:
        import ctypes

        def work():
            time.sleep(0.7)
            u = ctypes.windll.user32
            hwnd = u.FindWindowW(None, title)
            if not hwnd:
                return
            GWL_EXSTYLE, WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = -20, 0x80, 0x40000
            cur = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
            u.SetWindowLongW(hwnd, GWL_EXSTYLE, (cur | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
            u.ShowWindow(hwnd, 0)
            u.ShowWindow(hwnd, 5)

        threading.Thread(target=work, daemon=True).start()
    except Exception:
        pass


# ---------------------------------------------------------------- 退路：浏览器窗口
def find_chromium():
    for p in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/microsoft-edge",
        "/usr/bin/google-chrome",
    ):
        if os.path.exists(p):
            return p
    return None


def run_browser(url, page, size):
    exe = find_chromium()
    if not exe:
        import webbrowser

        webbrowser.open(url + page)
        print("\n  已用默认浏览器打开，关闭本窗口即退出（Ctrl+C）")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        return
    import subprocess

    prof = ROOT / ".appprofile"
    prof.mkdir(exist_ok=True)
    cmd = [
        exe,
        "--app=%s%s" % (url, page),
        "--window-size=%d,%d" % size,
        "--user-data-dir=" + str(prof),
        "--no-first-run",
        "--no-default-browser-check",
    ]
    print("  → 浏览器 --app 模式（无 pywebview 时的退路：不能置顶/透明）")
    subprocess.Popen(cmd).wait()


# ---------------------------------------------------------------- 主流程
def main():
    args = set(sys.argv[1:])
    mode = "widget"
    if "--console" in args:
        mode = "console"
    elif "--both" in args:
        mode = "both"
    elif "--setup" in args:
        mode = "setup"

    for f in ("widget.html", "index.html"):
        if not (ROOT / f).exists():
            sys.exit("找不到 %s，请确认文件和 system.py 在同一目录。" % f)

    # 已经有一份在跑就别再开一张——两张卡片共用存档，会互相打架
    if mode in ("widget", "both", "setup") and probe_running():
        print("  桌上已经有一份任务日志在跑着了（端口 8712）。")
        print("  要关掉它：在卡片上按右键 → 退出。")
        return

    port = pick_port()
    url = "http://127.0.0.1:%d/" % port
    httpd = serve(port)

    label = {"widget": "桌面卡片", "console": "控制台", "both": "卡片 + 控制台", "setup": "任务纸"}[mode]
    print("=" * 56)
    print("  登阶 · ASCEND   |   %s" % label)
    print("  %s" % url)
    print("=" * 56)

    api = Api(url)
    started = False
    try:
        import webview
        if mode in ("widget", "both"):
            api._widget = api._make_widget()
        if mode in ("console", "both"):
            api._console = webview.create_window(
                "登阶 · 控制台",
                url + "index.html",
                width=CONSOLE[0], height=CONSOLE[1], min_size=(900, 620),
                background_color="#04070A", js_api=api,
            )
        if mode == "setup":
            api.open_setup()
        print("  → pywebview：%s" % ("透明 · 无边框 · 置顶 · 隐藏任务栏"
                                    if mode in ("widget", "both") else "普通窗口"))
        icon = ROOT / "assets" / "ascend.ico"
        opts = dict(private_mode=False, storage_path=str(ROOT / ".webview"))
        if icon.exists() and os.name == "nt":
            opts["icon"] = str(icon)
        try:
            webview.start(**opts)
        except TypeError:
            webview.start(private_mode=False)
        started = True
    except ImportError:
        print("  → 未安装 pywebview（pip install pywebview 可获得透明置顶卡片）")
    except Exception as exc:
        print("  → pywebview 启动失败：%s" % exc)

    if not started:
        if mode == "console":
            run_browser(url, "index.html", CONSOLE)
        elif mode == "setup":
            run_browser(url, "setup.html", SETUP)
        else:
            run_browser(url, "widget.html", WIDGET)

    if api._widget is not None:
        try:
            save_pos(api._widget.x, api._widget.y)
        except Exception:
            pass
    httpd.shutdown()
    time.sleep(0.15)
    print("  已退出。进度保存在本机。")


if __name__ == "__main__":
    main()
