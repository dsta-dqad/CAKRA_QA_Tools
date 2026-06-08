from pathlib import Path

from qa_checker.core.config_loader import load_terms_and_template
from qa_checker.adapters.registry import get_adapter


def test_template_loads():
    root = Path(__file__).resolve().parents[1]
    cfg = load_terms_and_template(root / "config" / "terms.json", document_type="survei_konsumen")
    assert cfg["_document_type"] == "survei_konsumen"
    assert cfg["_template"]["display_name"] == "Survei Konsumen"
    assert any(i["code"] == "IKK" for i in cfg["_template"]["indicators"])


def test_adapter_registry_returns_survei_konsumen_adapter():
    adapter = get_adapter("survei_konsumen")
    assert adapter.document_type == "survei_konsumen"
