# -*- coding: utf-8 -*-
"""
SurveyCalcPro - 测量坐标反算专业版
A→B 斜距、平距、方位角、坡度 i、坡角 α；度分秒↔度；坡度↔坡角；Excel 批量计算
商务风高清 GUI，Windows 任务栏图标与程序图标一致
"""

from __future__ import annotations

import ctypes
import html
import os
import re
import sys
from typing import List, Optional, Sequence

from PyQt6.QtCore import Qt, QTimer, QTranslator, QUrl
from PyQt6.QtGui import (
    QAction, QDesktopServices, QFont, QIcon, QKeySequence, QShortcut, QTextCursor,
)
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMenuBar,
    QMessageBox, QPushButton, QSizePolicy, QSpacerItem, QStatusBar,
    QTabWidget, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import (  # noqa: E402
    COORD_CAD, COORD_SURVEY, HEADERS, CalcResult,
    angle_to_grade, calculate_ab, deg_to_dms, deg_to_dms_text,
    dms_to_deg, grade_to_angle, parse_dms_text,
    read_excel_inputs, write_input_template, write_results_excel,
)
from help_content import HELP_TEXT, build_help_html  # noqa: E402
from diagram import GeometryDiagram  # noqa: E402

APP_ID = "SurveyCalcPro.Enterprise.v1.0"
WINDOW_TITLE = "SurveyCalcPro  测量坐标反算专业版"


def app_dir() -> str:
    """程序所在目录（源码运行=项目根目录；打包后=exe 所在目录）"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(name: str) -> str:
    """兼容 PyInstaller onefile 与源码运行的资源定位"""
    candidates = []
    if hasattr(sys, "_MEIPASS"):
        candidates.append(os.path.join(sys._MEIPASS, name))
        candidates.append(os.path.join(sys._MEIPASS, "assets", os.path.basename(name)))
    base = app_dir()
    candidates.append(os.path.join(base, name))
    candidates.append(os.path.join(base, "assets", os.path.basename(name)))
    candidates.append(os.path.join(base, "src", os.path.basename(name)))
    for p in candidates:
        if os.path.isfile(p):
            return p
    return candidates[0]


def set_windows_app_icon() -> None:
    """让 Windows 任务栏使用与程序相同的独立图标，而非/pythonw 默认图标"""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def install_chinese_translator(app: QApplication) -> bool:
    """加载 Qt 简体中文语言包，使输入框/文本域标准右键菜单与系统按钮显示中文"""
    candidates = [resource_path("assets/qtbase_zh_CN.qm")]
    try:
        import PyQt6
        candidates.append(
            os.path.join(os.path.dirname(PyQt6.__file__), "Qt6", "translations", "qtbase_zh_CN.qm")
        )
    except Exception:
        pass
    for p in candidates:
        if os.path.isfile(p):
            tr = QTranslator(app)
            if tr.load(p):
                app.installTranslator(tr)
                # 保持 Python 侧引用，防止翻译器被回收后恢复英文
                app._zh_translator = tr
                return True
    return False


# ---------------------------------------------------------------------------
# Excel 式可编辑表格
# ---------------------------------------------------------------------------

class ExcelLikeTable(QTableWidget):
    """支持双击编辑、Ctrl+C/V 复制粘贴、Delete 删除选中行、右键菜单的表格"""

    def __init__(self, parent: "MainWindow"):
        super().__init__(parent)
        self.owner = parent
        self.setColumnCount(len(HEADERS))
        self.setHorizontalHeaderLabels(HEADERS)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.verticalHeader().setDefaultSectionSize(28)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setMinimumSectionSize(76)
        self.horizontalHeader().setStretchLastSection(False)
        self.setMinimumHeight(260)
        for c in range(len(HEADERS)):
            self.setColumnWidth(c, 88 if c in (0, 13, 16, 18) else 104)
        self.cellChanged.connect(self.owner.on_batch_item_changed)

    def keyPressEvent(self, event):
        mods = event.modifiers()
        key = event.key()
        if mods & Qt.KeyboardModifier.ControlModifier:
            if key == Qt.Key.Key_C:
                self.owner.copy_selected_cells()
                return
            if key == Qt.Key.Key_V:
                self.owner.paste_clipboard()
                return
            if key == Qt.Key.Key_A:
                self.selectAll()
                return
        if key == Qt.Key.Key_Delete:
            self.owner.delete_selected_rows()
            return
        if key == Qt.Key.Key_Backspace:
            self.owner.clear_selected_cells()
            return
        super().keyPressEvent(event)

    def build_context_menu(self) -> QMenu:
        """构建表格右键菜单（与 Excel 式操作一致）"""
        menu = QMenu(self)
        acts = [
            ("复制选中单元格  Ctrl+C", self.owner.copy_selected_cells),
            ("粘贴到表格  Ctrl+V", self.owner.paste_clipboard),
            None,
            ("在上方插入行", self.owner.insert_row_above),
            ("在下方插入行", self.owner.insert_row_below),
            ("删除选中行  Delete", self.owner.delete_selected_rows),
            ("清除单元格内容  Backspace", self.owner.clear_selected_cells),
            None,
            ("重新计算全部", self.owner.recalculate_all),
            ("清空全部数据", self.owner.clear_batch_table),
        ]
        for item in acts:
            if item is None:
                menu.addSeparator()
            else:
                a = menu.addAction(item[0])
                a.triggered.connect(item[1])
        return menu

    def contextMenuEvent(self, event):
        # 右键点在未选中的单元格上时，先将其设为当前单元格，粘贴与插入以此处为起点
        idx = self.indexAt(event.pos())
        if idx.isValid() and not self.selectionModel().isSelected(idx):
            self.setCurrentIndex(idx)
        menu = self.build_context_menu()
        menu.exec(event.globalPos())


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self, icon: QIcon):
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowIcon(icon)
        self.resize(1320, 820)
        self.setMinimumSize(1100, 680)
        self._batch_lock = False
        self._decimals = 3
        self.coord_mode = COORD_SURVEY
        self._dirty_rows: set[int] = set()
        self._recalc_timer = QTimer(self)
        self._recalc_timer.setSingleShot(True)
        self._recalc_timer.timeout.connect(self._flush_dirty_rows)

        self.root = QWidget()
        self.root.setObjectName("root")
        self.setCentralWidget(self.root)
        root_lay = QVBoxLayout(self.root)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        root_lay.addWidget(self._build_header())
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(False)
        root_lay.addWidget(self.tabs, 1)

        self.tab_manual = self._build_manual_tab()
        self.tab_batch = self._build_batch_tab()
        self.tab_convert = self._build_convert_tab()
        self.tab_help = self._build_help_tab()
        self.tabs.addTab(self.tab_manual, "  手动计算  ")
        self.tabs.addTab(self.tab_batch, "  批量计算（Excel）  ")
        self.tabs.addTab(self.tab_convert, "  度分秒 / 坡度坡角换算  ")
        self.tabs.addTab(self.tab_help, "  帮助  ")
        self.help_tab_index = self.tabs.count() - 1

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("就绪  |  测绘坐标系：X=北(N)，Y=东(E)，方位角自北顺时针  |  F5 计算 / F1 帮助")

        self._build_menu()
        self._shortcuts()
        QTimer.singleShot(0, self._sample_manual)

    # ---------------- 顶部品牌栏 ----------------
    def _build_header(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("header")
        bar.setFixedHeight(74)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 8, 20, 8)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(QIcon(resource_path("assets/app_icon.png")).pixmap(44, 44))
        lay.addWidget(icon_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        t = QLabel("SurveyCalcPro  测量坐标反算系统")
        t.setObjectName("appTitle")
        s = QLabel("斜距  ·  平距  ·  方位角  ·  坡度 i  ·  坡角 α  |  Excel 批量处理")
        s.setObjectName("appSubtitle")
        title_box.addWidget(t)
        title_box.addWidget(s)
        lay.addLayout(title_box)
        lay.addStretch(1)

        hint = QLabel("坐标系")
        hint.setObjectName("headerHint")
        lay.addWidget(hint)
        self.cmb_coord = QComboBox()
        self.cmb_coord.addItem("测绘：X=北 / Y=东", COORD_SURVEY)
        self.cmb_coord.addItem("CAD：X=东 / Y=北", COORD_CAD)
        self.cmb_coord.setFixedWidth(175)
        self.cmb_coord.currentIndexChanged.connect(self.on_coord_mode_changed)
        lay.addWidget(self.cmb_coord)

        hint2 = QLabel("精度")
        hint2.setObjectName("headerHint")
        lay.addWidget(hint2)
        self.cmb_prec = QComboBox()
        for n in (2, 3, 4, 6):
            self.cmb_prec.addItem(f"{n} 位小数", n)
        self.cmb_prec.setCurrentIndex(1)
        self.cmb_prec.setFixedWidth(100)
        self.cmb_prec.currentIndexChanged.connect(self.on_precision_changed)
        lay.addWidget(self.cmb_prec)
        return bar

    def _build_menu(self) -> None:
        mb = self.menuBar()
        help_menu = mb.addMenu("帮助")
        a_doc = QAction("使用说明与公式  (F1)", self)
        a_doc.setShortcut(QKeySequence(Qt.Key.Key_F1))
        a_doc.triggered.connect(self.open_help_tab)
        a_about = QAction("关于 SurveyCalcPro", self)
        a_about.triggered.connect(self.show_about)
        help_menu.addAction(a_doc)
        help_menu.addSeparator()
        help_menu.addAction(a_about)

    def _shortcuts(self) -> None:
        for key, fn in [
            (QKeySequence(Qt.Key.Key_F5), self.compute_manual),
        ]:
            a = QAction(self)
            a.setShortcut(key)
            a.triggered.connect(fn)
            self.addAction(a)
        # ApplicationShortcut：无论焦点在输入框、表格还是换算页，F1 都能直达帮助
        sc_f1 = QShortcut(QKeySequence(Qt.Key.Key_F1), self)
        sc_f1.setContext(Qt.ShortcutContext.ApplicationShortcut)
        sc_f1.activated.connect(self.open_help_tab)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_F1:
            self.open_help_tab()
            event.accept()
            return
        super().keyPressEvent(event)

    # ---------------- 通用小组件 ----------------
    @staticmethod
    def _field(label: str, default: str = "", read_only: bool = False,
               width: int = 170, unit: str = "m"):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        lb = QLabel(label)
        lb.setObjectName("fieldLabel")
        ed = QLineEdit(default)
        ed.setReadOnly(read_only)
        ed.setMinimumWidth(width)
        ed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(lb)
        h.addWidget(ed, 1)
        if unit:
            u = QLabel(unit)
            u.setObjectName("unitLabel")
            u.setFixedWidth(18)
            h.addWidget(u)
        return row, ed

    @staticmethod
    def _card_title(text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("cardTitle")
        return lb

    def _fmt(self, v: float, nd: Optional[int] = None) -> str:
        n = self._decimals if nd is None else nd
        return f"{v:.{n}f}"

    def _safe_float(self, text: str, default: float = 0.0) -> float:
        s = str(text).strip()
        if not s:
            return default
        return float(s)

    # ---------------- 手动计算页 ----------------
    def _build_manual_tab(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)

        left = QFrame()
        left.setObjectName("card")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(16, 14, 16, 14)
        lv.setSpacing(12)
        lv.addWidget(self._card_title("坐标输入（单位：m）"))

        ga = QGroupBox("A 点（起点）")
        gla = QVBoxLayout(ga)
        gla.setSpacing(8)
        for lb, attr in [("X / N", "a_x"), ("Y / E", "a_y"), ("Z / H", "a_z")]:
            row, ed = self._field(lb)
            setattr(self, attr, ed)
            gla.addWidget(row)
        lv.addWidget(ga)

        gb = QGroupBox("B 点（终点）")
        glb = QVBoxLayout(gb)
        glb.setSpacing(8)
        for lb, attr in [("X / N", "b_x"), ("Y / E", "b_y"), ("Z / H", "b_z")]:
            row, ed = self._field(lb)
            setattr(self, attr, ed)
            glb.addWidget(row)
        lv.addWidget(gb)

        btn_row = QHBoxLayout()
        b_swap = QPushButton("交换 A / B")
        b_swap.clicked.connect(self.swap_ab)
        b_clear = QPushButton("清空")
        b_clear.clicked.connect(self.clear_manual)
        b_paste = QPushButton("从剪贴板导入")
        b_paste.clicked.connect(self.paste_manual)
        btn_row.addWidget(b_swap)
        btn_row.addWidget(b_clear)
        btn_row.addWidget(b_paste)
        lv.addLayout(btn_row)

        self.chk_auto = QCheckBox("输入时自动计算")
        self.chk_auto.setChecked(True)
        lv.addWidget(self.chk_auto)

        b_calc = QPushButton("开始计算  (F5)")
        b_calc.setObjectName("primary")
        b_calc.setMinimumHeight(40)
        b_calc.clicked.connect(self.compute_manual)
        lv.addWidget(b_calc)
        lv.addStretch(1)
        lay.addWidget(left, 0, Qt.AlignmentFlag.AlignTop)

        right = QFrame()
        right.setObjectName("card")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(16, 14, 16, 14)
        rv.setSpacing(12)
        rv.addWidget(self._card_title("反算结果"))

        hero = QHBoxLayout()
        hero.setSpacing(12)
        self.card_slope = self._hero_card("斜距  S", "m", "#B8842C")
        self.card_horiz = self._hero_card("平距  D", "m", "#123C66")
        hero.addWidget(self.card_slope, 1)
        hero.addWidget(self.card_horiz, 1)
        rv.addLayout(hero)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.manual_result_labels = {}
        items = [
            ("ΔX 坐标增量", "dx", "m"),
            ("ΔY 坐标增量", "dy", "m"),
            ("ΔZ 高差", "dz", "m"),
            ("方位角", "az_deg", "°"),
            ("方位角（度分秒）", "az_dms", ""),
            ("坡度 i", "grade", ""),
            ("坡度 i（百分比）", "grade_pct", "%"),
            ("坡比", "ratio", ""),
            ("坡角 α", "angle_deg", "°"),
            ("坡角 α（度分秒）", "angle_dms", ""),
        ]
        for i, (title, key, unit) in enumerate(items):
            r, c = divmod(i, 2)
            cell = QWidget()
            ch = QHBoxLayout(cell)
            ch.setContentsMargins(0, 0, 0, 0)
            ch.setSpacing(6)
            k = QLabel(title)
            k.setObjectName("resultKey")
            v = QLabel("--")
            v.setObjectName("resultValue")
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            ch.addWidget(k, 3)
            ch.addWidget(v, 4)
            if unit:
                u = QLabel(unit)
                u.setObjectName("unitLabel")
                ch.addWidget(u)
            grid.addWidget(cell, r, c)
            self.manual_result_labels[key] = v
        rv.addLayout(grid)
        self.diagram = GeometryDiagram()
        rv.addWidget(self.diagram, 1)

        out_row = QHBoxLayout()
        b_copy = QPushButton("复制结果")
        b_copy.clicked.connect(self.copy_manual_result)
        b_export = QPushButton("导出当前结果到 Excel")
        b_export.setObjectName("accent")
        b_export.clicked.connect(self.export_manual_result)
        out_row.addWidget(b_copy)
        out_row.addWidget(b_export)
        rv.addLayout(out_row)

        lay.addWidget(right, 1)
        for ed in (self.a_x, self.a_y, self.a_z, self.b_x, self.b_y, self.b_z):
            ed.textChanged.connect(self.on_manual_input_changed)
        return page

    def _hero_card(self, title: str, unit: str, color: str) -> QFrame:
        f = QFrame()
        f.setObjectName("card")
        f.setStyleSheet(
            "QFrame#card{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 #F7FAFD,stop:1 #EAF2F9);border:1px solid #D4E2F0;border-radius:8px;}"
        )
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(2)
        t = QLabel(title)
        t.setStyleSheet(f"color:{color};font-size:10pt;font-weight:bold;")
        h = QHBoxLayout()
        val = QLabel("--")
        val.setObjectName("heroValue")
        val.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        u = QLabel(unit)
        u.setObjectName("heroUnit")
        h.addWidget(val)
        h.addWidget(u)
        h.addStretch(1)
        v.addWidget(t)
        v.addLayout(h)
        f.setProperty("valueLabel", val)
        return f

    def _sample_manual(self) -> None:
        self.a_x.setText("1000.000")
        self.a_y.setText("2000.000")
        self.a_z.setText("125.300")
        self.b_x.setText("1080.000")
        self.b_y.setText("2060.000")
        self.b_z.setText("133.800")
        self.compute_manual()

    def on_manual_input_changed(self, *_):
        if self.chk_auto.isChecked():
            self.compute_manual()

    def _read_manual_inputs(self) -> Optional[tuple]:
        try:
            return (
                self._safe_float(self.a_x.text()),
                self._safe_float(self.a_y.text()),
                self._safe_float(self.a_z.text()),
                self._safe_float(self.b_x.text()),
                self._safe_float(self.b_y.text()),
                self._safe_float(self.b_z.text()),
            )
        except ValueError:
            self.status.showMessage("输入有误：坐标必须为数字")
            return None

    def compute_manual(self) -> Optional[CalcResult]:
        vals = self._read_manual_inputs()
        if vals is None:
            return None
        try:
            r = calculate_ab(*vals, coord_mode=self.coord_mode)
        except Exception as e:
            self.status.showMessage(f"计算失败：{e}")
            return None
        self._last_manual = r
        self.card_slope.property("valueLabel").setText(self._fmt(r.slope))
        self.card_horiz.property("valueLabel").setText(self._fmt(r.horizontal))
        d = self.manual_result_labels
        d["dx"].setText(self._fmt(r.dx))
        d["dy"].setText(self._fmt(r.dy))
        d["dz"].setText(self._fmt(r.dz))
        d["az_deg"].setText(self._fmt(r.azimuth_deg, 4))
        d["az_dms"].setText(r.azimuth_dms)
        d["grade"].setText(self._fmt(r.grade, 6))
        d["grade_pct"].setText(self._fmt(r.grade_percent, 4))
        d["ratio"].setText(r.grade_ratio)
        d["angle_deg"].setText(self._fmt(r.slope_angle_deg, 6))
        d["angle_dms"].setText(r.slope_angle_dms)
        self.diagram.set_result(r, self._decimals, self.coord_mode)
        self.status.showMessage(
            f"A→B 计算完成  |  平距 {self._fmt(r.horizontal)} m  |  "
            f"斜距 {self._fmt(r.slope)} m  |  方位角 {r.azimuth_dms}  |  "
            f"坡度 {self._fmt(r.grade_percent, 3)}%  |  坡角 {r.slope_angle_dms}"
        )
        return r

    def swap_ab(self) -> None:
        for a, b in ((self.a_x, self.b_x), (self.a_y, self.b_y), (self.a_z, self.b_z)):
            ta, tb = a.text(), b.text()
            a.setText(tb)
            b.setText(ta)

    def clear_manual(self) -> None:
        for ed in (self.a_x, self.a_y, self.a_z, self.b_x, self.b_y, self.b_z):
            ed.clear()

    def paste_manual(self) -> None:
        txt = QApplication.clipboard().text().strip()
        if not txt:
            self.status.showMessage("剪贴板为空")
            return
        parts = [p for p in txt.replace(",", " ").replace("\t", " ").split() if p]
        if len(parts) >= 6:
            try:
                [float(x) for x in parts[:6]]
            except ValueError:
                self.status.showMessage("剪贴板内容需为 6 个数字：AX AY AZ BX BY BZ")
                return
            for ed, v in zip((self.a_x, self.a_y, self.a_z, self.b_x, self.b_y, self.b_z), parts[:6]):
                ed.setText(v)
        else:
            lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
            if len(lines) >= 2:
                p1 = [p for p in lines[0].replace(",", " ").replace("\t", " ").split()]
                p2 = [p for p in lines[1].replace(",", " ").replace("\t", " ").split()]
                if len(p1) >= 3 and len(p2) >= 3:
                    for ed, v in zip((self.a_x, self.a_y, self.a_z), p1[:3]):
                        ed.setText(v)
                    for ed, v in zip((self.b_x, self.b_y, self.b_z), p2[:3]):
                        ed.setText(v)
                else:
                    self.status.showMessage("无法识别坐标格式，请粘贴 AX AY AZ BX BY BZ 或两行 A/B 坐标")
            else:
                self.status.showMessage("剪贴板内容不足 6 个数字")

    def copy_manual_result(self) -> None:
        r = getattr(self, "_last_manual", None)
        if r is None:
            r = self.compute_manual()
        if r is None:
            return
        lines = [
            "SurveyCalcPro 测量坐标反算结果",
            f"A点: X={self.a_x.text()}  Y={self.a_y.text()}  Z={self.a_z.text()}",
            f"B点: X={self.b_x.text()}  Y={self.b_y.text()}  Z={self.b_z.text()}",
            f"ΔX={self._fmt(r.dx)} m  ΔY={self._fmt(r.dy)} m  ΔZ高差={self._fmt(r.dz)} m",
            f"平距 D={self._fmt(r.horizontal)} m",
            f"斜距 S={self._fmt(r.slope)} m",
            f"方位角={self._fmt(r.azimuth_deg, 4)}° ({r.azimuth_dms})",
            f"坡度 i={self._fmt(r.grade, 6)} ({self._fmt(r.grade_percent, 4)}%, 坡比 {r.grade_ratio})",
            f"坡角 α={self._fmt(r.slope_angle_deg, 6)}° ({r.slope_angle_dms})",
        ]
        QApplication.clipboard().setText("\n".join(lines))
        self.status.showMessage("结果已复制到剪贴板")

    def export_manual_result(self) -> None:
        r = getattr(self, "_last_manual", None)
        if r is None:
            r = self.compute_manual()
        if r is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出当前计算结果", os.path.join(app_dir(), "测量反算结果.xlsx"),
            "Excel 文件 (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            write_results_excel(path, [r.as_row(1)], "SurveyCalcPro 单点反算成果表")
            self.status.showMessage("已导出：" + path)
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))

    # ---------------- 批量计算页 ----------------
    def _build_batch_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        bar = QFrame()
        bar.setObjectName("card")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 8, 10, 8)
        bl.setSpacing(7)
        buttons = [
            ("导入 Excel", self.import_excel, "primary"),
            ("下载输入模板", self.download_template, ""),
            ("添加空白行", self.append_blank_row, ""),
            ("插入行", self.insert_row_below, ""),
            ("删除选中行", self.delete_selected_rows, "danger"),
            ("清空表格", self.clear_batch_table, "danger"),
            ("重新计算", self.recalculate_all, ""),
            ("导出结果 Excel", self.export_batch_result, "accent"),
        ]
        for text, fn, style in buttons:
            b = QPushButton(text)
            if style:
                b.setObjectName(style)
            b.clicked.connect(fn)
            bl.addWidget(b)
        self.lbl_batch_count = QLabel("共 0 行")
        self.lbl_batch_count.setObjectName("fieldLabel")
        bl.addStretch(1)
        bl.addWidget(self.lbl_batch_count)
        lay.addWidget(bar)

        self.table = ExcelLikeTable(self)
        lay.addWidget(self.table, 1)

        tip = QLabel(
            "操作提示：双击单元格即可编辑（仅 A_X~B_Z 六列可编辑，结果列自动计算）  |  "
            "Ctrl+C 复制 / Ctrl+V 粘贴（支持直接从 Excel 粘贴多行数据）  |  "
            "Delete 删除选中行 / Backspace 清除单元格  |  右键可插入行、删除行"
        )
        tip.setObjectName("fieldLabel")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        return page

    def _fill_result_row(self, row: int, r: CalcResult) -> None:
        """把结果写入第 7~18 列（0-based），对应 HEADERS 的 ΔX 到坡角DMS"""
        values = r.as_row(row + 1)[7:]
        nd = self._decimals
        formatted = [
            self._fmt(values[0], nd), self._fmt(values[1], nd), self._fmt(values[2], nd),
            self._fmt(values[3], nd), self._fmt(values[4], nd),
            self._fmt(values[5], 4), values[6],
            self._fmt(values[7], 6), self._fmt(values[8], 4), values[9],
            self._fmt(values[10], 6), values[11],
        ]
        prev = self.table.blockSignals(True)
        try:
            for offset, text in enumerate(formatted):
                c = 7 + offset
                item = self.table.item(row, c)
                if item is None:
                    item = QTableWidgetItem(text)
                    self.table.setItem(row, c, item)
                else:
                    item.setText(text)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if c in (13, 16, 18):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter)
        finally:
            self.table.blockSignals(prev)

    def _row_inputs(self, row: int) -> tuple:
        vals = []
        for c in range(1, 7):
            it = self.table.item(row, c)
            vals.append(self._safe_float(it.text() if it else ""))
        return tuple(vals)

    def _set_row_data(self, row: int, values: Sequence) -> None:
        prev = self.table.blockSignals(True)
        try:
            for c in range(1, 7):
                v = values[c - 1] if c - 1 < len(values) else ""
                if isinstance(v, float):
                    text = f"{v:.6f}".rstrip("0").rstrip(".")
                    if text == "-0":
                        text = "0"
                else:
                    text = str(v or "")
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, c, item)
            idx = QTableWidgetItem(str(row + 1))
            idx.setFlags(idx.flags() & ~Qt.ItemFlag.ItemIsEditable)
            idx.setTextAlignment(Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row, 0, idx)
        finally:
            self.table.blockSignals(prev)

    def on_batch_item_changed(self, row: int, col: int) -> None:
        """单元格编辑后排队重算本行，避免在 itemChanged 信号栈内重入修改表格"""
        if self._batch_lock or col < 1 or col > 6:
            return
        self._dirty_rows.add(row)
        if not self._recalc_timer.isActive():
            self._recalc_timer.start(0)

    def _flush_dirty_rows(self) -> None:
        rows = sorted(self._dirty_rows)
        self._dirty_rows.clear()
        self._batch_lock = True
        try:
            for row in rows:
                if row < self.table.rowCount():
                    try:
                        r = calculate_ab(*self._row_inputs(row), coord_mode=self.coord_mode)
                    except ValueError:
                        r = calculate_ab(0, 0, 0, 0, 0, 0)
                    self._fill_result_row(row, r)
        finally:
            self._batch_lock = False

    def append_blank_row(self) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self._set_row_data(row, ["", "", "", "", "", ""])
        self._batch_lock = True
        self._fill_result_row(row, calculate_ab(0, 0, 0, 0, 0, 0))
        self._batch_lock = False
        self._update_batch_count()

    def insert_row_above(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            row = 0
        self.table.insertRow(row)
        self._set_row_data(row, ["", "", "", "", "", ""])
        self._batch_lock = True
        self._fill_result_row(row, calculate_ab(0, 0, 0, 0, 0, 0))
        self._batch_lock = False
        self._renumber()
        self._update_batch_count()

    def insert_row_below(self) -> None:
        row = self.table.currentRow() + 1
        if self.table.rowCount() == 0:
            row = 0
        self.table.insertRow(row)
        self._set_row_data(row, ["", "", "", "", "", ""])
        self._batch_lock = True
        self._fill_result_row(row, calculate_ab(0, 0, 0, 0, 0, 0))
        self._batch_lock = False
        self._renumber()
        self._update_batch_count()

    def delete_selected_rows(self) -> None:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()}, reverse=True)
        if not rows:
            self.status.showMessage("请先选中要删除的行")
            return
        self._batch_lock = True
        for r in rows:
            self.table.removeRow(r)
        self._batch_lock = False
        self._renumber()
        self._update_batch_count()
        self.status.showMessage(f"已删除 {len(rows)} 行")

    def clear_selected_cells(self) -> None:
        self._batch_lock = True
        for idx in self.table.selectedIndexes():
            if 1 <= idx.column() <= 6:
                item = self.table.item(idx.row(), idx.column())
                if item:
                    item.setText("")
        self._batch_lock = False
        self.recalculate_all()

    def clear_batch_table(self) -> None:
        self._batch_lock = True
        self.table.setRowCount(0)
        self._batch_lock = False
        self._update_batch_count()
        self.status.showMessage("表格已清空")

    def _renumber(self) -> None:
        self._batch_lock = True
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it is None:
                it = QTableWidgetItem(str(r + 1))
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(r, 0, it)
            else:
                it.setText(str(r + 1))
        self._batch_lock = False

    def _update_batch_count(self) -> None:
        self.lbl_batch_count.setText(f"共 {self.table.rowCount()} 行")

    def copy_selected_cells(self) -> None:
        indexes = sorted(self.table.selectedIndexes(), key=lambda i: (i.row(), i.column()))
        if not indexes:
            return
        min_r, max_r = indexes[0].row(), indexes[-1].row()
        min_c = min(i.column() for i in indexes)
        max_c = max(i.column() for i in indexes)
        grid = {}
        for i in indexes:
            it = self.table.item(i.row(), i.column())
            grid[(i.row(), i.column())] = it.text() if it else ""
        lines = []
        for r in range(min_r, max_r + 1):
            lines.append("\t".join(grid.get((r, c), "") for c in range(min_c, max_c + 1)))
        QApplication.clipboard().setText("\n".join(lines))
        self.status.showMessage(f"已复制 {len(indexes)} 个单元格（可直接粘贴到 Excel）")

    @staticmethod
    def _paste_clean(raw: str) -> str:
        """清洗 Excel 单元格：去引号、全角空格、千分位逗号"""
        s = raw.strip().strip('"').strip()
        s = s.replace("\u3000", " ").replace("\xa0", " ").replace("，", ",")
        if "," in s:
            s = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)
        return s.strip()

    @staticmethod
    def _is_num(s: str) -> bool:
        try:
            float(s)
            return True
        except ValueError:
            return False

    @staticmethod
    def _clipboard_text() -> str:
        """优先取纯文本/UnicodeText；若只有 HTML 表格则从 HTML 还原 TSV"""
        md = QApplication.clipboard().mimeData()
        text = md.text() if md else ""
        if text.strip():
            return text
        if md and md.hasHtml():
            rows = re.findall(r"<tr[^>]*>(.*?)</tr>", md.html(), re.S | re.I)
            out = []
            for row in rows:
                cs = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)
                out.append("\t".join(html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in cs))
            return "\n".join(out)
        return text

    def paste_clipboard(self) -> None:
        """粘贴 Excel/TSV 数据；自动去表头、去引号、去千分位，整块 6 列坐标自动对齐 A_X"""
        text = self._clipboard_text()
        if not text.strip():
            self.status.showMessage("剪贴板为空，请先从 Excel 复制坐标数据")
            return
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        while lines and lines[-1].strip() == "":
            lines.pop()
        if not lines:
            self.status.showMessage("剪贴板中没有可粘贴的数据行")
            return
        cells = [[self._paste_clean(c) for c in ln.split("\t")] for ln in lines]

        # 自动跳过表头行（首行无数字、后续行有数字）
        skipped_header = False
        if cells and not any(self._is_num(v) for v in cells[0]) and any(
            any(self._is_num(v) for v in row) for row in cells[1:]
        ):
            cells = cells[1:]
            skipped_header = True

        sel = self.table.selectedIndexes()
        start_r = min(i.row() for i in sel) if sel else max(0, self.table.currentRow())
        start_c = min(i.column() for i in sel) if sel else max(1, self.table.currentColumn())
        start_c = max(1, min(6, start_c))

        # 包含连续 6 列数字（整块 A_X..B_Z，可带前导序号列）时自动对齐到 A_X 列
        width6 = None
        for off in range(max(1, len(cells[0]) - 5)):
            if any(
                len(row) >= off + 6 and all(self._is_num(v) for v in row[off:off + 6])
                for row in cells[: min(5, len(cells))]
            ):
                width6 = off
                break
        if width6 is not None:
            cells = [row[width6: width6 + 6] for row in cells]
            start_c = 1

        # 仅写入 6 个输入列；非法文本留空，避免触发模态警告打断粘贴
        invalid = 0
        cleaned = []
        for row in cells:
            out = []
            for v in row[: 7 - start_c]:
                if v == "" or self._is_num(v):
                    out.append(v)
                else:
                    out.append("")
                    invalid += 1
            cleaned.append(out)
        cells = cleaned

        self._batch_lock = True
        prev = self.table.blockSignals(True)
        try:
            for dr, row in enumerate(cells):
                r = start_r + dr
                while r >= self.table.rowCount():
                    self.table.insertRow(self.table.rowCount())
                for dc, val in enumerate(row):
                    c = start_c + dc
                    if c > 6:
                        break
                    item = self.table.item(r, c)
                    if item is None:
                        item = QTableWidgetItem()
                        self.table.setItem(r, c, item)
                    item.setText(val)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        finally:
            self.table.blockSignals(prev)
            self._batch_lock = False
        self.recalculate_all()
        hints = []
        if skipped_header:
            hints.append("已跳过表头")
        if invalid:
            hints.append(f"{invalid} 个非数字单元格已留空")
        suffix = "（" + "，".join(hints) + "）" if hints else ""
        self.status.showMessage(f"已粘贴 {len(cells)} 行数据并完成计算{suffix}")

    def recalculate_all(self) -> None:
        self._batch_lock = True
        error_rows = []
        for r in range(self.table.rowCount()):
            try:
                res = calculate_ab(*self._row_inputs(r), coord_mode=self.coord_mode)
            except ValueError:
                error_rows.append(r + 1)
                res = calculate_ab(0, 0, 0, 0, 0, 0)
            values = res.as_row(r + 1)[7:]
            nd = self._decimals
            formatted = [
                self._fmt(values[0], nd), self._fmt(values[1], nd), self._fmt(values[2], nd),
                self._fmt(values[3], nd), self._fmt(values[4], nd),
                self._fmt(values[5], 4), values[6],
                self._fmt(values[7], 6), self._fmt(values[8], 4), values[9],
                self._fmt(values[10], 6), values[11],
            ]
            for offset, text in enumerate(formatted):
                c = 7 + offset
                it = self.table.item(r, c)
                if it is None:
                    it = QTableWidgetItem(text)
                    self.table.setItem(r, c, it)
                else:
                    it.setText(text)
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                it.setTextAlignment(
                    Qt.AlignmentFlag.AlignCenter if c in (13, 16, 18)
                    else Qt.AlignmentFlag.AlignRight
                )
        self._renumber()
        self._batch_lock = False
        self._update_batch_count()
        if error_rows:
            QMessageBox.warning(self, "数据格式提示", f"第 {error_rows} 行含非数字坐标，已按 0 处理，请检查。")
        else:
            self.status.showMessage(f"已重新计算 {self.table.rowCount()} 行数据")

    def download_template(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "保存输入模板", os.path.join(app_dir(), "坐标输入模板.xlsx"), "Excel 文件 (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            write_input_template(path)
            self.status.showMessage("模板已生成：" + path)
            QMessageBox.information(self, "完成", "输入模板已生成。\n请按 A_X / A_Y / A_Z / B_X / B_Y / B_Z 填写坐标后导入。")
        except Exception as e:
            QMessageBox.warning(self, "失败", str(e))

    def import_excel(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入坐标 Excel", app_dir(), "Excel 文件 (*.xlsx *.xlsm *.xls)"
        )
        if not path:
            return
        try:
            rows, notice = read_excel_inputs(path)
        except Exception as e:
            QMessageBox.warning(self, "导入失败", f"读取 Excel 失败：{e}\n若为 .xls 旧格式，请先另存为 .xlsx。")
            return
        if not rows:
            QMessageBox.information(self, "提示", "未读取到有效数据行。")
            return
        self._batch_lock = True
        self.table.setRowCount(0)
        for r_idx, vals in enumerate(rows):
            self.table.insertRow(r_idx)
            self._set_row_data(r_idx, vals)
        self._batch_lock = False
        self.recalculate_all()
        self.status.showMessage(f"已导入 {len(rows)} 行：{os.path.basename(path)}  |  {notice}")

    def export_batch_result(self) -> None:
        if self.table.rowCount() == 0:
            QMessageBox.information(self, "提示", "表格为空，无可导出的数据。")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出批量计算成果", os.path.join(app_dir(), "测量坐标反算成果表.xlsx"),
            "Excel 文件 (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            out_rows = []
            for r in range(self.table.rowCount()):
                res = calculate_ab(*self._row_inputs(r), coord_mode=self.coord_mode)
                out_rows.append(res.as_row(r + 1))
            mode_txt = "测绘坐标系(X=北,Y=东)" if self.coord_mode == COORD_SURVEY else "CAD坐标系(X=东,Y=北)"
            write_results_excel(path, out_rows, f"SurveyCalcPro 测量坐标反算成果表  |  {mode_txt}")
            self.status.showMessage(f"已导出 {len(out_rows)} 条成果到：{path}")
            QMessageBox.information(self, "导出成功", f"共导出 {len(out_rows)} 条记录。\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))

    # ---------------- 换算页 ----------------
    def _build_convert_tab(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(14)

        grid = QGridLayout()
        grid.setSpacing(14)
        grid.addWidget(self._build_dms_to_deg_card(), 0, 0)
        grid.addWidget(self._build_deg_to_dms_card(), 0, 1)
        grid.addWidget(self._build_grade_to_angle_card(), 1, 0)
        grid.addWidget(self._build_angle_to_grade_card(), 1, 1)
        lay.addLayout(grid)
        return page

    def _convert_card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        v.addWidget(self._card_title(title))
        return f, v

    @staticmethod
    def _out_box(label: str = "结果") -> tuple[QHBoxLayout, QLineEdit]:
        h = QHBoxLayout()
        k = QLabel(label)
        k.setObjectName("resultKey")
        ed = QLineEdit()
        ed.setReadOnly(True)
        h.addWidget(k, 1)
        h.addWidget(ed, 3)
        return h, ed

    def _build_dms_to_deg_card(self) -> QFrame:
        f, v = self._convert_card("度分秒  →  十进制度")
        h = QHBoxLayout()
        self.cv_d, self.cv_m, self.cv_s = QLineEdit("123"), QLineEdit("45"), QLineEdit("30.5")
        for lb, ed in [("度 °", self.cv_d), ("分 ′", self.cv_m), ("秒 ″", self.cv_s)]:
            box = QVBoxLayout()
            l = QLabel(lb)
            l.setObjectName("fieldLabel")
            box.addWidget(l)
            box.addWidget(ed)
            h.addLayout(box)
        v.addLayout(h)
        b = QPushButton("转换为度")
        b.setObjectName("primary")
        b.clicked.connect(self.do_dms_to_deg)
        v.addWidget(b)
        row, self.out_dms_deg = self._out_box("十进制度 (°)")
        v.addLayout(row)
        paste_row = QHBoxLayout()
        self.cv_dms_text = QLineEdit("支持粘贴 123°45′30.5″ 或 123:45:30.5")
        b_parse = QPushButton("解析")
        b_parse.clicked.connect(self.do_parse_dms_text)
        paste_row.addWidget(self.cv_dms_text, 1)
        paste_row.addWidget(b_parse)
        v.addLayout(paste_row)
        v.addStretch(1)
        return f

    def _build_deg_to_dms_card(self) -> QFrame:
        f, v = self._convert_card("十进制度  →  度分秒")
        h, self.cv_deg = self._field("角度 (°)", "123.758472", unit="")
        v.addWidget(h)
        b = QPushButton("转换为度分秒")
        b.setObjectName("primary")
        b.clicked.connect(self.do_deg_to_dms)
        v.addWidget(b)
        for lbl, attr in [("度分秒", "out_deg_dms"), ("度 (°)", "out_deg_d"), ("分 (′)", "out_deg_m"), ("秒 (″)", "out_deg_s")]:
            row, ed = self._out_box(lbl)
            ed.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            setattr(self, attr, ed)
            v.addLayout(row)
        v.addStretch(1)
        return f

    def _build_grade_to_angle_card(self) -> QFrame:
        f, v = self._convert_card("坡度 i  →  坡角 α")
        h, self.cv_grade = self._field("坡度 i", "0.5", unit="")
        v.addWidget(h)
        self.cv_grade_pct = QCheckBox("输入值为百分比（如 12 表示 12%）")
        v.addWidget(self.cv_grade_pct)
        b = QPushButton("坡角 α = arctan(i)")
        b.setObjectName("primary")
        b.clicked.connect(self.do_grade_to_angle)
        v.addWidget(b)
        row1, self.out_angle_deg = self._out_box("坡角 α (°)")
        row2, self.out_angle_dms = self._out_box("坡角 α (°′″)")
        row3, self.out_angle_ratio = self._out_box("对应坡比")
        v.addLayout(row1)
        v.addLayout(row2)
        v.addLayout(row3)
        v.addStretch(1)
        return f

    def _build_angle_to_grade_card(self) -> QFrame:
        f, v = self._convert_card("坡角 α  →  坡度 i")
        h, self.cv_angle = self._field("坡角 α (°)", "26.565051", unit="")
        v.addWidget(h)
        h2, self.cv_angle_dms = self._field("或输入度分秒", "", unit="")
        v.addWidget(h2)
        b = QPushButton("坡度 i = tan(α)")
        b.setObjectName("primary")
        b.clicked.connect(self.do_angle_to_grade)
        v.addWidget(b)
        row1, self.out_grade = self._out_box("坡度 i (小数)")
        row2, self.out_grade_pct = self._out_box("坡度 i (%)")
        row3, self.out_grade_ratio = self._out_box("坡比 1:m")
        v.addLayout(row1)
        v.addLayout(row2)
        v.addLayout(row3)
        v.addStretch(1)
        return f

    def do_dms_to_deg(self) -> None:
        try:
            deg = dms_to_deg(self._safe_float(self.cv_d.text()),
                             self._safe_float(self.cv_m.text()),
                             self._safe_float(self.cv_s.text()))
            self.out_dms_deg.setText(f"{deg:.8f}")
            self.status.showMessage(f"度分秒转度完成：{deg:.8f}°")
        except ValueError as e:
            QMessageBox.warning(self, "输入错误", str(e))

    def do_parse_dms_text(self) -> None:
        try:
            deg = parse_dms_text(self.cv_dms_text.text())
            self.out_dms_deg.setText(f"{deg:.8f}")
            d, m, s = deg_to_dms(deg)
            self.cv_d.setText(str(d))
            self.cv_m.setText(str(m))
            self.cv_s.setText(f"{s:.2f}")
            self.status.showMessage(f"解析成功：{deg:.8f}°")
        except ValueError as e:
            QMessageBox.warning(self, "输入错误", str(e))

    def do_deg_to_dms(self) -> None:
        try:
            deg = self._safe_float(self.cv_deg.text())
            d, m, s = deg_to_dms(deg)
            self.out_deg_d.setText(str(d))
            self.out_deg_m.setText(str(m))
            self.out_deg_s.setText(f"{s:.4f}")
            self.out_deg_dms.setText(deg_to_dms_text(deg, decimals=2))
            self.status.showMessage(f"度转度分秒完成：{deg_to_dms_text(deg)}")
        except ValueError as e:
            QMessageBox.warning(self, "输入错误", str(e))

    def do_grade_to_angle(self) -> None:
        try:
            g = self._safe_float(self.cv_grade.text())
            a = grade_to_angle(g, is_percent=self.cv_grade_pct.isChecked())
            self.out_angle_deg.setText(f"{a:.8f}")
            self.out_angle_dms.setText(deg_to_dms_text(a))
            self.out_angle_ratio.setText(f"1:{1 / abs(g):.4f}" if abs(g) > 1e-12 else "0")
            self.status.showMessage(f"坡度转坡角完成：{a:.6f}°")
        except Exception as e:
            QMessageBox.warning(self, "输入错误", str(e))

    def do_angle_to_grade(self) -> None:
        try:
            txt = self.cv_angle_dms.text().strip()
            a = parse_dms_text(txt) if txt else self._safe_float(self.cv_angle.text())
            i = angle_to_grade(a)
            ratio = f"1:{abs(1 / i):.4f}" if abs(i) > 1e-12 else "0"
            prefix = "+" if i > 0 else ""
            self.out_grade.setText(f"{i:.8f}")
            self.out_grade_pct.setText(f"{prefix}{i * 100:.4f}%")
            self.out_grade_ratio.setText(f"{'-' if i < 0 else ''}{ratio}")
            self.status.showMessage(f"坡角转坡度完成：{i:.8f}（{i * 100:.4f}%）")
        except Exception as e:
            QMessageBox.warning(self, "输入错误", str(e))

    # ---------------- 全局设置 ----------------
    def on_coord_mode_changed(self) -> None:
        self.coord_mode = self.cmb_coord.currentData() or COORD_SURVEY
        self.compute_manual()
        self.recalculate_all()
        self.status.showMessage(
            "坐标系已切换为：" + ("测绘 X=北/Y=东" if self.coord_mode == COORD_SURVEY else "CAD X=东/Y=北")
        )

    def on_precision_changed(self) -> None:
        self._decimals = int(self.cmb_prec.currentData() or 3)
        self.compute_manual()
        self.recalculate_all()

    # ---------------- 帮助标签页与 F1 ----------------
    def _build_help_tab(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)

        # 左侧章节目录
        nav = QFrame()
        nav.setObjectName("card")
        nav.setMinimumWidth(305)
        nv = QVBoxLayout(nav)
        nv.setContentsMargins(10, 12, 10, 12)
        nv.setSpacing(8)
        nv.addWidget(self._card_title("帮助目录"))
        html_doc, toc = build_help_html()
        self.help_toc = QListWidget()
        self.help_toc.setObjectName("helpToc")
        for anchor, title in toc:
            it = QListWidgetItem(title)
            it.setData(Qt.ItemDataRole.UserRole, anchor)
            self.help_toc.addItem(it)
        self.help_toc.currentItemChanged.connect(self._on_help_toc_clicked)
        nv.addWidget(self.help_toc, 1)
        hint = QLabel("点击章节可快速跳转\n按 F1 可随时打开本帮助\n按 F5 执行手动计算")
        hint.setObjectName("fieldLabel")
        hint.setWordWrap(True)
        nv.addWidget(hint)
        lay.addWidget(nav, 0)

        # 右侧说明正文
        right = QFrame()
        right.setObjectName("card")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(10, 10, 12, 10)
        rv.setSpacing(8)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.help_search = QLineEdit()
        self.help_search.setPlaceholderText("输入关键词查找，例如：方位角、坡度、复制粘贴…")
        self.help_search.returnPressed.connect(self._find_in_help)
        bar.addWidget(self.help_search, 1)
        b_find = QPushButton("查找下一个")
        b_find.clicked.connect(self._find_in_help)
        b_copy = QPushButton("复制全文")
        b_copy.clicked.connect(self._copy_help_all)
        b_minus = QPushButton("A-")
        b_minus.setFixedWidth(38)
        b_minus.clicked.connect(lambda: self._zoom_help(-1))
        b_plus = QPushButton("A+")
        b_plus.setFixedWidth(38)
        b_plus.clicked.connect(lambda: self._zoom_help(1))
        b_file = QPushButton("打开 txt")
        b_file.clicked.connect(self._open_help_file)
        for b in (b_find, b_copy, b_minus, b_plus, b_file):
            bar.addWidget(b)
        rv.addLayout(bar)

        self.help_browser = QTextBrowser()
        self.help_browser.setObjectName("helpBrowser")
        self.help_browser.setOpenExternalLinks(True)
        self.help_browser.setHtml(html_doc)
        self.help_zoom = 1.0
        rv.addWidget(self.help_browser, 1)
        lay.addWidget(right, 1)
        return page

    def _on_help_toc_clicked(self, current, _previous) -> None:
        if current is None:
            return
        anchor = current.data(Qt.ItemDataRole.UserRole)
        if not anchor:
            return
        if hasattr(self.help_browser, "scrollToAnchor"):
            self.help_browser.scrollToAnchor(anchor)
        else:
            self.help_browser.setSource(QUrl("#" + anchor))

    def _find_in_help(self) -> None:
        kw = self.help_search.text().strip()
        if not kw:
            self.status.showMessage("请输入要查找的关键词")
            return
        found = self.help_browser.find(kw)
        if not found:
            cur = self.help_browser.textCursor()
            cur.movePosition(QTextCursor.MovePosition.Start)
            self.help_browser.setTextCursor(cur)
            found = self.help_browser.find(kw)
        self.status.showMessage(
            f"帮助查找：{'已定位到「' + kw + '」' if found else '未找到「' + kw + '」'}"
        )

    def _copy_help_all(self) -> None:
        QApplication.clipboard().setText(HELP_TEXT)
        self.status.showMessage("使用说明全文已复制到剪贴板")

    def _zoom_help(self, delta: int) -> None:
        self.help_zoom = max(0.7, min(2.0, round(self.help_zoom + delta * 0.1, 2)))
        html_doc, _ = build_help_html()
        html_doc = html_doc.replace(
            "font-size: 10.5pt", f"font-size: {10.5 * self.help_zoom:.1f}pt"
        )
        bar = self.help_browser.verticalScrollBar()
        pos = bar.value()
        self.help_browser.setHtml(html_doc)
        bar.setValue(pos)
        self.status.showMessage(f"帮助字号：{int(self.help_zoom * 100)}%")

    def _open_help_file(self) -> None:
        p = resource_path("使用说明.txt")
        if os.path.isfile(p):
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))
        else:
            self.status.showMessage("外部说明文件不可用，可点「复制全文」或直接在帮助页阅读")

    def open_help_tab(self) -> None:
        self.tabs.setCurrentIndex(self.help_tab_index)
        self.status.showMessage("帮助：左侧目录跳转，关键词查找，字号缩放  |  F1 随时打开帮助 / F5 计算")

    def show_help(self) -> None:
        self.open_help_tab()

    def show_about(self) -> None:
        QMessageBox.about(
            self, "关于 SurveyCalcPro",
            "<b>SurveyCalcPro 测量坐标反算专业版 v1.0</b><br><br>"
            "面向测绘、道路、土木工程的专业坐标反算工具。<br>"
            "支持手动输入与 Excel 批量计算、成果一键导出。<br><br>"
            "所有计算均在本地完成，无需联网。"
        )


def main() -> None:
    set_windows_app_icon()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    install_chinese_translator(app)
    app.setApplicationName("SurveyCalcPro")
    app.setApplicationDisplayName("SurveyCalcPro 测量坐标反算系统")
    icon = QIcon(resource_path("assets/app_icon.ico"))
    app.setWindowIcon(icon)

    qss_path = resource_path("style.qss")
    if os.path.isfile(qss_path):
        with open(qss_path, "r", encoding="utf-8") as f:
            app.setStyleSheet(f.read())

    w = MainWindow(icon)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
