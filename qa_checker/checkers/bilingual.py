from .common import *  # noqa: F403

def _numbers_equivalent(a: List[Decimal], b: List[Decimal]) -> bool:
    return [decimal_key(x) for x in a] == [decimal_key(x) for x in b]


def _bilingual_relevant_numbers(text: str) -> List[Decimal]:
    """Extract numbers that are likely to be publication data values.

    Earlier versions compared every number in an aligned ID/EN paragraph. That
    created false positives when Indonesian text used a digit for a time horizon
    such as "6 bulan" while English used words such as "six months".

    For bilingual QA, the high-risk items are the statistical values: indices,
    ratios, percentages, and month-to-month comparison values. Therefore this
    function removes: years, threshold 100, page/chart/table numbers, small
    integer horizons/ranges, and Rp/age range artifacts. Decimal values are kept,
    including small percentages such as 9,7/9.7.
    """
    relevant: List[Decimal] = []
    for raw in extract_number_strings(text):
        n = normalize_number(raw)
        if n is None:
            continue
        # Years are not bilingual data values for this check.
        if 1900 <= n <= 2100 and n == n.to_integral_value():
            continue
        # "indeks >100" is a threshold, not a reported observation.
        if n == Decimal("100"):
            continue
        # Small integers usually represent Grafik/Tabel numbers, page numbers,
        # horizons such as 6 bulan/six months, or age/rupiah ranges. Keep small
        # decimals because percentages like 9.7 are real publication values.
        is_integer = n == n.to_integral_value()
        has_decimal_marker = ("," in raw) or ("." in raw)
        if is_integer and n < Decimal("20") and not has_decimal_marker:
            continue
        relevant.append(n)
    return relevant


def check_bilingual_alignment(id_blocks: List[TextBlock], en_blocks: List[TextBlock], terms_config: dict) -> List[Finding]:
    findings: List[Finding] = []
    max_len = max(len(id_blocks), len(en_blocks))
    for i in range(max_len):
        idb = id_blocks[i] if i < len(id_blocks) else None
        enb = en_blocks[i] if i < len(en_blocks) else None
        if not idb or not enb:
            block = idb or enb
            if block:
                findings.append(Finding("MEDIUM", "Keselarasan Bilingual", block.file_name, block.location, excerpt(block.text), "Jumlah blok/paragraf Indonesia dan Inggris tidak sama.", "Cek apakah ada paragraf yang hilang/berlebih di salah satu bahasa."))
            continue
        id_nums2 = _bilingual_relevant_numbers(idb.text)
        en_nums2 = _bilingual_relevant_numbers(enb.text)
        if not _numbers_equivalent(id_nums2, en_nums2):
            findings.append(Finding("HIGH", "Keselarasan Bilingual - Angka", enb.file_name, enb.location, excerpt(enb.text), "Urutan atau nilai angka data/statistik pada versi Inggris tidak sama dengan versi Indonesia.", "Samakan angka data, periode, dan urutan informasi dengan versi Indonesia. Angka non-data seperti horizon 6 bulan, nomor grafik/tabel, dan ambang indeks >100 diabaikan otomatis.", evidence=f"ID={id_nums2}; EN={en_nums2}", status="FAIL"))

        id_dir = (contains_any(idb.text, UP_WORDS_ID), contains_any(idb.text, DOWN_WORDS_ID))
        en_dir = (contains_any(enb.text, UP_WORDS_EN), contains_any(enb.text, DOWN_WORDS_EN))
        if id_dir != en_dir:
            findings.append(Finding("MEDIUM", "Keselarasan Bilingual - Arah", enb.file_name, enb.location, excerpt(enb.text), "Arah perubahan pada versi Inggris berpotensi tidak sama dengan versi Indonesia.", "Cek kata increased/higher/lower/decreased agar sesuai dengan meningkat/lebih tinggi/lebih rendah pada versi Indonesia.", evidence=f"ID_direction={id_dir}; EN_direction={en_dir}"))

    # Term mapping across full docs.
    id_text = "\n".join(b.text for b in id_blocks)
    en_text = "\n".join(b.text for b in en_blocks)
    for id_term, en_term in terms_config.get("bilingual_map", {}).items():
        # Only check technical noun terms, not direction aliases.
        if "/" in en_term or id_term in ["meningkat", "lebih tinggi", "lebih rendah", "terjaga", "optimis"]:
            continue
        if id_term in id_text and en_term not in en_text:
            findings.append(Finding("MEDIUM", "Keselarasan Bilingual - Terminologi", "Dokumen Inggris", "Seluruh dokumen", id_term, f"Istilah Indonesia '{id_term}' ada, tetapi padanan Inggris '{en_term}' tidak ditemukan.", f"Gunakan padanan: {en_term}."))
    return findings



# -----------------------------------------------------------------------------
# Contextual Excel-vs-Narrative checker
# -----------------------------------------------------------------------------
# The first MVP only checked whether an angka from the narrative existed anywhere
# in PDF/Excel. That can miss errors when the wrong number is still present in the
# workbook for another period/indicator. The functions below compare angka by
# context: indicator + period + location in narrative.

MONTHS_ID_EN = {
    "januari": 1, "jan": 1, "january": 1,
    "februari": 2, "feb": 2, "february": 2,
    "maret": 3, "mar": 3, "march": 3,
    "april": 4, "apr": 4,
    "mei": 5, "may": 5,
    "juni": 6, "jun": 6, "june": 6,
    "juli": 7, "jul": 7, "july": 7,
    "agustus": 8, "agu": 8, "aug": 8, "august": 8,
    "september": 9, "sep": 9,
    "oktober": 10, "okt": 10, "oct": 10, "october": 10,
    "november": 11, "nov": 11,
    "desember": 12, "des": 12, "dec": 12, "december": 12,
}
MONTH_NAMES_ID = {1:"Januari",2:"Februari",3:"Maret",4:"April",5:"Mei",6:"Juni",7:"Juli",8:"Agustus",9:"September",10:"Oktober",11:"November",12:"Desember"}

INDICATOR_ALIASES: Dict[str, List[str]] = {
    "IKK": ["indeks keyakinan konsumen", "ikk", "consumer confidence index", "cci"],
    "IKE": ["indeks kondisi ekonomi saat ini", "ike", "current economic condition index", "ceci"],
    "IEK": ["indeks ekspektasi konsumen", "iek", "consumer expectation index", "cei"],
    "IPSI": ["indeks penghasilan saat ini", "ipsi", "current income index"],
    "IKLK": ["indeks ketersediaan lapangan kerja", "iklk", "job availability index"],
    "IPDG": ["indeks pembelian barang tahan lama", "durable goods", "ipdg"],
}


