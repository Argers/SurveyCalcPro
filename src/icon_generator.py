# -*- coding: utf-8 -*-
"""
SurveyCalcPro 图标生成器
视觉主题：线条勾勒的山峰（主视觉）+ 金色方位度盘 + A→B 照准斜距线 + 平距基线 + 坡角弧
采用纯线条勾勒风格，商务深蓝底，金色与青白描边，辨识度高且缩小到 16px 仍清晰
输出：assets/app_icon.ico（多尺寸）、assets/app_icon.png、assets/app_icon_512.png
"""

from __future__ import annotations

import math
import os
from PIL import Image, ImageDraw, ImageFilter

S = 4
BASE = 256
W = BASE * S

NAVY_TOP = (10, 30, 52)
NAVY_BOT = (24, 74, 118)
GOLD = (236, 188, 96)
GOLD_LIGHT = (255, 224, 158)
CYAN = (104, 216, 242)
WHITE = (240, 247, 255)


def v(n: float) -> int:
    return int(round(n * S))


def pt(x: float, y: float) -> tuple[int, int]:
    return (v(x), v(y))


def stroke(d: ImageDraw.ImageDraw, points, color, width: float, round_caps: bool = True) -> None:
    """带圆头圆角的多段折线，保证线条勾勒的顺滑质感"""
    p = [pt(x, y) for x, y in points]
    w = v(width)
    d.line(p, fill=color, width=w, joint="curve")
    if round_caps:
        r = w / 2
        for x, y in (p[0], p[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def build_icon() -> Image.Image:
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 深蓝渐变底
    for y in range(W):
        t = y / max(1, W - 1)
        r = int(NAVY_TOP[0] + (NAVY_BOT[0] - NAVY_TOP[0]) * t)
        g = int(NAVY_TOP[1] + (NAVY_BOT[1] - NAVY_TOP[1]) * t)
        b = int(NAVY_TOP[2] + (NAVY_BOT[2] - NAVY_TOP[2]) * t)
        d.line([(0, y), (W, y)], fill=(r, g, b, 255))

    # 顶部柔光
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([pt(-30, -90), pt(286, 120)], fill=(125, 205, 255, 44))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(v(28))))

    # 圆角裁切
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=v(46), fill=255)
    img.putalpha(mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([v(7), v(7), W - v(8), W - v(8)],
                        radius=v(40), outline=(148, 205, 245, 120), width=v(2))

    # ---- 线条勾勒的山峰（主视觉）----
    # 远层山脊（青色细线，淡）
    far_ridge = [(36, 170), (70, 128), (96, 146), (130, 104), (160, 132), (190, 108), (220, 170)]
    stroke(d, far_ridge, (120, 200, 232, 100), 3.4)

    # 主山脊（白色粗线，圆角勾勒）：左小峰 + 中央主峰 + 右次峰
    main_ridge = [
        (34, 180), (76, 120), (104, 144),
        (146, 68), (178, 116), (198, 96), (222, 180),
    ]
    stroke(d, main_ridge, WHITE + (248,), 6.8)

    # 主峰雪线/山脊纹理（短细线，增强山峰辨识度）
    stroke(d, [(146, 68), (137, 90), (147, 102)], (190, 224, 245, 195), 2.8)
    stroke(d, [(76, 120), (69, 138), (77, 146)], (190, 224, 245, 165), 2.4)
    stroke(d, [(198, 96), (192, 116), (200, 124)], (190, 224, 245, 150), 2.2)

    # ---- 测量元素（与软件功能呼应）----
    ax, ay = 44.0, 194.0     # A 测站
    bx, by = 146.0, 68.0     # B 目标点（主峰顶）

    # 平距基线（白色细线）
    stroke(d, [(ax, ay), (bx, ay)], WHITE + (215,), 3.2, round_caps=False)
    # 高差投影虚线
    yy = by + 6
    while yy < ay - 4:
        stroke(d, [(bx, yy), (bx, min(yy + 8, ay - 4))], (255, 255, 255, 150), 2.4, round_caps=False)
        yy += 14
    # 直角符号
    stroke(d, [(bx - 11, ay), (bx - 11, ay - 11), (bx, ay - 11)], (255, 255, 255, 150), 2.0, round_caps=False)

    # 斜距照准视线（金色高亮）
    stroke(d, [(ax, ay), (bx, by)], GOLD + (65,), 12.0)
    stroke(d, [(ax, ay), (bx, by)], GOLD_LIGHT + (255,), 4.2)

    # 坡角弧（A 处，斜距与平距夹角）
    slope_deg = math.degrees(math.atan2(ay - by, bx - ax))
    arc_r = 38.0
    arc_pts = []
    for i in range(25):
        a = math.radians(-slope_deg * i / 24.0)
        arc_pts.append((ax + arc_r * math.cos(a), ay + arc_r * math.sin(a)))
    stroke(d, arc_pts, CYAN + (255,), 3.4, round_caps=False)

    # A / B 测站靶点
    for (px, py), outer in [((ax, ay), WHITE + (255,)), ((bx, by), GOLD_LIGHT + (255,))]:
        r = 8.5
        d.ellipse([pt(px - r, py - r), pt(px + r, py + r)], fill=outer)
        d.ellipse([pt(px - 3.5, py - 3.5), pt(px + 3.5, py + 3.5)], fill=NAVY_TOP + (255,))

    return img.resize((BASE, BASE), Image.Resampling.LANCZOS)


def main() -> None:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets = os.path.join(base_dir, "assets")
    os.makedirs(assets, exist_ok=True)
    icon = build_icon()
    icon.save(os.path.join(assets, "app_icon.png"))
    icon.resize((512, 512), Image.Resampling.LANCZOS).save(os.path.join(assets, "app_icon_512.png"))
    icon.save(
        os.path.join(assets, "app_icon.ico"),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("图标已生成：", assets)


if __name__ == "__main__":
    main()
