from __future__ import annotations

from typing import Iterable, List

from qa_checker.models import Finding, TextBlock
from qa_checker.legacy_checkers import (
    check_narrative_numbers_against_sources,
    check_narrative_against_excel_context,
    check_pdf_text_extractability,
    check_pdf_visual_numbers_against_excel,
    check_pdf_ocr_availability,
)
from qa_checker.core.config_loader import enabled_rule


def run_source_number_checks(narrative_blocks: Iterable[TextBlock], source_blocks: Iterable[TextBlock], config: dict) -> List[Finding]:
    if not enabled_rule(config, "validate_data_vs_excel", True):
        return []
    return check_narrative_numbers_against_sources(narrative_blocks, source_blocks)


def run_contextual_excel_checks(blocks: Iterable[TextBlock], xlsx_path: str, config: dict) -> List[Finding]:
    if not enabled_rule(config, "validate_data_vs_excel", True):
        return []
    return check_narrative_against_excel_context(blocks, xlsx_path)


def run_pdf_checks(pdf_blocks: Iterable[TextBlock], xlsx_path: str | None, config: dict) -> List[Finding]:
    findings: List[Finding] = []
    if enabled_rule(config, "validate_pdf_ocr", True):
        findings.extend(check_pdf_ocr_availability(pdf_blocks))
    if xlsx_path and enabled_rule(config, "validate_pdf_vs_excel", True):
        findings.extend(check_pdf_visual_numbers_against_excel(pdf_blocks, xlsx_path))
    findings.extend(check_pdf_text_extractability(pdf_blocks))
    return findings
