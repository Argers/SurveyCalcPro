# -*- coding: utf-8 -*-
"""渲染三个标签页的界面预览图，用于 UI 视觉验收"""
import os
import sys

# 使用 Windows 原生平台渲染以验证中文字体
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon
import main as app_main


def main():
    app_main.set_windows_app_icon()
    app = QApplication(sys.argv)
    app_main.install_chinese_translator(app)
    icon = QIcon(app_main.resource_path("assets/app_icon.ico"))
    with open(app_main.resource_path("style.qss"), "r", encoding="utf-8") as f:
        app.setStyleSheet(f.read())
    w = app_main.MainWindow(icon)
    w.show()
    app.processEvents()
    out = os.path.join(app_main.app_dir(), "assets")

    # 1. 手动计算页
    app.processEvents()
    w.grab().save(os.path.join(out, "preview_manual.png"))

    # 2. 批量计算页（填入示例数据）
    w.tabs.setCurrentIndex(1)
    w._batch_lock = True
    sample = [
        (1000.0, 2000.0, 125.3, 1080.0, 2060.0, 133.8),
        (1000.0, 2000.0, 125.3, 950.0, 1980.0, 118.5),
        (3200.5, 4100.25, 86.4, 3350.75, 4250.6, 95.12),
        (500.0, 500.0, 10.0, 500.0, 600.0, 25.0),
    ]
    for i, vals in enumerate(sample):
        w.table.insertRow(i)
        w._set_row_data(i, vals)
    w._batch_lock = False
    w.recalculate_all()
    for _ in range(5):
        app.processEvents()
    w.table.viewport().repaint()
    app.processEvents()
    w.grab().save(os.path.join(out, "preview_batch.png"))

    # 3. 换算页
    w.tabs.setCurrentIndex(2)
    w.do_dms_to_deg()
    w.do_deg_to_dms()
    w.do_grade_to_angle()
    w.do_angle_to_grade()
    app.processEvents()
    w.grab().save(os.path.join(out, "preview_convert.png"))

    # 4. 帮助页（F1 对应入口）
    w.open_help_tab()
    app.processEvents()
    w.grab().save(os.path.join(out, "preview_help.png"))

    # 5. 表格右键菜单（验证菜单项文字可见）
    menu = w.table.build_context_menu()
    menu.show()
    app.processEvents()
    menu.grab().save(os.path.join(out, "preview_menu.png"))
    menu.close()

    # 6. 输入框标准右键菜单（验证中文翻译生效）
    std_menu = w.cv_deg.createStandardContextMenu()
    std_menu.show()
    app.processEvents()
    std_menu.grab().save(os.path.join(out, "preview_input_menu.png"))
    std_menu.close()
    print("预览图已生成：", out)
    app.quit()


if __name__ == "__main__":
    main()
