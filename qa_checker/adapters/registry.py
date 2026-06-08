from __future__ import annotations

from .generic_excel_adapter import GenericExcelAdapter
from .survei_konsumen_adapter import SurveiKonsumenAdapter


def get_adapter(document_type: str):
    adapters = {
        "survei_konsumen": SurveiKonsumenAdapter,
        "custom": GenericExcelAdapter,
    }
    return adapters.get(document_type, GenericExcelAdapter)()
