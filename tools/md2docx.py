# -*- coding: utf-8 -*-
"""把阶段报告 Markdown 转成统一排版的 Word（.docx）。

用法：
    python tools/md2docx.py --src stage4/提交物/阶段报告.md --out stage4/提交物/阶段报告.docx \
        --stage "第四阶段" --weeks "第 14—17 周" --title "数据库数据调用与补货应用"

支持：一级/二级/三级/四级标题、段落（含 **粗体** 与 `代码`）、无序与有序列表、
管道表格、围栏代码块、引用块、独立成行的图片（自动居中 + 图注）。

排版约定（四个阶段统一）：
    正文 宋体 10.5pt / 行距 1.4 / 首行缩进 2 字符
    标题 黑体，H1 16pt、H2 14pt、H3 12pt、H4 11pt
    表格 Table Grid，表头加浅灰底、全表 9.5pt
    代码 等线 9pt、浅灰底
    引用 楷体 10pt、灰色、左缩进
    图片 居中、最宽 15.5cm，图注 9pt 居中灰色
    封面单独一页，页脚居中页码
"""
import argparse
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

SONG = "宋体"
HEI = "黑体"
KAI = "楷体"
MONO = "等线"

BODY_PT = 10.5
MAX_IMG_CM = 15.5


# ---------- 基础排版工具 ----------
def set_run_font(run, name=SONG, size=BODY_PT, bold=None, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color


def shade(el, fill):
    pr = el.get_or_add_tcPr() if el.tag.endswith("}tc") else el.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def add_field(paragraph, instr):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = instr
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr_el)
    run._r.append(fld_end)
    return run


INLINE_RE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def add_inline(paragraph, text, base_font=SONG, base_size=BODY_PT, color=None):
    for piece in INLINE_RE.split(text):
        if not piece:
            continue
        if piece.startswith("**") and piece.endswith("**") and len(piece) > 4:
            run = paragraph.add_run(piece[2:-2])
            set_run_font(run, base_font, base_size, bold=True, color=color)
        elif piece.startswith("`") and piece.endswith("`") and len(piece) > 2:
            run = paragraph.add_run(piece[1:-1])
            set_run_font(run, MONO, base_size - 0.5, color=color)
        elif piece.startswith("[") and "](" in piece and piece.endswith(")"):
            label = piece[1:piece.index("]")]
            run = paragraph.add_run(label)
            set_run_font(run, base_font, base_size, color=color)
        else:
            run = paragraph.add_run(piece)
            set_run_font(run, base_font, base_size, color=color)


# ---------- 文档骨架 ----------
def build_doc(stage, weeks, title, subtitle, meta_lines):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(2.4), Cm(2.2)
    sec.left_margin, sec.right_margin = Cm(2.8), Cm(2.6)

    normal = doc.styles["Normal"]
    normal.font.name = SONG
    normal.font.size = Pt(BODY_PT)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), SONG)
    normal.paragraph_format.line_spacing = 1.4
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(4)

    # 封面
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("数据库系统实验")
    set_run_font(r, HEI, 22, color=RGBColor(0x40, 0x40, 0x40))
    p.paragraph_format.space_after = Pt(6)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{stage}阶段报告")
    set_run_font(r, HEI, 30)
    p.paragraph_format.space_after = Pt(10)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(subtitle or title)
    set_run_font(r, HEI, 14, color=RGBColor(0x40, 0x40, 0x40))
    p.paragraph_format.space_after = Pt(4)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(weeks)
    set_run_font(r, SONG, 12, color=RGBColor(0x59, 0x59, 0x59))

    for _ in range(6):
        doc.add_paragraph()

    for line in meta_lines:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(line)
        set_run_font(r, SONG, 12)
        p.paragraph_format.space_after = Pt(2)

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # 页脚页码
    footer_p = sec.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_field(footer_p, " PAGE ")
    for run in footer_p.runs:
        set_run_font(run, SONG, 9, color=RGBColor(0x59, 0x59, 0x59))

    return doc


def heading(doc, text, level):
    sizes = {1: 16, 2: 14, 3: 12, 4: 11}
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(14 if level == 1 else 10)
    pf.space_after = Pt(6)
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, HEI, sizes.get(level, 11), bold=False)
    return p


def body(doc, text, indent=True):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    if indent:
        pf.first_line_indent = Pt(BODY_PT * 2)
    pf.space_after = Pt(6)
    add_inline(p, text)
    return p


def bullet(doc, text, level=0, ordered=None):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(0.75 + 0.7 * level)
    pf.first_line_indent = Cm(-0.55)
    pf.space_after = Pt(2)
    prefix = ordered if ordered else "·"
    r = p.add_run(prefix + " ")
    set_run_font(r, SONG, BODY_PT)
    add_inline(p, text)
    return p


def code_block(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(0.4)
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(4)
    pf.space_after = Pt(6)
    pf.line_spacing = 1.0
    shade(p._p, "F5F5F5")
    lines = text.split("\n")
    for i, line in enumerate(lines):
        run = p.add_run(line)
        set_run_font(run, MONO, 9)
        if i < len(lines) - 1:
            run.add_break()


def quote(doc, text):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Cm(0.6)
    pf.right_indent = Cm(0.4)
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(4)
    pf.space_after = Pt(6)
    add_inline(p, text, base_font=KAI, base_size=9.5, color=RGBColor(0x40, 0x40, 0x40))


def table(doc, rows):
    if not rows:
        return
    cols = max(len(r) for r in rows)
    t = doc.add_table(rows=len(rows), cols=cols)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = t.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.1
            p.paragraph_format.first_line_indent = Pt(0)
            text = row[j] if j < len(row) else ""
            add_inline(p, text, base_size=9.5)
            if i == 0:
                for run in p.runs:
                    run.font.bold = True
                shade(cell._tc, "EEEEEE")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def image(doc, path, caption):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    try:
        run.add_picture(str(path), width=Cm(MAX_IMG_CM))
    except Exception:
        run.text = f"[图片缺失：{path.name}]"
        set_run_font(run, SONG, 9, color=RGBColor(0xC0, 0x00, 0x00))
        return
    if caption:
        cp = doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cp.paragraph_format.first_line_indent = Pt(0)
        cp.paragraph_format.space_after = Pt(10)
        cr = cp.add_run(caption)
        set_run_font(cr, SONG, 9, color=RGBColor(0x59, 0x59, 0x59))


# ---------- Markdown 解析 ----------
IMG_RE = re.compile(r"^!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+\"[^\"]*\")?\)\s*$")
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")
UL_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
OL_RE = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def convert(src: Path, out: Path, stage, weeks, subtitle, meta_lines, skip_first_h1=True):
    lines = src.read_text(encoding="utf-8").split("\n")
    doc = build_doc(stage, weeks, src.stem, subtitle, meta_lines)

    i = 0
    n = len(lines)
    skipped_h1 = False
    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 代码块
        if stripped.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            code_block(doc, "\n".join(buf))
            continue

        # 分隔线
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            i += 1
            continue

        # 标题
        m = HEAD_RE.match(stripped)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            if level == 1 and skip_first_h1 and not skipped_h1:
                skipped_h1 = True
                i += 1
                continue
            heading(doc, text, min(level, 4))
            i += 1
            continue

        # 图片
        m = IMG_RE.match(stripped)
        if m:
            rel = m.group("src")
            img_path = (src.parent / rel).resolve()
            image(doc, img_path, m.group("alt").strip())
            i += 1
            continue

        # 表格
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|?[\s:\-\|]+\|?$", lines[i + 1].strip()):
            rows = [split_row(stripped)]
            i += 2
            while i < n and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            table(doc, rows)
            continue

        # 引用
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            quote(doc, " ".join(x for x in buf if x))
            continue

        # 列表
        m = UL_RE.match(line)
        if m:
            level = len(m.group(1)) // 2
            bullet(doc, m.group(2).strip(), level)
            i += 1
            continue
        m = OL_RE.match(line)
        if m:
            level = len(m.group(1)) // 2
            bullet(doc, m.group(3).strip(), level, ordered=f"{m.group(2)}.")
            i += 1
            continue

        # 普通段落：合并到空行或其它块
        buf = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            s2 = nxt.strip()
            if (not s2 or s2.startswith("```") or s2.startswith("|") or s2.startswith(">")
                    or HEAD_RE.match(s2) or IMG_RE.match(s2) or UL_RE.match(nxt) or OL_RE.match(nxt)
                    or re.match(r"^(-{3,}|\*{3,}|_{3,})$", s2)):
                break
            buf.append(s2)
            i += 1
        body(doc, " ".join(buf))

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    print(f"saved: {out}  ({out.stat().st_size // 1024} KB)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", required=True, help="第一阶段 / 第二阶段 / 第三阶段 / 第四阶段")
    ap.add_argument("--weeks", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--meta", nargs="*", default=[])
    ap.add_argument("--keep-first-h1", action="store_true")
    args = ap.parse_args()

    meta = args.meta or [
        "小组：2024 级计算机（数据库小组）",
        "组长：胡海博（学号 24325098）　中山大学东校区 C304 班",
        "数据库：SQL Server 2022 Express · retail_store / retail_ml",
    ]
    convert(Path(args.src), Path(args.out), args.stage, args.weeks,
            args.subtitle, meta, skip_first_h1=not args.keep_first_h1)


if __name__ == "__main__":
    main()
