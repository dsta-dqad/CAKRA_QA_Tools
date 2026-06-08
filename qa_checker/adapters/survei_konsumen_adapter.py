from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Tuple

from qa_checker.legacy_checkers import build_excel_context_index
from .base_adapter import SourceValue


class SurveiKonsumenAdapter:
    """Excel adapter for Survei Konsumen.

    It wraps the proven v8 contextual Excel index builder, then converts the
    output into a generic adapter format. This keeps the Survei Konsumen logic
    stable while making future document types pluggable.
    """

    document_type = "survei_konsumen"

    def build_index(self, xlsx_path: str | Path) -> Dict[Tuple[str, str], List[SourceValue]]:
        raw = build_excel_context_index(xlsx_path)
        result: Dict[Tuple[str, str], List[SourceValue]] = {}
        source_file = Path(xlsx_path).name
        for key, values in raw.items():
            code, period = key
            converted: List[SourceValue] = []
            for value, loc in values:
                sheet = ""
                cell = ""
                # loc format example: file.xlsx | Sheet 'Tabel 1' | Cell FU9 | IKK Maret 2026
                parts = [p.strip() for p in str(loc).split("|")]
                for part in parts:
                    if part.startswith("Sheet "):
                        sheet = part.replace("Sheet ", "").strip("'")
                    elif part.startswith("Cell "):
                        cell = part.replace("Cell ", "").strip()
                converted.append(SourceValue(code, period, Decimal(value), sheet, cell, source_file))
            result[key] = converted
        return result
