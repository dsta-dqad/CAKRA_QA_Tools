from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import yaml
except Exception:  # pragma: no cover - PyYAML is in requirements
    yaml = None


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _read_yaml(path: Path) -> Dict[str, Any]:
    if yaml is None:
        raise RuntimeError("PyYAML belum terinstall. Jalankan: python -m pip install PyYAML")
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Template harus berupa mapping/object: {path}")
    return data


def load_template(template_path: str | Path) -> Dict[str, Any]:
    path = Path(template_path)
    if not path.exists():
        raise FileNotFoundError(f"Template tidak ditemukan: {path}")
    if path.suffix.lower() in {".yaml", ".yml"}:
        return _read_yaml(path)
    if path.suffix.lower() == ".json":
        return _read_json(path)
    raise ValueError(f"Format template belum didukung: {path.suffix}")


def resolve_template_path(
    document_type: str = "survei_konsumen",
    template_path: Optional[str | Path] = None,
    project_root: Optional[str | Path] = None,
) -> Path:
    if template_path:
        return Path(template_path)
    root = Path(project_root) if project_root else Path.cwd()
    candidates = [
        root / "templates" / f"{document_type}.yaml",
        root / "templates" / f"{document_type}.yml",
        Path(__file__).resolve().parents[2] / "templates" / f"{document_type}.yaml",
        Path(__file__).resolve().parents[2] / "templates" / f"{document_type}.yml",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"Template untuk document_type='{document_type}' tidak ditemukan.")


def load_terms_and_template(
    config_path: str | Path,
    document_type: str = "survei_konsumen",
    template_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Load legacy terms.json and attach a scalable document template.

    The legacy v8 checkers still expect the terms dictionary. To preserve all v8
    behaviour, we keep that structure and add a non-breaking `_template` key.
    Future checkers/adapters can read `_template` without changing old logic.
    """
    terms_path = Path(config_path)
    terms = _read_json(terms_path) if terms_path.exists() else {}
    root = terms_path.parent.parent if terms_path.parent.name == "config" else Path.cwd()
    tpl_path = resolve_template_path(document_type=document_type, template_path=template_path, project_root=root)
    template = load_template(tpl_path)
    terms.setdefault("_template", template)
    terms.setdefault("_template_path", str(tpl_path))
    terms.setdefault("_document_type", template.get("document_type", document_type))
    return terms


def enabled_rule(config: Dict[str, Any], rule_name: str, default: bool = True) -> bool:
    template = config.get("_template", {}) if isinstance(config, dict) else {}
    rules = template.get("rules", {}) if isinstance(template, dict) else {}
    return bool(rules.get(rule_name, default))
