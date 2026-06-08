from __future__ import annotations

"""Main QA pipeline orchestration.

The public function `run_pipeline` is kept for backward compatibility, while the
implementation is split into small methods that are easier to test, read, and
extend for new document types.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from qa_checker.adapters.registry import get_adapter
from qa_checker.checkers.bilingual_checker import run as run_bilingual
from qa_checker.checkers.logic_checker import run as run_logic
from qa_checker.checkers.number_consistency_checker import (
    run_contextual_excel_checks,
    run_pdf_checks,
    run_source_number_checks,
)
from qa_checker.checkers.terminology_checker import run as run_terminology
from qa_checker.checkers.text_quality_checker import run as run_text_quality
from qa_checker.checkers.generic_typo_checker import run as run_generic_typo
from qa_checker.checkers.generic_format_checker import run as run_generic_format
from qa_checker.core.config_loader import enabled_rule, load_terms_and_template
from qa_checker.extractors.document_extractors import load_document_inputs
from qa_checker.models import Finding, TextBlock
from qa_checker.report import export_html, export_xlsx


@dataclass(frozen=True)
class PipelineRequest:
    id_docx: Optional[str]
    en_docx: Optional[str]
    pdf: Optional[str]
    xlsx: Optional[str]
    config_path: str
    output_dir: str
    document_type: str = "survei_konsumen"
    template_path: Optional[str] = None
    wordlist_path: Optional[str] = None


@dataclass(frozen=True)
class PipelineResult:
    findings: List[Finding]
    blocks: Dict[str, List[TextBlock]]
    xlsx_report: str
    html_report: str
    document_type: str
    template: Dict[str, Any]
    adapter_index_size: int = 0

    def to_dict(self) -> Dict[str, object]:
        """Return the legacy dictionary shape expected by CLI/UI/tests."""
        return {
            "findings": self.findings,
            "blocks": self.blocks,
            "xlsx_report": self.xlsx_report,
            "html_report": self.html_report,
            "document_type": self.document_type,
            "template": self.template,
            "adapter_index_size": self.adapter_index_size,
        }


class QAPipeline:
    """Coordinate extraction, checking, and report export."""

    def __init__(self, request: PipelineRequest) -> None:
        self.request = request
        self.config: Dict[str, Any] = {}
        self.template: Dict[str, Any] = {}
        self.resolved_document_type = request.document_type
        self.adapter_index_size = 0
        self.blocks: Dict[str, List[TextBlock]] = {"id": [], "en": [], "pdf": [], "xlsx": []}
        self.findings: List[Finding] = []

    def run(self) -> PipelineResult:
        self._load_config()
        self._build_adapter_index()
        self._extract_inputs()
        self._run_document_checks()
        self._run_source_number_checks()
        self._run_pdf_checks()
        self._run_bilingual_checks()
        xlsx_report, html_report = self._export_reports()
        return PipelineResult(
            findings=self.findings,
            blocks=self.blocks,
            xlsx_report=str(xlsx_report),
            html_report=str(html_report),
            document_type=self.resolved_document_type,
            template=self.template,
            adapter_index_size=self.adapter_index_size,
        )

    def _load_config(self) -> None:
        self.config = load_terms_and_template(
            self.request.config_path,
            document_type=self.request.document_type,
            template_path=self.request.template_path,
        )
        self.template = self.config.get("_template", {})
        self.resolved_document_type = self.config.get("_document_type", self.request.document_type)

    def _build_adapter_index(self) -> None:
        """Build optional adapter index without blocking proven legacy checks."""
        if not self.request.xlsx:
            return
        adapter = get_adapter(self.resolved_document_type)
        try:
            adapter_index = adapter.build_index(self.request.xlsx)
        except Exception:
            # Adapter parsing is an extensibility layer. Legacy contextual Excel
            # checks still run below, so a future adapter issue should not break
            # the current Survei Konsumen workflow.
            self.adapter_index_size = 0
            return
        self.adapter_index_size = sum(len(values) for values in adapter_index.values()) if adapter_index else 0

    def _extract_inputs(self) -> None:
        enable_pdf_ocr = bool(self.template.get("generic_enable_pdf_ocr", True))
        self.blocks = load_document_inputs(
            id_docx=self.request.id_docx,
            en_docx=self.request.en_docx,
            pdf=self.request.pdf,
            xlsx=self.request.xlsx,
            enable_pdf_ocr=enable_pdf_ocr,
        )

    def _run_document_checks(self) -> None:
        document_blocks = self.blocks.get("id", []) + self.blocks.get("en", []) + self.blocks.get("pdf", [])
        docx_blocks = self.blocks.get("id", []) + self.blocks.get("en", [])

        if enabled_rule(self.config, "validate_generic_wordlist_typo", False):
            # Pass all blocks (docx + pdf) so single-file PDF uploads are also checked
            self.findings.extend(run_generic_typo(document_blocks, self.config, self.request.wordlist_path))

        if enabled_rule(self.config, "validate_generic_format", False):
            self.findings.extend(run_generic_format(document_blocks, self.config))

        if enabled_rule(self.config, "validate_text_quality", True):
            self.findings.extend(run_text_quality(document_blocks, self.config))
        if enabled_rule(self.config, "validate_terminology", True):
            self.findings.extend(run_terminology(document_blocks, self.config))
        if enabled_rule(self.config, "validate_direction", True):
            self.findings.extend(run_logic(document_blocks, self.config))

    def _run_source_number_checks(self) -> None:
        source_blocks = self.blocks.get("pdf", []) + self.blocks.get("xlsx", [])
        if not enabled_rule(self.config, "validate_data_vs_excel", True):
            return

        if source_blocks:
            self.findings.extend(run_source_number_checks(self.blocks.get("id", []), source_blocks, self.config))
            if self.blocks.get("en"):
                self.findings.extend(run_source_number_checks(self.blocks.get("en", []), source_blocks, self.config))

        if not self.request.xlsx:
            return
        self.findings.extend(run_contextual_excel_checks(self.blocks.get("id", []), self.request.xlsx, self.config))
        if self.blocks.get("en"):
            self.findings.extend(run_contextual_excel_checks(self.blocks.get("en", []), self.request.xlsx, self.config))
        if self.blocks.get("pdf"):
            self.findings.extend(run_contextual_excel_checks(self.blocks.get("pdf", []), self.request.xlsx, self.config))

    def _run_pdf_checks(self) -> None:
        if enabled_rule(self.config, "validate_pdf_vs_excel", True) and self.blocks.get("pdf"):
            self.findings.extend(run_pdf_checks(self.blocks.get("pdf", []), self.request.xlsx, self.config))

    def _run_bilingual_checks(self) -> None:
        if enabled_rule(self.config, "validate_bilingual", True) and self.blocks.get("id") and self.blocks.get("en"):
            self.findings.extend(run_bilingual(self.blocks["id"], self.blocks["en"], self.config))

    def _export_reports(self) -> tuple[Path, Path]:
        output_dir = Path(self.request.output_dir)
        xlsx_report = export_xlsx(self.findings, self.blocks, output_dir / "qa_report.xlsx")
        html_report = export_html(self.findings, output_dir / "qa_report.html")
        return xlsx_report, html_report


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
    """Run the QA pipeline and return the legacy dictionary result."""
    request = PipelineRequest(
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
    return QAPipeline(request).run().to_dict()
