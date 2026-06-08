"""Document extraction facade.

This wrapper preserves the v8 extraction logic while giving the scalable version
stable import paths for future file types such as PPTX, CSV, JSON, or database
extractors.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from qa_checker.legacy_extractors import extract_docx, extract_pdf, extract_xlsx, load_inputs
from qa_checker.models import TextBlock

__all__ = ["extract_docx", "extract_pdf", "extract_xlsx", "load_inputs", "TextBlock"]


def load_document_inputs(
    id_docx: Optional[str] = None,
    en_docx: Optional[str] = None,
    pdf: Optional[str] = None,
    xlsx: Optional[str] = None,
    enable_pdf_ocr: bool = True,
) -> Dict[str, List[TextBlock]]:
    return load_inputs(
        id_docx=id_docx,
        en_docx=en_docx,
        pdf=pdf,
        xlsx=xlsx,
        enable_pdf_ocr=enable_pdf_ocr,
    )
