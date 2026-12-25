# -*- coding: utf-8 -*-
"""示意图标签避让验收（Windows 原生平台，使用真实字体度量）。

断言：所有数值标签不压几何线、不与其他文字重叠；斜距标签旋转角与斜距线一致。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from core import COORD_SURVEY, calculate_ab
from diagram import GeometryDiagram

CASES = [
    ("示例缓上坡", (1000, 2000, 125.3, 1080, 2060, 133.8)),
    ("下坡", (0, 0, 100, 100, 50, 80)),
    ("第四象限陡坡", (0, 0, 0, 100, -50, 80)),
    ("第一象限陡坡", (0, 0, 0, 100, 50, 80)),
    ("近水平缓坡", (0, 0, 0, 100, 10, 1)),
    ("纯垂直高差", (0, 0, 0, 0, 0, 50)),
    ("西南象限", (0, 0, 200, -100, -50, 150)),
    ("东南象限下坡", (0, 0, 200, 100, -50, 150)),
]


def main() -> None:
    app = QApplication(sys.argv)
    total = 0
    for size in ((900, 240), (720, 200)):
        for name, vals in CASES:
            d = GeometryDiagram()
            d.resize(*size)
            d.set_result(calculate_ab(*vals, coord_mode=COORD_SURVEY), 3, COORD_SURVEY)
            d.show()
            app.processEvents()
            assert d.layout_issues == 0, (
                f"标签冲突: size={size}, 场景={name}, 详情={d.layout_details}"
            )
            assert abs(d.slope_label_angle - d.slope_line_angle) < 1e-9, (
                f"斜距标签未与斜线平行: size={size}, 场景={name}"
            )
            print(f"OK  {size}  {name}  斜距旋转角={d.slope_label_angle:+.3f}°", flush=True)
            d.close()
            total += 1
    print(f"verify_layout OK | {total} 组场景全部零冲突，斜距标签与斜线严格平行", flush=True)
    app.quit()


if __name__ == "__main__":
    main()
