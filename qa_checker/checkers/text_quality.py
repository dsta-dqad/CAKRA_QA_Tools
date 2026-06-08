from .common import *  # noqa: F403

def _sentence_start_capitalization_issues(text: str) -> List[str]:
    issues: List[str] = []
    # Beginning of block and text after . ! ? should normally start uppercase,
    # unless it starts with a number, abbreviation, or known lowercase unit.
    for m in re.finditer(r"(?:^|[.!?]\s+)([a-zà-ÿ])", text or ""):
        issues.append(m.group(1))
    return issues


def _punctuation_quality_findings(block: TextBlock) -> List[Finding]:
    findings: List[Finding] = []
    text = URL_RE.sub("", block.text)
    checks = [
        (r"[ \t]{2,}", "Spasi ganda terdeteksi.", "Rapikan menjadi satu spasi."),
        (r"\s+([,.;:!?])", "Ada spasi sebelum tanda baca.", "Hapus spasi sebelum tanda baca."),
        (r"([,.;:!?])\1+", "Tanda baca berulang terdeteksi.", "Gunakan satu tanda baca saja."),
        (r"\(\s+", "Ada spasi setelah kurung buka.", "Hapus spasi setelah kurung buka."),
        (r"\s+\)", "Ada spasi sebelum kurung tutup.", "Hapus spasi sebelum kurung tutup."),
        (r"(?<=[A-Za-zÀ-ÿ])[,;:!?](?=[A-Za-zÀ-ÿ])", "Tidak ada spasi setelah tanda baca.", "Tambahkan satu spasi setelah tanda baca."),
        (r"(?<=[.!?])(?=[A-Za-zÀ-ÿ])", "Tidak ada spasi setelah akhir kalimat.", "Tambahkan spasi setelah titik/tanda tanya/tanda seru."),
        (r"\s+-\s+", "Penggunaan tanda hubung berjarak terdeteksi.", "Untuk rentang, gunakan tanda hubung tanpa spasi, misalnya Rp4,1-5 juta."),
    ]
    for pattern, issue, suggestion in checks:
        if re.search(pattern, text):
            findings.append(Finding("LOW", "Ketelitian Teks - Tanda Baca", block.file_name, block.location, excerpt(text), issue, suggestion))
    if text.count("(") != text.count(")"):
        findings.append(Finding("MEDIUM", "Ketelitian Teks - Tanda Baca", block.file_name, block.location, excerpt(text), "Jumlah kurung buka dan kurung tutup tidak seimbang.", "Lengkapi pasangan tanda kurung."))
    if text.count('"') % 2 == 1:
        findings.append(Finding("LOW", "Ketelitian Teks - Tanda Baca", block.file_name, block.location, excerpt(text), "Jumlah tanda kutip ganda tidak seimbang.", "Lengkapi pasangan tanda kutip."))
    return findings


def _decimal_style_findings(block: TextBlock) -> List[Finding]:
    findings: List[Finding] = []
    for raw in extract_number_strings(block.text):
        if block.language == "id" and re.match(r"^\d{1,3}\.\d{1,2}$", raw):
            findings.append(Finding("MEDIUM", "Format Angka", block.file_name, block.location, excerpt(block.text), f"Format desimal '{raw}' memakai titik pada teks Indonesia.", "Gunakan koma desimal, contoh 123,0."))
        if block.language == "en" and re.match(r"^\d{1,3},\d+$", raw):
            findings.append(Finding("MEDIUM", "Format Angka", block.file_name, block.location, excerpt(block.text), f"Format desimal '{raw}' memakai koma pada teks Inggris.", "Gunakan titik desimal, contoh 123.0."))
    return findings


def _capitalization_findings(block: TextBlock, terms_config: dict) -> List[Finding]:
    findings: List[Finding] = []
    text = URL_RE.sub("", block.text)
    # Skip page-side labels/headings from PDFs; line breaks in PDF extraction often
    # make them look like lowercase sentence starts, but they are not prose.
    is_pdf_label = block.file_type == "pdf" and ("Judul/Label" in block.location or len(text) < 35)
    is_all_caps_heading = text.isupper() and len(text) < 80
    canonical_terms = _canonical_terms_for_language(terms_config, block.language)
    for term in canonical_terms:
        if is_all_caps_heading:
            continue
        if _find_case_insensitive_variant(text, term):
            findings.append(Finding(
                "MEDIUM", "Ketelitian Teks - Kapitalisasi Istilah", block.file_name, block.location, excerpt(text),
                f"Kapitalisasi istilah tidak konsisten untuk '{term}'.",
                f"Gunakan bentuk baku: {term}.", evidence=f"canonical={term}", status="WARNING"
            ))
    # Abbreviation case: IKK, IEK, CCI, etc.
    for abbr in _abbreviations_for_language(terms_config, block.language):
        for m in re.finditer(rf"\b{re.escape(abbr)}\b", text, flags=re.IGNORECASE):
            found = m.group(0)
            if found != abbr:
                findings.append(Finding(
                    "MEDIUM", "Ketelitian Teks - Kapitalisasi Singkatan", block.file_name, block.location, excerpt(text),
                    f"Singkatan '{found}' tidak memakai kapitalisasi baku.",
                    f"Gunakan bentuk baku: {abbr}.", evidence=f"found={found}; canonical={abbr}", status="WARNING"
                ))
    # Sentence starts lowercase. Only apply to full DOCX prose paragraphs.
    # PDF extraction often starts blocks in the middle of a sentence, so applying
    # this rule to PDF created false positives.
    if block.file_type == "docx" and not is_pdf_label and _sentence_start_capitalization_issues(text):
        findings.append(Finding(
            "LOW", "Ketelitian Teks - Kapitalisasi Kalimat", block.file_name, block.location, excerpt(text),
            "Ada kalimat yang kemungkinan diawali huruf kecil.",
            "Cek kapitalisasi awal kalimat setelah titik/tanda tanya/tanda seru.", status="WARNING"
        ))
    # Weird mixed-case word, excluding acronyms.
    for w in _WORD_RE.findall(text):
        if len(w) >= 4 and any(c.islower() for c in w) and any(c.isupper() for c in w[1:]) and not w.isupper():
            # Allow camel-ish official product names rarely; flag as low.
            if w not in {"Bank", "Indonesia"}:
                findings.append(Finding(
                    "LOW", "Ketelitian Teks - Kapitalisasi", block.file_name, block.location, excerpt(text),
                    f"Kata '{w}' memiliki kapitalisasi campuran yang tidak lazim.",
                    "Cek apakah kapitalisasi kata tersebut sudah sesuai pedoman redaksi.", evidence=f"word={w}", status="WARNING"
                ))
                break
    return findings


def _typo_findings(block: TextBlock, terms_config: dict) -> List[Finding]:
    findings: List[Finding] = []
    text = URL_RE.sub("", block.text)
    seen_typos: set[tuple[str, str]] = set()

    def add_typo(wrong: str, correct: str) -> None:
        key = (wrong.lower(), correct.lower())
        if key in seen_typos:
            return
        seen_typos.add(key)
        findings.append(Finding(
            "MEDIUM", "Ketelitian Teks - Typo", block.file_name, block.location, excerpt(text),
            f"Kemungkinan typo: '{wrong}'.", f"Ganti menjadi: '{correct}'.", evidence=f"wrong={wrong}; suggestion={correct}", status="WARNING"
        ))

    # 1) common typo dictionary
    for wrong, correct in _detect_common_typos(text, block.language, terms_config):
        add_typo(wrong, correct)
    # 2) conservative domain-word typo detection
    for wrong, correct in _detect_domain_word_typos(text, block.language, terms_config):
        add_typo(wrong, correct)
    # 3) near-miss official terms
    for suspect, canonical in _detect_technical_term_typos(text, _canonical_terms_for_language(terms_config, block.language)):
        findings.append(Finding(
            "HIGH", "Ketelitian Teks - Typo Istilah Teknis", block.file_name, block.location, excerpt(text),
            f"Istilah teknis kemungkinan salah ketik: '{suspect}'.",
            f"Gunakan istilah baku: '{canonical}'.", evidence=f"suspect={suspect}; canonical={canonical}", status="FAIL"
        ))
    # 4) repeated characters in alphabetic words, e.g. konsumen -> konsumennn.
    for w in _WORD_RE.findall(text):
        if len(w) >= 5 and re.search(r"([A-Za-zÀ-ÿ])\1{2,}", w) and not w.isupper():
            findings.append(Finding(
                "LOW", "Ketelitian Teks - Typo", block.file_name, block.location, excerpt(text),
                f"Kata '{w}' memiliki pengulangan huruf yang tidak lazim.",
                "Cek apakah kata tersebut salah ketik.", evidence=f"word={w}", status="WARNING"
            ))
            break
    return findings


def check_text_quality(blocks: Iterable[TextBlock], terms_config: dict) -> List[Finding]:
    findings: List[Finding] = []
    for b in blocks:
        if b.file_type == "pdf_meta" or b.language == "meta":
            continue
        # OCR text can be noisy; still check punctuation/number style only on non-OCR,
        # and apply terminology typo checks carefully to OCR/selectable PDF. This avoids
        # flooding the report with OCR artifacts.
        is_ocr = "OCR" in b.location
        if not is_ocr:
            findings.extend(_punctuation_quality_findings(b))
            findings.extend(_decimal_style_findings(b))
            findings.extend(_capitalization_findings(b, terms_config))
            findings.extend(_typo_findings(b, terms_config))

        # Preferred phrases for English central-bank style.
        if b.language == "en":
            for phrase, replacement in terms_config.get("preferred_en_phrases", {}).items():
                if phrase.lower() in b.text.lower():
                    findings.append(Finding("LOW", "Bilingual / Gaya Bahasa", b.file_name, b.location, excerpt(b.text), f"Frasa '{phrase}' benar secara makna, tetapi dapat terdengar kurang netral untuk publikasi statistik.", f"Pertimbangkan: {replacement}."))
    return findings


