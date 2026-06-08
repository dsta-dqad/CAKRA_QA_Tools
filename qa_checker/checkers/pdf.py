from .common import *  # noqa: F403

from .excel_context import _cell_numeric, _detect_indicators_in_text, _narrative_numbers_for_context, _norm_text

def _is_high_confidence_aggregate_sentence(sentence: str) -> bool:
    """Return True for sentences that are safe to compare directly to Excel national series.

    We intentionally skip subgroup/city/age/expenditure sentences in v3 because
    they need dimension-aware mapping. This prevents false positives such as
    treating "Rp4,1-5 juta" or "20-30 tahun" as index values.
    """
    low = _norm_text(sentence)
    if not low:
        return False
    # Skip chart/table references or subgroup narratives unless they are only
    # national component sentences.
    subgroup_patterns = [
        "kelompok pengeluaran", "kelompok usia", "tingkat pendidikan",
        "berdasarkan kelompok", "berdasarkan usia", "berdasarkan tingkat",
        "secara spasial", "kota", "responden usia", "responden kelompok",
        "pengeluaran rp", "rp", "juta", "tahun (", "tertinggi", "terendah",
        "jakarta", "bandung", "bodebek", "semarang", "surabaya", "medan",
        "makassar", "bandar lampung", "palembang", "banjarmasin", "padang",
        "pontianak", "samarinda", "manado", "denpasar", "mataram",
        "pangkal pinang", "ambon", "banten",
        "age", "expenditure", "education", "city", "spatial", "respondents aged",
    ]
    if any(x in low for x in subgroup_patterns):
        return False
    # Keep sentences with explicit indicator and value language.
    has_indicator = bool(_detect_indicators_in_text(sentence))
    value_markers = ["sebesar", "tercatat", "mencapai", "menjadi", "of ", "to ", "increased to", "stood at"]
    return has_indicator and any(m in low for m in value_markers)


def _extract_claimed_numbers_after_value_marker(sentence: str) -> List[Decimal]:
    """Extract likely claimed indicator values, excluding threshold and ranges.

    We prefer numbers after words such as sebesar/tercatat/of/to instead of all
    numbers in the sentence. This is safer for publication text because the same
    sentence can contain page/chart numbers, thresholds, or non-index ranges.
    """
    low = sentence
    # Capture up to two numeric values after common value markers.
    patterns = [
        r"(?:sebesar|tercatat sebesar|tercatat|mencapai|menjadi sebesar|menjadi)\s+((?:\d{1,4}[,.]\d+)(?:\s*(?:,|dan)\s*\d{1,4}[,.]\d+)*)",
        r"(?:of|to|at)\s+((?:\d{1,4}\.\d+)(?:\s*(?:,|and)\s*\d{1,4}\.\d+)*)",
    ]
    found: List[Decimal] = []
    for pat in patterns:
        for m in re.finditer(pat, low, flags=re.IGNORECASE):
            for raw in re.findall(r"\d{1,4}[,.]\d+", m.group(1)):
                n = normalize_number(raw)
                if n is not None and n != Decimal("100"):
                    found.append(n)
        if found:
            return found
    return _narrative_numbers_for_context(sentence)


def check_pdf_text_extractability(pdf_blocks: Iterable[TextBlock]) -> List[Finding]:
    """Warn only when a visual PDF page remains unread after OCR fallback.

    v4 changes the behavior from "this page has too few selectable numbers" to
    "this page still has too few numbers after selectable-text extraction + OCR".
    Therefore the old warning should no longer appear merely because a table or
    chart is image-based; it appears only when the program could not read it well.
    """
    findings: List[Finding] = []
    by_page: Dict[int, List[TextBlock]] = defaultdict(list)
    for b in pdf_blocks or []:
        if b.page:
            by_page[int(b.page)].append(b)
    for page, blocks in sorted(by_page.items()):
        readable_blocks = [b for b in blocks if b.file_type == "pdf"]
        meta_blocks = [b for b in blocks if b.file_type == "pdf_meta"]
        text = " ".join(b.text for b in readable_blocks)
        meta_text = " ".join(b.text for b in meta_blocks)
        low = _norm_text(text + " " + meta_text)
        if any(label in low for label in ["lampiran tabel", "tabel 1", "tabel 2", "tabel 3", "tabel 4", "tabel 5", "tabel 6", "tabel 7", "grafik"]):
            nums = extract_numbers(text, ignore_years=True, ignore_threshold_100=False)
            has_ocr = any("ocr" in b.location.lower() for b in readable_blocks)
            ocr_failed = "[ocr_warning]" in low
            if ocr_failed or (not has_ocr and len(nums) < 8 and page >= 8):
                findings.append(Finding(
                    "LOW", "PDF - Keterbacaan Tabel/Grafik", blocks[0].file_name, f"Halaman {page}", excerpt(text or meta_text),
                    "Halaman tabel/grafik PDF belum memiliki cukup angka yang berhasil dibaca setelah ekstraksi teks/OCR.",
                    "Cek halaman PDF secara manual atau tingkatkan kualitas PDF/scan. Jika memakai Windows, pastikan Tesseract OCR terinstall dan tersedia di PATH.",
                    evidence=f"readable_numbers={len(nums)}; has_ocr={has_ocr}; ocr_failed={ocr_failed}", status="WARNING"
                ))
    return findings


def summarize_findings(findings: List[Finding]) -> Dict[str, int]:
    """Backward-compatible wrapper around the centralized scoring policy."""
    from qa_checker.core.scoring import summarize_findings as _summarize_findings

    return _summarize_findings(findings)


# -----------------------------------------------------------------------------
# v4: OCR-aware PDF visual number checker
# -----------------------------------------------------------------------------

def _excel_global_number_keys(xlsx_path: str | Path) -> set[str]:
    keys: set[str] = set()
    path = Path(str(xlsx_path))
    if not path.exists():
        return keys
    wb = load_workbook(str(path), data_only=True, read_only=True)
    try:
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                for v in row:
                    val = _cell_numeric(v)
                    if val is None:
                        continue
                    # Keep likely publication values only: indices/percentages with one decimal.
                    if Decimal("0") <= val <= Decimal("300"):
                        keys.add(decimal_key(val))
    finally:
        wb.close()
    return keys


def check_pdf_visual_numbers_against_excel(pdf_blocks: Iterable[TextBlock], xlsx_path: str | Path) -> List[Finding]:
    """Detect OCR/extracted PDF numbers that do not exist in Excel.

    This is intentionally conservative and focuses on decimal index/percentage-like
    values. It is useful for scanned/image-based PDF pages where contextual row/col
    mapping is not possible yet. Contextual narrative checks still run separately.
    """
    findings: List[Finding] = []
    blocks = list(pdf_blocks or [])
    if not blocks or not xlsx_path:
        return findings
    excel_keys = _excel_global_number_keys(xlsx_path)
    if not excel_keys:
        return findings

    seen: set[tuple[str, str]] = set()
    for b in blocks:
        if b.file_type != "pdf":
            continue
        # Skip OCR metadata/warnings.
        if "OCR Confidence" in b.location or "[OCR_WARNING]" in b.text:
            continue
        location_low = b.location.lower()
        # Apply primarily to OCR blocks and table/chart pages. Selectable narrative
        # is handled by contextual checker, so we avoid duplicate findings.
        text_low = _norm_text(b.text)
        is_visual_context = "ocr" in location_low or any(x in text_low for x in ["grafik", "tabel", "lampiran", "chart", "table"])
        if not is_visual_context:
            continue
        for raw in re.findall(r"\b\d{2,3}[,.]\d\b", b.text):
            val = normalize_number(raw)
            if val is None:
                continue
            if not (Decimal("50") <= val <= Decimal("200")):
                continue
            key = decimal_key(val)
            dedup = (b.location, key)
            if dedup in seen:
                continue
            seen.add(dedup)
            if key not in excel_keys:
                findings.append(Finding(
                    "HIGH", "PDF Visual/OCR vs Excel - Angka Tidak Ditemukan", b.file_name, b.location, excerpt(b.text),
                    f"Angka {val} terbaca dari PDF visual/OCR, tetapi tidak ditemukan di Excel sumber.",
                    "Cek angka pada PDF final. Jika ini angka yang benar-benar ada di grafik/tabel, pastikan Excel sumber sudah final; jika hasil OCR keliru, cek halaman PDF secara manual.",
                    evidence=f"pdf_number={val}; rounded_key={key}; source=OCR/selectable PDF visual",
                    status="FAIL",
                ))
    return findings


def check_pdf_ocr_availability(pdf_blocks: Iterable[TextBlock]) -> List[Finding]:
    findings: List[Finding] = []
    for b in pdf_blocks or []:
        if "[OCR_WARNING]" in b.text:
            findings.append(Finding(
                "LOW", "PDF OCR - Setup", b.file_name, b.location, b.text,
                "Program perlu OCR untuk membaca halaman PDF ini, tetapi OCR engine belum tersedia atau gagal dijalankan.",
                "Install Tesseract OCR dan pastikan command 'tesseract' bisa dipanggil dari terminal, lalu jalankan ulang program.",
                evidence=b.text,
                status="WARNING",
            ))
    return findings
