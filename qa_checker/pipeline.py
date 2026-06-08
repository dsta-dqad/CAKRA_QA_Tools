from __future__ import annotations

from typing import Dict, Optional

from qa_checker.core.pipeline import run_pipeline as _run_pipeline


def run_pipeline(
    id_docx: Optional[str],
    en_docx: Optional[str],
    pdf: Optional[str],
    xlsx: Optional[str],
    config_path: str,
    output_dir: str,
    document_type: str = "survei_konsumen",
    template_path: Optional[str] = None,
    wordlist_path: Optional[str] = None,
) -> Dict[str, object]:
    return _run_pipeline(
        id_docx=id_docx,
        en_docx=en_docx,
        pdf=pdf,
        xlsx=xlsx,
        config_path=config_path,
        output_dir=output_dir,
        document_type=document_type,
        template_path=template_path,
        wordlist_path=wordlist_path,
    )
