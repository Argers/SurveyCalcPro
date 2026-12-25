# -*- coding: utf-8 -*-
"""A→B 几何关系实时示意图（平面投影 + 高程剖面），供手动计算页显示。

完全由 QPainter 矢量绘制，支持高 DPI 与窗口缩放；数值随计算结果实时刷新。
所有数值标签由 _LabelLayout 动态排布：自动避开几何线与其他文字，
斜距标签随坡角旋转并与斜距线平行放置。
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple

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


class _LabelLayout:
    """标签避让布局器：在候选位置中挑选不压几何线、不与其他文字重叠的位置。"""

    def __init__(self, bounds: QRectF) -> None:
        self.bounds = bounds
        self.lines: List[Tuple[float, float, float, float]] = []
        self.rects: List[QRectF] = []
        self.unresolved = 0   # 无法找到完全无冲突位置的标签数（用于自检）
        self.unresolved_names: List[Tuple[str, int]] = []

    def add_line(self, a: QPointF, b: QPointF) -> None:
        self.lines.append((float(a.x()), float(a.y()), float(b.x()), float(b.y())))

    def add_poly(self, pts: Sequence[QPointF]) -> None:
        for a, b in zip(pts, pts[1:]):
            self.add_line(a, b)

    def add_rect(self, rect: QRectF) -> None:
        self.rects.append(QRectF(rect))

    @staticmethod
    def _seg_hits_rect(ax: float, ay: float, bx: float, by: float, r: QRectF) -> bool:
        """Liang-Barsky 线段-矩形相交检测（含线段完全落在矩形内的情况）。"""
        x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
        dx, dy = bx - ax, by - ay
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
            if abs(p) < 1e-12:
                if q < 0:
                    return False
            else:
                t = q / p
                if p < 0:
                    if t > t1:
                        return False
                    t0 = max(t0, t)
                else:
                    if t < t0:
                        return False
                    t1 = min(t1, t)
        return True

    def _conflicts(self, rect: QRectF, margin: float) -> int:
        rr = rect.adjusted(-margin, -margin, margin, margin)
        score = 0
        for ax, ay, bx, by in self.lines:
            if self._seg_hits_rect(ax, ay, bx, by, rr):
                score += 2
        for other in self.rects:
            if rr.intersects(other):
                score += 3
        if not self.bounds.contains(rr):
            score += 10
        return score

    def pick(self, size: Tuple[float, float], candidates: Iterable[Tuple[float, float]],
             margin: float = 1.0, name: str = "") -> QRectF:
        """返回第一个完全无冲突的候选矩形；都冲突时返回冲突分最低的。"""
        w, h = size
        best: Optional[QRectF] = None
        best_score = 10 ** 9
        for cx, cy in candidates:
            rect = QRectF(cx - w / 2, cy - h / 2, w, h)
            score = self._conflicts(rect, margin)
            if score == 0:
                return rect
            if score < best_score:
                best_score, best = score, rect
        assert best is not None
        if best_score > 0:
            self.unresolved += 1
            self.unresolved_names.append((name, best_score))
        return best

    @staticmethod
    def grid(rect: QRectF, preferred: Tuple[float, float],
             size: Tuple[float, float] = (0.0, 0.0),
             step_x: float = 12.0, step_y: float = 10.0) -> List[Tuple[float, float]]:
        """按到偏好位置的距离排序的网格候选点，按标签尺寸内缩，保证不越界。"""
        inset_x = size[0] / 2 + 4.0
        inset_y = size[1] / 2 + 4.0
        pts: List[Tuple[float, float]] = []
        x = rect.left() + inset_x
        while x <= rect.right() - inset_x:
            y = rect.top() + inset_y
            while y <= rect.bottom() - inset_y:
                pts.append((x, y))
                y += step_y
            x += step_x
        px, py = preferred
        pts.sort(key=lambda pt: (pt[0] - px) ** 2 + (pt[1] - py) ** 2)
        return pts


class GeometryDiagram(QWidget):
    """显示两点之间的平面方位关系与高程剖面关系，并标注全部计算数值。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("geometryDiagram")
        self.result: Optional[CalcResult] = None
        self.decimals = 3
        self.coord_mode = "survey"
        self.layout_issues = 0       # 最近一次绘制中未解决的标签冲突数
        self.layout_details: List[Tuple[str, int]] = []
        self.slope_line_angle = 0.0  # 斜距线角度（度）
        self.slope_label_angle = 0.0 # 斜距标签旋转角度（度）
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
        f = QFont("Microsoft YaHei UI")
        f.setPointSizeF(float(size))
        f.setBold(bold)
        return f

    @staticmethod
    def _pill_size(text: str, size: float = 9, bold: bool = False) -> Tuple[float, float]:
        f = GeometryDiagram._font(size, bold)
        fm = QFontMetricsF(f)
        return fm.horizontalAdvance(text) + 14.0, fm.height() + 6.0

    @staticmethod
    def _draw_pill(p: QPainter, rect: QRectF, text: str, fg: QColor,
                   bg: QColor = WHITE, border: Optional[QColor] = None,
                   size: float = 9, bold: bool = False, angle: float = 0.0) -> None:
        """带浅底圆角框的标签；angle 不为 0 时绕中心旋转（如与斜距线平行）。"""
        f = GeometryDiagram._font(size, bold)
        p.save()
        p.setFont(f)
        if angle:
            p.translate(rect.center())
            p.rotate(angle)
            local = QRectF(-rect.width() / 2, -rect.height() / 2, rect.width(), rect.height())
        else:
            local = rect
        p.setPen(QPen(border or QColor("#D4E2F0"), 1.0))
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(local, 4, 4)
        p.setPen(QPen(fg, 1.0))
        p.drawText(local, Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter, text)
        p.restore()

    @staticmethod
    def _rotated_aabb(cx: float, cy: float, w: float, h: float, angle: float) -> QRectF:
        rad = math.radians(angle)
        ca, sa = abs(math.cos(rad)), abs(math.sin(rad))
        hw = (w * ca + h * sa) / 2
        hh = (w * sa + h * ca) / 2
        return QRectF(cx - hw, cy - hh, hw * 2, hh * 2)

    @staticmethod
    def _text_rect(p: QPainter, x: float, y: float, text: str, size: float = 9,
                   bold: bool = False, align: str = "left") -> QRectF:
        f = GeometryDiagram._font(size, bold)
        tw = QFontMetricsF(f).horizontalAdvance(text)
        th = 28.0
        if align == "right":
            left = x - tw
        elif align == "center":
            left = x - tw / 2
        else:
            left = x
        return QRectF(left, y - th / 2, tw, th)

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
             radius: float = 7.5, label_offset: tuple = (0, -15)) -> QRectF:
        p.setPen(QPen(WHITE, 2.0))
        p.setBrush(QBrush(color))
        p.drawEllipse(pt, radius, radius)
        p.setFont(GeometryDiagram._font(9, True))
        fm = QFontMetricsF(p.font())
        lw = fm.horizontalAdvance(label) + 8
        lh = fm.height() + 2
        lx = pt.x() + label_offset[0] - lw / 2
        ly = pt.y() + label_offset[1] - lh / 2
        rect = QRectF(lx, ly, lw, lh)
        p.setPen(QPen(QColor("#C8D5E3"), 1.0))
        p.setBrush(QBrush(WHITE))
        p.drawRoundedRect(rect, 3, 3)
        p.setPen(QPen(color, 1.0))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter, label)
        return rect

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
        self.layout_issues = 0
        self.layout_details = []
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

        # 左右分区：平面 42%，剖面 58%
        left_w = body.width() * 0.42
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
        title = "平面投影（俯视）"
        self._text(p, rect.x() + 8, rect.y() + 14, title, NAVY, 9.5, True)
        layout = _LabelLayout(rect)
        layout.add_rect(self._text_rect(p, rect.x() + 8, rect.y() + 14, title, 9.5, True))

        cx = rect.center().x()
        cy = rect.y() + rect.height() * 0.60
        rad = max(28.0, min(rect.width() * 0.28, rect.height() * 0.32))

        # 十字方位基准线（缩短下限以避开底部平距标签）
        h_line_a, h_line_b = QPointF(cx - rad * 1.05, cy), QPointF(cx + rad * 1.0, cy)
        v_line_a, v_line_b = QPointF(cx, cy - rad * 1.18), QPointF(cx, cy + rad * 0.72)
        p.setPen(QPen(QColor("#E0E8F0"), 1.0, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(h_line_a, h_line_b)
        p.drawLine(v_line_a, v_line_b)
        layout.add_line(h_line_a, h_line_b)
        layout.add_line(v_line_a, v_line_b)

        # 指北针与方位标识
        north_y = cy - rad * 1.18
        self._arrow(p, QPointF(cx, north_y + 20), QPointF(cx, north_y), NAVY, 1.8, 7)
        layout.add_line(QPointF(cx, north_y + 20), QPointF(cx, north_y))
        n_txt = "N 北"
        e_txt = "E 东"
        self._text(p, cx, north_y - 11, n_txt, NAVY, 8.5, True, "center")
        self._text(p, cx + rad * 1.0 + 4, cy, e_txt, SLATE, 8, False, "left")
        layout.add_rect(self._text_rect(p, cx, north_y - 11, n_txt, 8.5, True, "center"))
        layout.add_rect(self._text_rect(p, cx + rad * 1.0 + 4, cy, e_txt, 8, False))

        # 方位角圆弧（自正北顺时针转到 AB′；采样折线，方向完全可控）
        az = r.azimuth_deg
        arc_r = rad * 0.30
        arc_pts: List[QPointF] = []
        if az >= 0.2:
            steps = max(8, int(round(min(az, 359.8) / 3)))
            arc_pts.append(QPointF(cx, cy - arc_r))
            for i in range(1, steps + 1):
                a = -math.pi / 2 + math.radians(min(az, 359.8)) * i / steps
                arc_pts.append(QPointF(cx + arc_r * math.cos(a), cy + arc_r * math.sin(a)))
            p.setPen(QPen(GOLD, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for a, b in zip(arc_pts, arc_pts[1:]):
                self._line(p, a, b, GOLD, 1.8)
            layout.add_poly(arc_pts)

        # A → B′ 水平投影方向（屏幕坐标：北向上，东向右）
        theta = math.radians(az)
        ux, uy = math.sin(theta), -math.cos(theta)
        bx, by = cx + rad * ux, cy + rad * uy
        b_pt, a_pt = QPointF(bx, by), QPointF(cx, cy)

        # ΔX / ΔY 分量折线（A → (cx, by) → B′）
        corner = QPointF(cx, by)
        self._line(p, a_pt, corner, BLUE, 1.3, Qt.PenStyle.DashLine)
        self._line(p, corner, b_pt, BLUE, 1.3, Qt.PenStyle.DashLine)
        layout.add_line(a_pt, corner)
        layout.add_line(corner, b_pt)

        # 水平投影主向量
        self._arrow(p, a_pt, b_pt, NAVY, 2.6, 9)
        layout.add_line(a_pt, b_pt)

        # 底部固定信息区（平距 + 方位角度分秒），作为障碍避免其他标签压入
        d_txt = f"平距 D = {self._f(r.horizontal)} m"
        dms_txt = f"方位角 {r.azimuth_dms}"
        d_size = self._pill_size(d_txt, 8.5, True)
        d_rect = QRectF(cx - d_size[0] / 2, rect.bottom() - 44, d_size[0], d_size[1])
        layout.add_rect(d_rect)
        layout.add_rect(self._text_rect(p, cx, rect.bottom() - 12, dms_txt, 8, False, "center"))

        # 点标签（优先靠近点，加入障碍）
        a_off = (-16, 14) if uy < 0 else (-16, -14)
        b_off = (18, -12) if ux >= 0 else (-18, -12)
        layout.add_rect(self._dot(p, a_pt, NAVY, "A", 7.0, a_off))
        layout.add_rect(self._dot(p, b_pt, GOLD, "B′", 7.0, b_off))

        # 动态标签：先放分量标签，再放方位角标签（按偏好位置 + 全区域网格候选）
        dx_sign = "北" if r.dx >= 0 else "南"
        dy_sign = "东" if r.dy >= 0 else "西"
        if abs(r.dx) > 1e-9:
            txt = f"ΔX {self._signed(r.dx)} ({dx_sign})"
            pref = (cx - 52, (cy + by) / 2 + 12)
            sz = self._pill_size(txt, 7.5)
            rect_dx = layout.pick(sz, _LabelLayout.grid(rect, pref, sz), name="ΔX")
            self._draw_pill(p, rect_dx, txt, BLUE, WHITE, QColor("#C7DCEB"), 7.5)
            layout.add_rect(rect_dx)
        if abs(r.dy) > 1e-9:
            txt = f"ΔY {self._signed(r.dy)} ({dy_sign})"
            pref = ((cx + bx) / 2, by - 16 if uy < 0 else by + 20)
            sz = self._pill_size(txt, 7.5)
            rect_dy = layout.pick(sz, _LabelLayout.grid(rect, pref, sz), name="ΔY")
            self._draw_pill(p, rect_dy, txt, BLUE, WHITE, QColor("#C7DCEB"), 7.5)
            layout.add_rect(rect_dy)

        az_txt = f"方位角 Az {self._f(az, 4)}°"
        pref_az = (bx + ux * 46 + 30, by + uy * 46 - 8)
        az_size = self._pill_size(az_txt, 7.5, True)
        rect_az = layout.pick(az_size, _LabelLayout.grid(rect, pref_az, az_size), name="方位角Az")
        self._draw_pill(p, rect_az, az_txt, GOLD, GOLD_LIGHT, GOLD, 7.5, True)
        layout.add_rect(rect_az)

        self._draw_pill(p, d_rect, d_txt, NAVY, WHITE, QColor("#C7DCEB"), 8.5, True)
        self._text(p, cx, rect.bottom() - 12, dms_txt, SLATE, 8, False, "center")
        self.layout_issues += layout.unresolved
        self.layout_details.extend(layout.unresolved_names)

    # ------------------------------------------------------------------
    # 右：高程剖面（侧视图）
    # ------------------------------------------------------------------
    def _draw_profile(self, p: QPainter, rect: QRectF, r: CalcResult) -> None:
        title = "高程剖面（侧视）"
        self._text(p, rect.x() + 8, rect.y() + 14, title, NAVY, 9.5, True)
        layout = _LabelLayout(rect)
        layout.add_rect(self._text_rect(p, rect.x() + 8, rect.y() + 14, title, 9.5, True))

        # 右上角坡度汇总卡片作为障碍
        card_x, card_y, card_w, card_h = rect.right() - 106, rect.y() + 6, 100, 66
        layout.add_rect(QRectF(card_x, card_y, card_w, card_h))

        pad_l = 56.0
        pad_r = 172.0   # 右侧留出「高差 ΔZ」与「B′ (水平投影)」的完整空间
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
            layout.add_line(a_pt, b_pt)
            layout.add_rect(self._dot(p, a_pt, NAVY, "A", 7.5, (-16, 14)))
            layout.add_rect(self._dot(p, b_pt, GOLD, "B", 7.5, (-16, -14)))
            dz_txt = f"高差 ΔZ = {self._signed(r.dz)} m"
            dz_size = self._pill_size(dz_txt, 9, True)
            pref = (ax + 18 + dz_size[0] / 2, (ay + b_pt.y()) / 2)
            dz_rect = layout.pick(dz_size, _LabelLayout.grid(rect, pref, dz_size), name="高差ΔZ垂直")
            self._draw_pill(p, dz_rect, dz_txt, NAVY, WHITE, QColor("#C7DCEB"), 9, True)
            self._text(p, rect.center().x(), rect.bottom() - 14,
                       "平距 D = 0，坡角按 ±90° 处理", SLATE, 9, False, "center")
            self.layout_issues += layout.unresolved
            self.layout_details.extend(layout.unresolved_names)
            return

        # 水平/垂直比例：常规坡度 1:1 显示，超限时等比压缩并提示
        slope_px = (r.dz / r.horizontal) * base_len
        max_h = rect.height() * 0.40
        scaled = abs(slope_px) > max_h
        h_px = slope_px * (max_h / abs(slope_px)) if scaled else slope_px
        b_pt = QPointF(b2.x(), ay - h_px)

        # 地面基准虚线（止于 B′ 之前，不穿过右侧高差标签区）
        ground_a, ground_b = QPointF(rect.x() + 12, ay), QPointF(b2.x() - 4, ay)
        self._line(p, ground_a, ground_b, QColor("#C8D5E3"), 1.2, Qt.PenStyle.DashLine)
        layout.add_line(ground_a, ground_b)

        # 平距（水平投影）、高差（垂直）、斜距（A→B 主线）
        self._arrow(p, a_pt, b2, BLUE, 2.6, 9)
        self._arrow(p, b2, b_pt, NAVY, 2.2, 8)
        self._arrow(p, a_pt, b_pt, GOLD, 3.2, 10)
        layout.add_line(a_pt, b2)
        layout.add_line(b2, b_pt)
        layout.add_line(a_pt, b_pt)

        # 坡角弧（采样折线，纳入障碍）
        visual_deg = math.degrees(math.atan2(-h_px, base_len))
        arc_r = 42.0
        arc_pts: List[QPointF] = []
        steps = max(6, int(round(abs(visual_deg) / 2)))
        for i in range(steps + 1):
            a_rad = (math.radians(-visual_deg) if h_px >= 0 else 0.0) + \
                    math.radians(visual_deg) * i / steps
            arc_pts.append(QPointF(ax + arc_r * math.cos(a_rad), ay + arc_r * math.sin(a_rad)))
        p.setPen(QPen(GOLD, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for a, b in zip(arc_pts, arc_pts[1:]):
            self._line(p, a, b, GOLD, 1.8)
        layout.add_poly(arc_pts)

        # 三点与点标签
        layout.add_rect(self._dot(p, a_pt, NAVY, "A", 7.5, (-18, 14)))
        b_off = (18, -14) if (h_px >= 0 or b_pt.y() > rect.bottom() - 26) else (18, 18)
        layout.add_rect(self._dot(p, b_pt, GOLD, "B", 7.5, b_off))
        p.setPen(QPen(BLUE, 1.4))
        p.setBrush(QBrush(WHITE))
        p.drawEllipse(b2, 4.5, 4.5)
        b2_txt = "B′ (水平投影)"
        b2_anchor = QPointF(b2.x() + 6, b2.y() + (24 if h_px >= 0 else -24))
        self._text(p, b2_anchor.x(), b2_anchor.y(), b2_txt, BLUE, 8, False, "left")
        layout.add_rect(self._text_rect(p, b2_anchor.x(), b2_anchor.y(), b2_txt, 8, False))

        # ① 斜距标签：随坡角旋转，与斜距线平行，沿斜线法线外侧自适应偏移
        s_txt = f"斜距 S = {self._f(r.slope)} m"
        s_w, s_h = self._pill_size(s_txt, 9, True)
        ang = math.atan2(b_pt.y() - a_pt.y(), b_pt.x() - a_pt.x())
        ang_deg = math.degrees(ang)
        self.slope_line_angle = ang_deg
        nx, ny = math.sin(ang), -math.cos(ang)   # 指向斜线上方（屏幕坐标）的单位法线
        side_pref = 1 if h_px >= 0 else -1       # 放在斜线外侧（远离夹角）
        half_hh = (s_w * abs(math.sin(ang)) + s_h * abs(math.cos(ang))) / 2
        s_cands: List[Tuple[float, float]] = []
        for t in (0.56, 0.68, 0.44, 0.78, 0.32, 0.86, 0.22):
            px = a_pt.x() + (b_pt.x() - a_pt.x()) * t
            py = a_pt.y() + (b_pt.y() - a_pt.y()) * t
            for side in (side_pref, -side_pref):
                for gap in (9.0, 20.0, 32.0):
                    dist = half_hh + gap
                    s_cands.append((px + nx * dist * side, py + ny * dist * side))
        s_rect = layout.pick((s_w, s_h), s_cands, name="斜距S")
        self._draw_pill(p, s_rect, s_txt, GOLD, GOLD_LIGHT, GOLD, 9, True, ang_deg)
        self.slope_label_angle = ang_deg
        layout.add_rect(self._rotated_aabb(s_rect.center().x(), s_rect.center().y(),
                                           s_w, s_h, ang_deg))

        # ② 坡角 α 标签：围绕坡角弧外侧动态选址
        alpha_txt = "坡角 α = " + self._signed(r.slope_angle_deg, 6) + "°"
        pref_alpha = (ax + 56, ay + (-46 if h_px >= 0 else 56))
        alpha_size = self._pill_size(alpha_txt, 8.5, True)
        alpha_rect = layout.pick(alpha_size,
                                 _LabelLayout.grid(rect, pref_alpha, alpha_size), name="坡角α")
        self._draw_pill(p, alpha_rect, alpha_txt, GOLD, WHITE, GOLD, 8.5, True)
        layout.add_rect(alpha_rect)

        # ③ 平距 D 标签：沿基线方向动态选址，贴近基线
        d_txt = f"平距 D = {self._f(r.horizontal)} m"
        pref_d = (a_pt.x() + base_len * 0.62, ay + (16 if h_px >= 0 else -16))
        d_cands: List[Tuple[float, float]] = []
        for t in (0.62, 0.45, 0.75, 0.30, 0.85, 0.20):
            for off in ((16, 30, -18) if h_px >= 0 else (-16, -30, 18)):
                d_cands.append((a_pt.x() + base_len * t, ay + off))
        d_size = self._pill_size(d_txt, 9, True)
        d_cands.extend(_LabelLayout.grid(rect, pref_d, d_size))
        d_rect = layout.pick(d_size, d_cands, name="平距D")
        self._draw_pill(p, d_rect, d_txt, BLUE, WHITE, QColor("#C7DCEB"), 9, True)
        layout.add_rect(d_rect)

        # ④ 高差 ΔZ 标签：垂直线右侧/左侧动态选址，绝不盖住 B′→B 线
        dz_txt = f"高差 ΔZ = {self._signed(r.dz)} m"
        dz_w, dz_h = self._pill_size(dz_txt, 8.5, True)
        dz_cands: List[Tuple[float, float]] = []
        for side in (1, -1):
            for gap in (14.0, 26.0, 40.0):
                cx_dz = b2.x() + side * (gap + dz_w / 2)
                for t in (0.5, 0.32, 0.68, 0.18, 0.82):
                    dz_cands.append((cx_dz, b2.y() + (b_pt.y() - b2.y()) * t))
        dz_cands.extend(_LabelLayout.grid(
            rect, (b2.x() + 16 + dz_w / 2, (b2.y() + b_pt.y()) / 2), (dz_w, dz_h)))
        dz_rect = layout.pick((dz_w, dz_h), dz_cands, name="高差ΔZ")
        self._draw_pill(p, dz_rect, dz_txt, NAVY, WHITE, QColor("#C7DCEB"), 8.5, True)
        layout.add_rect(dz_rect)

        # 右上角坡度汇总卡片
        p.setPen(QPen(QColor("#D4E2F0"), 1.0))
        p.setBrush(QBrush(WHITE))
        p.drawRoundedRect(QRectF(card_x, card_y, card_w, card_h), 6, 6)
        p.setFont(self._font(8.5, True))
        p.setPen(QPen(NAVY, 1.0))
        p.drawText(QRectF(card_x + 6, card_y + 3, card_w - 12, 16),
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
        self.layout_issues += layout.unresolved
        self.layout_details.extend(layout.unresolved_names)
