"""Advisor bot service: builds grounded portfolio + market context and asks
an LLM to reason over it under a strict JSON contract.

Public entry point: :func:`run_advisor` in ``advisor.py``.
"""

from app.services.advisor.advisor import AdvisorError, run_advisor

__all__ = ["AdvisorError", "run_advisor"]
