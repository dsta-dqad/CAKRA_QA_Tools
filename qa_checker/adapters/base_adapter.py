from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Protocol, Tuple


@dataclass(frozen=True)
class SourceValue:
    indicator_code: str
    period: str
    value: Decimal
    sheet: str
    cell: str
    source_file: str


class SourceDataAdapter(Protocol):
    document_type: str

    def build_index(self, xlsx_path: str | Path) -> Dict[Tuple[str, str], List[SourceValue]]:
        ...
