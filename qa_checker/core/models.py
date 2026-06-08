"""Core data models.

The canonical dataclasses stay in qa_checker.models for backward compatibility
with v8. This module re-exports them so new scalable modules can import from a
clearer namespace without breaking old code/tests.
"""
from qa_checker.models import Finding, TextBlock

__all__ = ["Finding", "TextBlock"]
