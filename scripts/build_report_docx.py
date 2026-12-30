"""Convert reports/report.md into a formatted Word document."""

from __future__ import annotations

import html
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reports" / "report.md"
OUTPUT = ROOT / "reports" / "大模型时代网络安全岗位研究_分析报告.docx"

BODY_FONT_CN = "宋体"
HEAD_FONT_CN = "黑体"
BODY_FONT_LATIN = "Times New Roman"
CODE_FONT = "Consolas"
ACCENT = RGBColor(0x1F, 0x38, 0x64)
GRAY = RGBColor(0x59, 0x59, 0x59)
LIGHT_GRAY = RGBColor(0x6B, 0x6B, 0x6B)

SPECIAL = re.compile(r"(\*\*|\*|`|\[|<https?://)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def set_run_font(run, *, size: Pt | None = None, bold: bool | None = None,
                 italic: bool | None = None, color: RGBColor | None = None,
                 latin: str = BODY_FONT_LATIN, east_asia: str = BODY_FONT_CN,
                 code: bool = False) -> None:
    if size is not None:
        run.font.size = size
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    run.font.name = CODE_FONT if code else latin
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), CODE_FONT if code else latin)
    rfonts.set(qn("w:hAnsi"), CODE_FONT if code else latin)
    rfonts.set(qn("w:eastAsia"), east_asia)


def add_code_shading(run, fill: str = "F2F2F2") -> None:
    rpr = run._element.get_or_add_rPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    rpr.append(shd)


def add_plain_run(paragraph, text: str, *, base_bold: bool = False,
                  base_italic: bool = False, size: Pt | None = None,
                  color: RGBColor | None = None, code: bool = False) -> None:
    if not text:
        return
    run = paragraph.add_run(text)
    set_run_font(
        run,
        size=size,
        bold=base_bold,
        italic=base_italic,
        color=color,
        code=code,
        east_asia=BODY_FONT_CN,
    )
    if code:
        add_code_shading(run)


def add_plain_text(paragraph, text: str, *, base_bold: bool = False,
                   base_italic: bool = False, size: Pt | None = None,
                   color: RGBColor | None = None, code: bool = False) -> None:
    if not text:
        return
    parts = text.split("\n")
    for i, part in enumerate(parts):
        if part:
            add_plain_run(
                paragraph,
                part,
                base_bold=base_bold,
                base_italic=base_italic,
                size=size,
                color=color,
                code=code,
            )
        if i < len(parts) - 1:
            run = paragraph.add_run()
            run.add_break()


def strip_markdown_markup(text: str) -> str:
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = text.replace("**", "")
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\1", text)
    return html.unescape(text.strip())


def resolve_link_target(url: str) -> str:
    url = html.unescape(url.strip())
    if url.startswith(("http://", "https://", "mailto:")):
        return url
    if url.startswith("#"):
        return url
    path_part = url.split("#", 1)[0]
    target = (SOURCE.parent / path_part).resolve()
    if target.exists():
        return target.as_uri()
    return url


def add_hyperlink(paragraph, label: str, url: str, *, size: Pt | None = None,
                  code: bool = False) -> None:
    target = resolve_link_target(url)
    rel_id = paragraph.part.relate_to(target, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rel_id)

    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    rstyle = OxmlElement("w:rStyle")
    rstyle.set(qn("w:val"), "Hyperlink")
    rpr.append(rstyle)

    rfonts = OxmlElement("w:rFonts")
    rfonts.set(qn("w:ascii"), BODY_FONT_LATIN)
    rfonts.set(qn("w:hAnsi"), BODY_FONT_LATIN)
    rfonts.set(qn("w:eastAsia"), BODY_FONT_CN)
    rpr.append(rfonts)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    rpr.append(color)

    if size is not None:
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), str(int(size.pt * 2)))
        rpr.append(sz)
        szcs = OxmlElement("w:szCs")
        szcs.set(qn("w:val"), str(int(size.pt * 2)))
        rpr.append(szcs)

    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(underline)

    run.append(rpr)
    text = strip_markdown_markup(label)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    run.append(t)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_markdown_runs(paragraph, text: str, *, base_bold: bool = False,
                      base_italic: bool = False, size: Pt | None = None,
                      color: RGBColor | None = None) -> None:
    pos = 0
    while pos < len(text):
        match = SPECIAL.search(text, pos)
        if not match:
            add_plain_text(
                paragraph,
                text[pos:],
                base_bold=base_bold,
                base_italic=base_italic,
                size=size,
                color=color,
            )
            break

        if match.start() > pos:
            add_plain_text(
                paragraph,
                text[pos : match.start()],
                base_bold=base_bold,
                base_italic=base_italic,
                size=size,
                color=color,
            )

        marker = match.group(1)
        if marker == "**":
            end = text.find("**", match.end())
            if end == -1:
                add_plain_text(paragraph, "**", base_bold=base_bold, base_italic=base_italic, size=size, color=color)
                pos = match.end()
                continue
            add_markdown_runs(
                paragraph,
                text[match.end() : end],
                base_bold=True,
                base_italic=base_italic,
                size=size,
                color=color,
            )
            pos = end + 2
            continue

        if marker == "*":
            end = text.find("*", match.end())
            if end == -1 or (end + 1 < len(text) and text[end + 1] == "*"):
                add_plain_text(paragraph, "*", base_bold=base_bold, base_italic=base_italic, size=size, color=color)
                pos = match.end()
                continue
            add_markdown_runs(
                paragraph,
                text[match.end() : end],
                base_bold=base_bold,
                base_italic=True,
                size=size,
                color=color,
            )
            pos = end + 1
            continue

        if marker == "`":
            end = text.find("`", match.end())
            if end == -1:
                add_plain_text(paragraph, "`", base_bold=base_bold, base_italic=base_italic, size=size, color=color)
                pos = match.end()
                continue
            add_plain_run(
                paragraph,
                text[match.end() : end],
                base_bold=base_bold,
                base_italic=base_italic,
                size=size,
                color=color,
                code=True,
            )
            pos = end + 1
            continue

        if marker == "[":
            link = LINK_RE.match(text, match.start())
            if not link:
                add_plain_text(paragraph, "[", base_bold=base_bold, base_italic=base_italic, size=size, color=color)
                pos = match.end()
                continue
            label, url = link.group(1), link.group(2)
            add_hyperlink(
                paragraph,
                label,
                url,
                size=size,
                code=label.startswith("`") and label.endswith("`"),
            )
            pos = link.end()
            continue

        # <https://...>
        end = text.find(">", match.end())
        if end == -1:
            add_plain_text(paragraph, "<", base_bold=base_bold, base_italic=base_italic, size=size, color=color)
            pos = match.start() + 1
            continue
        url = text[match.start() + 1 : end]
        add_hyperlink(paragraph, url, url, size=size)
        pos = end + 1


def add_paragraph(doc, text: str, style: str = "BodyCN", *, size: Pt | None = None,
                  base_bold: bool = False, base_italic: bool = False,
                  color: RGBColor | None = None, align=None) -> None:
    paragraph = doc.add_paragraph(style=style)
    if align is not None:
        paragraph.alignment = align
    add_markdown_runs(
        paragraph,
        text,
        base_bold=base_bold,
        base_italic=base_italic,
        size=size,
        color=color,
    )


def add_bottom_border(paragraph, *, color: str = "B4C6E7", size: str = "6",
                      space: str = "4") -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        ppr.append(pbdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), space)
    bottom.set(qn("w:color"), color)
    pbdr.append(bottom)


def add_left_border_and_shading(paragraph, *, color: str = "5B8DB8",
                                 fill: str = "F4F7FB") -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "12")
    left.set(qn("w:space"), "8")
    left.set(qn("w:color"), color)
    pbdr.append(left)
    ppr.append(pbdr)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    ppr.append(shd)


def add_hr(doc) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    add_bottom_border(p, color="D0D7E2", size="4", space="1")


def add_image(doc, alt: str, path: Path) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    run = p.add_run()
    shape = run.add_picture(str(path), width=Cm(14.0))
    try:
        shape._inline.docPr.set("descr", alt)
    except Exception:
        pass


def add_caption(doc, text: str) -> None:
    s = text.strip()
    if len(s) > 2 and s.startswith("*") and s.endswith("*") and not s.startswith("**"):
        s = s[1:-1].strip()
    is_figure = s.startswith("图")
    p = doc.add_paragraph(style="CaptionCN")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if is_figure else WD_ALIGN_PARAGRAPH.LEFT
    add_markdown_runs(p, s, base_italic=True, size=Pt(9), color=GRAY)


def set_cell_shading(cell, fill: str) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    shd = tcpr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcpr.append(shd)
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)


def set_table_header(row) -> None:
    trpr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    trpr.append(header)


def set_table_row_cant_split(row) -> None:
    trpr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    el.set(qn("w:val"), "true")
    trpr.append(el)


def set_table_borders(table, color: str = "B4C6E7") -> None:
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblpr.append(borders)


def split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in cells)


def column_alignments(cells: list[str]) -> list[WD_ALIGN_PARAGRAPH]:
    result = []
    for c in cells:
        s = c.strip()
        if s.startswith(":") and s.endswith(":"):
            result.append(WD_ALIGN_PARAGRAPH.CENTER)
        elif s.endswith(":"):
            result.append(WD_ALIGN_PARAGRAPH.RIGHT)
        else:
            result.append(WD_ALIGN_PARAGRAPH.LEFT)
    return result


def add_table(doc, lines: list[str]) -> None:
    rows = [split_table_row(line) for line in lines]
    if len(rows) < 2:
        return
    header = rows[0]
    aligns = column_alignments(rows[1]) if is_separator(rows[1]) else [WD_ALIGN_PARAGRAPH.LEFT] * len(header)
    data = rows[2:] if is_separator(rows[1]) else rows[1:]
    ncols = len(header)
    size = Pt(7.5) if ncols >= 8 else (Pt(8.0) if ncols == 7 else Pt(8.5))

    table = doc.add_table(rows=0, cols=ncols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    set_table_borders(table)

    for r_idx, row_values in enumerate([header] + data):
        row = table.add_row()
        set_table_row_cant_split(row)
        values = list(row_values)
        if len(values) < ncols:
            values.extend([""] * (ncols - len(values)))
        if len(values) > ncols:
            values = values[:ncols]
        for c_idx, value in enumerate(values):
            cell = row.cells[c_idx]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.first_line_indent = Cm(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if r_idx == 0 else aligns[c_idx]
            add_markdown_runs(
                p,
                value,
                base_bold=(r_idx == 0),
                size=size,
            )
        if r_idx == 0:
            set_table_header(row)
            for cell in row.cells:
                set_cell_shading(cell, "DCE6F1")
        elif r_idx % 2 == 0:
            for cell in row.cells:
                set_cell_shading(cell, "F6F8FB")

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(2)


def join_lines(lines: list[str]) -> str:
    out = ""
    for idx, line in enumerate(lines):
        hard_break = line.endswith("  ") or line.endswith("\\")
        core = line.rstrip()
        if core.endswith("\\"):
            core = core[:-1]
        out += core
        if idx < len(lines) - 1:
            nxt = lines[idx + 1].strip()
            if hard_break:
                out += "\n"
            else:
                prev_char = out[-1] if out else ""
                next_char = nxt[0] if nxt else ""
                if prev_char.isascii() and next_char.isascii() and (
                    prev_char.isalnum() or prev_char in ",.;:!?)]}*"
                ) and (next_char.isalnum() or next_char in "([{"):
                    out += " "
                elif (
                    ("\u3400" <= prev_char <= "\u9fff") and next_char.isascii() and next_char.isalnum()
                ) or (
                    ("\u3400" <= next_char <= "\u9fff") and prev_char.isascii() and prev_char.isalnum()
                ):
                    out += " "
    return out


def add_header_footer(doc) -> None:
    section = doc.sections[0]
    header = section.header
    hp = header.paragraphs[0]
    hp.text = ""
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = hp.add_run("大模型时代网络安全岗位研究")
    set_run_font(run, size=Pt(8.5), color=GRAY, east_asia=HEAD_FONT_CN)
    add_bottom_border(hp, color="D0D7E2", size="4", space="2")

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.text = ""
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = fp.add_run("第 ")
    set_run_font(run, size=Pt(8.5), color=GRAY)
    fld_run = fp.add_run()
    set_run_font(fld_run, size=Pt(8.5), color=GRAY)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    fld_run._r.append(fld_begin)
    fld_run._r.append(instr)
    fld_run._r.append(fld_end)
    run2 = fp.add_run(" 页")
    set_run_font(run2, size=Pt(8.5), color=GRAY)


def configure_document(doc) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.1)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.header_distance = Cm(0.8)
    section.footer_distance = Cm(0.8)

    styles = doc.styles

    normal = styles["Normal"]
    normal.font.name = BODY_FONT_LATIN
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
    normal._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), BODY_FONT_CN)

    title = styles["Title"]
    title.font.name = BODY_FONT_LATIN
    title.font.size = Pt(20)
    title.font.bold = True
    title.font.color.rgb = ACCENT
    title._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), HEAD_FONT_CN)
    title.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(10)
    title.paragraph_format.space_after = Pt(8)

    for name, size, before, after in [
        ("Heading 1", 15, 14, 6),
        ("Heading 2", 12, 10, 4),
    ]:
        style = styles[name]
        style.font.name = BODY_FONT_LATIN
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = ACCENT
        style._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), HEAD_FONT_CN)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True

    if "BodyCN" not in styles:
        body = styles.add_style("BodyCN", WD_STYLE_TYPE.PARAGRAPH)
        body.base_style = styles["Normal"]
    body = styles["BodyCN"]
    body.font.name = BODY_FONT_LATIN
    body.font.size = Pt(10.5)
    body._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), BODY_FONT_CN)
    body.paragraph_format.first_line_indent = Cm(0.74)
    body.paragraph_format.line_spacing = 1.35
    body.paragraph_format.space_before = Pt(0)
    body.paragraph_format.space_after = Pt(4)

    for name in ("MetaCN", "QuoteCN", "CaptionCN", "LabelCN", "CodeCN"):
        if name not in styles:
            styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    meta = styles["MetaCN"]
    meta.base_style = styles["Normal"]
    meta.font.size = Pt(9.5)
    meta.font.color.rgb = GRAY
    meta.paragraph_format.space_before = Pt(0)
    meta.paragraph_format.space_after = Pt(2)

    label = styles["LabelCN"]
    label.base_style = styles["Normal"]
    label.font.name = BODY_FONT_LATIN
    label.font.size = Pt(10.5)
    label.font.bold = True
    label._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), BODY_FONT_CN)
    label.paragraph_format.first_line_indent = Cm(0)
    label.paragraph_format.space_before = Pt(6)
    label.paragraph_format.space_after = Pt(2)
    label.paragraph_format.keep_with_next = True

    quote = styles["QuoteCN"]
    quote.base_style = styles["Normal"]
    quote.font.size = Pt(9.5)
    quote.font.color.rgb = GRAY
    quote.paragraph_format.left_indent = Cm(0.5)
    quote.paragraph_format.right_indent = Cm(0.3)
    quote.paragraph_format.space_before = Pt(4)
    quote.paragraph_format.space_after = Pt(6)

    caption = styles["CaptionCN"]
    caption.base_style = styles["Normal"]
    caption.font.size = Pt(9)
    caption.font.color.rgb = GRAY
    caption.paragraph_format.space_before = Pt(0)
    caption.paragraph_format.space_after = Pt(6)

    code = styles["CodeCN"]
    code.base_style = styles["Normal"]
    code.font.name = CODE_FONT
    code.font.size = Pt(8.5)
    code._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), BODY_FONT_CN)
    code.paragraph_format.left_indent = Cm(0.25)
    code.paragraph_format.right_indent = Cm(0.2)
    code.paragraph_format.first_line_indent = Cm(0)
    code.paragraph_format.space_before = Pt(3)
    code.paragraph_format.space_after = Pt(6)

    # No need for a second section; keep A4 portrait throughout.
    doc.sections[0].different_first_page_header_footer = False


def parse_blocks(lines: list[str]):
    blocks: list[tuple] = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if re.match(r"^#{1,6}\s+", line):
            m = re.match(r"^(#{1,6})\s+(.*)$", line)
            blocks.append(("heading", len(m.group(1)), m.group(2).strip()))
            i += 1
            continue
        if line.strip() == "---":
            blocks.append(("hr",))
            i += 1
            continue
        stripped = line.strip()
        if stripped.startswith("```"):
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i].rstrip("\n"))
                i += 1
            i += 1  # closing fence
            blocks.append(("code", "\n".join(code_lines)))
            continue
        image_match = re.match(r"^!\[(.*?)\]\((.*?)\)$", stripped)
        if image_match:
            blocks.append(("image", image_match.group(1), image_match.group(2)))
            i += 1
            continue
        if stripped.startswith(">"):
            qlines = []
            while i < n and lines[i].strip().startswith(">"):
                q = lines[i].strip()[1:]
                if q.startswith(" "):
                    q = q[1:]
                qlines.append(q.rstrip())
                i += 1
            blocks.append(("blockquote", join_lines(qlines)))
            continue
        if stripped.startswith("|"):
            table_lines = []
            while i < n and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            blocks.append(("table", table_lines))
            continue
        bullet = re.match(r"^\s*[-*]\s+(.*)$", line)
        if bullet:
            item_lines = [bullet.group(1)]
            i += 1
            while i < n:
                nxt = lines[i]
                if not nxt.strip():
                    break
                if re.match(r"^\s*[-*]\s+", nxt) or re.match(r"^\s*\d+\.\s+", nxt):
                    break
                if not (nxt.startswith(" ") or nxt.startswith("\t")):
                    break
                item_lines.append(nxt.strip())
                i += 1
            blocks.append(("bullet", join_lines(item_lines)))
            continue
        numbered = re.match(r"^\s*(\d+)\.\s+(.*)$", line)
        if numbered:
            item_lines = [numbered.group(2)]
            number = numbered.group(1)
            i += 1
            while i < n:
                nxt = lines[i]
                if not nxt.strip():
                    break
                if re.match(r"^\s*[-*]\s+", nxt) or re.match(r"^\s*\d+\.\s+", nxt):
                    break
                if not (nxt.startswith(" ") or nxt.startswith("\t")):
                    break
                item_lines.append(nxt.strip())
                i += 1
            blocks.append(("number", number, join_lines(item_lines)))
            continue

        plines = []
        while i < n:
            cur = lines[i]
            if not cur.strip():
                break
            if re.match(r"^#{1,6}\s+", cur):
                break
            if cur.strip() == "---":
                break
            if cur.strip().startswith("|"):
                break
            if cur.strip().startswith(">"):
                break
            if re.match(r"^!\[.*\]\(.*\)$", cur.strip()):
                break
            if re.match(r"^\s*[-*]\s+", cur) or re.match(r"^\s*\d+\.\s+", cur):
                break
            plines.append(cur)
            i += 1
        blocks.append(("paragraph", join_lines(plines)))
    return blocks


def convert() -> None:
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    blocks = parse_blocks(lines)
    doc = Document()
    configure_document(doc)
    add_header_footer(doc)

    doc.core_properties.title = "大模型时代网络安全岗位研究：203 条 JD、本地 Qwen 抽取评测与 SOC 学习路径"
    doc.core_properties.subject = "《开源人工智能》课程作业"
    doc.core_properties.author = "CyberJobs LLM Lab"
    doc.core_properties.keywords = "网络安全；招聘 JD；Qwen；本地推理；SOC；学习路径"
    doc.core_properties.comments = "Converted from reports/report.md"

    first_heading_done = False
    for block in blocks:
        kind = block[0]
        if kind == "heading":
            level = block[1]
            text = block[2]
            if level == 1 and not first_heading_done:
                p = doc.add_paragraph(style="Title")
                add_markdown_runs(p, text, size=Pt(20), color=ACCENT, base_bold=True)
                first_heading_done = True
            else:
                if (level == 2 and text.startswith("1. 引言")) or (level == 3 and text.startswith("4.5 ")):
                    doc.add_page_break()
                style = "Heading 1" if level == 2 else "Heading 2"
                p = doc.add_paragraph(style=style)
                add_markdown_runs(p, text)
        elif kind == "paragraph":
            text = block[1]
            meta_prefixes = ("**课程**", "**作者**", "**数据快照**", "**仓库**", "**关键词**")
            if first_heading_done and text.startswith(meta_prefixes):
                p = doc.add_paragraph(style="MetaCN")
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_markdown_runs(p, text, size=Pt(9.5), color=GRAY)
            elif re.fullmatch(r"\*\*[^*]+\*\*", text.strip()):
                p = doc.add_paragraph(style="LabelCN")
                add_markdown_runs(p, text, size=Pt(10.5))
            elif text.strip().startswith("*") and text.strip().endswith("*") and not text.strip().startswith("**"):
                add_caption(doc, text)
            else:
                add_paragraph(doc, text)
        elif kind == "blockquote":
            p = doc.add_paragraph(style="QuoteCN")
            add_left_border_and_shading(p)
            add_markdown_runs(p, block[1], size=Pt(9.5), color=GRAY)
        elif kind == "hr":
            add_hr(doc)
        elif kind == "bullet":
            p = doc.add_paragraph(style="Normal")
            p.paragraph_format.left_indent = Cm(0.85)
            p.paragraph_format.first_line_indent = Cm(-0.43)
            p.paragraph_format.line_spacing = 1.35
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            add_plain_run(p, "•  ", size=Pt(10.5))
            add_markdown_runs(p, block[1])
        elif kind == "number":
            p = doc.add_paragraph(style="Normal")
            p.paragraph_format.left_indent = Cm(0.9)
            p.paragraph_format.first_line_indent = Cm(-0.45)
            p.paragraph_format.line_spacing = 1.35
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            add_plain_run(p, f"{block[1]}.  ", size=Pt(10.5))
            add_markdown_runs(p, block[2])
        elif kind == "image":
            alt, rel = block[1], block[2]
            image_path = (SOURCE.parent / rel).resolve()
            if not image_path.exists():
                raise FileNotFoundError(image_path)
            add_image(doc, alt, image_path)
        elif kind == "table":
            add_table(doc, block[1])
        elif kind == "code":
            p = doc.add_paragraph(style="CodeCN")
            add_left_border_and_shading(p, color="C9D5E3", fill="F4F7FB")
            add_plain_text(p, block[1], size=Pt(8.5), color=GRAY, code=True)
        else:
            raise RuntimeError(f"Unknown block: {kind}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    convert()
