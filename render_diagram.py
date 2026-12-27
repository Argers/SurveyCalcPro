# -*- coding: utf-8 -*-
"""改坐标 → 一键重新渲染 A→B 几何关系示意图（高清 PNG + 数值摘要）。

与程序内「手动计算」页的示意图完全共用同一套算法(core.py)和矢量绘制(diagram.py)，
因此渲染结果、标签避让规则、斜距标签平行于斜线等效果都与 exe 内一致。

【最常用】
  1) 直接编辑 coordinates.json 里的 a、b 六个数字，保存后运行：
        python render_diagram.py
  2) 不想编辑文件，直接在命令行给坐标：
        python render_diagram.py --a 1000,2000,125.3 --b 1080,2060,133.8
  3) 从 Excel 第 1 行取坐标：
        python render_diagram.py --excel 示例数据_测量坐标.xlsx
  4) 边改文件边看（监听 coordinates.json，一保存就自动重渲染）：
        python render_diagram.py --watch
  5) 让 exe 打开时默认显示新坐标（会改 src/main.py 并重新打包）：
        python render_diagram.py --a ... --b ... --update-default --rebuild

输出：
  示意图_预览.png      高清示意图（默认 900x240 逻辑尺寸 × 2 倍 = 1800x480 像素）
  示意图_计算摘要.txt  与示意图对应的全部计算数值
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# 路径与默认配置
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from PyQt6.QtCore import QPoint
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QApplication

from core import COORD_CAD, COORD_SURVEY, calculate_ab, read_excel_inputs
from diagram import GeometryDiagram

CONFIG_PATH = ROOT / "coordinates.json"
PNG_PATH = ROOT / "示意图_预览.png"
SUMMARY_PATH = ROOT / "示意图_计算摘要.txt"
MAIN_PY = SRC / "main.py"

DEFAULT_CONFIG: Dict[str, Any] = {
    "coord_mode": COORD_SURVEY,   # survey = X北/Y东；cad = X东/Y北
    "decimals": 3,                # 示意图中长度显示的小数位数
    "width": 900,                 # 示意图逻辑宽度（与程序内一致）
    "height": 240,                # 示意图逻辑高度
    "scale": 2,                   # 超采样倍数，2 = 2 倍高清
    "a": [1000.0, 2000.0, 125.3],
    "b": [1080.0, 2060.0, 133.8],
}


# ---------------------------------------------------------------------------
# 配置文件读写
# ---------------------------------------------------------------------------
def load_config(path: Path) -> Dict[str, Any]:
    """读取 coordinates.json；不存在则用默认示例创建一份，方便直接改数字。"""
    if not path.exists():
        save_config(DEFAULT_CONFIG, path)
        print(f"[初始化] 已生成默认坐标配置文件：{path}")
        print("         以后直接修改其中的 a、b 六个数字并保存，再运行本脚本即可。")
        return dict(DEFAULT_CONFIG)

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"配置文件格式错误（应为 JSON 对象）：{path}")

    cfg = dict(DEFAULT_CONFIG)
    cfg.update(data)
    for key in ("a", "b"):
        vals = cfg.get(key)
        if not isinstance(vals, (list, tuple)) or len(vals) != 3:
            raise ValueError(f"配置文件中 {key} 必须是 3 个数字 [X, Y, Z]")
        cfg[key] = [float(v) for v in vals]
    cfg["width"] = int(cfg["width"])
    cfg["height"] = int(cfg["height"])
    cfg["scale"] = max(1, int(cfg["scale"]))
    cfg["decimals"] = max(0, min(6, int(cfg["decimals"])))
    if cfg["coord_mode"] not in (COORD_SURVEY, COORD_CAD):
        cfg["coord_mode"] = COORD_SURVEY
    return cfg


def save_config(cfg: Dict[str, Any], path: Path) -> None:
    payload = {
        "_说明": "修改 a、b 的 X/Y/Z 后保存，再运行 python render_diagram.py 即可重渲染示意图",
        "coord_mode": cfg["coord_mode"],
        "decimals": cfg["decimals"],
        "width": cfg["width"],
        "height": cfg["height"],
        "scale": cfg["scale"],
        "a": [float(v) for v in cfg["a"]],
        "b": [float(v) for v in cfg["b"]],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ---------------------------------------------------------------------------
# 坐标来源解析
# ---------------------------------------------------------------------------
def parse_triple(text: str) -> Tuple[float, float, float]:
    """解析 'x,y,z' 或 'x y z'，允许中文逗号/全角空格。"""
    cleaned = text.replace("，", ",").replace("、", ",").replace("\u3000", " ")
    parts = [p for p in re.split(r"[,\s]+", cleaned.strip()) if p]
    if len(parts) != 3:
        raise ValueError(f"需要 3 个数字 X,Y,Z，实际收到：{text!r}")
    return tuple(float(p) for p in parts)  # type: ignore[return-value]


def read_excel_row(path: Path, row_no: int = 1) -> Tuple[float, float, float, float, float, float]:
    """从 Excel 读取指定数据行（row_no 从 1 开始，自动跳过表头）。"""
    rows, notice = read_excel_inputs(str(path))
    if not rows:
        raise ValueError(f"Excel 中没有可用坐标行：{path}（{notice}）")
    idx = row_no - 1
    if idx < 0 or idx >= len(rows):
        raise ValueError(f"--row {row_no} 超出范围，该文件共有 {len(rows)} 行数据")
    vals = [float(v) for v in rows[idx][:6]]
    print(f"[Excel] {notice}；使用第 {row_no} 行：{vals}")
    return tuple(vals)  # type: ignore[return-value]


def resolve_inputs(args: argparse.Namespace, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """按 命令行 > Excel > coordinates.json 的优先级决定最终坐标。"""
    changed = False
    if args.a is not None or args.b is not None:
        if args.a is None or args.b is None:
            raise ValueError("命令行指定坐标时，--a 与 --b 必须同时提供")
        cfg["a"] = list(parse_triple(args.a))
        cfg["b"] = list(parse_triple(args.b))
        changed = True
    elif args.excel is not None:
        vals = read_excel_row(args.excel, args.row)
        cfg["a"], cfg["b"] = list(vals[:3]), list(vals[3:])
        changed = True

    if args.coord_mode is not None:
        cfg["coord_mode"] = args.coord_mode
        changed = True
    if args.decimals is not None:
        cfg["decimals"] = args.decimals
        changed = True
    if args.size is not None:
        cfg["width"], cfg["height"] = parse_size(args.size)
        changed = True
    if args.scale is not None:
        cfg["scale"] = args.scale
        changed = True

    # 命令行/Excel 给出的新坐标写回配置文件，便于下次直接双击运行沿用
    if changed and not args.no_save and not args.watch:
        save_config(cfg, args.config)
        print(f"[配置] 已同步写回：{args.config}")
    return cfg


def parse_size(text: str) -> Tuple[int, int]:
    m = re.fullmatch(r"\s*(\d+)\s*[xX×*]\s*(\d+)\s*", text)
    if not m:
        raise ValueError(f"--size 格式应为 宽x高，例如 900x240，实际收到：{text!r}")
    return int(m.group(1)), int(m.group(2))


# ---------------------------------------------------------------------------
# 高清渲染（与 exe 内示意图共用 GeometryDiagram）
# ---------------------------------------------------------------------------
def render(cfg: Dict[str, Any], png_path: Path, summary_path: Optional[Path]) -> Any:
    app = QApplication.instance() or QApplication(sys.argv)

    a, b = cfg["a"], cfg["b"]
    r = calculate_ab(a[0], a[1], a[2], b[0], b[1], b[2], coord_mode=cfg["coord_mode"])

    w, h, scale = cfg["width"], cfg["height"], cfg["scale"]
    d = GeometryDiagram()
    d.resize(w, h)
    d.set_result(r, cfg["decimals"], cfg["coord_mode"])
    d.show()
    app.processEvents()
    # GeometryDiagram 有 minimumHeight=260，resize 后以实际生效尺寸为准，避免底部文字被裁
    w, h = d.width(), d.height()

    # 用 QImage + painter.scale 做矢量超采样，文字与线条按 scale 倍率原生绘制（不糊）
    img = QImage(w * scale, h * scale, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#FFFFFF"))
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(float(scale), float(scale))
    d.render(painter, QPoint(0, 0))
    painter.end()

    png_path.parent.mkdir(parents=True, exist_ok=True)
    if not img.save(str(png_path)):
        raise RuntimeError(f"示意图保存失败：{png_path}")

    # 布局验收：与 verify_layout.py 使用同一套断言
    if d.layout_issues:
        print(f"[警告] 存在 {d.layout_issues} 处标签冲突：{d.layout_details}")
    else:
        print("[验收] 标签零压线、零重叠")
    if abs(d.slope_label_angle - d.slope_line_angle) >= 1e-9:
        print(f"[警告] 斜距标签未与斜线平行：{d.slope_label_angle} vs {d.slope_line_angle}")
    else:
        print(f"[验收] 斜距标签与斜线严格平行（{d.slope_label_angle:+.3f}°）")
    d.close()

    summary = build_summary(r, cfg)
    if summary_path is not None:
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(summary, encoding="utf-8")

    print(f"[输出] 示意图：{png_path}（{w * scale} x {h * scale} 像素）")
    if summary_path is not None:
        print(f"[输出] 计算摘要：{summary_path}")
    print(summary)
    return r


def build_summary(r: Any, cfg: Dict[str, Any]) -> str:
    nd = cfg["decimals"]
    mode = "测绘坐标 X=北(N)/Y=东(E)" if cfg["coord_mode"] == COORD_SURVEY else "CAD 坐标 X=东(E)/Y=北(N)"
    sgn = lambda v: f"{v:+.{nd}f}"
    return "\n".join([
        "SurveyCalcPro — A→B 几何关系示意计算摘要",
        "=" * 46,
        f"坐标系：{mode}",
        f"A 点：X={r.ax:.6f}  Y={r.ay:.6f}  Z={r.az:.6f} m",
        f"B 点：X={r.bx:.6f}  Y={r.by:.6f}  Z={r.bz:.6f} m",
        "-" * 46,
        f"ΔX = {sgn(r.dx)} m    ΔY = {sgn(r.dy)} m    ΔZ高差 = {sgn(r.dz)} m",
        f"平距 D = {r.horizontal:.{nd}f} m",
        f"斜距 S = {r.slope:.{nd}f} m",
        f"方位角 = {r.azimuth_deg:.4f}°（{r.azimuth_dms}）",
        f"坡度 i = {r.grade:.6f}（{r.grade_percent:.4f}%，坡比 {r.grade_ratio}）",
        f"坡角 α = {r.slope_angle_deg:+.6f}°（{r.slope_angle_dms}）",
        "=" * 46,
    ]) + "\n"


# ---------------------------------------------------------------------------
# 可选：同步 exe 默认示例坐标并重新打包
# ---------------------------------------------------------------------------
def update_default_in_main(a: Sequence[float], b: Sequence[float]) -> None:
    """只替换 src/main.py 中 _sample_manual() 的 6 个默认坐标字符串，不动其他代码。"""
    text = MAIN_PY.read_text(encoding="utf-8")
    start = text.find("def _sample_manual(self) -> None:")
    if start < 0:
        raise RuntimeError("未在 src/main.py 中找到 _sample_manual")
    end = text.find("\n    def ", start + 1)
    if end < 0:
        raise RuntimeError("未找到 _sample_manual 方法结束位置")
    block = text[start:end]
    pairs = [
        ("self.a_x", a[0]), ("self.a_y", a[1]), ("self.a_z", a[2]),
        ("self.b_x", b[0]), ("self.b_y", b[1]), ("self.b_z", b[2]),
    ]
    for attr, val in pairs:
        pat = rf'({re.escape(attr)}\.setText\(")[^"]*("\))'
        new_block, n = re.subn(pat, lambda m: f"{m.group(1)}{val:.3f}{m.group(2)}", block, count=1)
        if n != 1:
            raise RuntimeError(f"未找到默认坐标赋值：{attr}")
        block = new_block
    MAIN_PY.write_text(text[:start] + block + text[end:], encoding="utf-8")
    print(f"[同步] 已更新 {MAIN_PY} 中 exe 启动时的默认示例坐标（保留 3 位小数）")


def rebuild_exe() -> None:
    """按 build.bat 完全相同的参数重新打包单文件 exe。"""
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed", "--name", "SurveyCalcPro",
        "--icon", "assets/app_icon.ico",
        "--add-data", "assets;assets",
        "--add-data", "src/style.qss;.",
        "--distpath", ".", "--workpath", "build", "--specpath", ".",
        "src/main.py",
    ]
    print("[打包] 正在重新生成 SurveyCalcPro.exe ...")
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    print(f"[打包] 完成：{ROOT / 'SurveyCalcPro.exe'}")


# ---------------------------------------------------------------------------
# 监听模式：编辑 coordinates.json 保存后自动重渲染
# ---------------------------------------------------------------------------
def watch_loop(args: argparse.Namespace) -> None:
    target = args.config
    if not target.exists():
        load_config(target)
    last_sig: Optional[Tuple[float, int]] = None
    print(f"[监听] 正在监视 {target}；改完坐标按 Ctrl+S 保存即自动重渲染，Ctrl+C 退出。")
    try:
        while True:
            st = target.stat()
            sig = (st.st_mtime_ns, st.st_size)
            if sig != last_sig:
                last_sig = sig
                try:
                    cfg = load_config(target)
                    print(f"\n[变更] A={cfg['a']}  B={cfg['b']}")
                    render(cfg, args.output, None if args.no_summary else SUMMARY_PATH)
                except Exception as exc:
                    print(f"[错误] {exc}（请修正 coordinates.json 后保存重试）")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[监听] 已退出。")


# ---------------------------------------------------------------------------
# 命令行入口
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="改坐标 → 重新渲染 A→B 几何关系示意图（与 SurveyCalcPro.exe 内同源）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--a", help="A 点坐标 X,Y,Z，例如 --a 1000,2000,125.3")
    ap.add_argument("--b", help="B 点坐标 X,Y,Z，例如 --b 1080,2060,133.8")
    ap.add_argument("--excel", help="从 Excel 读取坐标（自动识别表头或按前 6 列）")
    ap.add_argument("--row", type=int, default=1, help="Excel 数据行号，默认 1（不含表头）")
    ap.add_argument("--config", type=Path, default=CONFIG_PATH, help="坐标配置文件路径")
    ap.add_argument("--output", type=Path, default=PNG_PATH, help="示意图 PNG 输出路径")
    ap.add_argument("--coord-mode", choices=[COORD_SURVEY, COORD_CAD], help="坐标系模式")
    ap.add_argument("--decimals", type=int, choices=range(0, 7), help="长度小数位 0~6")
    ap.add_argument("--size", help="逻辑尺寸 宽x高，例如 900x240")
    ap.add_argument("--scale", type=int, help="超采样倍数，例如 2 或 3")
    ap.add_argument("--no-save", action="store_true", help="不把本次坐标写回 coordinates.json")
    ap.add_argument("--no-summary", action="store_true", help="不生成计算摘要 txt")
    ap.add_argument("--watch", action="store_true", help="监听 coordinates.json 变动并自动重渲染")
    ap.add_argument("--update-default", action="store_true", help="同步更新 exe 内默认示例坐标")
    ap.add_argument("--rebuild", action="store_true", help="重新打包 SurveyCalcPro.exe（耗时较长）")
    return ap


def normalize_argv(argv: Sequence[str]) -> list:
    """允许 --a -100,0,0 这种以负号开头的坐标，不必写成 --a=-100,0,0。"""
    out: list = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok in ("--a", "--b") and i + 1 < len(argv) and argv[i + 1].startswith("-"):
            out.append(f"{tok}={argv[i + 1]}")
            i += 2
        else:
            out.append(tok)
            i += 1
    return out


def main() -> None:
    args = build_parser().parse_args(normalize_argv(sys.argv[1:]))
    cfg = load_config(args.config)
    cfg = resolve_inputs(args, cfg)

    if args.update_default:
        update_default_in_main(cfg["a"], cfg["b"])
    if args.rebuild:
        rebuild_exe()
        return

    if args.watch:
        watch_loop(args)
        return

    render(cfg, args.output, None if args.no_summary else SUMMARY_PATH)


if __name__ == "__main__":
    main()
