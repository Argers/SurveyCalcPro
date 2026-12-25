# -*- coding: utf-8 -*-
"""
SurveyCalcPro 核心计算与 Excel 读写模块
测量坐标反算：斜距、平距、方位角、坡度 i、坡角 α
度分秒 <-> 度、坡度 <-> 坡角 互转
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# 常量与数据模型
# ---------------------------------------------------------------------------

COORD_SURVEY = "survey"  # X=北(N), Y=东(E)，测绘标准：方位角自北顺时针
COORD_CAD = "cad"        # X=东(E), Y=北(N)，CAD/数学：方位角自北顺时针

HEADERS = [
    "序号",
    "A_X(m)", "A_Y(m)", "A_Z(m)",
    "B_X(m)", "B_Y(m)", "B_Z(m)",
    "ΔX(m)", "ΔY(m)", "ΔZ高差(m)",
    "平距D(m)", "斜距S(m)",
    "方位角(°)", "方位角(°′″)",
    "坡度i", "坡度i(%)", "坡比",
    "坡角α(°)", "坡角α(°′″)",
]

# 输入表列数（不含可选序号/备注）：A_X, A_Y, A_Z, B_X, B_Y, B_Z
INPUT_HEADERS = ["A_X(m)", "A_Y(m)", "A_Z(m)", "B_X(m)", "B_Y(m)", "B_Z(m)"]


@dataclass
class CalcResult:
    """A→B 的完整反算结果"""
    ax: float = 0.0
    ay: float = 0.0
    az: float = 0.0
    bx: float = 0.0
    by: float = 0.0
    bz: float = 0.0
    dx: float = 0.0
    dy: float = 0.0
    dz: float = 0.0
    horizontal: float = 0.0       # 平距 D
    slope: float = 0.0            # 斜距 S
    azimuth_deg: float = 0.0      # 方位角 [0, 360)
    grade: float = 0.0            # 坡度 i = ΔZ / D（小数，上坡为正）
    grade_percent: float = 0.0    # 坡度 i(%)
    slope_angle_deg: float = 0.0  # 坡角 α（度，-90 ~ +90）
    coord_mode: str = COORD_SURVEY

    @property
    def azimuth_dms(self) -> str:
        return deg_to_dms_text(self.azimuth_deg, decimals=2, signed=False)

    @property
    def slope_angle_dms(self) -> str:
        return deg_to_dms_text(self.slope_angle_deg, decimals=2, signed=True)

    @property
    def grade_ratio(self) -> str:
        """坡比 1:m（上坡为正，下坡为负，平地为 0）"""
        if abs(self.grade) < 1e-12:
            return "0"
        m = abs(self.horizontal / self.dz)
        return f"{'+' if self.dz > 0 else '-'}1:{m:.2f}"

    def as_row(self, index: int = 1) -> list:
        """输出与 core.HEADERS 严格对应的 19 列"""
        return [
            index,
            self._f(self.ax), self._f(self.ay), self._f(self.az),
            self._f(self.bx), self._f(self.by), self._f(self.bz),
            self._f(self.dx), self._f(self.dy), self._f(self.dz),
            self._f(self.horizontal), self._f(self.slope),
            self._f(self.azimuth_deg, 4), self.azimuth_dms,
            self._f(self.grade, 6), self._f(self.grade_percent, 4),
            self.grade_ratio,
            self._f(self.slope_angle_deg, 6), self.slope_angle_dms,
        ]

    @staticmethod
    def _f(v: float, nd: int = 4) -> float:
        return round(float(v) + 0.0, nd)


# ---------------------------------------------------------------------------
# 度分秒 <-> 度
# ---------------------------------------------------------------------------

def dms_to_deg(degrees: float, minutes: float = 0.0, seconds: float = 0.0) -> float:
    """度分秒转十进制度。若 degrees 为负，整体取负号（分、秒按正值处理）。"""
    sign = -1.0 if degrees < 0 else 1.0
    d = abs(float(degrees))
    m = abs(float(minutes))
    s = abs(float(seconds))
    if m >= 60 or s >= 60:
        raise ValueError("分与秒必须小于 60")
    return sign * (d + m / 60.0 + s / 3600.0)


def deg_to_dms(deg: float, seconds_decimals: int = 2) -> Tuple[int, int, float]:
    """十进制度转 (度, 分, 秒)，自动处理秒进位与正负号。"""
    sign = -1 if deg < 0 else 1
    total = abs(float(deg)) * 3600.0
    # 四舍五入到指定秒小数位，避免 59.999999 这类浮点误差
    total = round(total, seconds_decimals)
    d = int(total // 3600)
    rem = total - d * 3600
    m = int(rem // 60)
    s = round(rem - m * 60, seconds_decimals)
    if s >= 60:
        s -= 60
        m += 1
    if m >= 60:
        m -= 60
        d += 1
    return sign * d, m, s


def deg_to_dms_text(deg: float, decimals: int = 2, signed: bool = True) -> str:
    d, m, s = deg_to_dms(deg, decimals)
    prefix = "-" if d < 0 else ("+" if signed and deg > 0 else "")
    return f"{prefix}{abs(d)}°{m:02d}′{s:0{3 + decimals}.{decimals}f}″"


_DMS_RE = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*"
    r"(?:[°dD:]\s*(\d+(?:\.\d+)?)\s*"
    r"(?:[′'mMeE:]\s*(\d+(?:\.\d+)?)\s*(?:[″\"sS])?)?)?\s*$"
)


def parse_dms_text(text: str) -> float:
    """解析 '123°45′30.5″' / '123 45 30.5' / '123:45:30.5' / '123.758' 为十进制度"""
    t = str(text).strip()
    if not t:
        raise ValueError("度分秒输入为空")
    m = _DMS_RE.match(t.replace(" ", "")) or _DMS_RE.match(t)
    if not m:
        raise ValueError(f"无法解析角度：{text}")
    d = float(m.group(1))
    mi = float(m.group(2)) if m.group(2) else 0.0
    s = float(m.group(3)) if m.group(3) else 0.0
    return dms_to_deg(d, mi, s)


# ---------------------------------------------------------------------------
# 坡度 i <-> 坡角 α
# ---------------------------------------------------------------------------

def grade_to_angle(grade: float, is_percent: bool = False) -> float:
    """坡度 → 坡角（度）。is_percent=True 时输入为百分比数值（如 12 表示 12%）。"""
    i = float(grade) / 100.0 if is_percent else float(grade)
    return math.degrees(math.atan(i))


def angle_to_grade(angle_deg: float, as_percent: bool = False) -> float:
    """坡角（度）→ 坡度。as_percent=True 时返回百分比数值。"""
    if abs(float(angle_deg)) >= 90:
        raise ValueError("坡角绝对值必须小于 90°")
    i = math.tan(math.radians(float(angle_deg)))
    return i * 100.0 if as_percent else i


def normalize_azimuth(deg: float) -> float:
    """方位角归一化到 [0, 360)"""
    a = float(deg) % 360.0
    return 0.0 if abs(a - 360.0) < 1e-9 else a


# ---------------------------------------------------------------------------
# A→B 坐标反算
# ---------------------------------------------------------------------------

def calculate_ab(
    ax: float, ay: float, az: float,
    bx: float, by: float, bz: float,
    coord_mode: str = COORD_SURVEY,
) -> CalcResult:
    """
    由 A(X,Y,Z)、B(X,Y,Z) 反算 A→B 的斜距、平距、方位角、坡度、坡角。

    平距 D = √(ΔX² + ΔY²)
    斜距 S = √(ΔX² + ΔY² + ΔZ²)
    方位角：测绘坐标系(X=北,Y=东) atan2(ΔY, ΔX)；
            CAD坐标系(X=东,Y=北)   atan2(ΔX, ΔY)；结果归一到 [0,360)
    坡度 i = ΔZ / D（上坡为正，下坡为负）
    坡角 α = arctan(i)
    """
    dx = float(bx) - float(ax)
    dy = float(by) - float(ay)
    dz = float(bz) - float(az)
    horizontal = math.hypot(dx, dy)
    slope = math.sqrt(dx * dx + dy * dy + dz * dz)

    if horizontal < 1e-12:
        azimuth = 0.0
        grade = 0.0
        angle = 0.0
        # 垂直方向有高差时坡角为 ±90° 的极限，坡度趋于无穷
        if abs(dz) > 1e-12:
            grade = math.copysign(float("inf"), dz)
            angle = 90.0 if dz > 0 else -90.0
    else:
        if coord_mode == COORD_CAD:
            azimuth = normalize_azimuth(math.degrees(math.atan2(dx, dy)))
        else:
            azimuth = normalize_azimuth(math.degrees(math.atan2(dy, dx)))
        grade = dz / horizontal
        angle = math.degrees(math.atan(grade))

    return CalcResult(
        ax=ax, ay=ay, az=az, bx=bx, by=by, bz=bz,
        dx=dx, dy=dy, dz=dz,
        horizontal=horizontal, slope=slope,
        azimuth_deg=azimuth,
        grade=grade,
        grade_percent=grade * 100.0,
        slope_angle_deg=angle,
        coord_mode=coord_mode,
    )


# ---------------------------------------------------------------------------
# Excel 读写
# ---------------------------------------------------------------------------

# 表头别名表（规范化后全小写、去除空格下划线标点）
_ALIASES = {
    "A_X": ["ax", "xa", "x1", "axm", "起点x", "a点x", "a点x坐标", "起点x坐标", "ax坐标", "a_x", "x_a"],
    "A_Y": ["ay", "ya", "y1", "aym", "起点y", "a点y", "a点y坐标", "起点y坐标", "ay坐标", "a_y", "y_a"],
    "A_Z": ["az", "za", "z1", "azm", "起点z", "a点z", "a点z坐标", "起点z坐标", "az坐标", "a_z", "z_a"],
    "B_X": ["bx", "xb", "x2", "bxm", "终点x", "b点x", "b点x坐标", "终点x坐标", "bx坐标", "b_x", "x_b"],
    "B_Y": ["by", "yb", "y2", "bym", "终点y", "b点y", "b点y坐标", "终点y坐标", "by坐标", "b_y", "y_b"],
    "B_Z": ["bz", "zb", "z2", "bzm", "终点z", "b点z", "b点z坐标", "终点z坐标", "bz坐标", "b_z", "z_b"],
    "NAME": ["编号", "序号", "点号", "名称", "备注", "id", "name", "no", "line", "测线"],
}


def _norm_header(v) -> str:
    s = str(v or "").strip().lower()
    return re.sub(r"[\s_\-()（）\[\]【】°′″.\"'：:、/\\()m]", "", s)


def _detect_columns(first_rows: Sequence[Sequence]) -> dict:
    """在前若干行中自动识别 6 个坐标列及可选名称列"""
    best: dict = {}
    best_score = 0
    for row in first_rows:
        mapping: dict = {}
        for idx, cell in enumerate(row):
            key = _norm_header(cell)
            if not key:
                continue
            for field, aliases in _ALIASES.items():
                if field in mapping:
                    continue
                if key == field.lower() or key in aliases:
                    mapping[field] = idx
                    break
        score = len(mapping)
        if score > best_score:
            best, best_score = mapping, score
    return best


def read_excel_inputs(path: str) -> Tuple[List[list], str]:
    """
    读取批量输入 Excel，返回 (rows, notice)。
    rows: 每行 [A_X, A_Y, A_Z, B_X, B_Y, B_Z]
    """
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb.active
    raw = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        raw.append(list(row))
        if i >= 8:
            break
    wb.close()

    mapping = _detect_columns(raw)
    required = ["A_X", "A_Y", "A_Z", "B_X", "B_Y", "B_Z"]
    notice = "自动识别表头成功" if all(k in mapping for k in required) else "未识别到完整表头，按第 1~6 列顺序读取"

    if all(k in mapping for k in required):
        cols = [mapping[k] for k in required]
        name_col = mapping.get("NAME")
        start = 0
        for i, row in enumerate(raw):
            # 找到表头所在行之后开始读数据
            if any(_norm_header(c) in sum(_ALIASES.values(), []) for c in row):
                start = i + 1
                break
        rows = []
    else:
        cols = list(range(6))
        name_col = 0 if len(raw) and isinstance(raw[0][0], str) and not _is_number(raw[0][0]) and len(raw[0]) >= 7 else None
        start = 0
        # 若首行是文本表头则跳过
        if raw and any(isinstance(c, str) and not _is_number(c) for c in raw[0][:6]):
            start = 1
        notice += "（已跳过表头行）" if start else ""
        rows = []

    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb.active
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i < start:
            continue
        vals = [row[c] if c < len(row) else None for c in cols]
        if all(v is None or str(v).strip() == "" for v in vals):
            continue
        nums = []
        for v in vals:
            if v is None or str(v).strip() == "":
                nums.append("")
            elif _is_number(v):
                nums.append(float(v))
            else:
                nums.append(str(v).strip())
        rows.append(nums)
    wb.close()
    return rows, notice


def _is_number(v) -> bool:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    try:
        float(str(v).strip())
        return True
    except (ValueError, TypeError):
        return False


def write_input_template(path: str) -> None:
    """生成批量计算输入模板 Excel"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "坐标输入"
    headers = ["编号"] + INPUT_HEADERS
    ws.append(headers)
    sample = [
        ["测线-01", 1000.000, 2000.000, 125.300, 1080.000, 2060.000, 133.800],
        ["测线-02", 1000.000, 2000.000, 125.300, 950.000, 1980.000, 118.500],
        ["测线-03", 3200.500, 4100.250, 86.400, 3350.750, 4250.600, 95.120],
    ]
    for r in sample:
        ws.append(r)

    thin = Side(style="thin", color="D5DEE8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill("solid", fgColor="16324F")
    for c in range(1, len(headers) + 1):
        cell = ws.cell(1, c)
        cell.font = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
        ws.column_dimensions[get_column_letter(c)].width = 15 if c > 1 else 14
    for r in range(2, len(sample) + 2):
        for c in range(1, len(headers) + 1):
            cell = ws.cell(r, c)
            cell.font = Font(name="微软雅黑", size=10, color="1F2D3D")
            cell.border = border
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if c > 1:
                cell.number_format = "0.000"
    ws.row_dimensions[1].height = 26
    ws.freeze_panes = "A2"
    wb.save(path)


def write_results_excel(path: str, rows: Sequence[Sequence], title: str = " SurveyCalcPro 测量坐标反算成果表") -> None:
    """导出计算结果到 Excel，rows 为与 OUTPUT_HEADERS 对应的数据行"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "计算成果"

    # 标题行
    ncols = len(HEADERS)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    tcell = ws.cell(1, 1, title.strip())
    tcell.font = Font(name="微软雅黑", size=14, bold=True, color="FFFFFF")
    tcell.fill = PatternFill("solid", fgColor="0F2740")
    tcell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 34

    # 表头
    for c, h in enumerate(HEADERS, start=1):
        cell = ws.cell(2, c, h)
        cell.font = Font(name="微软雅黑", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D4E7A")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(
            left=Side(style="thin", color="C9D6E2"),
            right=Side(style="thin", color="C9D6E2"),
            top=Side(style="thin", color="C9D6E2"),
            bottom=Side(style="thin", color="C9D6E2"),
        )
    ws.row_dimensions[2].height = 30

    thin = Side(style="thin", color="D8E1EA")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    num_fmt = {1: "0", 2: "0.000", 3: "0.000", 4: "0.000", 5: "0.000",
               6: "0.000", 7: "0.000", 8: "0.000", 9: "0.000", 10: "0.000",
               11: "0.000", 12: "0.000", 13: "0.0000", 15: "0.000000",
               16: "0.0000", 18: "0.000000"}
    for r_idx, row in enumerate(rows, start=3):
        stripe = PatternFill("solid", fgColor="F3F7FB") if r_idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(r_idx, c_idx, val)
            cell.font = Font(name="微软雅黑", size=10, color="1B2A3A")
            cell.fill = stripe
            cell.border = border
            cell.alignment = Alignment(
                horizontal="center" if c_idx in (1, 14, 17, 19) else "right",
                vertical="center",
            )
            if c_idx in num_fmt and isinstance(val, (int, float)):
                cell.number_format = num_fmt[c_idx]
        ws.row_dimensions[r_idx].height = 22

    widths = [7, 12, 12, 11, 12, 12, 11, 11, 11, 12, 12, 12, 12, 16, 12, 12, 11, 12, 16]
    for c, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(c)].width = w

    ws.freeze_panes = "A3"
    if rows:
        ws.auto_filter.ref = f"A2:{get_column_letter(ncols)}{len(rows) + 2}"
    ws.sheet_view.showGridLines = False
    wb.save(path)


# ---------------------------------------------------------------------------
# 自检
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    r = calculate_ab(0, 0, 0, 100, 0, 50)
    assert abs(r.horizontal - 100) < 1e-9
    assert abs(r.slope - math.hypot(100, 50)) < 1e-9
    assert abs(r.azimuth_deg - 0) < 1e-9
    assert abs(r.grade - 0.5) < 1e-9
    assert abs(r.slope_angle_deg - math.degrees(math.atan(0.5))) < 1e-9
    assert abs(dms_to_deg(123, 45, 30.5) - 123.7584722222) < 1e-8
    d, m, s = deg_to_dms(123.7584722222)
    assert (d, m, round(s, 2)) == (123, 45, 30.5)
    assert abs(grade_to_angle(0.5) - 26.565051177) < 1e-8
    assert abs(angle_to_grade(26.565051177) - 0.5) < 1e-8
    print("core.py 自检通过")
