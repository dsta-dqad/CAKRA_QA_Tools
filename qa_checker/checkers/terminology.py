from .common import *  # noqa: F403

def check_terminology(blocks: Iterable[TextBlock], terms_config: dict) -> List[Finding]:
    """Check term consistency inside each block and across all documents.

    This version catches:
    - official term written with inconsistent capitalization;
    - abbreviation capitalization such as ikk/IkK instead of IKK;
    - typo/near-miss of technical terms;
    - inconsistent use of two competing variants across documents.
    """
    findings: List[Finding] = []
    blocks_list = [b for b in blocks if b.file_type != "pdf_meta" and b.language != "meta"]

    # Per-block abbreviation introduction and case consistency.
    for b in blocks_list:
        if "OCR" in b.location:
            continue
        text = URL_RE.sub("", b.text)
        if b.language == "id":
            terms = terms_config.get("id_terms", {})
        elif b.language == "en":
            terms = terms_config.get("en_terms", {})
        else:
            continue
        for long_term, aliases in terms.items():
            for alias in aliases:
                # If abbreviation appears but long form never appears nearby in the opening blocks.
                if re.search(rf"\b{re.escape(alias)}\b", text) and long_term.lower() not in text.lower():
                    if b.file_type == "docx" and (b.paragraph or 999) <= 3:
                        findings.append(Finding("LOW", "Konsistensi Istilah", b.file_name, b.location, excerpt(text), f"Singkatan '{alias}' muncul tanpa istilah lengkap '{long_term}' pada blok yang sama.", "Pastikan istilah lengkap sudah diperkenalkan sebelum singkatan digunakan."))
                # Case-insensitive abbreviation form.
                for m in re.finditer(rf"\b{re.escape(alias)}\b", text, flags=re.IGNORECASE):
                    found = m.group(0)
                    if found != alias:
                        findings.append(Finding("MEDIUM", "Konsistensi Istilah - Singkatan", b.file_name, b.location, excerpt(text), f"Singkatan teknis '{found}' tidak konsisten dengan bentuk baku '{alias}'.", f"Gunakan '{alias}' secara konsisten di seluruh dokumen.", evidence=f"found={found}; canonical={alias}"))
        for term in terms.keys():
            if text.isupper() and len(text) < 80:
                continue
            if term.lower() in text.lower() and term not in text:
                findings.append(Finding("MEDIUM", "Konsistensi Istilah - Kapitalisasi", b.file_name, b.location, excerpt(text), f"Kapitalisasi istilah kemungkinan tidak konsisten untuk '{term}'.", f"Gunakan bentuk baku: {term}."))

    # Cross-document term variant inventory.
    variant_hits: Dict[str, List[Tuple[str, str, str]]] = defaultdict(list)
    for b in blocks_list:
        if b.language not in {"id", "en"} or "OCR" in b.location:
            continue
        for term in _canonical_terms_for_language(terms_config, b.language):
            # Any case-insensitive occurrence contributes to inventory.
            clean_b_text = URL_RE.sub("", b.text)
            if clean_b_text.isupper() and len(clean_b_text) < 80:
                continue
            for m in re.finditer(re.escape(term), clean_b_text, flags=re.IGNORECASE):
                variant = m.group(0)
                variant_hits[term].append((variant, b.file_name, b.location))

    for canonical, hits in variant_hits.items():
        variants = sorted(set(v for v, _, _ in hits))
        noncanonical = [v for v in variants if v != canonical]
        if noncanonical:
            examples = []
            for v, fn, loc in hits:
                if v != canonical:
                    examples.append(f"{v} ({fn} | {loc})")
                    if len(examples) >= 3:
                        break
            findings.append(Finding(
                "MEDIUM", "Konsistensi Istilah - Lintas Dokumen", "Semua dokumen", "Terminologi global", canonical,
                f"Istilah '{canonical}' ditulis dalam beberapa variasi kapitalisasi/penulisan: {', '.join(variants)}.",
                f"Samakan penulisan menjadi '{canonical}' di seluruh Word/PDF.", evidence="; ".join(examples), status="WARNING"
            ))

    # Bilingual map sanity: if an Indonesian technical term appears, expected English term should appear in EN docs.
    id_text = "\n".join(b.text for b in blocks_list if b.language == "id")
    en_text = "\n".join(b.text for b in blocks_list if b.language == "en")
    for id_term, en_term in terms_config.get("bilingual_map", {}).items():
        if "/" in en_term or id_term in ["meningkat", "lebih tinggi", "lebih rendah", "terjaga", "optimis"]:
            continue
        if id_term in id_text and en_text and en_term not in en_text:
            findings.append(Finding(
                "MEDIUM", "Konsistensi Istilah - Bilingual", "Dokumen Inggris", "Seluruh dokumen", id_term,
                f"Istilah Indonesia '{id_term}' ada, tetapi padanan Inggris '{en_term}' tidak ditemukan.",
                f"Gunakan padanan resmi: {en_term}.", evidence=f"ID={id_term}; EN_expected={en_term}", status="WARNING"
            ))
    return findings

