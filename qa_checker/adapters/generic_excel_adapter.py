from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

from .base_adapter import SourceValue


class GenericExcelAdapter:
    """Placeholder adapter for future report types.

    The generic adapter is intentionally conservative. New report types should
    implement their own mapping from Excel layout to indicator-period-value.
    """

    document_type = "custom"

    def build_index(self, xlsx_path: str | Path) -> Dict[Tuple[str, str], List[SourceValue]]:
        return {}
