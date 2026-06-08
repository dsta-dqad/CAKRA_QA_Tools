from __future__ import annotations

from typing import Iterable, List

from qa_checker.models import Finding, TextBlock
from qa_checker.legacy_checkers import check_bilingual_alignment as _check_bilingual_alignment
from qa_checker.core.config_loader import enabled_rule


def run(id_blocks: Iterable[TextBlock], en_blocks: Iterable[TextBlock], config: dict) -> List[Finding]:
    if not enabled_rule(config, "validate_bilingual", True):
        return []
    return _check_bilingual_alignment(id_blocks, en_blocks, config)
