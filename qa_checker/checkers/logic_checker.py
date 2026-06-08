from __future__ import annotations

from typing import Iterable, List

from qa_checker.models import Finding, TextBlock
from qa_checker.legacy_checkers import check_direction_and_logic as _check_direction_and_logic
from qa_checker.core.config_loader import enabled_rule


def run(blocks: Iterable[TextBlock], config: dict) -> List[Finding]:
    if not enabled_rule(config, "validate_direction", True):
        return []
    return _check_direction_and_logic(blocks)
