from __future__ import annotations

"""Generic writing-format checker for Custom / Generic documents.

The checker is intentionally rule-based and lightweight so it can run quickly on
uploaded Word/PDF files without an API call. It focuses on common editorial
issues that are safe to detect automatically:

- lower-case letter at the beginning of a sentence;
- double or excessive spaces;
- unnecessary space before punctuation;
- missing space after punctuation;
- repeated punctuation such as "!!" or ",,".
"""

import re
from typing import Iterable, List, Set, Tuple

from qa_checker.models import Finding, TextBlock
from qa_checker.utils import excerpt

SUPPORTED_FILE_TYPES = {"docx", "pdf"}
NOISE_TOKENS = {"arz"}

# Sentence start: beginning of block, or after . ! ? followed by whitespace.
_SENTENCE_START_RE = re.compile(
    r"(^|[.!?]\s+)([a-zà-ÿ])",
    flags=re.UNICODE,
)
_DOUBLE_SPACE_RE = re.compile(r"(?<!\n)[ \t]{2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"[ \t]+([,.;:!?%])")
# Missing space after punctuation, excluding decimal numbers and abbreviation-like
# tokens such as "U.S.". This catches examples like "naik.Tekanan" or "baik,namun".
_MISSING_SPACE_AFTER_PUNCT_RE = re.compile(
    r"(?<!\b[A-Za-z])(?<!\d)([,.;:!?])(?=[A-Za-zÀ-ÿ])(?!\.)",
    flags=re.UNICODE,
)
_REPEATED_PUNCT_RE = re.compile(r"([,;:!?])\1+|(?<!\.)\.\.\.\.+|(?<!\.)\.\.(?!\.)")


def _is_ocr_block(block: TextBlock) -> bool:
    return block.file_type == "pdf" and "OCR" in (block.location or "")


def _is_noise_block(block: TextBlock) -> bool:
    """Skip tiny extraction artefacts that are not reliable editorial text.

    PDF and DOCX extractors may expose page numbers, bullets, or hidden template
    anchors such as ``arz`` as separate blocks. These fragments are not useful
    for capitalization/punctuation QA and would create false findings.
    """
    text = (block.text or "").strip()
    compact = re.sub(r"\s+", "", text)
    if not compact:
        return True
    if compact.lower() in NOISE_TOKENS:
        return True
    if len(compact) <= 3 and (compact.isalpha() or compact.isdigit()):
        return True
    if re.fullmatch(r"[•·*\-–—_.,;:!?|/\\]+", compact):
        return True
    return False


def _context(text: str, start: int, end: int, radius: int = 70) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    snippet = text[left:right].replace("\n", " ")
    return excerpt(snippet, 180)


def _add_finding(
    findings: List[Finding],
    seen: Set[Tuple[str, str, str, int]],
    block: TextBlock,
    match_start: int,
    match_end: int,
    category: str,
    issue: str,
    suggestion: str,
    evidence: str,
    severity: str = "LOW",
) -> None:
    key = (block.file_name, block.location, category, match_start)
    if key in seen:
        return
    seen.add(key)
    findings.append(
        Finding(
            severity,
            category,
            block.file_name,
            block.location,
            _context(block.text or "", match_start, match_end),
            issue,
            suggestion,
            evidence=evidence,
            status="WARNING",
        )
    )


def _check_sentence_capitalization(block: TextBlock, findings: List[Finding], seen: Set[Tuple[str, str, str, int]]) -> None:
    text = block.text or ""
    for match in _SENTENCE_START_RE.finditer(text):
        letter = match.group(2)
        letter_pos = match.start(2)

        # Avoid flagging URL/email fragments or file-like strings.
        before = text[max(0, letter_pos - 12):letter_pos].lower()
        if "http://" in before or "https://" in before or "www." in before or "@" in before:
            continue

        word_match = re.match(r"[A-Za-zÀ-ÿ]+", text[letter_pos:], flags=re.UNICODE)
        word = word_match.group(0) if word_match else letter
        suggestion_word = word[:1].upper() + word[1:]

        _add_finding(
            findings,
            seen,
            block,
            letter_pos,
            letter_pos + len(word),
            "Custom / Generic - Kapitalisasi",
            f"Awal kalimat menggunakan huruf kecil: '{word}'.",
            f"Gunakan huruf kapital di awal kalimat: '{suggestion_word}'.",
            evidence=f"lowercase_sentence_start={word}",
            severity="LOW",
        )


def _check_spacing_and_punctuation(block: TextBlock, findings: List[Finding], seen: Set[Tuple[str, str, str, int]]) -> None:
    text = block.text or ""

    for match in _DOUBLE_SPACE_RE.finditer(text):
        _add_finding(
            findings,
            seen,
            block,
            match.start(),
            match.end(),
            "Custom / Generic - Spasi",
            "Terdapat spasi ganda atau spasi berlebih.",
            "Ubah menjadi satu spasi.",
            evidence=f"spaces={len(match.group(0))}",
            severity="LOW",
        )

    for match in _SPACE_BEFORE_PUNCT_RE.finditer(text):
        punct = match.group(1)
        _add_finding(
            findings,
            seen,
            block,
            match.start(),
            match.end(),
            "Custom / Generic - Tanda Baca",
            f"Terdapat spasi sebelum tanda baca '{punct}'.",
            f"Hapus spasi sebelum tanda baca '{punct}'.",
            evidence=f"space_before_punctuation={punct}",
            severity="LOW",
        )

    for match in _MISSING_SPACE_AFTER_PUNCT_RE.finditer(text):
        punct = match.group(1)
        _add_finding(
            findings,
            seen,
            block,
            match.start(),
            match.end(),
            "Custom / Generic - Tanda Baca",
            f"Tidak ada spasi setelah tanda baca '{punct}'.",
            f"Tambahkan satu spasi setelah tanda baca '{punct}'.",
            evidence=f"missing_space_after_punctuation={punct}",
            severity="LOW",
        )

    for match in _REPEATED_PUNCT_RE.finditer(text):
        token = match.group(0)
        _add_finding(
            findings,
            seen,
            block,
            match.start(),
            match.end(),
            "Custom / Generic - Tanda Baca",
            f"Tanda baca berulang tidak wajar: '{token}'.",
            "Gunakan satu tanda baca yang sesuai. Gunakan elipsis '...' hanya jika memang diperlukan.",
            evidence=f"repeated_punctuation={token}",
            severity="LOW",
        )


def run(blocks: Iterable[TextBlock], config: dict | None = None) -> List[Finding]:
    """Run generic capitalization, spacing, and punctuation checks."""
    findings: List[Finding] = []
    seen: Set[Tuple[str, str, str, int]] = set()

    template = config.get("_template", {}) if isinstance(config, dict) else {}
    check_ocr = bool(template.get("generic_format_check_ocr", False))

    for block in blocks:
        if block.file_type not in SUPPORTED_FILE_TYPES:
            continue
        if not (block.text or "").strip():
            continue
        if _is_noise_block(block):
            continue
        if _is_ocr_block(block) and not check_ocr:
            continue
        _check_sentence_capitalization(block, findings, seen)
        _check_spacing_and_punctuation(block, findings, seen)

    return findings
