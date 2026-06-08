from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import io
import shutil
import re

from docx import Document
from docx.oxml.ns import qn
import fitz  # PyMuPDF
from openpyxl import load_workbook

from .models import TextBlock
from .utils import normalize_ws, extract_numbers



_W_T = qn("w:t")
_W_DEL_TEXT = qn("w:delText")
_W_DEL = qn("w:del")
_W_TAB = qn("w:tab")
_W_BR = qn("w:br")
_W_CR = qn("w:cr")


def _visible_text_from_oxml(element, inside_deleted: bool = False) -> str:
    """Return the current text shown in the Word document body.

    The extractor reads the document body directly from OOXML instead of relying
    only on ``python-docx`` run text. In some DOCX files, a visible character can
    live inside a revision/insert node, while old deleted characters live inside
    delete nodes. For QA we only want the text that belongs to the current
    readable document content: read normal/inserted text nodes and ignore deleted
    text nodes so the checker does not see fragments such as ``erkembangan`` or
    combined strings such as ``pPerkembangan``.
    """
    tag = getattr(element, "tag", "")
    if inside_deleted or tag in {_W_DEL, _W_DEL_TEXT}:
        return ""
    if tag == _W_T:
        return element.text or ""
    if tag == _W_TAB:
        return "\t"
    if tag in {_W_BR, _W_CR}:
        return "\n"
    return "".join(_visible_text_from_oxml(child, False) for child in element)


def _paragraph_visible_text(paragraph) -> str:
    return _visible_text_from_oxml(paragraph._p)


def _cell_visible_text(cell) -> str:
    parts = []
    for paragraph in cell.paragraphs:
        text = _paragraph_visible_text(paragraph).strip()
        if text:
            parts.append(text)
    return "\n".join(parts)

def _is_docx_noise_paragraph(paragraph) -> bool:
    """Return True for tiny DOCX artefacts that are not visible editorial text.

    Some Word templates contain anchor/initial fragments such as ``a`` ``r`` ``z``
    in no-proof runs. ``python-docx`` exposes them as normal paragraph text even
    though users do not treat them as document content. Skipping only very short,
    no-proof-only alphabetic fragments avoids false QA findings without hiding
    real narrative paragraphs.
    """
    text = (_paragraph_visible_text(paragraph) or "").strip()
    compact = re.sub(r"\s+", "", text)
    if not compact or not compact.isalpha() or len(compact) > 3:
        return False

    runs_with_text = [run for run in paragraph.runs if (run.text or "").strip()]
    if not runs_with_text:
        return False
    return all(bool(run._r.xpath(".//w:noProof")) for run in runs_with_text)


def extract_docx(path: str | Path, language: str) -> List[TextBlock]:
    path = Path(path)
    doc = Document(str(path))
    blocks: List[TextBlock] = []

    # Keep internal spacing exactly as written so Custom / Generic can detect
    # double spaces. We only strip leading/trailing whitespace to ignore empty
    # paragraphs and accidental paragraph indentation.
    idx = 0
    for p in doc.paragraphs:
        if _is_docx_noise_paragraph(p):
            continue
        text = (_paragraph_visible_text(p) or "").strip()
        if not text:
            continue
        idx += 1
        blocks.append(
            TextBlock(
                file_name=path.name,
                file_type="docx",
                language=language,
                location=f"Paragraf {idx}",
                paragraph=idx,
                text=text,
            )
        )

    # Tables inside Word, if any.
    for ti, table in enumerate(doc.tables, start=1):
        for ri, row in enumerate(table.rows, start=1):
            cells = [(_cell_visible_text(cell) or "").strip() for cell in row.cells]
            text = " | ".join([c for c in cells if c])
            if text:
                blocks.append(
                    TextBlock(
                        file_name=path.name,
                        file_type="docx",
                        language=language,
                        location=f"Tabel Word {ti}, Baris {ri}",
                        paragraph=None,
                        text=text,
                    )
                )
    return blocks


def _text_blocks_from_pdf_page(path: Path, page_num: int, text: str, language: str, prefix: str = "") -> List[TextBlock]:
    blocks: List[TextBlock] = []
    # Keep lines because report location in publication tends to be page/paragraph.
    paras = [normalize_ws(x) for x in (text or "").split("\n") if normalize_ws(x)]
    paragraph_idx = 0
    # Merge short lines into simple paragraphs where possible.
    buf: List[str] = []
    label_prefix = f"{prefix} " if prefix else ""
    for line in paras:
        if len(line) < 35 and not any(ch.isdigit() for ch in line):
            if buf:
                paragraph_idx += 1
                blocks.append(TextBlock(path.name, "pdf", language, f"Halaman {page_num}, {label_prefix}Blok {paragraph_idx}", " ".join(buf), page=page_num, paragraph=paragraph_idx))
                buf = []
            paragraph_idx += 1
            blocks.append(TextBlock(path.name, "pdf", language, f"Halaman {page_num}, {label_prefix}Judul/Label {paragraph_idx}", line, page=page_num, paragraph=paragraph_idx))
        else:
            buf.append(line)
            if line.endswith((".", ":")) or len(" ".join(buf)) > 450:
                paragraph_idx += 1
                blocks.append(TextBlock(path.name, "pdf", language, f"Halaman {page_num}, {label_prefix}Blok {paragraph_idx}", " ".join(buf), page=page_num, paragraph=paragraph_idx))
                buf = []
    if buf:
        paragraph_idx += 1
        blocks.append(TextBlock(path.name, "pdf", language, f"Halaman {page_num}, {label_prefix}Blok {paragraph_idx}", " ".join(buf), page=page_num, paragraph=paragraph_idx))
    return blocks


def _pdf_page_should_ocr(page_text: str, page_num: int) -> bool:
    """Return True when selectable text likely misses visual table/chart content.

    OCR is slower, so we avoid it for fully selectable narrative pages. We trigger
    it for scanned/image pages, pages with table/chart labels but too few numeric
    values, or pages with very little extracted text.
    """
    clean = normalize_ws(page_text)
    if not clean or len(clean) < 120:
        return True
    nums = extract_numbers(clean, ignore_years=True, ignore_threshold_100=False)
    low = clean.lower()
    visual_keywords = ["grafik", "gambar", "tabel", "lampiran tabel", "chart", "table", "figure"]
    if any(k in low for k in visual_keywords) and len(nums) < 12:
        return True
    # Many appendix pages contain only headings in selectable text, while the
    # actual table is an image. Page number threshold is deliberately broad.
    if page_num >= 2 and len(nums) < 6 and any(k in low for k in visual_keywords):
        return True
    return False


def _ocr_page_with_tesseract(page: fitz.Page, zoom: float = 1.5, lang: str = "ind+eng") -> Tuple[str, Optional[float], str]:
    """OCR a PDF page rendered as an image.

    Returns: (text, average_confidence, error_message). If Tesseract is not
    installed or OCR fails, text is empty and error_message explains why.
    """
    if shutil.which("tesseract") is None:
        return "", None, "Tesseract OCR belum terinstall atau belum masuk PATH."
    try:
        import pytesseract
        from PIL import Image, ImageOps, ImageFilter
    except Exception as exc:  # pragma: no cover - depends on local environment
        return "", None, f"Library OCR belum lengkap: {exc}"

    try:
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        # Light preprocessing helps scanned tables: grayscale, contrast, sharpen.
        img = ImageOps.grayscale(img)
        img = ImageOps.autocontrast(img)
        img = img.filter(ImageFilter.SHARPEN)

        # PSM 6 works well for pages with blocks/tables; preserve spacing helps tables.
        config = "--psm 6 -c preserve_interword_spaces=1"
        data = pytesseract.image_to_data(img, lang=lang, config=config, output_type=pytesseract.Output.DICT, timeout=8)
        words: List[str] = []
        confs: List[float] = []
        n = len(data.get("text", []))
        last_block = last_par = last_line = None
        line_parts: List[str] = []
        lines: List[str] = []
        for i in range(n):
            txt = (data["text"][i] or "").strip()
            try:
                conf = float(data["conf"][i])
            except Exception:
                conf = -1
            block_key = (data.get("block_num", [None])[i], data.get("par_num", [None])[i], data.get("line_num", [None])[i])
            if last_line is not None and block_key != (last_block, last_par, last_line):
                if line_parts:
                    lines.append(" ".join(line_parts))
                    line_parts = []
            last_block, last_par, last_line = block_key
            if txt:
                # Fix common OCR substitutions in index values: 123,O -> 123,0; 129.G -> 129.6 is too risky, so only O/o/l/I.
                txt = re.sub(r"(?<=\d)[Oo](?=\b)", "0", txt)
                txt = re.sub(r"(?<=\d)[Il](?=\b)", "1", txt)
                line_parts.append(txt)
                if conf >= 0:
                    confs.append(conf)
        if line_parts:
            lines.append(" ".join(line_parts))
        text = "\n".join(lines)
        avg_conf = round(sum(confs) / len(confs), 1) if confs else None
        return text, avg_conf, ""
    except Exception as exc:  # pragma: no cover - depends on PDF/image quality
        return "", None, f"OCR gagal: {exc}"


def extract_pdf(path: str | Path, language: str = "id", enable_ocr: bool = True) -> List[TextBlock]:
    """Extract PDF text using selectable text + OCR fallback.

    v4 improvement:
    - Selectable text is extracted first with PyMuPDF.
    - If a page is scanned/image-based or table/chart numbers are not selectable,
      the page is rendered and OCR'ed with Tesseract (Indonesian + English).
    - OCR blocks are added with locations marked "OCR", so the report can show
      exactly which PDF page was read visually.
    """
    path = Path(path)
    blocks: List[TextBlock] = []
    doc = fitz.open(str(path))
    try:
        for page_num, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            page_blocks = _text_blocks_from_pdf_page(path, page_num, text, language)
            blocks.extend(page_blocks)

            if enable_ocr and _pdf_page_should_ocr(text, page_num):
                ocr_text, avg_conf, err = _ocr_page_with_tesseract(page)
                if ocr_text and normalize_ws(ocr_text) != normalize_ws(text):
                    ocr_blocks = _text_blocks_from_pdf_page(path, page_num, ocr_text, language, prefix="OCR")
                    # Add a small metadata block so the audit trail records OCR confidence.
                    if avg_conf is not None:
                        blocks.append(TextBlock(path.name, "pdf_meta", "meta", f"Halaman {page_num}, OCR Confidence", f"OCR average confidence: {avg_conf}", page=page_num))
                    blocks.extend(ocr_blocks)
                elif err:
                    blocks.append(TextBlock(path.name, "pdf_meta", "meta", f"Halaman {page_num}, OCR Warning", f"[OCR_WARNING] {err}", page=page_num))
    finally:
        doc.close()
    return blocks


def extract_xlsx(path: str | Path, language: str = "data") -> List[TextBlock]:
    path = Path(path)
    wb = load_workbook(str(path), data_only=True, read_only=True)
    blocks: List[TextBlock] = []
    for ws in wb.worksheets:
        for row_idx, row in enumerate(ws.iter_rows(), start=1):
            values = []
            for cell in row:
                if cell.value is not None:
                    values.append(str(cell.value))
            if not values:
                continue
            text = " | ".join(values)
            blocks.append(
                TextBlock(
                    file_name=path.name,
                    file_type="xlsx",
                    language=language,
                    location=f"Sheet '{ws.title}', Baris {row_idx}",
                    sheet=ws.title,
                    row=row_idx,
                    text=normalize_ws(text),
                )
            )
    wb.close()
    return blocks


def load_inputs(
    id_docx: str | None,
    en_docx: str | None,
    pdf: str | None,
    xlsx: str | None,
    enable_pdf_ocr: bool = True,
) -> Dict[str, List[TextBlock]]:
    data: Dict[str, List[TextBlock]] = {"id": [], "en": [], "pdf": [], "xlsx": []}
    if id_docx:
        data["id"] = extract_docx(id_docx, "id")
    if en_docx:
        data["en"] = extract_docx(en_docx, "en")
    if pdf:
        data["pdf"] = extract_pdf(pdf, "id", enable_ocr=enable_pdf_ocr)
    if xlsx:
        data["xlsx"] = extract_xlsx(xlsx, "data")
    return data
