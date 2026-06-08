"""Focused checker modules and backward-compatible exports."""
from __future__ import annotations

from .common import load_terms
from .text_quality import check_text_quality
from .terminology import check_terminology
from .logic import check_direction_and_logic, _sentence_direction_check
from .number_sources import build_number_inventory, check_narrative_numbers_against_sources
from .bilingual import check_bilingual_alignment, _bilingual_relevant_numbers
from .excel_context import build_excel_context_index, check_narrative_against_excel_context, _extract_claimed_numbers_after_value_marker
from .pdf import (
    check_pdf_ocr_availability,
    check_pdf_text_extractability,
    check_pdf_visual_numbers_against_excel,
    summarize_findings,
)

__all__ = [
    "load_terms",
    "check_text_quality",
    "check_terminology",
    "check_direction_and_logic",
    "_sentence_direction_check",
    "build_number_inventory",
    "check_narrative_numbers_against_sources",
    "check_bilingual_alignment",
    "_bilingual_relevant_numbers",
    "build_excel_context_index",
    "check_narrative_against_excel_context",
    "_extract_claimed_numbers_after_value_marker",
    "check_pdf_ocr_availability",
    "check_pdf_text_extractability",
    "check_pdf_visual_numbers_against_excel",
    "summarize_findings",
]
