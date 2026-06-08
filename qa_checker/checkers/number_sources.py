from .common import *  # noqa: F403

def build_number_inventory(blocks: Iterable[TextBlock]) -> Dict[str, List[TextBlock]]:
    inv: Dict[str, List[TextBlock]] = defaultdict(list)
    for b in blocks:
        for n in extract_numbers(b.text, ignore_years=True, ignore_threshold_100=False):
            # Ignore small integers that often refer to grafik/table/page numbers.
            if n == n.to_integral_value() and n < Decimal("20"):
                continue
            inv[decimal_key(n)].append(b)
    return inv


def check_narrative_numbers_against_sources(narrative_blocks: Iterable[TextBlock], source_blocks: Iterable[TextBlock]) -> List[Finding]:
    findings: List[Finding] = []
    source_inv = build_number_inventory(source_blocks)
    for b in narrative_blocks:
        for n in extract_numbers(b.text, ignore_years=True, ignore_threshold_100=False):
            # Skip threshold 100 and small graph refs.
            if n == Decimal("100") or (n == n.to_integral_value() and n < Decimal("20")):
                continue
            key = decimal_key(n)
            if key not in source_inv:
                findings.append(Finding("MEDIUM", "Data vs Narasi - Angka", b.file_name, b.location, excerpt(b.text), f"Angka {n} muncul di narasi tetapi tidak ditemukan pada sumber pembanding yang diekstrak.", "Cek kembali angka pada Excel/PDF atau tambahkan toleransi jika angka berasal dari grafik visual yang tidak terbaca teks.", evidence=f"number={n}"))
    return findings


