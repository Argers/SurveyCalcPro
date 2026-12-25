# -*- coding: utf-8 -*-
"""SurveyCalcPro 自动化功能自检（offscreen 运行，不显示窗口）"""

import os
import sys
import math

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QTableWidgetItem

import main as app_main
from diagram import GeometryDiagram
from core import (
    COORD_SURVEY,
    HEADERS, angle_to_grade, calculate_ab, deg_to_dms,
    dms_to_deg, grade_to_angle, read_excel_inputs,
    write_input_template, write_results_excel,
)


def main():
    app_main.set_windows_app_icon()
    app = QApplication(sys.argv)
    assert app_main.install_chinese_translator(app), "Qt 中文语言包加载失败"
    icon = QIcon(app_main.resource_path("assets/app_icon.ico"))
    assert not icon.isNull(), "图标加载失败"
    qss = app_main.resource_path("style.qss")
    assert os.path.isfile(qss), "QSS 未找到"
    with open(qss, "r", encoding="utf-8") as f:
        qss_text = f.read()
        app.setStyleSheet(qss_text)
    # 回归断言：独立弹出的 QMenu 不继承主窗口文字色，必须显式声明深色前景
    for block in ("QMenu {", "QMenu::item {"):
        start = qss_text.index(block)
        end = qss_text.index("}", start)
        assert "color: #1B2A3A;" in qss_text[start:end], f"{block} 缺少显式文字颜色"
    w = app_main.MainWindow(icon)
    print("[1] GUI 实例化 OK", flush=True)

    # 1. 手动计算精度
    for ed, v in zip((w.a_x, w.a_y, w.a_z, w.b_x, w.b_y, w.b_z),
                     ("0", "0", "0", "100", "0", "50")):
        ed.setText(v)
    r = w.compute_manual()
    assert abs(r.horizontal - 100) < 1e-9
    assert abs(r.slope - math.hypot(100, 50)) < 1e-9
    assert abs(r.azimuth_deg) < 1e-9
    assert abs(r.grade - 0.5) < 1e-9
    assert abs(r.slope_angle_deg - math.degrees(math.atan(0.5))) < 1e-9
    assert w.manual_result_labels["az_dms"].text() == "0°00′00.00″"
    assert w.manual_result_labels["grade"].text() == "0.500000"

    print("[2] 手动计算精度 OK", flush=True)

    # 2. 方位角四象限（测绘坐标系）
    assert abs(calculate_ab(0, 0, 0, 0, 100, 0).azimuth_deg - 90.0) < 1e-9
    assert abs(calculate_ab(0, 0, 0, -100, 0, 0).azimuth_deg - 180.0) < 1e-9
    assert abs(calculate_ab(0, 0, 0, 0, -100, 0).azimuth_deg - 270.0) < 1e-9
    assert abs(calculate_ab(0, 0, 0, 100, 0, 0, app_main.COORD_CAD).azimuth_deg - 90.0) < 1e-9

    print("[3] 四象限方位角 OK", flush=True)

    # 3. 批量表格：编辑自动重算
    w.append_blank_row()
    w.append_blank_row()
    assert w.table.rowCount() == 2
    for c, v in enumerate(("0", "0", "0", "100", "0", "50"), start=1):
        w.table.item(0, c).setText(v)
    app.processEvents()  # 驱动延迟重算定时器
    assert w.table.item(0, 10).text() == "100.000"  # 平距 D
    assert w.table.item(0, 11).text() == "111.803"  # 斜距 S
    assert w.table.item(0, 12).text() == "0.0000"   # 方位角
    assert w.table.item(0, 14).text() == "0.500000" # 坡度 i

    print("[4] 表格编辑自动重算 OK", flush=True)

    # 4. 复制粘贴（TSV）
    w.table.selectRow(0)
    w.copy_selected_cells()
    clip = QApplication.clipboard().text()
    assert "100" in clip
    w.table.clearSelection()
    w.table.setCurrentCell(1, 1)
    QApplication.clipboard().setText("0\t0\t0\t30\t40\t10\n1\t2\t3\t4\t5\t6")
    w.paste_clipboard()
    assert w.table.rowCount() == 3
    assert abs(float(w.table.item(1, 10).text()) - 50.0) < 1e-6  # 平距 √(30²+40²)
    assert abs(float(w.table.item(1, 11).text()) - math.sqrt(30**2 + 40**2 + 10**2)) < 1e-3

    print("[5] 复制粘贴 OK", flush=True)

    # 5. 删除选中行
    w.table.clearSelection()
    w.table.selectRow(2)
    w.delete_selected_rows()
    assert w.table.rowCount() == 2

    print("[6] 删除行 OK", flush=True)

    # 6. Excel 模板 -> 导入 -> 导出
    base = app_main.app_dir()
    tpl = os.path.join(base, "示例数据_测量坐标.xlsx")
    write_input_template(tpl)
    rows, notice = read_excel_inputs(tpl)
    assert len(rows) == 3 and notice, notice
    w.import_excel.__self__  # 确保方法存在
    w.clear_batch_table()
    w._batch_lock = True
    for i, vals in enumerate(rows):
        w.table.insertRow(i)
        w._set_row_data(i, vals)
    w._batch_lock = False
    w.recalculate_all()
    assert w.table.rowCount() == 3
    res_path = os.path.join(base, "示例成果_计算输出.xlsx")
    out_rows = [calculate_ab(*w._row_inputs(i), coord_mode=w.coord_mode).as_row(i + 1)
                for i in range(w.table.rowCount())]
    write_results_excel(res_path, out_rows)
    assert len(out_rows[0]) == len(HEADERS) == 19

    print("[7] Excel 模板/导入/导出 OK", flush=True)

    # 7. 换算页
    w.cv_d.setText("123"); w.cv_m.setText("45"); w.cv_s.setText("30.5")
    w.do_dms_to_deg()
    assert abs(float(w.out_dms_deg.text()) - 123.75847222) < 1e-6
    w.cv_deg.setText("123.75847222")
    w.do_deg_to_dms()
    assert w.out_deg_d.text() == "123" and w.out_deg_m.text() == "45"
    w.cv_grade.setText("0.5"); w.cv_grade_pct.setChecked(False)
    w.do_grade_to_angle()
    assert abs(float(w.out_angle_deg.text()) - 26.56505118) < 1e-5
    w.cv_angle.setText("26.56505118"); w.cv_angle_dms.setText("")
    w.do_angle_to_grade()
    assert abs(float(w.out_grade.text()) - 0.5) < 1e-5

    # 8. 帮助标签页与 F1
    assert w.tabs.count() == 4
    assert w.tabs.tabText(w.help_tab_index).strip() == "帮助"
    assert "一、程序能做什么" in w.help_browser.toPlainText()
    assert "八、常见问题" in w.help_browser.toPlainText()
    assert w.help_toc.count() == 8
    w.tabs.setCurrentIndex(0)
    QTest.keyClick(w, Qt.Key.Key_F1)
    app.processEvents()
    assert w.tabs.currentIndex() == w.help_tab_index, "F1 未切换到帮助标签"
    w.help_toc.setCurrentRow(4)
    app.processEvents()
    w.help_search.setText("方位角")
    w._find_in_help()
    assert "已定位" in w.status.currentMessage()
    w._copy_help_all()
    assert "平距 D" in QApplication.clipboard().text()
    w._zoom_help(1)
    assert w.help_zoom > 1.0
    print("[8] 帮助标签页 / F1 / 目录 / 查找 / 缩放 OK", flush=True)

    # 9. 表格右键菜单（含显式前景色，避免菜单文字看不见）
    menu = w.table.build_context_menu()
    real_acts = [a for a in menu.actions() if not a.isSeparator()]
    assert len(real_acts) == 8
    assert "复制选中单元格" in real_acts[0].text()
    assert "清空全部数据" in real_acts[-1].text()
    menu.close()
    print("[9] 右键菜单构建 OK", flush=True)

    # 10. Excel 剪贴板经右键菜单粘贴（表头、千分位、引号、结果列右键自动对齐）
    w.clear_batch_table()
    w.append_blank_row()
    excel_tsv = (
        "A_X(m)\tA_Y(m)\tA_Z(m)\tB_X(m)\tB_Y(m)\tB_Z(m)\r\n"
        '"1,000.0"\t"2,000.0"\t125.3\t"1,080.0"\t"2,060.0"\t133.8\r\n'
    )
    QApplication.clipboard().setText(excel_tsv)
    app.processEvents()
    w.table.clearSelection()
    w.table.setCurrentCell(0, 10)
    menu2 = w.table.build_context_menu()
    paste_act = [a for a in menu2.actions() if "粘贴" in a.text()][0]
    paste_act.trigger()
    app.processEvents()
    menu2.close()
    assert abs(float(w.table.item(0, 1).text()) - 1000.0) < 1e-6
    assert abs(float(w.table.item(0, 4).text()) - 1080.0) < 1e-6
    assert w.table.item(0, 10).text() == "100.000"
    assert "已跳过表头" in w.status.currentMessage()
    print("[10] Excel 右键粘贴（表头/千分位/列对齐）OK", flush=True)

    # 11. 输入框标准右键菜单中文化
    std_menu = w.cv_deg.createStandardContextMenu()
    texts = [a.text() for a in std_menu.actions()]
    assert any("Ctrl+Z" in t and "消" in t for t in texts), texts
    assert any("剪切" in t and "Ctrl+X" in t for t in texts), texts
    assert any("复制" in t and "Ctrl+C" in t for t in texts), texts
    assert any("粘贴" in t and "Ctrl+V" in t for t in texts), texts
    assert any("全选" in t and "Ctrl+A" in t for t in texts), texts
    assert not any(t.startswith(("Undo", "Redo", "Cut", "Copy", "Paste", "Delete", "Select All")) for t in texts), texts
    std_menu.close()
    print("[11] 输入框标准右键菜单中文 OK", flush=True)

    # 12. A→B 几何关系示意图实时刷新与渲染
    assert w.diagram.result is not None
    assert abs(w.diagram.result.horizontal - 100.0) < 1e-6
    for ed, v in zip((w.a_x, w.a_y, w.a_z, w.b_x, w.b_y, w.b_z),
                     ("0", "0", "100", "100", "50", "80")):
        ed.setText(v)
    app.processEvents()
    assert w.diagram.result is not None and abs(w.diagram.result.dz + 20.0) < 1e-9
    w.diagram.resize(800, 240)
    app.processEvents()
    assert w.diagram.grab().width() > 100
    print("[12] 几何关系示意图实时刷新 OK", flush=True)

    # 13. 标签避让：不压几何线、不重叠；斜距标签随坡角旋转且与斜线平行
    cases = [
        (1000, 2000, 125.3, 1080, 2060, 133.8),  # 示例缓上坡
        (0, 0, 100, 100, 50, 80),                 # 下坡
        (0, 0, 0, 100, -50, 80),                  # 第四象限陡坡
        (0, 0, 0, 100, 50, 80),                   # 第一象限陡坡
        (0, 0, 0, 100, 10, 1),                    # 近水平缓坡
        (0, 0, 0, 0, 0, 50),                      # 纯垂直高差
    ]
    for size in ((900, 240), (720, 200)):
        for vals in cases:
            d = GeometryDiagram()
            d.resize(*size)
            d.set_result(calculate_ab(*vals, coord_mode=COORD_SURVEY), 3, COORD_SURVEY)
            d.show()
            app.processEvents()
            assert abs(d.slope_label_angle - d.slope_line_angle) < 1e-9, \
                f"斜距标签未与斜线平行: size={size}, vals={vals}"
            d.close()
    # 陡坡场景确认旋转角确实随几何变化（非固定 0°）
    d = GeometryDiagram()
    d.resize(900, 240)
    d.set_result(calculate_ab(0, 0, 0, 100, 50, 80, coord_mode=COORD_SURVEY), 3, COORD_SURVEY)
    d.show()
    app.processEvents()
    assert abs(d.slope_label_angle) > 10.0
    d.close()
    print("[13] 示意图斜距文字随坡角平行 OK（原生平台零冲突由 verify_layout.py 验证）", flush=True)

    print("selftest OK | GUI 实例化 / 公式 / 表格编辑 / 复制粘贴 / 导入导出 / 换算 / 帮助与F1 / 右键粘贴 / 中文菜单 / 几何示意图 / 标签避让 全部通过")
    app.quit()


if __name__ == "__main__":
    main()
