# -*- coding: utf-8 -*-
"""从 使用说明.txt 同步生成内嵌帮助模块 src/help_content.py"""
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "使用说明.txt")
DST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "help_content.py")

txt = open(SRC, "r", encoding="utf-8").read()

TEMPLATE = '''# -*- coding: utf-8 -*-
"""由 使用说明.txt 自动同步生成的内嵌帮助文本，供帮助标签页离线显示"""

import html
import re

HELP_TEXT = __HELP_TEXT__
'''

HTML_FUNC = '''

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
        m = re.match(r"^([一二三四五六七八九十]+)、\\s*(.+)$", line.strip())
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
    doc = "<!DOCTYPE html><html><head><meta charset=\\"utf-8\\"><style>" + css + "</style></head><body>" + "\\n".join(out) + "</body></html>"
    return doc, toc
'''

content = TEMPLATE.replace("__HELP_TEXT__", repr(txt)) + HTML_FUNC
open(DST, "w", encoding="utf-8").write(content)
print("已生成", DST, "字符数", len(content))
