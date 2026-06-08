from .common import *  # noqa: F403

def _parse_num(raw: str) -> Decimal:
    val = normalize_number(raw)
    return val if val is not None else Decimal("NaN")


def _compare_current_previous(block: TextBlock, sentence: str, current: Decimal, previous: Decimal, direction: str) -> List[Finding]:
    findings: List[Finding] = []
    if direction == "up" and current <= previous:
        findings.append(Finding("HIGH", "Data vs Narasi - Arah", block.file_name, block.location, excerpt(sentence), f"Narasi menyatakan meningkat/lebih tinggi, tetapi angka {current} tidak lebih besar dari {previous}.", "Perbaiki kata arah perubahan atau angka acuannya.", evidence=f"current={current}; previous={previous}", status="FAIL"))
    if direction == "down" and current >= previous:
        findings.append(Finding("HIGH", "Data vs Narasi - Arah", block.file_name, block.location, excerpt(sentence), f"Narasi menyatakan menurun/lebih rendah, tetapi angka {current} tidak lebih kecil dari {previous}.", "Perbaiki kata arah perubahan atau angka acuannya.", evidence=f"current={current}; previous={previous}", status="FAIL"))
    return findings


def _sentence_direction_check(block: TextBlock, sentence: str) -> List[Finding]:
    """Check only high-confidence current-vs-previous patterns.

    This avoids false positives from age ranges (20-30), chart numbers (Grafik 4),
    expenditure ranges (Rp4,1-5 juta), and list sentences using "masing-masing".
    """
    findings: List[Finding] = []
    s = normalize_ws(sentence)
    low = s.lower()

    # Pattern: sebesar 123,0, meningkat/lebih tinggi ... sebesar 122,9
    patterns = [
        (r"sebesar\s+(\d{1,4}[,.]\d+)\D{0,120}(meningkat|lebih tinggi|naik)\D{0,120}sebesar\s+(\d{1,4}[,.]\d+)", "up"),
        (r"sebesar\s+(\d{1,4}[,.]\d+)\D{0,120}(lebih rendah|menurun|turun)\D{0,120}sebesar\s+(\d{1,4}[,.]\d+)", "down"),
        (r"tercatat\s+(?:sebesar\s+)?(\d{1,4}[,.]\d+)\D{0,120}(lebih tinggi|meningkat)\D{0,120}(?:sebesar\s+)?(\d{1,4}[,.]\d+)", "up"),
        (r"tercatat\s+(?:sebesar\s+)?(\d{1,4}[,.]\d+)\D{0,120}(lebih rendah|menurun)\D{0,120}(?:sebesar\s+)?(\d{1,4}[,.]\d+)", "down"),
        (r"of\s+(\d{1,4}\.\d+)\D{0,80}(up from|higher than|increased from)\D{0,80}(\d{1,4}\.\d+)", "up"),
        (r"to\s+(\d{1,4}\.\d+)\D{0,80}from\s+(\d{1,4}\.\d+)", "up"),
        (r"of\s+(\d{1,4}\.\d+)\D{0,80}(lower than|retreating from|down from)\D{0,80}(\d{1,4}\.\d+)", "down"),
    ]
    for pattern, direction in patterns:
        for m in re.finditer(pattern, low, flags=re.IGNORECASE):
            # In some patterns group 2 is direction, in others group 2 is previous.
            nums = re.findall(r"\d{1,4}[,.]\d+", m.group(0))
            if len(nums) >= 2:
                current, previous = _parse_num(nums[0]), _parse_num(nums[1])
                findings.extend(_compare_current_previous(block, s, current, previous, direction))

    # Pattern for paired lists using masing-masing: current list and previous list.
    # Example: masing-masing sebesar 108,8 dan 112,6, lebih tinggi dari bulan sebelumnya sebesar 107,8 dan 109,2
    if "masing-masing" in low and ("lebih tinggi" in low or "lebih rendah" in low):
        parts = re.findall(r"sebesar\s+((?:\d{1,4}[,.]\d+)(?:\s*(?:,|dan)\s*\d{1,4}[,.]\d+)*)", low)
        if len(parts) >= 2:
            current_nums = [_parse_num(x) for x in re.findall(r"\d{1,4}[,.]\d+", parts[0])]
            previous_nums = [_parse_num(x) for x in re.findall(r"\d{1,4}[,.]\d+", parts[1])]
            direction = "up" if "lebih tinggi" in low else "down"
            for cur, prev in zip(current_nums, previous_nums):
                findings.extend(_compare_current_previous(block, s, cur, prev, direction))

    # Stable claims only when current and previous are explicit in the same sentence.
    if "relatif stabil" in low and "dibanding" in low:
        nums = re.findall(r"\d{1,4}[,.]\d+", low)
        if len(nums) >= 2:
            current, previous = _parse_num(nums[0]), _parse_num(nums[1])
            if abs(current - previous) > Decimal("1.0"):
                findings.append(Finding("MEDIUM", "Logika Narasi", block.file_name, block.location, excerpt(sentence), f"Narasi menyatakan relatif stabil, namun perubahan {current} vs {previous} lebih dari 1 poin.", "Pastikan threshold 'relatif stabil' sesuai pedoman redaksi/statistik.", evidence=f"selisih={abs(current-previous)}"))
    return findings


def check_direction_and_logic(blocks: Iterable[TextBlock]) -> List[Finding]:
    findings: List[Finding] = []
    for b in blocks:
        if b.file_type not in {"docx", "pdf"}:
            continue
        for sent in split_sentences(b.text):
            findings.extend(_sentence_direction_check(b, sent))

            # Optimistic/pessimistic logic only for likely index values (100-200 with decimal).
            # This avoids misreading page/chart numbers, age ranges, and expenditure ranges as index values.
            s = sent.lower()
            likely_index_values = []
            for raw in re.findall(r"\d{1,4}[,.]\d+", sent):
                val = normalize_number(raw)
                if val is not None and Decimal("50") <= val <= Decimal("200") and val != Decimal("100"):
                    likely_index_values.append(val)
            if contains_any(s, ["level optimis", "zona optimis", "optimistic level", "optimistic"]):
                for n in likely_index_values:
                    if n < Decimal("100"):
                        findings.append(Finding("HIGH", "Logika Indeks", b.file_name, b.location, excerpt(sent), f"Kalimat menyatakan optimis, tetapi ada angka indeks {n} di bawah 100.", "Cek ulang klaim optimis/pesimis atau angka indeks terkait.", status="FAIL"))
            if contains_any(s, ["zona pesimis", "level pesimis", "pessimistic"]):
                for n in likely_index_values:
                    if n > Decimal("100"):
                        findings.append(Finding("HIGH", "Logika Indeks", b.file_name, b.location, excerpt(sent), f"Kalimat menyatakan pesimis, tetapi ada angka indeks {n} di atas 100.", "Cek ulang klaim optimis/pesimis atau angka indeks terkait.", status="FAIL"))
    return findings


