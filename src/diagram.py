# -*- coding: utf-8 -*-
"""A→B 几何关系实时示意图（平面投影 + 高程剖面），供手动计算页显示。

完全由 QPainter 矢量绘制，支持高 DPI 与窗口缩放；数值随计算结果实时刷新。
"""

from __future__ import annotations

import math
from typing import Optional

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from core import COORD_CAD, CalcResult

# 商务配色（与程序图标、QSS 保持一致）
NAVY = QColor("#123C66")
NAVY_DARK = QColor("#0C243E")
BLUE = QColor("#2E8BC0")
GOLD = QColor("#C99A3E")
GOLD_LIGHT = QColor("#F5E9CE")
TEAL = QColor("#1D8A8A")
SLATE = QColor("#5A7086")
GRID = QColor("#DCE6F0")
PANEL = QColor("#F7FAFD")
WHITE = QColor("#FFFFFF")
RED = QColor("#C0504D")


class GeometryDiagram(QWidget):
    """显示两点之间的平面方位关系与高程剖面关系，并标注全部计算数值。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("geometryDiagram")
        self.result: Optional[CalcResult] = None
        self.decimals = 3
        self.coord_mode = "survey"
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setToolTip("A→B 几何关系示意图：左为平面投影与方位角，右为高程剖面与坡度坡角")

    def set_result(self, result: Optional[CalcResult], decimals: int = 3,
                   coord_mode: str = "survey") -> None:
        self.result = result
        self.decimals = decimals
        self.coord_mode = coord_mode
        self.update()

    def _f(self, value: float, nd: Optional[int] = None) -> str:
        return f"{value:.{self.decimals if nd is None else nd}f}"

    def _signed(self, value: float, nd: Optional[int] = None) -> str:
        s = self._f(value, nd)
        return ("+" + s) if value > 0 else s

    # ------------------------------------------------------------------
    # 绘制辅助
    # ------------------------------------------------------------------
    @staticmethod
    def _font(size: float, bold: bool = False) -> QFont:
        f = QFont("Microsoft YaHei UI", int(round(size)))
        f.setBold(bold)
        return f

    @staticmethod
    def _pill(p: QPainter, x: float, y: float, text: str, fg: QColor,
              bg: QColor = WHITE, border: Optional[QColor] = None,
              size: float = 9, bold: bool = False, align: str = "center") -> QRectF:
        """带浅底圆角框的标签，避免文字压在几何线条上"""
        f = GeometryDiagram._font(size, bold)
        p.setFont(f)
        fm = QFontMetricsF(f)
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        pad_x, pad_y = 7.0, 3.0
        w = tw + pad_x * 2
        h = th + pad_y * 2
        if align == "center":
            left = x - w / 2
        elif align == "right":
            left = x - w
        else:
            left = x
        rect = QRectF(left, y - h / 2, w, h)
        p.setPen(QPen(border or QColor("#D4E2F0"), 1.0))
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(rect, 4, 4)
        p.setPen(QPen(fg, 1.0))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter, text)
        return rect

    @staticmethod
    def _text(p: QPainter, x: float, y: float, text: str, color: QColor,
              size: float = 9, bold: bool = False, align: str = "left") -> None:
        p.setFont(GeometryDiagram._font(size, bold))
        p.setPen(QPen(color, 1.0))
        w = 600.0
        if align == "right":
            left, hflag = x - w, Qt.AlignmentFlag.AlignRight
        elif align == "center":
            left, hflag = x - w / 2, Qt.AlignmentFlag.AlignHCenter
        else:
            left, hflag = x, Qt.AlignmentFlag.AlignLeft
        p.drawText(QRectF(left, y - 14, w, 28),
                   hflag | Qt.AlignmentFlag.AlignVCenter, text)

    @staticmethod
    def _dot(p: QPainter, pt: QPointF, color: QColor, label: str,
             radius: float = 7.5, label_offset: tuple = (0, -15)) -> None:
        p.setPen(QPen(WHITE, 2.0))
        p.setBrush(QBrush(color))
        p.drawEllipse(pt, radius, radius)
        p.setFont(GeometryDiagram._font(9, True))
        fm = QFontMetricsF(p.font())
        lw = fm.horizontalAdvance(label) + 8
        lh = fm.height() + 2
        lx = pt.x() + label_offset[0] - lw / 2
        ly = pt.y() + label_offset[1] - lh / 2
        p.setPen(QPen(QColor("#C8D5E3"), 1.0))
        p.setBrush(QBrush(WHITE))
        p.drawRoundedRect(QRectF(lx, ly, lw, lh), 3, 3)
        p.setPen(QPen(color, 1.0))
        p.drawText(QRectF(lx, ly, lw, lh),
                   Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter, label)

    @staticmethod
    def _line(p: QPainter, a: QPointF, b: QPointF, color: QColor,
              width: float = 2.0, dash: Qt.PenStyle = Qt.PenStyle.SolidLine) -> None:
        p.setPen(QPen(color, width, dash))
        p.drawLine(a, b)

    @staticmethod
    def _arrow(p: QPainter, a: QPointF, b: QPointF, color: QColor,
               width: float = 2.0, head: float = 8.0) -> None:
        GeometryDiagram._line(p, a, b, color, width)
        ang = math.atan2(b.y() - a.y(), b.x() - a.x())
        for sgn in (-1, 1):
            ang2 = ang + math.pi + sgn * 0.42
            tip = QPointF(b.x() + head * math.cos(ang2), b.y() + head * math.sin(ang2))
            GeometryDiagram._line(p, b, tip, color, width)

    # ------------------------------------------------------------------
    # 主绘制入口
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(PANEL))
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)
        p.setPen(QPen(QColor("#D4E2F0"), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 8, 8)

        # 顶部标题条
        title_h = 30.0
        grad = QLinearGradient(0, 0, w, 0)
        grad.setColorAt(0, QColor("#EAF2F9"))
        grad.setColorAt(1, QColor("#F7FAFD"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawRoundedRect(QRectF(1, 1, w - 2, title_h), 8, 8)
        p.setPen(QPen(QColor("#D4E2F0"), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(1, title_h), QPointF(w - 1, title_h))
        p.setFont(self._font(9.5, True))
        p.setPen(QPen(NAVY, 1.0))
        p.drawText(QRectF(14, 2, w - 28, title_h - 4),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   "A→B 几何关系示意图   左：平面投影与方位角   |   右：高程剖面与坡度坡角")
        mode_txt = "测绘坐标 X=北/Y=东" if self.coord_mode != COORD_CAD else "CAD 坐标 X=东/Y=北"
        self._text(p, w - 14, title_h / 2, mode_txt, SLATE, 8.5, False, "right")

        body = QRectF(10, title_h + 6, w - 20, h - title_h - 16)
        if body.height() < 80 or body.width() < 300:
            return

        if self.result is None:
            self._text(p, w / 2, title_h + body.height() / 2,
                       "输入 A、B 两点坐标后，此处将实时显示几何关系示意图",
                       SLATE, 11, False, "center")
            return

        # 左右分区：平面 38%，剖面 62%
        left_w = body.width() * 0.38
        right_x = body.x() + left_w
        right_w = body.width() - left_w
        p.setPen(QPen(QColor("#E2EAF2"), 1.0))
        p.drawLine(QPointF(right_x - 6, body.y() + 8), QPointF(right_x - 6, body.bottom() - 8))

        self._draw_plan(p, QRectF(body.x(), body.y(), left_w - 10, body.height()), self.result)
        self._draw_profile(p, QRectF(right_x + 4, body.y(), right_w - 4, body.height()), self.result)

    # ------------------------------------------------------------------
    # 左：平面投影（俯视图，正北朝上）
    # ------------------------------------------------------------------
    def _draw_plan(self, p: QPainter, rect: QRectF, r: CalcResult) -> None:
        self._text(p, rect.x() + 8, rect.y() + 14, "平面投影（俯视）", NAVY, 9.5, True)

        cx = rect.center().x()
        cy = rect.y() + rect.height() * 0.62
        rad = max(28.0, min(rect.width() * 0.30, rect.height() * 0.36))

        # 十字方位基准线
        p.setPen(QPen(QColor("#E0E8F0"), 1.0, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(cx - rad * 1.25, cy), QPointF(cx + rad * 1.25, cy))
        p.drawLine(QPointF(cx, cy - rad * 1.20), QPointF(cx, cy + rad * 1.20))

        # 指北针
        north_y = cy - rad * 1.20
        self._arrow(p, QPointF(cx, north_y + 20), QPointF(cx, north_y), NAVY, 1.8, 7)
        self._text(p, cx, north_y - 10, "N 北", NAVY, 8.5, True, "center")
        self._text(p, cx + rad * 1.25 + 4, cy, "E 东", SLATE, 8, False, "left")

        # 方位角圆弧（自正北顺时针转到 AB′；用采样折线绘制，方向完全可控）
        az = r.azimuth_deg
        arc_r = rad * 0.38
        if az >= 0.2:
            steps = max(8, int(round(min(az, 359.8) / 3)))
            prev = QPointF(cx, cy - arc_r)
            p.setPen(QPen(GOLD, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i in range(1, steps + 1):
                a = -math.pi / 2 + math.radians(min(az, 359.8)) * i / steps
                cur = QPointF(cx + arc_r * math.cos(a), cy + arc_r * math.sin(a))
                self._line(p, prev, cur, GOLD, 1.8)
                prev = cur

        # A → B′ 水平投影方向（屏幕坐标：北向上，东向右）
        theta = math.radians(az)
        bx = cx + rad * math.sin(theta)
        by = cy - rad * math.cos(theta)
        b_pt = QPointF(bx, by)
        a_pt = QPointF(cx, cy)

        # 方位角标签目标位置（移到 A→B′ 延长线外侧，并约束在绘图区内）
        ux, uy = math.sin(theta), -math.cos(theta)
        az_x = max(rect.x() + 74, min(rect.right() - 74, bx + ux * 46 + 30))
        az_y = max(rect.y() + 36, min(rect.bottom() - 60, by + uy * 46 - 8))

        # ΔX / ΔY 分量折线（A → (cx, by) → B′）
        corner = QPointF(cx, by)
        self._line(p, a_pt, corner, BLUE, 1.3, Qt.PenStyle.DashLine)
        self._line(p, corner, b_pt, BLUE, 1.3, Qt.PenStyle.DashLine)
        dx_sign = "北" if r.dx >= 0 else "南"
        dy_sign = "东" if r.dy >= 0 else "西"
        if abs(r.dx) > 1e-9:
            self._pill(p, cx - 52, (cy + by) / 2 + 12,
                       f"ΔX {self._signed(r.dx)} ({dx_sign})",
                       BLUE, WHITE, QColor("#C7DCEB"), 8)
        if abs(r.dy) > 1e-9:
            dy_x = (cx + bx) / 2
            dy_y = by - 16
            if abs(dy_y - az_y) < 28 and abs(dy_x - az_x) < 130:
                dy_y = by + 20   # 与方位角标签冲突时移到分量虚线另一侧
            self._pill(p, dy_x, dy_y,
                       f"ΔY {self._signed(r.dy)} ({dy_sign})",
                       BLUE, WHITE, QColor("#C7DCEB"), 8)

        # 水平投影主向量
        self._arrow(p, a_pt, b_pt, NAVY, 2.6, 9)
        self._dot(p, a_pt, NAVY, "A", 7.0, (-16, 12))
        self._dot(p, b_pt, GOLD, "B′", 7.0, (18 if ux >= 0 else -18, -12))

        # 方位角数值随箭头方向移到 A→B′ 延长线外侧，避开 B′ 与分量标签
        az_txt = f"方位角 Az {self._f(az, 4)}°"
        self._pill(p, az_x, az_y, az_txt, GOLD, GOLD_LIGHT, GOLD, 8.5, True)

        d_txt = f"平距 D = {self._f(r.horizontal)} m"
        self._pill(p, cx, rect.bottom() - 34, d_txt, NAVY, WHITE, QColor("#C7DCEB"), 9, True)
        self._text(p, cx, rect.bottom() - 12,
                   f"方位角 {r.azimuth_dms}", SLATE, 8.5, False, "center")

    # ------------------------------------------------------------------
    # 右：高程剖面（侧视图）
    # ------------------------------------------------------------------
    def _draw_profile(self, p: QPainter, rect: QRectF, r: CalcResult) -> None:
        self._text(p, rect.x() + 8, rect.y() + 14, "高程剖面（侧视）", NAVY, 9.5, True)

        pad_l = 62.0
        pad_r = 168.0   # 为右侧「高差 ΔZ」标签留出完整空间，避免覆盖 B′→B 垂直线
        ax = rect.x() + pad_l
        ay = rect.y() + rect.height() * 0.68
        base_len = max(90.0, rect.width() - pad_l - pad_r)
        b2 = QPointF(ax + base_len, ay)
        a_pt = QPointF(ax, ay)

        if r.horizontal < 1e-9:
            # 纯垂直高差或两点重合
            if abs(r.dz) < 1e-9:
                self._text(p, rect.center().x(), rect.center().y(),
                           "A、B 两点重合（斜距、平距、高差均为 0）",
                           SLATE, 10.5, True, "center")
                return
            h_px = max(48.0, min(rect.height() * 0.42, 120.0))
            b_pt = QPointF(ax, ay - h_px if r.dz > 0 else ay + h_px)
            self._arrow(p, a_pt, b_pt, GOLD, 3.0, 9)
            self._dot(p, a_pt, NAVY, "A", 7.5, (-16, 14))
            self._dot(p, b_pt, GOLD, "B", 7.5, (-16, -14))
            self._pill(p, ax + 18, (ay + b_pt.y()) / 2,
                       f"高差 ΔZ = {self._signed(r.dz)} m", NAVY, WHITE,
                       QColor("#C7DCEB"), 9, True, align="left")
            self._text(p, rect.center().x(), rect.bottom() - 14,
                       "平距 D = 0，坡角按 ±90° 处理", SLATE, 9, False, "center")
            return

        # 水平/垂直比例：常规坡度 1:1 显示，超限时等比压缩并提示
        slope_px = (r.dz / r.horizontal) * base_len
        max_h = rect.height() * 0.40
        scaled = abs(slope_px) > max_h
        if scaled:
            factor = max_h / abs(slope_px)
            h_px = slope_px * factor
        else:
            h_px = slope_px
        b_pt = QPointF(b2.x(), ay - h_px)

        # 地面基准虚线
        self._line(p, QPointF(rect.x() + 12, ay), QPointF(rect.right() - 12, ay),
                   QColor("#C8D5E3"), 1.2, Qt.PenStyle.DashLine)

        # 平距（水平投影）
        self._arrow(p, a_pt, b2, BLUE, 2.6, 9)
        # 高差（垂直）
        self._arrow(p, b2, b_pt, NAVY, 2.2, 8)
        # 斜距（A→B 主线）
        self._arrow(p, a_pt, b_pt, GOLD, 3.2, 10)

        # 坡角弧
        visual_deg = math.degrees(math.atan2(-h_px, base_len))
        arc_r = 42.0
        arc_box = QRectF(ax - arc_r, ay - arc_r, arc_r * 2, arc_r * 2)
        p.setPen(QPen(GOLD, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        span = int(round(abs(visual_deg) * 16))
        if visual_deg > 0:
            p.drawArc(arc_box, -span, span)
        elif visual_deg < 0:
            p.drawArc(arc_box, 0, span)

        # 三点
        self._dot(p, a_pt, NAVY, "A", 7.5, (-18, 14))
        self._dot(p, b_pt, GOLD, "B", 7.5, (18, -14))
        p.setPen(QPen(BLUE, 1.4))
        p.setBrush(QBrush(WHITE))
        p.drawEllipse(b2, 4.5, 4.5)
        self._text(p, b2.x() + 6, b2.y() + (24 if h_px >= 0 else -24),
                   "B′ (水平投影)", BLUE, 8, False, "left")

        # 斜距标签（按箭头方向移到斜线外侧上方/下方，并靠右避开坡角标签）
        t = 0.66
        sx = a_pt.x() + (b_pt.x() - a_pt.x()) * t
        sy = a_pt.y() + (b_pt.y() - a_pt.y()) * t
        ang = math.atan2(b_pt.y() - a_pt.y(), b_pt.x() - a_pt.x())
        nx, ny = math.sin(ang), -math.cos(ang)
        side = 1 if h_px >= 0 else -1
        self._pill(p, sx + nx * 24 * side, sy + ny * 24 * side,
                   f"斜距 S = {self._f(r.slope)} m", GOLD, GOLD_LIGHT, GOLD, 9, True)

        # 平距标签按箭头方向贴近基线、略微右移；高差标签左对齐置于垂直线右侧不盖线
        self._pill(p, a_pt.x() + base_len * 0.62, ay + (16 if h_px >= 0 else -16),
                   f"平距 D = {self._f(r.horizontal)} m", BLUE, WHITE, QColor("#C7DCEB"), 9, True)
        dz_label = f"高差 ΔZ = {self._signed(r.dz)} m"
        self._pill(p, b2.x() + 16, (b2.y() + b_pt.y()) / 2,
                   dz_label, NAVY, WHITE, QColor("#C7DCEB"), 8.5, True, align="left")
        self._pill(p, ax + 56, ay + (-46 if h_px >= 0 else 56),
                   "坡角 α = " + self._signed(r.slope_angle_deg, 6) + "°",
                   GOLD, WHITE, GOLD, 8.5, True)

        # 右上角坡度汇总卡片（避开高差与投影标注）
        card_x = rect.right() - 106
        card_y = rect.y() + 6
        p.setPen(QPen(QColor("#D4E2F0"), 1.0))
        p.setBrush(QBrush(WHITE))
        p.drawRoundedRect(QRectF(card_x, card_y, 100, 66), 6, 6)
        p.setFont(self._font(8.5, True))
        p.setPen(QPen(NAVY, 1.0))
        p.drawText(QRectF(card_x + 6, card_y + 3, 88, 16),
                   Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter, "坡度汇总")
        self._text(p, card_x + 50, card_y + 28,
                   f"i = {self._f(r.grade, 6)}", NAVY, 8.5, True, "center")
        self._text(p, card_x + 50, card_y + 44,
                   f"i% = {self._f(r.grade_percent, 4)}%", GOLD, 8.5, True, "center")
        self._text(p, card_x + 50, card_y + 59,
                   f"坡比 {r.grade_ratio}", TEAL, 8, False, "center")

        if scaled:
            self._text(p, rect.center().x(), rect.bottom() - 10,
                       "注：高差垂直比例已缩放，数值标注为真实值", RED, 8, False, "center")
