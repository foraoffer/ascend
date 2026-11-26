# -*- coding: utf-8 -*-
"""生成透明背景的应用图标（PNG + ICO）。改配色/形状后重跑即可。"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
S = 1024                      # 先按大图绘制再缩小，边缘才干净
PAPER = (243, 236, 222, 255)
PAPER_D = (231, 221, 203, 255)
RUST = (169, 106, 69, 255)
RUST_L = (192, 138, 99, 150)


def rounded_gradient(size, radius, top, bottom):
    """圆角矩形 + 竖向渐变。"""
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / max(1, size - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
        d.line([(0, y), (size, y)], fill=c)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    return out, mask


def build():
    pad = int(S * 0.055)
    radius = int(S * 0.235)
    card, mask = rounded_gradient(S - 2 * pad, radius, PAPER, PAPER_D)
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    canvas.paste(card, (pad, pad), card)

    d = ImageDraw.Draw(canvas)
    # 外描边
    d.rounded_rectangle(
        [pad, pad, S - pad - 1, S - pad - 1], radius=radius,
        outline=(150, 127, 99, 210), width=max(2, int(S * 0.012)),
    )
    # 顶部细横线（像卡片上的分隔线）
    ly = int(S * 0.30)
    d.line([(S * 0.26, ly), (S * 0.74, ly)], fill=RUST_L, width=max(2, int(S * 0.008)))

    # 勾
    w = int(S * 0.085)
    pts = [(S * 0.335, S * 0.575), (S * 0.455, S * 0.695), (S * 0.685, S * 0.415)]
    d.line(pts, fill=RUST, width=w, joint="curve")
    for px, py in (pts[0], pts[-1]):
        d.ellipse([px - w / 2, py - w / 2, px + w / 2, py + w / 2], fill=RUST)

    OUT.mkdir(exist_ok=True)
    canvas.resize((512, 512), Image.LANCZOS).save(OUT / "ascend.png")
    canvas.resize((256, 256), Image.LANCZOS).save(
        OUT / "ascend.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("写入", OUT / "ascend.ico")


if __name__ == "__main__":
    build()
