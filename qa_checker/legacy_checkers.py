"""Backward-compatible facade for checker functions.

The original project kept all checker logic in this file. The implementation is
now split into focused modules under ``qa_checker.checkers`` so each checker is
easier to read, maintain, test, and extend. Existing imports from
``qa_checker.legacy_checkers`` continue to work.
"""
from __future__ import annotations

from .checkers.common import load_terms
from .checkers.text_quality import check_text_quality
from .checkers.terminology import check_terminology
from .checkers.logic import check_direction_and_logic
from .checkers.number_sources import (
    build_number_inventory,
    check_narrative_numbers_against_sources,
)
from .checkers.bilingual import check_bilingual_alignment
from .checkers.excel_context import (
    build_excel_context_index,
    check_narrative_against_excel_context,
)
from .checkers.pdf import (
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
    "build_number_inventory",
    "check_narrative_numbers_against_sources",
    "check_bilingual_alignment",
    "build_excel_context_index",
    "check_narrative_against_excel_context",
    "check_pdf_ocr_availability",
    "check_pdf_text_extractability",
    "check_pdf_visual_numbers_against_excel",
    "summarize_findings",
]
