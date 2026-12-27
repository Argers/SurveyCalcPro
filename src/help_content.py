# -*- coding: utf-8 -*-
"""由 使用说明.txt 自动同步生成的内嵌帮助文本，供帮助标签页离线显示"""

import html
import re

HELP_TEXT = '====================================================================\n  SurveyCalcPro 测量坐标反算专业版  v1.0  —— 使用说明\n====================================================================\n\n一、程序能做什么\n  1. 已知 A 点、B 点的 X、Y、Z 坐标，自动计算 A→B 的：\n     - 平距 D（水平距离）\n     - 斜距 S（空间直线距离）\n     - 方位角（十进制度 + 度分秒两种显示）\n     - 坡度 i（小数、百分比、坡比 1:m）\n     - 坡角 α（十进制度 + 度分秒）\n     - 坐标增量 ΔX、ΔY、ΔZ（高差）\n  2. 度分秒 ↔ 十进制度 互相转换\n  3. 坡度 i ↔ 坡角 α 互相转换\n  4. 手动输入计算 + 实时几何关系示意图 + Excel 批量导入计算 + 结果导出 Excel\n  5. 表格支持像 Excel 一样双击编辑、删除、复制粘贴\n  6. 内置完整帮助标签页，按 F1 随时打开；支持章节目录跳转、\n     关键词查找、字号缩放与全文复制\n  快捷键：F5 执行手动计算；F1 打开帮助标签页\n\n二、计算公式（务必先确认坐标系）\n  默认「测绘坐标系」：X = 北坐标(N)，Y = 东坐标(E)，Z = 高程(H)\n     ΔX = Xb - Xa，ΔY = Yb - Ya，ΔZ = Zb - Za（高差，上坡为正）\n     平距 D = √(ΔX² + ΔY²)\n     斜距 S = √(ΔX² + ΔY² + ΔZ²)\n     方位角 = atan2(ΔY, ΔX)，归化到 0°~360°（从正北顺时针量）\n     坡度 i = ΔZ / D；坡度(%) = i × 100\n     坡角 α = arctan(i)\n  若你的数据来自 CAD 图纸（X = 东、Y = 北），\n  请在窗口右上角「坐标系」下拉框切换为「CAD：X=东 / Y=北」。\n\n  右上角「精度」可选 2 / 3 / 4 / 6 位小数，切换后手动页和批量页同步刷新。\n\n三、手动计算（第 1 个标签页）\n  1. 打开程序后默认已填入一组示例数据，右侧直接显示结果。\n  2. 在左侧「A 点（起点）」和「B 点（终点）」分别输入 X/N、Y/E、Z/H。\n  3. 勾选「输入时自动计算」时，每输完一个数字就立刻刷新结果；\n     也可按 F5 或点击「开始计算」手动触发。\n     结果区下方的「A→B 几何关系示意图」会同步刷新：\n     左侧为平面投影（正北朝上、方位角圆弧、ΔX/ΔY 分量、平距 D），\n     右侧为高程剖面（斜距 S、平距 D、高差 ΔZ、坡角 α、坡度 i 与坡比），\n     下坡、陡坡与纯垂直高差均自动适配显示。\n     所有数值标签由动态避让布局器排布，不压几何线、不互相重叠，\n     位置随坐标、坡角与窗口尺寸自动调整；斜距 S 的文字会随坡角旋转，\n     与金色斜距线保持平行。\n  4. 实用按钮：\n     - 交换 A / B：把起点与终点对调（方位角会相差约 180°）\n     - 清空：清空六个输入框\n     - 从剪贴板导入：粘贴一行 6 个数字（AX AY AZ BX BY BZ），\n       或粘贴两行（第 1 行 A 点三点、第 2 行 B 点三点）\n     - 复制结果：把完整文字结果复制到剪贴板\n     - 导出当前结果到 Excel：生成带格式的 .xlsx 成果表\n\n四、度分秒 / 坡度坡角换算（第 3 个标签页）\n  1. 度分秒 → 度：输入度、分、秒，点「转换为度」；\n     也可在下方文本框直接粘贴 123°45′30.5″ 或 123:45:30.5 后点「解析」。\n  2. 度 → 度分秒：输入十进制度，点「转换为度分秒」，自动处理秒进位。\n  3. 坡度 → 坡角：输入坡度 i，点「坡角 α = arctan(i)」；\n     若数值是百分比（如 12 代表 12%），先勾选复选框。\n  4. 坡角 → 坡度：输入坡角（度）或度分秒（二选一，填了度分秒优先），\n     点「坡度 i = tan(α)」，同时给出小数、百分比与坡比。\n\n五、Excel 批量计算（第 2 个标签页）\n  1. 先点「下载输入模板」，得到 坐标输入模板.xlsx，\n     按 A_X(m)、A_Y(m)、A_Z(m)、B_X(m)、B_Y(m)、B_Z(m) 填数据（可加编号列）。\n     表头也兼容 A_X / AY / X1 / 起点X 等常见写法；\n     若没有表头，程序会从第 1 行起按前 6 列顺序读取。\n  2. 点「导入 Excel」，选择 .xlsx 文件（旧版 .xls 请先另存为 .xlsx）。\n     导入后每一行结果自动算好。\n  3. 像 Excel 一样编辑表格：\n     - 双击单元格修改数值（只有 A_X~B_Z 六列可编辑，结果列自动计算）\n     - Ctrl + C 复制选中单元格，Ctrl + V 粘贴（可直接从 Excel 复制多行粘贴进来）\n       也支持在表格上点右键选「粘贴到表格」；自动跳过表头行、去除引号与\n       千分位逗号，复制整块 6 列坐标时自动对齐到 A_X 列写入\n     - Delete 删除选中行；Backspace 清除选中单元格内容\n     - 在表格上点鼠标右键：复制、粘贴、插入行、删除行、清除、重新计算、清空全部\n     - 点「添加空白行」手动新增一行\n  4. 点「导出结果 Excel」，生成 19 列完整成果表：\n     序号、A/B 三点坐标、ΔX/ΔY/ΔZ、平距、斜距、方位角(度/度分秒)、\n     坡度 i(小数/百分比)、坡比、坡角 α(度/度分秒)。\n     成果表自带标题、深蓝表头、斑马纹、冻结表头与筛选。\n\n六、任务栏图标说明\n  程序使用坐标网格与青色 A→B 斜距线主题图标，窗口图标、任务栏图标与\n  SurveyCalcPro.exe 文件图标完全一致（Windows 已绑定独立 AppUserModelID）。\n  图标文件位于 assets\\app_icon.ico（含 16~256 多尺寸），\n  源图为 assets\\app_icon_source.png；更换图标只需替换源图后运行\n  python src\\icon_generator.py 并重新打包。\n\n七、目录结构\n  SurveyCalcPro.exe          主程序（双击运行，无需安装）\n  assets\\                     图标、界面预览图\n  src\\                        源代码（main.py / core.py / diagram.py / help_content.py 等）\n  build.bat                   一键重新打包脚本\n  requirements.txt            Python 依赖清单\n  示例数据_测量坐标.xlsx       可直接导入的示例数据\n  示例成果_计算输出.xlsx       示例导出成果\n  使用说明.txt                本说明\n\n八、常见问题\n  Q：方位角与 CAD 里量出来的差 90° 怎么办？\n  A：在右上角切换坐标系（测绘 X=北/Y=东 与 CAD X=东/Y=北 互换）。\n\n  Q：坡度是 8.5% 还是 0.085？\n  A：两者是同一个值，程序中「坡度 i」列为小数 0.085，「坡度 i(%)」列为 8.5%。\n     换算页可通过复选框指定输入的是小数还是百分比。\n\n  Q：Excel 导入提示失败？\n  A：请确认文件为 .xlsx/.xlsm 格式；若为老版 .xls，用 Excel 另存为 .xlsx 再导入。\n\n  Q：输入框或文本框右键菜单显示英文？\n  A：程序已内置 Qt 简体中文语言包，撤销/重做/剪切/复制/粘贴/全选等\n     标准菜单均显示中文；若仍为英文，请确认运行的是最新版 SurveyCalcPro.exe。\n\n  Q：从 Excel 复制后粘贴没反应？\n  A：请先在 Excel 中选中数字单元格按 Ctrl+C（不要复制图片或单个公式），\n     再回到本程序表格右键选「粘贴到表格」或按 Ctrl+V；状态栏会提示粘贴行数。\n     若复制内容带表头、引号或千分位逗号，程序会自动识别并清理。\n\n  Q：两点的 X、Y 完全相同（纯垂直高差）？\n  A：平距为 0，坡度趋于无穷，坡角按 ±90° 处理，方位角记为 0°。\n'


def build_help_html():
    """把纯文本说明渲染为商务风 HTML，返回 (html, [(anchor, title), ...])"""
    lines = HELP_TEXT.splitlines()
    out = []
    toc = []
    sec_no = 0
    in_code = False
    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            if in_code:
                out.append("</div>")
                in_code = False
            continue
        esc = html.escape(line)
        if set(line.strip()) == {"="}:
            continue
        m = re.match(r"^([一二三四五六七八九十]+)、\s*(.+)$", line.strip())
        if m:
            if in_code:
                out.append("</div>")
                in_code = False
            sec_no += 1
            anchor = "sec%d" % sec_no
            toc.append((anchor, "%s、%s" % (m.group(1), m.group(2))))
            out.append('<h2 id="%s">%s</h2>' % (anchor, esc))
            continue
        if line.startswith("  SurveyCalcPro 测量坐标反算专业版"):
            out.append('<div class="doc-title">%s</div>' % esc)
            continue
        if line.startswith("  ") and not line.lstrip().startswith(("Q：", "A：")):
            if not in_code:
                out.append('<div class="code">')
                in_code = True
            out.append(esc)
            continue
        if in_code:
            out.append("</div>")
            in_code = False
        if line.lstrip().startswith("Q："):
            out.append('<p class="qa-q">%s</p>' % esc)
        elif line.lstrip().startswith("A："):
            out.append('<p class="qa-a">%s</p>' % esc)
        else:
            out.append('<p class="body">%s</p>' % esc)
    if in_code:
        out.append("</div>")
    css = """
body { font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; color: #1B2A3A;
       font-size: 10.5pt; line-height: 1.65; margin: 0 14px 24px 14px; }
.doc-title { font-size: 15pt; font-weight: bold; color: #12365B;
             margin: 14px 0 10px 0; padding-bottom: 8px; border-bottom: 2px solid #C99A3E; }
h2 { font-size: 12pt; color: #123C66; background: #EAF2F9; border-left: 4px solid #C99A3E;
     padding: 6px 10px; margin: 18px 0 8px 0; border-radius: 3px; }
p.body { margin: 3px 0; }
.code { background: #F4F8FC; border: 1px solid #DCE6F0; border-radius: 4px;
        padding: 8px 12px; margin: 6px 0 10px 0;
        font-family: "Consolas", "Microsoft YaHei UI", monospace;
        font-size: 9.8pt; color: #1A3A5C; white-space: pre-wrap; }
.qa-q { color: #9A6A1E; font-weight: bold; margin: 10px 0 2px 0; }
.qa-a { color: #1B2A3A; margin: 0 0 6px 18px; }
"""
    doc = "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><style>" + css + "</style></head><body>" + "\n".join(out) + "</body></html>"
    return doc, toc
