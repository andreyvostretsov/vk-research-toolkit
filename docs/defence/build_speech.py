"""Собрать текст доклада в DOCX (для чтения с трибуны) — источник PDF."""

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from docs.defence.speech_text import BLOCKS, SUBTITLE, TITLE, WPM, spoken_words

OUT = "docs/defence/krasnoyarsk-rent-speech.docx"


def add_page_number(paragraph) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(end)


def main() -> None:
    document = Document()
    section = document.sections[0]
    section.page_height = Cm(29.7)
    section.page_width = Cm(21.0)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.2)

    style = document.styles["Normal"]
    style.font.name = "Georgia"
    style.font.size = Pt(13.5)
    style.paragraph_format.line_spacing = 1.55
    style.paragraph_format.space_after = Pt(8)

    footer = document.sections[0].footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number(footer)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run(TITLE)
    run.bold = True
    run.font.size = Pt(17)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(SUBTITLE)
    run.italic = True
    run.font.size = Pt(12)
    run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    words = 0
    for block in BLOCKS:
        kind = block[0]
        if kind == "h":
            heading = document.add_paragraph()
            heading.paragraph_format.space_before = Pt(16)
            heading.paragraph_format.space_after = Pt(4)
            heading.paragraph_format.keep_with_next = True
            when = heading.add_run(f"{block[1]}  ")
            when.bold = True
            when.font.size = Pt(12)
            when.font.color.rgb = RGBColor(0x99, 0x33, 0x00)
            name = heading.add_run(block[2])
            name.bold = True
            name.font.size = Pt(15)
            ref = heading.add_run("  ·  показать " + block[3])
            ref.font.size = Pt(10.5)
            ref.font.color.rgb = RGBColor(0x33, 0x55, 0x77)
        elif kind == "show":
            cue = document.add_paragraph()
            cue.paragraph_format.left_indent = Cm(0.6)
            cue.paragraph_format.space_after = Pt(10)
            cue.paragraph_format.keep_together = True
            run = cue.add_run("▸ " + block[1])
            run.italic = True
            run.font.size = Pt(11)
            run.font.color.rgb = RGBColor(0x22, 0x55, 0x88)
        else:
            paragraph = document.add_paragraph(block[1])
            paragraph.paragraph_format.first_line_indent = Cm(0.9)
            paragraph.paragraph_format.keep_together = True
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            words += spoken_words(block[1])

    document.save(OUT)
    shows = sum(1 for block in BLOCKS if block[0] == "show")
    print(f"saved {OUT}; слов в речи: {words}; показов: {shows}; минут при {WPM} сл/мин: {words / WPM:.1f}")


if __name__ == "__main__":
    main()
