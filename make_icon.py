#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成 katharsis 图标：黑色大写 K，背后一把红色匕首。

    python make_icon.py            # 生成 assets/katharsis.png 与 katharsis.ico

纯 Pillow，不联网。改配色改下面几个常量就行。
"""

import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
SIZE = 512

RED_LIGHT = (226, 59, 46)
RED_MID = (176, 32, 22)
RED_DARK = (92, 15, 10)
BLACK = (12, 12, 14)
WHITE = (245, 245, 248)
FONT_CANDIDATES = ("C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/arialbd.ttf")


def load_font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def draw_dagger(img):
    """竖放的红匕首：柄在上、刃朝下，整把贯穿画面中线。"""
    d = ImageDraw.Draw(img)
    cx = SIZE // 2

    # 刃：从护手下方收窄成尖
    d.polygon([(cx - 17, 176), (cx + 17, 176), (cx + 11, 402), (cx, 468), (cx - 11, 402)],
              fill=RED_MID)
    # 刃面高光（左半）
    d.polygon([(cx - 13, 184), (cx - 2, 184), (cx - 2, 404), (cx - 8, 420)],
              fill=RED_LIGHT)
    # 血槽中线
    d.line([(cx + 4, 190), (cx + 4, 392)], fill=RED_DARK, width=3)

    # 护手
    d.rounded_rectangle([cx - 78, 150, cx + 78, 176], radius=8, fill=RED_DARK)
    d.rounded_rectangle([cx - 70, 154, cx + 70, 162], radius=4, fill=RED_MID)

    # 柄
    d.rounded_rectangle([cx - 15, 72, cx + 15, 152], radius=6, fill=(46, 10, 8))
    for i in range(4):
        y = 82 + i * 18
        d.line([(cx - 15, y), (cx + 15, y + 8)], fill=RED_MID, width=5)

    # 柄首
    d.ellipse([cx - 24, 34, cx + 24, 82], fill=RED_DARK)
    d.ellipse([cx - 16, 42, cx + 4, 62], fill=RED_LIGHT)


def draw_k(img):
    """黑色大写 K，细白描边让它在红底上不粘连。"""
    d = ImageDraw.Draw(img)
    font = load_font(330)
    text = "K"
    bbox = d.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    x = (SIZE - w) / 2 - bbox[0]
    y = (SIZE - h) / 2 - bbox[1]
    d.text((x, y), text, font=font, fill=BLACK, stroke_width=5, stroke_fill=WHITE)


def main():
    os.makedirs(ASSETS, exist_ok=True)

    # 1) 先画匕首，稍微模糊一下制造"背景感"
    dagger_layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw_dagger(dagger_layer)
    dagger_layer = dagger_layer.filter(ImageFilter.GaussianBlur(1.2))

    # 2) 压暗一点点，让它退到后面
    overlay = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 40))
    dagger_layer = Image.alpha_composite(dagger_layer, overlay)

    # 3) 阴影 + K
    k_layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw_k(k_layer)

    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 110), (0, 0), k_layer.split()[3])
    shadow = shadow.filter(ImageFilter.GaussianBlur(10))

    img = Image.alpha_composite(dagger_layer, shadow)
    img = Image.alpha_composite(img, k_layer)

    png = os.path.join(ASSETS, "katharsis.png")
    img.save(png)
    print("PNG:", png)

    ico = os.path.join(ASSETS, "katharsis.ico")
    img.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ICO:", ico)

    # 顺手出个深色背景版本，方便当仓库 social 图
    bg = Image.new("RGBA", (SIZE, SIZE), (18, 20, 28, 255))
    social = Image.alpha_composite(bg, img)
    sp = os.path.join(ASSETS, "katharsis-dark.png")
    social.save(sp)
    print("深色版:", sp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
