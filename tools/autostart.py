#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
开机自启开关 —— 你自己运行一次就行，不写注册表。

    python tools/autostart.py            安装：登录 Windows 后自动把卡片放上桌面
    python tools/autostart.py --status   看看现在开没开
    python tools/autostart.py --remove   卸载：不再自启

原理：往「启动」文件夹里放一个 .cmd，系统登录时会执行它。
用不惯随时删掉那个文件也一样。
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "ascend-widget.cmd"


def startup_dir():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        sys.exit("找不到 %APPDATA%，这个脚本只支持 Windows。")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def main():
    args = [a for a in sys.argv[1:] if a.strip()]
    if any(a in ("-h", "--help", "/?") for a in args):
        print(__doc__.strip())
        return
    unknown = [a for a in args if a not in ("--remove", "--status")]
    if unknown:
        print("不认识的参数：%s\n" % " ".join(unknown))
        print(__doc__.strip())
        sys.exit(2)

    target = startup_dir() / NAME
    if "--status" in args:
        print("已开启。" if target.exists() else "未开启。")
        if target.exists():
            print("文件：%s" % target)
        return
    if "--remove" in args:
        if target.exists():
            target.unlink()
            print("已取消开机自启：%s" % target)
        else:
            print("本来就没装。")
        return

    launch = ROOT / "launch.cmd"
    if not launch.exists():
        sys.exit("找不到 %s，请把仓库下完整。" % launch)
    if target.exists() and str(launch) in target.read_text(encoding="gbk", errors="replace"):
        print("已经是开启状态了：%s" % target)
        print("取消：python tools\\autostart.py --remove")
        return

    body = (
        "@echo off\r\n"
        "rem 登阶 · 任务日志 开机自启，由 tools/autostart.py 生成\r\n"
        'call "%s"\r\n' % launch
    )
    target.write_text(body, encoding="gbk", errors="replace")
    print("已加入开机自启：%s" % target)
    print("下次登录 Windows，卡片会自动出现。")
    print("取消：python tools\\autostart.py --remove")


if __name__ == "__main__":
    main()
