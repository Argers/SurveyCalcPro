# -*- coding: utf-8 -*-
"""
SurveyCalcPro 图标生成器（以 assets/app_icon_source.png 为唯一图标源）

源图：坐标网格 + 青色 A→B 斜距线 + 橙色测站 + 坡角弧 + 高差虚线 + 绿点标注。
本脚本只负责按 Windows 图标规范缩放生成多尺寸资源，不改动原图任何内容：
  assets/app_icon.ico     16/24/32/48/64/128/256 多尺寸（exe 文件图标、窗口与任务栏图标）
  assets/app_icon.png     256x256（程序标题栏 44x44 展示）
  assets/app_icon_512.png 512x512（高分辨率备用）

以后要换图标：只需替换 assets/app_icon_source.png，再运行本脚本并重新打包即可。
"""

from __future__ import annotations

import os
from PIL import Image

BASE = 256
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def build_icon(assets: str) -> Image.Image:
    src = os.path.join(assets, "app_icon_source.png")
    if not os.path.isfile(src):
        raise FileNotFoundError(f"图标源图不存在：{src}")
    with Image.open(src) as im:
        icon = im.convert("RGBA")
    if icon.width != icon.height:
        raise ValueError(f"图标源图应为正方形，实际为 {icon.size}")
    return icon.resize((BASE, BASE), Image.Resampling.LANCZOS)


def main() -> None:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets = os.path.join(base_dir, "assets")
    os.makedirs(assets, exist_ok=True)

    icon = build_icon(assets)
    icon.save(os.path.join(assets, "app_icon.png"))
    icon.resize((512, 512), Image.Resampling.LANCZOS).save(
        os.path.join(assets, "app_icon_512.png")
    )
    icon.save(
        os.path.join(assets, "app_icon.ico"),
        format="ICO",
        sizes=ICO_SIZES,
    )
    print("图标已由 app_icon_source.png 重新生成：", assets)
    for size in ICO_SIZES:
        print(f"  ICO 尺寸 {size[0]}x{size[1]}")


if __name__ == "__main__":
    main()
