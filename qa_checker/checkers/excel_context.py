from .common import *  # noqa: F403

# Contextual Excel-vs-Narrative checker
# The first MVP only checked whether an angka from the narrative existed anywhere
# in PDF/Excel. This module compares angka by context: indicator + period +
# location in narrative.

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

def _norm_text(s: Any) -> str:
    return normalize_ws(str(s or "")).lower()


def _period_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def _prev_period(period: str) -> str:
    year, month = [int(x) for x in period.split("-")]
    if month == 1:
        return _period_key(year - 1, 12)
    return _period_key(year, month - 1)


def _period_label(period: str) -> str:
    year, month = [int(x) for x in period.split("-")]
    return f"{MONTH_NAMES_ID.get(month, str(month))} {year}"


def _parse_period_from_value(value: Any, fallback_year: Optional[int] = None) -> Optional[str]:
    """Parse Excel/date/header values into YYYY-MM.

    Handles actual Excel dates, strings like Apr-26, April 2026, 2026-04,
    202604, and Indonesian month names.
    """
    if value is None:
        return None
    if hasattr(value, "year") and hasattr(value, "month"):
        try:
            y = int(value.year)
            if 1900 <= y <= 2100:
                return _period_key(y, int(value.month))
        except Exception:
            pass
    s = _norm_text(value)
    if not s:
        return None

    # 2026-04 or 2026/04
    m = re.search(r"\b(20\d{2})[-/](0?[1-9]|1[0-2])\b", s)
    if m:
        return _period_key(int(m.group(1)), int(m.group(2)))

    # 202604
    m = re.search(r"\b(20\d{2})(0[1-9]|1[0-2])\b", s)
    if m:
        return _period_key(int(m.group(1)), int(m.group(2)))

    # Apr-26, Apr 2026, April 2026, April'26
    for name, month in MONTHS_ID_EN.items():
        if re.search(rf"\b{re.escape(name)}\b", s):
            y = None
            ym = re.search(r"\b(20\d{2})\b", s)
            if ym:
                y = int(ym.group(1))
            else:
                ym = re.search(r"(?:-|\s|')([0-9]{2})\b", s)
                if ym:
                    yy = int(ym.group(1))
                    y = 2000 + yy if yy < 70 else 1900 + yy
            if y is None:
                y = fallback_year
            if y:
                return _period_key(y, month)
    return None


def _detect_doc_period(blocks: Iterable[TextBlock]) -> Optional[str]:
    joined = "\n".join(b.text for b in blocks[:8] if getattr(b, "text", None)) if isinstance(blocks, list) else ""
    p = _parse_period_from_value(joined)
    if p:
        return p
    # Fallback: any Month Year anywhere near the beginning.
    for b in list(blocks)[:10] if isinstance(blocks, list) else []:
        p = _parse_period_from_value(b.text)
        if p:
            return p
    return None


def _detect_indicators_in_text(text: str) -> List[Tuple[str, int]]:
    low = _norm_text(text)
    found: List[Tuple[str, int]] = []
    for code, aliases in INDICATOR_ALIASES.items():
        best = None
        for alias in aliases:
            # Word boundary for short abbreviations, substring for long technical terms.
            if len(alias) <= 4:
                m = re.search(rf"\b{re.escape(alias)}\b", low)
            else:
                m = re.search(re.escape(alias), low)
            if m:
                best = m.start() if best is None else min(best, m.start())
        if best is not None:
            found.append((code, best))
    return sorted(found, key=lambda x: x[1])


def _cell_numeric(value: Any) -> Optional[Decimal]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            d = Decimal(str(value))
            if Decimal("-10000") <= d <= Decimal("10000"):
                return d
        except Exception:
            return None
    # Avoid taking numbers embedded in long labels unless value is mostly numeric.
    s = str(value).strip()
    if re.fullmatch(r"[-+]?\d{1,4}(?:[,.]\d+)?%?", s):
        return normalize_number(s)
    return None


def _find_year_near_header(rows: List[Tuple[Any, ...]], row_idx0: int, col_idx0: int) -> Optional[int]:
    """Find the nearest year header for a month header cell.

    Many BI Excel tables use merged-looking year headers: one year cell above the
    first month, followed by 12 month columns. openpyxl reads only the first cell
    of a merged region, so we scan upward and left to find the nearest year.
    """
    best: Optional[Tuple[int, int]] = None  # distance, year
    for rr in range(max(0, row_idx0 - 5), row_idx0 + 1):
        row = rows[rr]
        for cc in range(max(0, col_idx0 - 12), col_idx0 + 1):
            if cc >= len(row):
                continue
            v = row[cc]
            year: Optional[int] = None
            if isinstance(v, int) and 1900 <= v <= 2100:
                year = int(v)
            elif isinstance(v, str):
                m = re.search(r"\b(20\d{2})\b", v)
                if m:
                    year = int(m.group(1))
            if year:
                dist = abs(row_idx0 - rr) * 20 + abs(col_idx0 - cc)
                if best is None or dist < best[0]:
                    best = (dist, year)
    return best[1] if best else None


def _month_from_value(value: Any) -> Optional[int]:
    s = _norm_text(value)
    if not s:
        return None
    # Exact-ish month cell. Avoid matching long narrative text as a header.
    if len(s) > 12:
        return None
    for name, month in MONTHS_ID_EN.items():
        if re.fullmatch(rf"{re.escape(name)}\.?", s):
            return month
    return None


def build_excel_context_index(xlsx_path: str | Path) -> Dict[Tuple[str, str], List[Tuple[Decimal, str]]]:
    """Build index {(indicator, YYYY-MM): [(value, location), ...]} from Excel.

    The public wrapper is cached per file path + modified time. The pipeline calls
    this index several times for ID, EN, and PDF checks, so caching avoids reading
    the same workbook repeatedly while still refreshing when the file changes.
    """
    if not xlsx_path:
        return defaultdict(list)
    path = Path(xlsx_path)
    if not path.exists():
        return defaultdict(list)
    return _build_excel_context_index_cached(str(path.resolve()), path.stat().st_mtime_ns)


@lru_cache(maxsize=16)
def _build_excel_context_index_cached(path_str: str, mtime_ns: int) -> Dict[Tuple[str, str], List[Tuple[Decimal, str]]]:
    del mtime_ns  # Used only as cache invalidation key.
    index: Dict[Tuple[str, str], List[Tuple[Decimal, str]]] = defaultdict(list)
    path = Path(path_str)
    wb = load_workbook(str(path), data_only=True, read_only=True)
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            max_cols = max(len(r) for r in rows)
            col_period: List[Optional[str]] = [None] * max_cols

            for r_idx0, row in enumerate(rows):
                padded = list(row) + [None] * (max_cols - len(row))

                # Update period map from header rows/cells.
                for c_idx0, v in enumerate(padded):
                    p = _parse_period_from_value(v)
                    if p:
                        col_period[c_idx0] = p
                        continue
                    month = _month_from_value(v)
                    if month:
                        year = _find_year_near_header(rows, r_idx0, c_idx0)
                        if year:
                            col_period[c_idx0] = _period_key(year, month)

                # Detect indicator only from the label area, not the entire row,
                # so row titles/sheet titles don't contaminate all numeric cells.
                label_area = " | ".join(str(v) for v in padded[:8] if v is not None)
                indicators = _detect_indicators_in_text(label_area)
                if not indicators:
                    continue
                code = indicators[0][0]

                for c_idx0, v in enumerate(padded):
                    val = _cell_numeric(v)
                    period = col_period[c_idx0] if c_idx0 < len(col_period) else None
                    if val is None or period is None:
                        continue
                    if val == Decimal("100") or (val == val.to_integral_value() and val < Decimal("20")):
                        continue
                    loc = f"{path.name} | Sheet '{ws.title}' | Cell {get_column_letter(c_idx0 + 1)}{r_idx0 + 1} | {code} {_period_label(period)}"
                    index[(code, period)].append((val, loc))
    finally:
        wb.close()
    return index


def _get_expected_values(excel_index: Dict[Tuple[str, str], List[Tuple[Decimal, str]]], code: str, period: str, sentence: str) -> List[Tuple[Decimal, str]]:
    """Return context-appropriate Excel candidates.

    For headline/general narrative, prefer Sheet 'Tabel 1' (aggregate/national
    series). If the sentence mentions city/group dimensions, keep all candidates.
    """
    vals = excel_index.get((code, period), [])
    if not vals:
        return []
    low = _norm_text(sentence)
    subgroup_terms = [
        "kota", "spasial", "kelompok", "usia", "pengeluaran", "pendidikan",
        "city", "spatial", "age", "expenditure", "education", "group",
        "jakarta", "bandung", "surabaya", "medan", "pontianak", "mataram",
    ]
    if not any(t in low for t in subgroup_terms):
        t1 = [x for x in vals if "Sheet 'Tabel 1'" in x[1]]
        if t1:
            return t1
    return vals

def _value_matches(a: Decimal, b: Decimal, tolerance: Decimal = Decimal("0.05")) -> bool:
    return abs(a - b) <= tolerance


def _excel_expected_text(values: List[Tuple[Decimal, str]]) -> str:
    if not values:
        return "tidak ditemukan"
    # De-duplicate while preserving first locations.
    seen = []
    for val, loc in values:
        key = (decimal_key(val), loc)
        if key not in seen:
            seen.append(key)
    return "; ".join(f"{v} ({loc})" for v, loc in seen[:5])


def _narrative_numbers_for_context(sentence: str) -> List[Decimal]:
    nums = []
    for n in extract_numbers(sentence, ignore_years=True, ignore_threshold_100=False):
        # Remove threshold 100 and small integers that are usually chart/table refs.
        if n == Decimal("100") or (n == n.to_integral_value() and n < Decimal("20")):
            continue
        nums.append(n)
    return nums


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



def check_narrative_against_excel_context(narrative_blocks: Iterable[TextBlock], xlsx_path: str | Path) -> List[Finding]:
    """High-confidence context check between Word narrative and Excel source.

    Supported patterns cover the common central-bank press-release style:
    - single indicator sentence: IKK April 2026 ... 123,0 ... bulan sebelumnya 122,9
    - paired/current list: IKE dan IEK masing-masing 116,5 dan 129,6
    - English equivalents with CCI/CECI/CEI and previous month.
    """
    blocks = list(narrative_blocks or [])
    findings: List[Finding] = []
    if not blocks or not xlsx_path:
        return findings
    excel_index = build_excel_context_index(xlsx_path)
    if not excel_index:
        findings.append(Finding(
            "MEDIUM", "Data vs Excel - Setup", Path(str(xlsx_path)).name, "Workbook",
            "", "Program belum berhasil membangun index indikator-periode dari Excel.",
            "Pastikan sheet Excel punya baris header periode/bulan dan baris indikator seperti IKK/IKE/IEK. Jika format Excel berbeda, tambahkan mapping manual.",
            status="WARNING",
        ))
        return findings

    doc_period = _detect_doc_period(blocks)
    for b in blocks:
        for sent in split_sentences(b.text):
            indicators = _detect_indicators_in_text(sent)
            if not indicators:
                continue
            if not _is_high_confidence_aggregate_sentence(sent):
                continue
            nums = _extract_claimed_numbers_after_value_marker(sent)
            if not nums:
                continue

            # Current period: explicit in sentence; otherwise use doc title period.
            current_period = _parse_period_from_value(sent) or doc_period
            if not current_period:
                continue
            previous_period = _prev_period(current_period)

            low = _norm_text(sent)
            category_prefix = "PDF vs Excel" if b.file_type == "pdf" else "Data vs Excel"
            # Case A: multiple indicators with "masing-masing" / "respectively".
            # If only one indicator survived extraction but there are multiple values,
            # skip because the PDF text extraction probably split the sentence.
            if len(indicators) < 2 and ("masing-masing" in low or "respectively" in low) and len(nums) > 1:
                continue
            if len(indicators) >= 2 and ("masing-masing" in low or "respectively" in low):
                marker = "masing-masing" if "masing-masing" in low else "respectively"
                marker_pos = low.find(marker)
                current_segment = sent[:]
                # Use the part of the sentence before the comparison to previous month.
                for cut in ["lebih tinggi", "lebih rendah", "dibanding", "from the previous", "previous month"]:
                    cut_pos = _norm_text(current_segment).find(cut)
                    if cut_pos > 0:
                        current_segment = current_segment[:cut_pos]
                        break
                # If the sentence says a parent indicator is supported by components,
                # map only the component indicators after "ditopang/bersumber".
                seg_low = _norm_text(current_segment)
                for trigger in ["ditopang oleh", "bersumber dari", "supported by"]:
                    pos = seg_low.find(trigger)
                    if pos >= 0:
                        current_segment = current_segment[pos + len(trigger):]
                        break
                map_indicators = _detect_indicators_in_text(current_segment)
                current_nums = _extract_claimed_numbers_after_value_marker(current_segment)
                # High-confidence only: the number of indicators and current values must align.
                if len(map_indicators) != len(current_nums):
                    continue
                for idx, (code, _) in enumerate(map_indicators):
                    claimed = current_nums[idx]
                    expected_values = _get_expected_values(excel_index, code, current_period, sent)
                    if expected_values and not any(_value_matches(claimed, exp) for exp, _ in expected_values):
                        findings.append(Finding(
                            "HIGH", f"{category_prefix} - Angka Kontekstual", b.file_name, b.location, excerpt(sent),
                            f"Angka narasi untuk {code} {_period_label(current_period)} adalah {claimed}, tetapi Excel menunjukkan {_excel_expected_text(expected_values)}.",
                            "Perbaiki angka narasi atau cek kembali Excel sumber jika data terbaru belum dimasukkan.",
                            evidence=f"indicator={code}; period={current_period}; claimed={claimed}; expected={_excel_expected_text(expected_values)}",
                            status="FAIL",
                        ))
                continue

            # Case B: one indicator in a sentence.
            # Skip explanatory support/source sentences where the numeric values refer
            # to components not represented by the parent indicator.
            if any(x in low for x in ["ditopang oleh", "bersumber dari", "supported by"]):
                continue
            code = indicators[0][0]
            # First number is usually current value.
            claimed_current = nums[0]
            expected_current = _get_expected_values(excel_index, code, current_period, sent)
            if expected_current and not any(_value_matches(claimed_current, exp) for exp, _ in expected_current):
                findings.append(Finding(
                    "HIGH", f"{category_prefix} - Angka Kontekstual", b.file_name, b.location, excerpt(sent),
                    f"Angka narasi untuk {code} {_period_label(current_period)} adalah {claimed_current}, tetapi Excel menunjukkan {_excel_expected_text(expected_current)}.",
                    "Perbaiki angka narasi atau cek kembali Excel sumber jika data terbaru belum dimasukkan.",
                    evidence=f"indicator={code}; period={current_period}; claimed={claimed_current}; expected={_excel_expected_text(expected_current)}",
                    status="FAIL",
                ))

            # Previous-month number if sentence explicitly compares to previous month.
            has_previous_phrase = any(x in low for x in ["bulan sebelumnya", "previous month", "from", "dibandingkan bulan sebelumnya", "indeks bulan sebelumnya"])
            if has_previous_phrase and len(nums) >= 2:
                claimed_prev = nums[1]
                expected_prev = _get_expected_values(excel_index, code, previous_period, sent)
                if expected_prev and not any(_value_matches(claimed_prev, exp) for exp, _ in expected_prev):
                    findings.append(Finding(
                        "HIGH", f"{category_prefix} - Angka Kontekstual", b.file_name, b.location, excerpt(sent),
                        f"Angka narasi untuk {code} bulan sebelumnya ({_period_label(previous_period)}) adalah {claimed_prev}, tetapi Excel menunjukkan {_excel_expected_text(expected_prev)}.",
                        "Perbaiki angka pembanding bulan sebelumnya atau cek kembali Excel sumber.",
                        evidence=f"indicator={code}; period={previous_period}; claimed={claimed_prev}; expected={_excel_expected_text(expected_prev)}",
                        status="FAIL",
                    ))
    return findings


